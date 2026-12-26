"""The turn loop: retrieve, call the LLM with tools, update the cart, reply.

Replies are written in code from cart results, so the model's free text
is never shown or spoken and can never state a price (PLAN rule 7). Phase
changes go through `next_phase`, so the model cannot skip the closing check
(PLAN rule 6).
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from drivethru.agent.classify import Answer, keyword_answer, parse_label
from drivethru.agent.phases import OrderPhase, PhaseEvent, next_phase
from drivethru.agent.prompts import (
    CLASSIFY_SYSTEM_PROMPT,
    CONFIRM_QUESTION,
    MORE_ITEMS_QUESTION,
    ORDER_SYSTEM_PROMPT,
    menu_context,
)
from drivethru.cart import CartError, CartTools, Order
from drivethru.menu import MenuError
from drivethru.menu.models import MenuItem
from drivethru.llm import LLMClient, LLMError, Message, ToolCall, ToolSpec
from drivethru.retrieval import Retriever

END_ITEMS = "end_items"
END_ITEMS_SPEC = ToolSpec(
    name=END_ITEMS,
    description=(
        "Call when the customer says they are finished ordering. "
        "The order is then read back for confirmation."
    ),
    parameters={"type": "object", "properties": {}},
)
_CHANGE_KEYS = ("added", "updated", "removed")


@dataclass(frozen=True)
class TurnResult:
    """What the customer should hear next, and the phase the order is now in."""

    reply: str
    phase: OrderPhase


class Agent:
    """Runs one order. Call `handle_turn` once per customer utterance."""

    def __init__(
        self,
        llm: LLMClient,
        order: Order,
        retriever: Retriever | None = None,
        *,
        top_k: int = 5,
        max_rounds: int = 4,
        history_limit: int = 40,
    ) -> None:
        """Set up one order's agent.

        `llm` answers each turn, `order` is the cart it edits, and `retriever`
        picks the menu items shown to the model (BM25 when omitted). `top_k`
        is how many items to retrieve, `max_rounds` caps tool rounds per turn,
        and `history_limit` caps the messages kept between turns.
        """
        self._llm = llm
        self._order = order
        self._cart = CartTools(order, retriever)
        self._top_k = top_k
        self._max_rounds = max_rounds
        self._history_limit = history_limit
        self._history: list[Message] = []
        self._specs: tuple[ToolSpec, ...] = (*CartTools.specs(), END_ITEMS_SPEC)
        self.phase = OrderPhase.TAKING_ITEMS

    def handle_turn(self, utterance: str) -> TurnResult:
        """Handle one customer utterance and return the reply and the new phase.

        If the model backend fails partway through, the turn is undone (cart,
        phase and history) and the customer is asked to repeat. Without the
        rollback, a retry would apply the same items twice.

        Every utterance and reply is kept in the history, including the gate
        answers, so the model knows what the customer is responding to.
        """
        phase, cart_state, history = self.phase, self._order.snapshot(), list(self._history)
        try:
            self._history.append(Message(role="user", content=utterance))
            result = self._dispatch(utterance)
        except LLMError:
            self.phase = phase
            self._order.restore(cart_state)
            self._history = history
            return TurnResult("Sorry, I'm having trouble right now. Could you say that again?", phase)
        self._history.append(Message(role="assistant", content=result.reply))
        self._trim_history()
        return result

    def _dispatch(self, utterance: str) -> TurnResult:
        """Route the utterance to the handler for the current phase."""
        if self.phase is OrderPhase.DONE:
            return TurnResult("Your order has been already placed. Thank you so much!", self.phase)
        if self.phase is OrderPhase.CONFIRMING_END:
            return self._answer_more_items(utterance)
        if self.phase is OrderPhase.READ_BACK:
            return self._answer_read_back(utterance)
        return self._take_items(utterance)

    # Item-taking turn: the model proposes tool calls, the cart applies them.

    def _take_items(
        self, utterance: str, prompt: str = "Sorry, what would you like to order?"
    ) -> TurnResult:
        """Run one item-taking turn: apply the model's tool calls and pick the reply.

        A successful add, update or remove moves the order to CONFIRMING_END
        and asks "Anything else?". An end_items request on a non-empty order
        goes straight to the read-back. Otherwise the reply reports errors, or
        is `prompt` when the model did nothing.

        If an item still needs a size, the reply ends with that question and
        the phase stays TAKING_ITEMS, so the answer comes back here.
        """
        items = self._cart.retriever.search(utterance, k=self._top_k)
        steps, end_requested = self._run_tools(utterance, items)
        changes = [r for _, r in steps if any(k in r for k in _CHANGE_KEYS)]
        failed = _unrecovered_errors(steps)
        errors = _unique(f"{r['error']}." for r in failed if "question" not in r)
        questions = _unique(r["question"] for r in failed if "question" in r)

        if questions:
            spoken = [_describe_change(r) for r in changes]
            return TurnResult(" ".join([*spoken, *errors, *questions]), self.phase)

        if changes:
            self._move(PhaseEvent.ITEM_CHANGED)
            spoken = [_describe_change(r) for r in changes] + errors
            return TurnResult(" ".join([*spoken, "Anything else?"]), self.phase)

        if end_requested and self._order.lines():
            self._move(PhaseEvent.END_ITEMS)
            return self._read_back()

        if end_requested:
            return TurnResult(
                "You haven't ordered anything yet. What would you like?", self.phase
            )
        if errors:
            return TurnResult(" ".join([*errors, "What would you like to order?"]), self.phase)
        return TurnResult(prompt, self.phase)

    def _run_tools(
        self, utterance: str, items: tuple[MenuItem, ...]
    ) -> tuple[list[tuple[ToolCall, dict[str, Any]]], bool]:
        """Call the model in a loop, running its tool calls against the cart.

        Each round sends the system prompt with this turn's menu items and the
        conversation so far. The loop stops when the model replies without tool
        calls, calls end_items, or reaches `max_rounds`. Returns each tool call
        with its result, in order, and whether the model asked to end the
        items. The model's text is dropped.
        """
        system = Message(role="system", content=f"{ORDER_SYSTEM_PROMPT}\n\n{menu_context(items)}")
        steps: list[tuple[ToolCall, dict[str, Any]]] = []
        end_requested = False
        for _ in range(self._max_rounds):
            response = self._llm.chat([system, *self._history], tools=self._specs)
            if not response.tool_calls:
                break
            self._history.append(Message(role="assistant", tool_calls=response.tool_calls))
            for call in response.tool_calls:
                if call.name == END_ITEMS:
                    end_requested = True
                    result: dict[str, Any] = {"ok": True}
                else:
                    result = self._size_question(call, utterance) or self._cart.call(
                        call.name, call.arguments
                    )
                steps.append((call, result))
                self._history.append(_tool_message(call, result))
            if end_requested:
                break
        return steps, end_requested

    def _size_question(self, call: ToolCall, utterance: str) -> dict[str, Any] | None:
        """Return an error with a question if the call needs a size nobody has said.

        The size sets the price, so the model may not pick one. This covers
        adding an item sold in several sizes, turning a line into a meal, and
        changing a size. Returns None when the call can go to the cart, which
        also reports any invalid argument.
        """
        args = call.arguments
        size, meal = args.get("size"), args.get("meal")
        try:
            if call.name == "add_item":
                item = self._order.menu.get(str(args.get("item_id")))
            elif call.name == "update_item":
                line = self._order.get_line(args.get("line_id"))
                item = self._order.menu.get(line.item_id)
                meal = line.meal if meal is None else meal
                if meal == line.meal and size in (None, line.size):
                    return None  # the size is not changing
            else:
                return None
        except (CartError, MenuError):
            return None
        options = list(item.meal_sizes if meal else item.sizes)
        said = size in options and size in re.findall(r"[a-z]+", utterance.lower())
        if len(options) < 2 or said or (size is not None and size not in options):
            return None
        name = f"{item.name} meal" if meal else item.name
        choices = f"{', '.join(options[:-1])} or {options[-1]}"
        return {
            "error": f"The customer has not said a size for {name}. Do not choose one",
            "question": f"What size {name} would you like: {choices}?",
        }

    # "Anything else?" gate.

    def _answer_more_items(self, utterance: str) -> TurnResult:
        """Answer "anything else?": "no" reads the order back, "yes" asks for items.

        An utterance that names a menu item is an order, whatever words come
        with it ("no, I also want a coke"), so it goes to the item path. Other
        answers use the exact keyword match first, then the model's label. A
        labelled "yes" may still be a request ("make that two"), so the item
        path sees it too. An unclear answer re-asks and keeps the phase.
        """
        exact = keyword_answer(utterance)
        if exact is None and self._mentions_menu(utterance):
            self._move(PhaseEvent.MORE_ITEMS)
            return self._take_items(utterance)
        answer = exact if exact is not None else self._classify(MORE_ITEMS_QUESTION, utterance)
        if answer is Answer.NO:
            if not self._order.lines():
                self._move(PhaseEvent.MORE_ITEMS)
                return TurnResult("Your order is empty. What would you like?", self.phase)
            self._move(PhaseEvent.NO_MORE_ITEMS)
            return self._read_back()
        if answer is Answer.YES:
            self._move(PhaseEvent.MORE_ITEMS)
            prompt = "What would you like to add?"
            if exact is Answer.YES:
                return TurnResult(prompt, self.phase)
            return self._take_items(utterance, prompt)
        return TurnResult("Sorry, would you like anything else? Please say yes or no.", self.phase)

    # Read-back gate.

    def _answer_read_back(self, utterance: str) -> TurnResult:
        """Answer the read-back: "yes" closes the order, anything else reopens it.

        An utterance that names a menu item is a change, not a confirmation
        ("yes, and add a coke" or "no, make the fries medium"), so it goes to
        the item path and the order is checked again. A plain "no" asks what to
        change. An unclear answer repeats the read-back and keeps the phase.
        """
        exact = keyword_answer(utterance)
        if exact is None and self._mentions_menu(utterance):
            self._move(PhaseEvent.CORRECT)
            return self._take_items(utterance)
        answer = exact if exact is not None else self._classify(CONFIRM_QUESTION, utterance)
        if answer is Answer.YES:
            self._move(PhaseEvent.CONFIRM)
            return TurnResult("Thank you, your order is confirmed.", self.phase)
        if answer is Answer.NO:
            self._move(PhaseEvent.CORRECT)
            prompt = "What would you like to change?"
            if exact is Answer.NO:
                return TurnResult(prompt, self.phase)
            return self._take_items(utterance, prompt)
        return TurnResult(f"Sorry, I didn't catch that. {self._read_back_text()}", self.phase)

    # Helpers.

    def _move(self, event: PhaseEvent) -> None:
        """Apply a phase event to the current phase. Raises `PhaseError` if not allowed."""
        self.phase = next_phase(self.phase, event)

    def _mentions_menu(self, utterance: str) -> bool:
        """True if the utterance names a menu item, so it is an order, not a yes or no."""
        return bool(self._cart.retriever.search(utterance, k=1))

    def _read_back(self) -> TurnResult:
        """Return the read-back as a reply, in the phase the order is now in."""
        return TurnResult(self._read_back_text(), self.phase)

    def _read_back_text(self) -> str:
        """Build the read-back sentence from the cart's `get_order` output (no LLM)."""
        summary = self._cart.call("get_order")
        lines = [_describe_line(line) for line in summary["lines"]]
        body = " ".join(f"{text}." for text in lines)
        return f"Your order: {body} Your total is {summary['total']}. Is that right?"

    def _classify(self, question: str, utterance: str) -> Answer:
        """Ask the model to label one answer yes, no or unsure, with no tools offered."""
        messages = [
            Message(role="system", content=CLASSIFY_SYSTEM_PROMPT.format(question=question)),
            Message(role="user", content=utterance),
        ]
        return parse_label(self._llm.chat(messages, tools=()).content)

    def _trim_history(self) -> None:
        """Keep the newest `history_limit` messages, starting at a user message."""
        if len(self._history) <= self._history_limit:
            return
        cut = len(self._history) - self._history_limit
        # Start at a user message so no tool result is left without its call.
        while cut < len(self._history) and self._history[cut].role != "user":
            cut += 1
        self._history = self._history[cut:]


def _tool_message(call: ToolCall, result: dict[str, Any]) -> Message:
    return Message(
        role="tool",
        content=json.dumps(result),
        tool_name=call.name,
        tool_call_id=call.id,
    )


def _unique(texts: Iterable[str]) -> list[str]:
    """Drop repeats and keep the order."""
    return list(dict.fromkeys(texts))


def _unrecovered_errors(
    steps: list[tuple[ToolCall, dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Failed results worth telling the customer about.

    An error is dropped when a later call to the same tool for the same item
    or line succeeded, because the model has already corrected itself.
    """

    def target(call: ToolCall) -> tuple[str, Any, Any]:
        return call.name, call.arguments.get("item_id"), call.arguments.get("line_id")

    return [
        result
        for i, (call, result) in enumerate(steps)
        if "error" in result
        and not any(target(c) == target(call) and "error" not in r for c, r in steps[i + 1 :])
    ]


def _describe_line(line: dict[str, Any]) -> str:
    """Speak one order line from the cart's line view (no prices)."""
    parts = [f"{line['quantity']} {line['name']}"]
    if line["size"] != "regular":
        parts.append(line["size"])
    if line["meal"]:
        parts.append("meal")
    if line["modifiers"]:
        parts.append("with " + " and ".join(m["name"].lower() for m in line["modifiers"]))
    return " ".join(parts)


def _describe_change(result: dict[str, Any]) -> str:
    if "added" in result:
        return f"Added {_describe_line(result['added'])}."
    if "updated" in result:
        return f"Changed to {_describe_line(result['updated'])}."
    return f"Removed {result['removed']['name']}."
