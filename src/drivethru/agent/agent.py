"""The turn loop: retrieve, call the LLM with tools, update the cart, reply.

Replies are written in code from cart results, so the model's free text
is never shown or spoken and can never state a price (PLAN rule 7). Phase
changes go through `next_phase`, so the model cannot skip the closing check
(PLAN rule 6).
"""

import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from drivethru.agent.classify import Answer, has_number, keyword_answer, parse_label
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

_log = logging.getLogger(__name__)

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
# Words that give up on an item still waiting for a size ("forget the fries").
_DROP = re.compile(r"\b(forget|cancel|skip|never ?mind|don'?t|leave (off|out))\b")


@dataclass(frozen=True)
class _Step:
    """One tool call, the round it was made in, and its result."""

    round: int
    call: ToolCall
    result: dict[str, Any]


@dataclass(frozen=True)
class _PendingSize:
    """A size question the customer has not answered yet."""

    item_id: str
    line_id: int | None  # set when an existing line is being changed
    name: str
    question: str
    asked: int = 1

    def settled_by(self, step: _Step) -> bool:
        """True if the step added this item, or changed or removed this line."""
        if "error" in step.result:
            return False
        if self.line_id is None:
            return "added" in step.result and step.result["added"]["item_id"] == self.item_id
        change = step.result.get("updated") or step.result.get("removed")
        return change is not None and change["line_id"] == self.line_id


@dataclass(frozen=True)
class TurnResult:
    """What the customer should hear next, and the phase the order is now in."""

    reply: str
    phase: OrderPhase
    failed: bool = False  # the model backend failed and the turn was undone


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
        self._pending: list[_PendingSize] = []
        # Sizes the customer said for an item whose call failed for another reason.
        self._said_sizes: dict[str, frozenset[str]] = {}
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
        pending, said_sizes = list(self._pending), dict(self._said_sizes)
        try:
            self._history.append(Message(role="user", content=utterance))
            result = self._dispatch(utterance)
        except LLMError as e:
            # The customer only hears an apology, so the cause must be logged.
            _log.warning("model backend failed, turn undone: %s", e)
            self.phase = phase
            self._order.restore(cart_state)
            self._history = history
            self._pending, self._said_sizes = pending, said_sizes
            return TurnResult(
                "Sorry, I'm having trouble right now. Could you say that again?", phase, failed=True
            )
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
        the phase stays TAKING_ITEMS, so the answer comes back here. Errors are
        always spoken before the order can move on to the read-back.
        """
        items = self._cart.retriever.search(utterance, k=self._top_k)
        steps, end_requested = self._run_tools(utterance, items)
        changes = [s.result for s in steps if any(k in s.result for k in _CHANGE_KEYS)]
        failed = _unrecovered_errors(steps)
        errors = _unique(f"{r['error']}." for r in failed if "question" not in r)
        left_off = self._update_pending(utterance, steps, failed)
        questions = [p.question for p in self._pending]
        spoken = [*(_describe_change(r) for r in changes), *errors, *left_off]

        if questions:
            return TurnResult(" ".join([*spoken, *questions]), self.phase)

        if changes:
            self._move(PhaseEvent.ITEM_CHANGED)
            return TurnResult(" ".join([*spoken, "Anything else?"]), self.phase)

        if errors:
            return TurnResult(" ".join([*spoken, "What would you like to order?"]), self.phase)

        if end_requested and self._order.lines():
            self._move(PhaseEvent.END_ITEMS)
            return TurnResult(" ".join([*spoken, self._read_back_text()]), self.phase)

        if left_off and self._order.lines():
            self._move(PhaseEvent.ITEM_CHANGED)
            return TurnResult(" ".join([*spoken, "Anything else?"]), self.phase)
        if left_off:
            return TurnResult(" ".join([*spoken, "What would you like to order?"]), self.phase)
        if end_requested:
            return TurnResult(
                "You haven't ordered anything yet. What would you like?", self.phase
            )
        return TurnResult(prompt, self.phase)

    def _run_tools(
        self, utterance: str, items: tuple[MenuItem, ...]
    ) -> tuple[list[_Step], bool]:
        """Call the model in a loop, running its tool calls against the cart.

        Each round sends the system prompt with this turn's menu items and the
        conversation so far. The loop stops when the model replies without tool
        calls, calls end_items with nothing left to correct, or reaches
        `max_rounds`. Returns each tool call
        with its result, in order, and whether the model asked to end the
        items. The model's text is dropped.
        """
        system = Message(role="system", content=f"{ORDER_SYSTEM_PROMPT}\n\n{menu_context(items)}")
        steps: list[_Step] = []
        end_requested = False
        for round_number in range(self._max_rounds):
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
                    self._remember_size(call, result, utterance)
                steps.append(_Step(round_number, call, result))
                self._history.append(_tool_message(call, result))
            # After an error the model gets another round to correct its call.
            failed = any("error" in s.result for s in steps if s.round == round_number)
            if end_requested and not failed:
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
        said = size in options and (
            size in _spoken_words(utterance) or size in self._said_sizes.get(item.id, ())
        )
        if len(options) < 2 or said or (size is not None and size not in options):
            return None
        name = f"{item.name} meal" if meal else item.name
        choices = f"{', '.join(options[:-1])} or {options[-1]}"
        return {
            "error": f"The customer has not said a size for {name}. Do not choose one",
            "question": f"What size {name} would you like: {choices}?",
            "item_id": item.id,
            "line_id": args.get("line_id") if call.name == "update_item" else None,
            "name": name,
        }

    def _remember_size(self, call: ToolCall, result: dict[str, Any], utterance: str) -> None:
        """Keep a size said for an item whose call failed, so it is not asked for again.

        For example "a large big mac meal with pickles" fails on the pickles, and
        the item is added on a later turn. A successful call clears it.
        """
        item_id, size = call.arguments.get("item_id"), call.arguments.get("size")
        if not isinstance(item_id, str) or "question" in result:
            return
        if "error" not in result:
            self._said_sizes.pop(item_id, None)
        elif isinstance(size, str) and size in _spoken_words(utterance):
            self._said_sizes[item_id] = self._said_sizes.get(item_id, frozenset()) | {size}

    def _update_pending(
        self, utterance: str, steps: list[_Step], failed: list[dict[str, Any]]
    ) -> list[str]:
        """Update the open size questions and return a sentence for each one given up.

        A question closes when its item is added or its line changes. Otherwise
        it is asked once more, then the item is left off out loud. It is left
        off at once if the customer says so ("forget the fries").
        """
        new = [
            _PendingSize(r["item_id"], r["line_id"], r["name"], r["question"])
            for r in failed
            if "question" in r
        ]
        new = list(dict.fromkeys(new))
        new_questions = {p.question for p in new}
        carried = [
            p
            for p in self._pending
            if p.question not in new_questions and not any(p.settled_by(s) for s in steps)
        ]
        dropped: set[str] = set()
        if _DROP.search(utterance.lower()) or keyword_answer(utterance) is Answer.NO:
            open_ids = {p.item_id for p in carried}
            named = {i.id for i in self._cart.retriever.search(utterance, k=self._top_k)}
            dropped = (open_ids & named) or open_ids
        given_up = [p for p in carried if p.item_id in dropped or p.asked >= 2]
        again = [replace(p, asked=p.asked + 1) for p in carried if p not in given_up]
        self._pending = [*again, *new]
        return [
            f"I've left off the {p.name}."
            if p.line_id is None
            else "I've left that item as it was."
            for p in given_up
        ]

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
        change. An unclear answer repeats the read-back and keeps the phase. So
        does a "yes" with a number in it ("yeah, 20"): the model labels it yes,
        but it may be a new quantity, and closing the order would lose it.
        """
        exact = keyword_answer(utterance)
        if exact is None and self._mentions_menu(utterance):
            self._move(PhaseEvent.CORRECT)
            return self._take_items(utterance)
        answer = exact if exact is not None else self._classify(CONFIRM_QUESTION, utterance)
        if exact is None and answer is Answer.YES and has_number(utterance):
            answer = Answer.UNSURE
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


def _spoken_words(utterance: str) -> list[str]:
    return re.findall(r"[a-z]+", utterance.lower())


def _requested(call: ToolCall) -> set[str]:
    """Names of the options a call really asks for, leaving out defaults."""
    defaults: tuple[Any, ...] = (None,)
    if call.name == "add_item":
        defaults = (None, False, [], 1, "regular")
    return {key for key, value in call.arguments.items() if value not in defaults}


def _corrects(later: _Step, failed: _Step) -> bool:
    """True if `later` is the model's successful retry of `failed`.

    It must come from a later round, because calls in one round are separate
    requests. It must also cover everything the failed call asked for, so
    falling back from a meal to the plain item does not count.

    An update of a line that did not exist yet is also corrected by the add
    that then created that line with the same options.
    """
    old, new = failed.call, later.call
    added = later.result.get("added")
    if old.name == "update_item" and added is not None:
        # The line view lists modifiers as {id, name}; calls list only the ids.
        added = added | {"modifiers": [m["id"] for m in added["modifiers"]]}
        return later.round > failed.round and all(
            added.get(key) == value for key, value in old.arguments.items() if value is not None
        )
    return (
        "error" not in later.result
        and later.round > failed.round
        and new.name == old.name
        and all(new.arguments.get(k) == old.arguments.get(k) for k in ("item_id", "line_id"))
        and bool(new.arguments.get("meal")) == bool(old.arguments.get("meal"))
        and _requested(old) <= _requested(new)
    )


def _unrecovered_errors(steps: list[_Step]) -> list[dict[str, Any]]:
    """Failed results the customer should hear about, without those the model corrected."""
    return [
        step.result
        for step in steps
        if "error" in step.result and not any(_corrects(later, step) for later in steps)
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
