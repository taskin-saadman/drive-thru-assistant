import json
from pathlib import Path

import pytest

from drivethru.cart import TOOL_SPECS, CartTools, Order
from drivethru.llm.types import ToolSpec
from drivethru.menu import load_menu

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


@pytest.fixture
def tools() -> CartTools:
    return CartTools(Order(load_menu(FIXTURE)))


def test_specs_cover_the_five_agent_tools():
    names = [spec.name for spec in TOOL_SPECS]
    assert names == ["search_menu", "add_item", "update_item", "remove_item", "get_order"]
    assert all(isinstance(spec, ToolSpec) for spec in TOOL_SPECS)
    assert CartTools.specs() == TOOL_SPECS


def test_every_spec_is_json_schema_object():
    for spec in TOOL_SPECS:
        assert spec.parameters["type"] == "object"
        json.dumps(spec.parameters)  # must be serialisable for the LLM request


def test_search_menu_returns_prices_from_menu(tools):
    result = tools.call("search_menu", {"query": "big mac"})
    match = result["matches"][0]
    assert match["item_id"] == "big-mac"
    assert match["sizes"] == {"regular": "$8.55"}
    assert match["meal_sizes"] == {"small": "$13.30", "medium": "$14.30", "large": "$15.30"}
    assert {m["id"] for m in match["modifiers"]} == {"bacon", "extra-cheese", "extra-patty"}


def test_search_menu_no_match_is_empty_list(tools):
    assert tools.call("search_menu", {"query": "pizza"}) == {"matches": []}


def test_search_menu_rejects_non_string_query(tools):
    assert "error" in tools.call("search_menu", {"query": 5})


def test_add_item_returns_line_and_total(tools):
    result = tools.call("add_item", {"item_id": "coke", "size": "medium", "quantity": 2})
    assert result["added"]["line_id"] == 1
    assert result["added"]["line_total"] == "$9.10"
    assert result["total"] == "$9.10"
    assert result["total_cents"] == 910


def test_add_meal_through_tool(tools):
    result = tools.call(
        "add_item", {"item_id": "big-mac", "size": "large", "meal": True}
    )
    assert result["added"]["meal"] is True
    assert result["added"]["unit_price"] == "$15.30"


def test_add_item_error_is_returned_not_raised(tools):
    result = tools.call("add_item", {"item_id": "coke"})
    assert "needs a size" in result["error"]
    assert tools.call("get_order")["lines"] == []


def test_update_item_through_tool(tools):
    line_id = tools.call("add_item", {"item_id": "fries", "size": "small"})["added"]["line_id"]
    result = tools.call("update_item", {"line_id": line_id, "size": "large", "quantity": 2})
    assert result["updated"]["size"] == "large"
    assert result["total"] == "$11.00"


def test_update_item_unknown_line_returns_error(tools):
    assert "no order line" in tools.call("update_item", {"line_id": 7, "quantity": 2})["error"]


def test_remove_item_through_tool(tools):
    line_id = tools.call("add_item", {"item_id": "apple-slices"})["added"]["line_id"]
    result = tools.call("remove_item", {"line_id": line_id})
    assert result["removed"]["item_id"] == "apple-slices"
    assert result["lines"] == []
    assert result["total"] == "$0.00"


def test_get_order_summarises_all_lines(tools):
    tools.call("add_item", {"item_id": "big-mac", "meal": True, "size": "medium"})
    tools.call("add_item", {"item_id": "oreo-mcflurry", "modifiers": ["cadbury-flake"]})
    result = tools.call("get_order")
    assert [line["name"] for line in result["lines"]] == ["Big Mac", "Oreo McFlurry"]
    assert result["total_cents"] == 1430 + 555 + 80
    assert result["total"] == "$20.65"


def test_unknown_tool_returns_error(tools):
    assert tools.call("drop_table", {}) == {"error": "unknown tool 'drop_table'"}


def test_unexpected_argument_returns_error(tools):
    result = tools.call("add_item", {"item_id": "coke", "size": "small", "price": 0})
    assert "invalid arguments for add_item" in result["error"]
    assert tools.call("get_order")["lines"] == []


def test_missing_required_argument_returns_error(tools):
    result = tools.call("remove_item", {})
    assert "invalid arguments for remove_item" in result["error"]


def test_model_cannot_set_a_price(tools):
    result = tools.call("add_item", {"item_id": "apple-slices", "price_cents": 1})
    assert "error" in result
    assert tools.call("get_order")["total_cents"] == 0


def test_all_results_are_json_serialisable(tools):
    results = [
        tools.call("search_menu", {"query": "coke"}),
        tools.call("add_item", {"item_id": "coke", "size": "small"}),
        tools.call("update_item", {"line_id": 1, "meal": True}),
        tools.call("get_order"),
        tools.call("remove_item", {"line_id": 1}),
    ]
    for result in results:
        json.dumps(result)
