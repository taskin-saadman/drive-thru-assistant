"""Agent turn-loop tests driven by scripted transcripts (no Ollama, no audio).

`ScriptedLLM` returns canned model replies in order. Customer text is
injected here at the agent layer only, as PLAN rule 4 allows for tests.
"""

from collections.abc import Sequence
from pathlib import Path

import pytest

from drivethru.agent import Agent, OrderPhase
from drivethru.agent.agent import TurnResult
from drivethru.cart import Order
from drivethru.llm import ChatResponse, LLMError, Message, ToolCall, ToolSpec
from drivethru.menu import Menu, format_cents, load_menu
from drivethru.menu.models import MenuItem

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"

T = OrderPhase.TAKING_ITEMS
C = OrderPhase.CONFIRMING_END
R = OrderPhase.READ_BACK
D = OrderPhase.DONE


class ScriptedLLM:
    """Returns scripted replies in order, then `default` for any later call.

    An exception in the script is raised instead of returned, to simulate a backend failure.
    """

    def __init__(
        self,
        script: Sequence[ChatResponse | Exception] = (),
        default: ChatResponse | None = None,
    ):
        self.script = list(script)
        self.default = default if default is not None else says("")
        self.calls: list[tuple[list[Message], tuple[ToolSpec, ...]]] = []

    def chat(self, messages, tools=()) -> ChatResponse:
        self.calls.append((list(messages), tuple(tools)))
        if self.script:
            reply = self.script.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply
        return self.default


def call(name: str, **arguments) -> ToolCall:
    return ToolCall(name=name, arguments=arguments)


def tool_reply(*calls: ToolCall, text: str = "") -> ChatResponse:
    return ChatResponse(content=text, tool_calls=tuple(calls))


def says(text: str) -> ChatResponse:
    return ChatResponse(content=text)


def item_turn(*calls: ToolCall) -> list[ChatResponse]:
    """A model reply that calls tools, then the closing text reply the loop expects."""
    return [tool_reply(*calls), says("")]


@pytest.fixture
def menu() -> Menu:
    return load_menu(FIXTURE)


def make_agent(menu: Menu, script: Sequence[ChatResponse] = (), **kwargs):
    llm = ScriptedLLM(script)
    order = Order(menu)
    return Agent(llm, order, **kwargs), llm, order


def total_text(order: Order) -> str:
    return format_cents(order.total_cents())


def test_three_item_order_with_end_of_order_check(menu):
    """Done criterion: a 3-item order gets "anything else?" after each item and
    a read-back with the cart total before it is closed.

    Must hold:
    - Each item adds a line and moves the order to CONFIRMING_END.
    - "yes" to "anything else?" needs no model call and returns to TAKING_ITEMS.
    - "no thanks" reads back every line and the cart total, in READ_BACK.
    - "yes" to the read-back closes the order (DONE).
    """
    agent, llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="big-mac", meal=True, size="large")),
            *item_turn(call("add_item", item_id="fries", size="large", quantity=2)),
            *item_turn(call("add_item", item_id="coke", size="medium")),
        ],
    )
    big_mac = menu.get("big-mac").name
    fries = menu.get("fries").name

    first = agent.handle_turn("can I get a large big mac meal")
    assert first.phase is C
    assert first.reply == f"Added 1 {big_mac} large meal. Anything else?"

    assert agent.handle_turn("yes") == TurnResult("What would you like to add?", T)

    agent.handle_turn("large fries please")
    assert agent.phase is C
    agent.handle_turn("yes")
    agent.handle_turn("and a medium coke")
    assert agent.phase is C
    assert len(order.lines()) == 3

    readback = agent.handle_turn("no thanks")
    assert readback.phase is R
    assert readback.reply.startswith(f"Your order: 1 {big_mac} large meal.")
    assert f"2 {fries} large." in readback.reply
    assert f"Your total is {total_text(order)}." in readback.reply
    assert readback.reply.endswith("Is that right?")

    done = agent.handle_turn("yes")
    assert done.phase is D
    assert agent.handle_turn("hello?").reply == "Your order has been already placed. Thank you so much!"
    # Three item turns make two model calls each (tool round, then closing text).
    # The keyword yes/no answers make none.
    assert len(llm.calls) == 6


def test_model_cannot_close_the_order_without_the_read_back(menu):
    """end_items and "that's all" both lead to the read-back, never to DONE.

    Must hold:
    - end_items with an empty order does not move the phase.
    - end_items after an item, once the customer has said "yes", goes to READ_BACK.
    - "that's all" at "anything else?" goes to READ_BACK, not DONE.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            tool_reply(call("end_items")),
            says(""),
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("end_items")),
        ],
    )

    empty = agent.handle_turn("that's all")
    assert empty.phase is T
    assert "haven't ordered anything" in empty.reply

    agent.handle_turn("a small coke")
    assert agent.phase is C
    agent.handle_turn("yes")
    assert agent.phase is T

    closed = agent.handle_turn("and that's it")
    assert closed.phase is R
    assert len(order.lines()) == 1


def test_that_is_all_goes_to_read_back_not_done(menu):
    """"that's all" at "anything else?" reads the order back; it does not close it."""
    agent, _llm, _order = make_agent(menu, item_turn(call("add_item", item_id="coke", size="small")))
    agent.handle_turn("small coke")
    assert agent.handle_turn("that's all").phase is R


def test_correction_during_read_back_reopens_and_updates_total(menu):
    """Done criterion: a correction during the read-back reopens the order,
    the cart updates, and a second read-back shows the new total.

    Must hold:
    - "no, change the fries to medium" names a menu item, so it is a change:
      the phase goes back to TAKING_ITEMS and update_item runs.
    - The change is followed by "anything else?", then a fresh read-back.
    - The new total equals the cart total after the change.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="fries", size="large")),
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("update_item", line_id=1, size="medium")),
        ],
    )

    agent.handle_turn("large fries")
    agent.handle_turn("yes")
    agent.handle_turn("a small coke")
    agent.handle_turn("that's all")
    assert agent.phase is R
    before = total_text(order)

    fixed = agent.handle_turn("no, change the fries to medium")
    assert fixed.phase is C
    assert fixed.reply.startswith("Changed to 1 ")
    assert "medium" in fixed.reply
    assert fixed.reply.endswith("Anything else?")
    assert order.get_line(1).size == "medium"
    assert total_text(order) != before

    second = agent.handle_turn("no")
    assert second.phase is R
    assert f"Your total is {total_text(order)}." in second.reply

    agent.handle_turn("yes")
    assert agent.phase is D


def test_bare_no_at_read_back_asks_what_to_change_without_a_model_call(menu):
    """A plain "no" to the read-back asks what to change and makes no model call."""
    agent, llm, _order = make_agent(menu, item_turn(call("add_item", item_id="coke", size="small")))
    agent.handle_turn("small coke")
    agent.handle_turn("nothing else")
    assert agent.phase is R
    calls_before = len(llm.calls)

    reply = agent.handle_turn("no")
    assert reply == TurnResult("What would you like to change?", T)
    assert len(llm.calls) == calls_before


def test_unclear_answer_at_the_gate_reasks_and_keeps_phase(menu):
    """An answer the keywords cannot read and the model cannot label keeps the phase.

    Must hold: the model labels "hmm, maybe" as unsure, so the phase stays
    CONFIRMING_END and the reply asks again.
    """
    agent, _llm, _order = make_agent(
        menu,
        [*item_turn(call("add_item", item_id="coke", size="small")), says("unsure")],
    )
    agent.handle_turn("small coke")
    reply = agent.handle_turn("hmm, maybe")
    assert reply.phase is C
    assert reply.reply.startswith("Sorry, would you like anything else?")


def test_item_named_at_anything_else_is_an_order_not_a_yes(menu):
    """At "anything else?", an utterance that names an item is an order.

    Must hold: the item is added in the same turn and the phase is CONFIRMING_END again.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("add_item", item_id="sprite", size="small")),
        ],
    )
    agent.handle_turn("small coke")
    result = agent.handle_turn("a small sprite as well")
    assert result.reply == f"Added 1 {menu.get('sprite').name} small. Anything else?"
    assert result.phase is C
    assert len(order.lines()) == 2


def test_no_with_an_extra_item_at_anything_else_keeps_the_item(menu):
    """"no, I also want a small sprite" is an order, so the sprite is not dropped.

    Must hold: the phase is CONFIRMING_END with both lines in the cart, and no read-back.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("add_item", item_id="sprite", size="small")),
        ],
    )
    agent.handle_turn("small coke")
    result = agent.handle_turn("no, I also want a small sprite")
    assert result.phase is C
    assert len(order.lines()) == 2


def test_yes_with_an_extra_item_at_read_back_does_not_close_the_order(menu):
    """"yes, and add a small sprite" at the read-back is a change, not a confirmation.

    Must hold: the order is not DONE, the sprite is added, and the order is
    back at "anything else?".
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("add_item", item_id="sprite", size="small")),
        ],
    )
    agent.handle_turn("small coke")
    agent.handle_turn("that's all")
    assert agent.phase is R

    result = agent.handle_turn("yes, and add a small sprite")
    assert result.phase is C
    assert agent.phase is not D
    assert len(order.lines()) == 2


def test_yeah_sure_at_anything_else_asks_what_to_add(menu):
    """An acknowledgement that names no item gets a prompt, not an empty item turn.

    Must hold: the model labels "yeah sure" as yes, the phase moves to TAKING_ITEMS,
    and the reply asks what to add.
    """
    agent, _llm, _order = make_agent(
        menu,
        [*item_turn(call("add_item", item_id="coke", size="small")), says("yes")],
    )
    agent.handle_turn("small coke")
    assert agent.handle_turn("yeah sure") == TurnResult("What would you like to add?", T)


def test_llm_failure_mid_turn_is_rolled_back(menu):
    """A backend error after a cart change undoes the turn, so a retry does not double the item.

    Must hold:
    - The reply asks the customer to repeat.
    - The cart and the phase are the same as before the failed turn.
    - Retrying the same utterance adds the item once.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            tool_reply(call("add_item", item_id="coke", size="small")),
            LLMError("backend down"),
            tool_reply(call("add_item", item_id="coke", size="small")),
            says(""),
        ],
    )
    reply = agent.handle_turn("small coke")
    assert reply.phase is T
    assert "trouble" in reply.reply
    assert order.lines() == ()
    assert agent._history == []

    retry = agent.handle_turn("small coke")
    assert retry.phase is C
    assert len(order.lines()) == 1


def test_only_retrieved_items_reach_the_model_and_without_prices(menu):
    """Only the retriever's results go into the system prompt, and no price is in it.

    Must hold:
    - The retriever is called with the customer's words and k=top_k.
    - The system message lists the retrieved item id and not an unrelated one.
    - The system message contains no "$" price.
    """

    class FixedRetriever:
        def __init__(self) -> None:
            self.queries: list[tuple[str, int]] = []

        def search(self, query: str, k: int = 5) -> tuple[MenuItem, ...]:
            self.queries.append((query, k))
            return (menu.get("big-mac"),)

    retriever = FixedRetriever()
    agent, llm, _order = make_agent(
        menu,
        item_turn(call("add_item", item_id="big-mac", size="regular")),
        retriever=retriever,
        top_k=3,
    )
    agent.handle_turn("big mac")

    assert retriever.queries == [("big mac", 3)]
    system = llm.calls[0][0][0]
    assert system.role == "system"
    assert "id=big-mac" in system.content
    assert "id=cheeseburger" not in system.content
    assert "$" not in system.content


def test_model_text_is_never_spoken(menu):
    """The model's free text is discarded, so it cannot state a price.

    Must hold: the reply comes from cart results; a "$1.00" in the model's text does not appear.
    """
    agent, _llm, _order = make_agent(
        menu,
        [tool_reply(call("add_item", item_id="coke", size="small"), text="That's $1.00."), says("")],
    )
    reply = agent.handle_turn("small coke").reply
    assert "$" not in reply
    assert reply == f"Added 1 {menu.get('coke').name} small. Anything else?"


def test_tool_loop_is_capped_and_unknown_tools_are_errors(menu):
    """A model that keeps calling tools stops after `max_rounds`, and unknown
    tool names come back as readable errors.

    Must hold:
    - The model is called exactly max_rounds times in one turn.
    - The reply names the error and asks the customer again.
    - The phase stays TAKING_ITEMS, because nothing changed.
    """
    llm = ScriptedLLM(default=tool_reply(call("bogus_tool")))
    agent = Agent(llm, Order(menu), max_rounds=3)
    reply = agent.handle_turn("something")
    assert len(llm.calls) == 3
    assert reply.phase is T
    assert "unknown tool 'bogus_tool'" in reply.reply


def test_removing_every_line_does_not_read_back_an_empty_order(menu):
    """Emptying the cart at "anything else?" goes back to taking items.

    Must hold: "no" with an empty order says it is empty and stays in TAKING_ITEMS.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="coke", size="small")),
            *item_turn(call("remove_item", line_id=1)),
        ],
    )
    agent.handle_turn("small coke")
    agent.handle_turn("yes")
    agent.handle_turn("actually remove it")
    assert agent.phase is C
    assert order.lines() == ()

    reply = agent.handle_turn("no")
    assert reply == TurnResult("Your order is empty. What would you like?", T)


def test_history_is_bounded_and_starts_at_a_user_message(menu):
    """Old turns are dropped so the history stays within `history_limit`.

    Must hold: after many turns the history is within the limit and its first
    message is a user message, so no tool result is left without its call.
    """
    script = [tool_reply(call("add_item", item_id="coke", size="small")) for _ in range(6)]
    agent = Agent(ScriptedLLM(script), Order(menu), history_limit=6)
    for _ in range(6):
        agent.handle_turn("small coke")
        agent.handle_turn("yes")  # keyword yes at the gate: no model call
    assert len(agent._history) <= 6
    assert agent._history[0].role == "user"
