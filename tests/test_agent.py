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
            *item_turn(call("add_item", item_id="coke", size="small")),
            tool_reply(call("end_items")),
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


def test_change_without_an_item_name_at_anything_else_is_applied(menu):
    """"make that two" names no item, but a "yes" label still sends it to the item path."""
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="coke", size="small")),
            says("yes"),
            *item_turn(call("update_item", line_id=1, quantity=2)),
        ],
    )
    agent.handle_turn("small coke")
    assert agent.handle_turn("make that two").phase is C
    assert order.get_line(1).quantity == 2


def test_model_sees_gate_answers_and_agent_replies(menu):
    """The history holds both sides of the conversation, including the gate turns.

    Must hold: when the customer answers "What would you like to add?", the model
    is sent that question and the "yes" before it.
    """
    agent, llm, _order = make_agent(menu, item_turn(call("add_item", item_id="coke", size="small")))
    agent.handle_turn("small coke")
    agent.handle_turn("yes")
    agent.handle_turn("actually nothing")
    tail = [(m.role, m.content) for m in llm.calls[-1][0][-4:]]
    assert tail == [
        ("assistant", "Added 1 Coke small. Anything else?"),
        ("user", "yes"),
        ("assistant", "What would you like to add?"),
        ("user", "actually nothing"),
    ]


def test_only_errors_the_model_did_not_fix_are_spoken(menu):
    """A corrected call hides its earlier error; an uncorrected one is still reported.

    Must hold: the bad modifier id is not mentioned once the retry works, and
    the invalid Coke quantity is.
    """
    agent, _llm, _order = make_agent(
        menu,
        [
            tool_reply(
                call("add_item", item_id="big-mac", modifiers=["Bacon"]),
                call("add_item", item_id="coke", size="small", quantity=0),
            ),
            *item_turn(call("add_item", item_id="big-mac", modifiers=["bacon"])),
        ],
    )
    reply = agent.handle_turn("a big mac with bacon and a small coke").reply
    assert reply == (
        "Added 1 Big Mac with bacon. "
        "quantity must be a whole number from 1 to 99. Anything else?"
    )


def test_end_items_stops_the_tool_loop(menu):
    """Nothing useful follows end_items, so no further model call is made."""
    agent, llm, _order = make_agent(menu, [tool_reply(call("end_items"))])
    agent.handle_turn("I'm finished")
    assert len(llm.calls) == 1


@pytest.mark.parametrize("guess", [{}, {"size": "medium"}])
def test_missing_size_is_asked_for_and_never_guessed(menu, guess):
    """With no size spoken, the agent asks, even if the model picked a size itself.

    Must hold: nothing is added until the customer says a size, then it is.
    """
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="big-mac", meal=True, **guess)),
            *item_turn(call("add_item", item_id="big-mac", meal=True, size="large")),
        ],
    )
    asked = agent.handle_turn("a big mac meal")
    assert asked == TurnResult("What size Big Mac meal would you like: small, medium or large?", T)
    assert order.lines() == ()

    assert agent.handle_turn("large").reply == "Added 1 Big Mac large meal. Anything else?"


def test_size_question_comes_after_the_items_that_were_added(menu):
    """One item is added and the other needs a size: confirm the first, then ask."""
    agent, _llm, order = make_agent(
        menu,
        item_turn(call("add_item", item_id="fries"), call("add_item", item_id="cheeseburger")),
    )
    result = agent.handle_turn("a cheeseburger and fries")
    assert result == TurnResult(
        "Added 1 Cheeseburger. What size Fries would you like: small, medium or large?", T
    )
    assert len(order.lines()) == 1


def test_turning_a_line_into_a_meal_asks_for_the_meal_size(menu):
    """"make it a meal" keeps the line as it was until a meal size is said."""
    agent, _llm, order = make_agent(
        menu,
        [
            *item_turn(call("add_item", item_id="big-mac")),
            says("yes"),
            *item_turn(call("update_item", line_id=1, meal=True, size="medium")),
        ],
    )
    agent.handle_turn("a big mac")
    assert "What size Big Mac meal" in agent.handle_turn("combo it").reply
    assert not order.get_line(1).meal


def test_failed_item_is_not_lost_when_the_model_also_ends_the_order(menu):
    """An error in the same round as end_items is corrected or spoken, never skipped.

    Must hold: with a retry the item is added; without one the error is spoken
    and the order is not read back.
    """
    bad = call("add_item", item_id="big-mac", modifiers=["Bacon"])
    good = call("add_item", item_id="big-mac", modifiers=["bacon"])
    for retry, phase, text in ([good], C, "Added 1 Big Mac with bacon."), ([], T, "no modifier"):
        agent, _llm, _order = make_agent(
            menu,
            [
                *item_turn(call("add_item", item_id="coke", size="small")),
                tool_reply(bad, call("end_items")),
                *(tool_reply(c) for c in retry),
            ],
        )
        agent.handle_turn("a small coke")
        result = agent.handle_turn("a big mac with bacon and that's everything")
        assert result.phase is phase
        assert text in result.reply


@pytest.mark.parametrize(
    ("utterance", "script", "added"),
    [
        (
            "a big mac meal",
            [
                tool_reply(call("add_item", item_id="big-mac", meal=True)),
                tool_reply(call("add_item", item_id="big-mac")),
            ],
            "Added 1 Big Mac.",
        ),
        (
            "a coke and a large coke",
            [
                tool_reply(
                    call("add_item", item_id="coke"),
                    call("add_item", item_id="coke", size="large"),
                )
            ],
            "Added 1 Coke large.",
        ),
    ],
)
def test_a_different_request_does_not_answer_the_size_question(menu, utterance, script, added):
    """Adding the plain burger or a second Coke leaves the size question open."""
    agent, _llm, _order = make_agent(menu, script)
    result = agent.handle_turn(utterance)
    assert result.reply.startswith(f"{added} What size")
    assert result.phase is T


def two_open_sizes(menu, *later: ChatResponse):
    """An agent that has just asked for a Coke size and a Fries size."""
    agent, llm, order = make_agent(
        menu,
        [*item_turn(call("add_item", item_id="coke"), call("add_item", item_id="fries")), *later],
    )
    assert agent.handle_turn("a coke and fries").reply.count("What size") == 2
    return agent, llm, order


def test_unanswered_size_is_asked_again_then_left_off_out_loud(menu):
    """Answering for the Coke only does not lose the fries silently.

    Must hold: the fries are asked about once more, then the agent says it left them off.
    """
    agent, _llm, order = two_open_sizes(
        menu, *item_turn(call("add_item", item_id="coke", size="large")), says("")
    )
    again = agent.handle_turn("large coke")
    assert again == TurnResult(
        "Added 1 Coke large. What size Fries would you like: small, medium or large?", T
    )
    assert agent.handle_turn("hmm") == TurnResult("I've left off the Fries. Anything else?", C)
    assert len(order.lines()) == 1


def test_customer_can_drop_an_item_waiting_for_a_size(menu):
    """"forget the fries" closes that question only."""
    agent, _llm, _order = two_open_sizes(menu, says(""))
    result = agent.handle_turn("forget the fries")
    assert result.reply == (
        "I've left off the Fries. What size Coke would you like: small, medium or large?"
    )


def test_open_size_questions_survive_a_backend_failure(menu):
    """A failed turn is rolled back, including which sizes are still open."""
    agent, _llm, _order = two_open_sizes(
        menu,
        tool_reply(call("add_item", item_id="coke", size="large")),
        LLMError("backend down"),
        *item_turn(call("add_item", item_id="coke", size="large")),
    )
    agent.handle_turn("large coke")
    assert "What size Fries" in agent.handle_turn("large coke").reply


def test_size_said_before_a_failed_call_is_not_asked_for_again(menu):
    """The size from "a large big mac meal with pickles" still counts on the next turn."""
    agent, _llm, _order = make_agent(
        menu,
        [
            *item_turn(
                call("add_item", item_id="big-mac", meal=True, size="large", modifiers=["pickles"])
            ),
            *item_turn(call("add_item", item_id="big-mac", meal=True, size="large")),
        ],
    )
    assert "no modifier" in agent.handle_turn("a large big mac meal with pickles").reply
    reply = agent.handle_turn("okay, just without the pickles then").reply
    assert reply == "Added 1 Big Mac large meal. Anything else?"


@pytest.mark.parametrize(
    ("update", "spoken"),
    [
        ({"line_id": 1, "size": "medium"}, ""),
        ({"line_id": 1, "size": "medium", "quantity": 2}, "no order line with id 1. "),
        ({"line_id": 1, "modifiers": ["bacon"]}, "no order line with id 1. "),
        ({"line_id": 7, "size": "medium"}, "no order line with id 7. "),
    ],
)
def test_update_of_a_line_that_is_then_added_is_not_spoken(menu, update, spoken):
    """The model answers "Medium." by updating the line it is about to add. The
    error is only hidden if the add made that line with everything asked for."""
    agent, _llm, _order = make_agent(
        menu,
        [
            tool_reply(call("update_item", **update)),
            *item_turn(call("add_item", item_id="chocolate-shake", size="medium")),
        ],
    )
    reply = agent.handle_turn("a medium chocolate shake").reply
    assert reply == f"Added 1 Chocolate Shake medium. {spoken}Anything else?"


def test_update_with_modifiers_then_add_is_not_spoken(menu):
    agent, _llm, _order = make_agent(
        menu,
        [
            tool_reply(call("update_item", line_id=1, modifiers=["bacon"])),
            *item_turn(call("add_item", item_id="big-mac", modifiers=["bacon"])),
        ],
    )
    assert agent.handle_turn("a big mac with bacon").reply == (
        "Added 1 Big Mac with bacon. Anything else?"
    )


@pytest.mark.parametrize("utterance", ["Yeah, 20.", "Yeah, twenty."])
def test_yes_with_a_number_does_not_close_the_order(menu, utterance):
    """The model labels it yes, but the customer may be changing the quantity."""
    agent, _llm, order = make_agent(menu, [says("yes")])
    order.add("big-mac")
    agent.phase = R
    result = agent.handle_turn(utterance)
    assert result.phase is R
    assert "Is that right?" in result.reply


def test_backend_failure_is_logged(menu, caplog):
    """The customer only hears an apology, so the cause has to reach the log."""
    agent, _llm, _order = make_agent(menu, [LLMError("is `ollama serve` running?")])
    agent.handle_turn("a big mac")
    assert "ollama serve" in caplog.text
