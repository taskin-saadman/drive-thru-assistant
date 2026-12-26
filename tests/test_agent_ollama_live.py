"""Live agent-loop tests against the local Ollama model.

Opt-in: `uv run pytest -m ollama tests/test_agent_ollama_live.py`. Add `-s` to
read the conversations. They check the cart and the phase, not the model's
wording, because replies are code templates. A failing test prints its transcript.
"""

from pathlib import Path

import httpx
import pytest

from drivethru.agent import Agent, OrderPhase
from drivethru.agent.agent import TurnResult
from drivethru.cart import Order
from drivethru.llm import OllamaClient
from drivethru.llm.ollama import DEFAULT_BASE_URL, DEFAULT_MODEL
from drivethru.menu import format_cents, load_menu

pytestmark = pytest.mark.ollama

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


class Conversation:
    """An agent, its order, and the real client, printing each turn."""

    def __init__(self, client: OllamaClient) -> None:
        self.order = Order(load_menu(FIXTURE))
        self.agent = Agent(client, self.order)

    def say(self, utterance: str) -> TurnResult:
        result = self.agent.handle_turn(utterance)
        print(f"\ncustomer: {utterance}\nagent [{result.phase.value}]: {result.reply}")
        # The agent turns an LLMError into this reply; report it as a backend failure.
        assert "having trouble" not in result.reply, "the Ollama request failed"
        return result

    def cart(self) -> list[tuple[str, str, int, bool, tuple[str, ...]]]:
        """Every line as (item_id, size, quantity, meal, modifiers), sorted."""
        return sorted(
            (line.item_id, line.size, line.quantity, line.meal, line.modifiers)
            for line in self.order.lines()
        )


@pytest.fixture(scope="module")
def client():
    try:
        tags = httpx.get(f"{DEFAULT_BASE_URL}/api/tags", timeout=2).json()
    except httpx.HTTPError:
        pytest.skip(f"Ollama is not reachable at {DEFAULT_BASE_URL}")
    if DEFAULT_MODEL not in {m.get("name") for m in tags.get("models", [])}:
        pytest.skip(f"model {DEFAULT_MODEL} is not pulled")
    with OllamaClient(options={"temperature": 0, "seed": 0}) as c:
        yield c


@pytest.fixture
def chat(client) -> Conversation:
    return Conversation(client)


@pytest.mark.parametrize(
    ("utterance", "expected"),
    [
        ("can I get a large fries please", ("fries", "large", 1, False, ())),
        ("two small cokes", ("coke", "small", 2, False, ())),
        ("I'd like a cheeseburger", ("cheeseburger", "regular", 1, False, ())),
        ("a large big mac meal", ("big-mac", "large", 1, True, ())),
        ("a big mac with bacon", ("big-mac", "regular", 1, False, ("bacon",))),
    ],
)
def test_spoken_item_becomes_one_correct_cart_line(chat, utterance, expected):
    """The model picks the right item, size, quantity, meal flag and modifiers."""
    result = chat.say(utterance)
    assert chat.cart() == [expected]
    assert result.phase is OrderPhase.CONFIRMING_END
    assert "has no" not in result.reply  # an error the model already recovered from


@pytest.mark.parametrize(
    ("utterance", "answer", "expected"),
    [
        ("can I get a big mac meal", "medium please", ("big-mac", "medium", 1, True, ())),
        ("can I get some fries", "large", ("fries", "large", 1, False, ())),
    ],
)
def test_missing_size_is_asked_for_then_used(chat, utterance, answer, expected):
    """No size said: the agent asks, adds nothing, then uses the customer's answer."""
    asked = chat.say(utterance)
    assert "What size" in asked.reply
    assert chat.cart() == []
    chat.say(answer)
    assert chat.cart() == [expected]


def test_two_missing_sizes_are_both_settled(chat):
    """Sizes answered one at a time: neither item is lost."""
    chat.say("a coke and fries")
    chat.say("large coke")
    chat.say("small fries")
    assert chat.cart() == [("coke", "large", 1, False, ()), ("fries", "small", 1, False, ())]


def test_make_it_a_meal_asks_for_the_size(chat):
    """Upgrading a burger asks for the meal size, then changes the same line."""
    chat.say("a big mac")
    assert "What size" in chat.say("make it a meal").reply
    chat.say("large")
    assert chat.cart() == [("big-mac", "large", 1, True, ())]


def test_two_items_in_one_utterance_are_both_added(chat):
    """Both items named in one turn end up in the cart, once each."""
    chat.say("a cheeseburger and a medium sprite")
    assert chat.cart() == [
        ("cheeseburger", "regular", 1, False, ()),
        ("sprite", "medium", 1, False, ()),
    ]


def test_full_order_with_correction_during_read_back(chat):
    """The M4 done criterion with the real model: 3 items, a correction, then done.

    Must hold: the correction edits the existing fries line rather than adding
    one, and the second read-back states the new cart total.
    """
    chat.say("can I get a large big mac meal")
    chat.say("yes")
    chat.say("a large fries")
    chat.say("and a small coke")
    assert len(chat.order.lines()) == 3

    first = chat.say("no thanks")
    assert first.phase is OrderPhase.READ_BACK
    assert format_cents(chat.order.total_cents()) in first.reply

    chat.say("no, change the fries to medium")
    assert chat.cart() == [
        ("big-mac", "large", 1, True, ()),
        ("coke", "small", 1, False, ()),
        ("fries", "medium", 1, False, ()),
    ]

    second = chat.say("that's all")
    assert second.phase is OrderPhase.READ_BACK
    assert format_cents(chat.order.total_cents()) in second.reply
    assert chat.say("yes").phase is OrderPhase.DONE


@pytest.mark.parametrize(
    ("utterance", "expected"),
    [("make that two", ("coke", "small", 2)), ("make it a large", ("coke", "large", 1))],
)
def test_change_without_naming_the_item(chat, utterance, expected):
    """"that" and "it" refer to the line just added, which is changed in place."""
    chat.say("a small coke")
    chat.say(utterance)
    assert chat.cart() == [(*expected, False, ())]


def test_remove_item_by_name(chat):
    """"take off the coke" removes that line and leaves the other one."""
    chat.say("a cheeseburger")
    chat.say("and a small coke")
    chat.say("actually, take off the coke")
    assert chat.cart() == [("cheeseburger", "regular", 1, False, ())]


@pytest.mark.parametrize(
    ("answer_to_gate", "utterance"),
    [
        (None, "no, I also want a small sprite"),  # at "anything else?"
        ("that's all", "yes, and add a small sprite"),  # at the read-back
    ],
)
def test_item_named_with_a_yes_or_no_is_added(chat, answer_to_gate, utterance):
    """An item named alongside a yes or no is added, and the order stays open."""
    chat.say("a small coke")
    if answer_to_gate:
        chat.say(answer_to_gate)
    result = chat.say(utterance)
    assert result.phase is OrderPhase.CONFIRMING_END
    assert chat.cart() == [("coke", "small", 1, False, ()), ("sprite", "small", 1, False, ())]


@pytest.mark.parametrize(
    ("setup", "utterance", "expected"),
    [
        ([], "I think I'm done now", OrderPhase.READ_BACK),
        ([], "yeah there's something more", OrderPhase.TAKING_ITEMS),
        (["that's all"], "yep that all looks good to me", OrderPhase.DONE),
        (["that's all"], "hang on, that isn't right", OrderPhase.TAKING_ITEMS),
    ],
)
def test_model_labels_answers_the_keywords_miss(chat, setup, utterance, expected):
    """Loose yes/no answers reach the model's classifier and move to the right phase."""
    chat.say("a small coke")
    for line in setup:
        chat.say(line)
    assert chat.say(utterance).phase is expected
    assert chat.cart() == [("coke", "small", 1, False, ())]


def test_model_calls_end_items_when_the_customer_finishes(chat):
    """Finishing while taking items uses end_items, which leads to the read-back."""
    chat.say("a small coke")
    chat.say("yes")
    assert chat.say("actually no, that's everything").phase is OrderPhase.READ_BACK
    assert chat.cart() == [("coke", "small", 1, False, ())]


def test_item_not_on_the_menu_is_not_added(chat):
    """An unknown item adds nothing, not even a substitute, and the order stays open."""
    result = chat.say("can I get a pepperoni pizza")
    assert chat.cart() == []
    assert result.phase is OrderPhase.TAKING_ITEMS
