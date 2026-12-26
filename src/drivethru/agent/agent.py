"""The turn loop: retrieve, call the LLM with tools, update the cart, reply.

Replies are written in code from cart results, so the model's free text
is never shown or spoken and can never state a price (PLAN rule 7). Phase
changes go through `next_phase`, so the model cannot skip the closing check
(PLAN rule 6).
"""

import json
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
from drivethru.cart import CartTools, Order
from drivethru.menu.models import MenuItem
from drivethru.llm import LLMClient, Message, ToolCall, ToolSpec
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
CHANGE_TOOLS = ("add_item", "update_item", "remove_item")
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

        Dispatches on the current phase: item-taking, the "anything else?"
        gate, the read-back gate, or a fixed reply once the order is DONE.
        """
        if self.phase is OrderPhase.DONE:
            return TurnResult("Your order has been already placed. Thank you so much!", self.phase)
        if self.phase is OrderPhase.CONFIRMING_END:
            return self._answer_more_items(utterance)
        if self.phase is OrderPhase.READ_BACK:
            return self._answer_read_back(utterance)
        return self._take_items(utterance)

    # Item-taking turn: the model proposes tool calls, the cart applies them.

    def _take_items(self, utterance: str) -> TurnResult:
        """Run one item-taking turn: apply the model's tool calls and pick the reply.

        A successful add, update or remove moves the order to CONFIRMING_END
        and asks "Anything else?". An end_items request on a non-empty order
        goes straight to the read-back. Otherwise the reply reports errors or
        asks what the customer wants.
        """
        items = self._cart.retriever.search(utterance, k=self._top_k)
        results, end_requested = self._run_tools(utterance, items)
        changes = [r for r in results if any(k in r for k in _CHANGE_KEYS)]
        errors = [r["error"] for r in results if "error" in r]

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
        return TurnResult("Sorry, what would you like to order?", self.phase)

    def _run_tools(
        self, utterance: str, items: tuple[MenuItem, ...]
    ) -> tuple[list[dict[str, Any]], bool]:
        """Call the model in a loop, running its tool calls against the cart.

        Each round sends the system prompt with this turn's menu items and the
        conversation so far. The loop stops when the model replies without tool
        calls or after `max_rounds`. Returns each tool result in order and
        whether the model asked to end the items. The model's text is dropped.
        """
        self._history.append(Message(role="user", content=utterance))
        system = Message(role="system", content=f"{ORDER_SYSTEM_PROMPT}\n\n{menu_context(items)}")
        results: list[dict[str, Any]] = []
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
                    result = self._cart.call(call.name, call.arguments)
                results.append(result)
                self._history.append(_tool_message(call, result))
        self._trim_history()
        return results, end_requested

    # "Anything else?" gate.

    def _answer_more_items(self, utterance: str) -> TurnResult:
        """Answer "anything else?": "no" reads the order back, "yes" asks for items.

        Exact keyword answers are used first. Otherwise the model labels the
        answer. A "yes" that carries an item is handled as an item order in the
        same turn. An unclear answer re-asks and keeps the phase.
        """
        exact = keyword_answer(utterance)
        answer = exact if exact is not None else self._classify(MORE_ITEMS_QUESTION, utterance)
        if answer is Answer.NO:
            if not self._order.lines():
                self._move(PhaseEvent.MORE_ITEMS)
                return TurnResult("Your order is empty. What would you like?", self.phase)
            self._move(PhaseEvent.NO_MORE_ITEMS)
            return self._read_back()
        if answer is Answer.YES:
            self._move(PhaseEvent.MORE_ITEMS)
            if exact is Answer.YES:
                return TurnResult("What would you like to add?", self.phase)
            # The LLM read the utterance as "more items", so it is an order itself.
            return self._take_items(utterance)
        return TurnResult("Sorry, would you like anything else? Please say yes or no.", self.phase)

    # Read-back gate.

    def _answer_read_back(self, utterance: str) -> TurnResult:
        """Answer the read-back: "yes" closes the order, anything else reopens it.

        A plain "no" asks what to change. A "no" that carries a change (such as
        "no, make the fries medium") is applied as items in the same turn. An
        unclear answer repeats the read-back and keeps the phase.
        """
        exact = keyword_answer(utterance)
        answer = exact if exact is not None else self._classify(CONFIRM_QUESTION, utterance)
        if answer is Answer.YES:
            self._move(PhaseEvent.CONFIRM)
            return TurnResult("Thank you, your order is confirmed.", self.phase)
        if answer is Answer.NO:
            self._move(PhaseEvent.CORRECT)
            if exact is Answer.NO:
                return TurnResult("What would you like to change?", self.phase)
            # Mixed utterance such as "no, make the fries medium": apply it now.
            return self._take_items(utterance)
        return TurnResult(f"Sorry, I didn't catch that. {self._read_back_text()}", self.phase)

    # Helpers.

    def _move(self, event: PhaseEvent) -> None:
        """Apply a phase event to the current phase. Raises `PhaseError` if not allowed."""
        self.phase = next_phase(self.phase, event)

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
