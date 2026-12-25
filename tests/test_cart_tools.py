import json
from pathlib import Path

import pytest

from drivethru.cart import TOOL_SPECS, CartTools, Order
from drivethru.llm.types import ToolSpec
from drivethru.menu import load_menu

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


@pytest.fixture
def tools() -> CartTools:
    """Return a `CartTools` over an empty order and the sample menu fixture."""
    return CartTools(Order(load_menu(FIXTURE)))


def test_specs_cover_the_five_agent_tools():
    """The tool specs are exactly the five agent tools, in a fixed order.

    Must hold:
    - The spec names are search_menu, add_item, update_item, remove_item and get_order.
    - Every entry is a `ToolSpec`.
    - `CartTools.specs()` returns the same `TOOL_SPECS` tuple.
    """
    names = [spec.name for spec in TOOL_SPECS]
    assert names == ["search_menu", "add_item", "update_item", "remove_item", "get_order"]
    assert all(isinstance(spec, ToolSpec) for spec in TOOL_SPECS)
    assert CartTools.specs() == TOOL_SPECS


def test_every_spec_is_json_schema_object():
    """Each tool's parameters are a JSON Schema object that can be serialised.

    Must hold:
    - Each `parameters` has `"type": "object"`.
    - Each `parameters` dict serialises with `json.dumps`, so it can be sent
      in an LLM request.
    """
    for spec in TOOL_SPECS:
        assert spec.parameters["type"] == "object"
        json.dumps(spec.parameters)  # must be serialisable for the LLM request


def test_search_menu_returns_prices_from_menu(tools):
    """Search results carry prices taken from the menu, as display strings.

    Must hold:
    - Searching "big mac" returns Big Mac first, with item id "big-mac".
    - Its à la carte size price is "$8.55" and its meal prices are "$13.30",
      "$14.30" and "$15.30".
    - Its modifiers are bacon, extra-cheese and extra-patty.
    """
    result = tools.call("search_menu", {"query": "big mac"})
    match = result["matches"][0]
    assert match["item_id"] == "big-mac"
    assert match["sizes"] == {"regular": "$8.55"}
    assert match["meal_sizes"] == {"small": "$13.30", "medium": "$14.30", "large": "$15.30"}
    assert {m["id"] for m in match["modifiers"]} == {"bacon", "extra-cheese", "extra-patty"}


def test_search_menu_no_match_is_empty_list(tools):
    """A query with no matching items returns an empty match list, not an error.

    Must hold:
    - Searching "pizza" returns no matches and `truncated` is False.
    """
    assert tools.call("search_menu", {"query": "pizza"}) == {"matches": [], "truncated": False}


def test_search_menu_flags_truncated_results(tools):
    """When more than the limit matches, the result says it was cut short.

    Must hold:
    - Searching "regular" (which matches 11 items) returns exactly 10 matches.
    - `truncated` is True.
    - Searching "big mac" (one match) returns `truncated` False.
    """
    many = tools.call("search_menu", {"query": "regular"})
    assert len(many["matches"]) == 10
    assert many["truncated"] is True
    assert tools.call("search_menu", {"query": "big mac"})["truncated"] is False


def test_handler_bug_is_not_reported_as_bad_arguments(tools, monkeypatch):
    """A TypeError raised inside a handler propagates; it is not turned into a model-facing error.

    Must hold:
    - When a handler itself raises TypeError, `call` lets it through, so a
      real bug is not reported to the model as "invalid arguments".
    """

    def broken_handler():
        raise TypeError("internal bug")

    monkeypatch.setitem(tools._handlers, "get_order", broken_handler)
    with pytest.raises(TypeError, match="internal bug"):
        tools.call("get_order", {})


def test_search_menu_rejects_non_string_query(tools):
    """A non-string query comes back as an error result, not an exception.

    Must hold:
    - Searching with query 5 returns a dict containing an "error" key.
    """
    assert "error" in tools.call("search_menu", {"query": 5})


def test_add_item_returns_line_and_total(tools):
    """`add_item` returns the new line and the updated order total.

    Must hold:
    - The first line gets line_id 1.
    - Two medium Cokes give a line total of "$9.10", which is also the order
      total, with `total_cents` 910.
    """
    result = tools.call("add_item", {"item_id": "coke", "size": "medium", "quantity": 2})
    assert result["added"]["line_id"] == 1
    assert result["added"]["line_total"] == "$9.10"
    assert result["total"] == "$9.10"
    assert result["total_cents"] == 910


def test_add_meal_through_tool(tools):
    """Passing `meal: true` through the tool adds a meal priced at its meal size.

    Must hold:
    - The added line has meal set to True.
    - A large Big Mac meal has unit price "$15.30".
    """
    result = tools.call(
        "add_item", {"item_id": "big-mac", "size": "large", "meal": True}
    )
    assert result["added"]["meal"] is True
    assert result["added"]["unit_price"] == "$15.30"


def test_add_item_error_is_returned_not_raised(tools):
    """A rejected add comes back as `{"error": ...}` and the order stays empty.

    Must hold:
    - Adding Coke with no size returns an "error" mentioning "needs a size".
    - The order has no lines afterwards.
    """
    result = tools.call("add_item", {"item_id": "coke"})
    assert "needs a size" in result["error"]
    assert tools.call("get_order")["lines"] == []


def test_update_item_through_tool(tools):
    """`update_item` changes a line and returns the new size and order total.

    Must hold:
    - Updating a small fries line to large with quantity 2 reports size "large".
    - The order total is two large fries, "$11.00".
    """
    line_id = tools.call("add_item", {"item_id": "fries", "size": "small"})["added"]["line_id"]
    result = tools.call("update_item", {"line_id": line_id, "size": "large", "quantity": 2})
    assert result["updated"]["size"] == "large"
    assert result["total"] == "$11.00"


def test_update_item_unknown_line_returns_error(tools):
    """Updating a line id that does not exist returns an error result.

    Must hold:
    - `update_item` with line_id 7 on an empty order returns an "error"
      containing "no order line".
    """
    assert "no order line" in tools.call("update_item", {"line_id": 7, "quantity": 2})["error"]


def test_remove_item_through_tool(tools):
    """`remove_item` returns the removed line and the order without it.

    Must hold:
    - The removed line is the apple slices line.
    - The `lines` list is empty afterwards and the total is "$0.00".
    """
    line_id = tools.call("add_item", {"item_id": "apple-slices"})["added"]["line_id"]
    result = tools.call("remove_item", {"line_id": line_id})
    assert result["removed"]["item_id"] == "apple-slices"
    assert result["lines"] == []
    assert result["total"] == "$0.00"


def test_get_order_summarises_all_lines(tools):
    """`get_order` lists every line in insertion order and gives the total.

    Must hold:
    - With a medium Big Mac meal and an Oreo McFlurry with Cadbury Flake, the
      lines are "Big Mac" then "Oreo McFlurry", in that order.
    - `total_cents` is 1430 + 555 + 80 and `total` is "$20.65".
    """
    tools.call("add_item", {"item_id": "big-mac", "meal": True, "size": "medium"})
    tools.call("add_item", {"item_id": "oreo-mcflurry", "modifiers": ["cadbury-flake"]})
    result = tools.call("get_order")
    assert [line["name"] for line in result["lines"]] == ["Big Mac", "Oreo McFlurry"]
    assert result["total_cents"] == 1430 + 555 + 80
    assert result["total"] == "$20.65"


def test_unknown_tool_returns_error(tools):
    """Calling a tool name that does not exist returns an error result.

    Must hold:
    - `call("drop_table", {})` returns exactly `{"error": "unknown tool 'drop_table'"}`.
    """
    assert tools.call("drop_table", {}) == {"error": "unknown tool 'drop_table'"}


def test_unexpected_argument_returns_error(tools):
    """An argument the tool does not accept returns an error and changes nothing.

    Must hold:
    - Passing an extra `price` argument to `add_item` returns an error saying
      "invalid arguments for add_item".
    - The order still has no lines.
    """
    result = tools.call("add_item", {"item_id": "coke", "size": "small", "price": 0})
    assert "invalid arguments for add_item" in result["error"]
    assert tools.call("get_order")["lines"] == []


def test_missing_required_argument_returns_error(tools):
    """A call missing a required argument returns an error result.

    Must hold:
    - `remove_item` called with no arguments returns an error saying
      "invalid arguments for remove_item".
    """
    result = tools.call("remove_item", {})
    assert "invalid arguments for remove_item" in result["error"]


def test_model_cannot_set_a_price(tools):
    """The model cannot inject a price: a price argument is rejected and ignored.

    Must hold:
    - Passing `price_cents` to `add_item` returns an "error" result.
    - The order total stays at 0 cents.
    """
    result = tools.call("add_item", {"item_id": "apple-slices", "price_cents": 1})
    assert "error" in result
    assert tools.call("get_order")["total_cents"] == 0


def test_all_results_are_json_serialisable(tools):
    """Every tool result, including error results, can be serialised to JSON.

    Must hold:
    - Results from search, add, update (which errors here, since line 1 is a
      small Coke that cannot be a meal), get_order and remove all pass
      `json.dumps`.
    """
    results = [
        tools.call("search_menu", {"query": "coke"}),
        tools.call("add_item", {"item_id": "coke", "size": "small"}),
        tools.call("update_item", {"line_id": 1, "meal": True}),
        tools.call("get_order"),
        tools.call("remove_item", {"line_id": 1}),
    ]
    for result in results:
        json.dumps(result)
