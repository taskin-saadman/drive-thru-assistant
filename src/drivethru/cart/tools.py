"""Agent tools over the cart: search_menu, add_item, update_item, remove_item, get_order.

Every result is a JSON-serialisable dict. Errors come back as `{"error": ...}`
so the model can read them and try again; they are never raised to the caller.
Prices in results come from the menu and the cart, never from the model.
"""

import inspect
from collections.abc import Callable, Mapping
from typing import Any

from drivethru.cart.order import MAX_QUANTITY, CartError, LineItem, Order
from drivethru.llm.types import ToolSpec
from drivethru.menu import MenuError, format_cents
from drivethru.menu.models import MenuItem
from drivethru.retrieval import BM25Retriever, Retriever

SEARCH_LIMIT = 10

_SIZE_DOC = (
    "Size name from search_menu, e.g. small, medium, large, or regular "
    "for items sold in one size."
)

TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="search_menu",
        description=(
            "Find menu items matching the words in the query, best match first. "
            "Returns item ids, sizes, meal availability and prices."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Words to look for"},
            },
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="add_item",
        description=(
            "Add an item to the order. Set meal to true to order it as a meal "
            "in a meal size (the meal includes fries and a drink)."
        ),
        parameters={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "size": {"type": "string", "description": _SIZE_DOC},
                "quantity": {"type": "integer", "minimum": 1, "maximum": MAX_QUANTITY},
                "meal": {"type": "boolean"},
                "modifiers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Modifier ids from search_menu",
                },
            },
            "required": ["item_id"],
        },
    ),
    ToolSpec(
        name="update_item",
        description="Change the size, quantity, meal flag or modifiers of an order line.",
        parameters={
            "type": "object",
            "properties": {
                "line_id": {"type": "integer"},
                "size": {"type": "string", "description": _SIZE_DOC},
                "quantity": {"type": "integer", "minimum": 1, "maximum": MAX_QUANTITY},
                "meal": {"type": "boolean"},
                "modifiers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["line_id"],
        },
    ),
    ToolSpec(
        name="remove_item",
        description="Remove an order line by its line_id.",
        parameters={
            "type": "object",
            "properties": {"line_id": {"type": "integer"}},
            "required": ["line_id"],
        },
    ),
    ToolSpec(
        name="get_order",
        description="Return every order line and the order total.",
        parameters={"type": "object", "properties": {}},
    ),
)


class CartTools:
    """Dispatches tool calls against one `Order`."""

    def __init__(self, order: Order, retriever: Retriever | None = None) -> None:
        self.order = order
        self.retriever: Retriever = (
            retriever if retriever is not None else BM25Retriever(order.menu)
        )
        self._handlers: dict[str, Callable[..., dict[str, Any]]] = {
            "search_menu": self._search_menu,
            "add_item": self._add_item,
            "update_item": self._update_item,
            "remove_item": self._remove_item,
            "get_order": self._get_order,
        }

    @staticmethod
    def specs() -> tuple[ToolSpec, ...]:
        return TOOL_SPECS

    def call(self, name: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        handler = self._handlers.get(name)
        if handler is None:
            return {"error": f"unknown tool {name!r}"}
        kwargs = dict(arguments or {})
        # Bind first, so a TypeError raised inside a handler is not mistaken
        # for a bad argument from the model.
        try:
            inspect.signature(handler).bind(**kwargs)
        except TypeError as exc:
            return {"error": f"invalid arguments for {name}: {exc}"}
        try:
            return handler(**kwargs)
        except (CartError, MenuError) as exc:
            return {"error": str(exc)}

    def _search_menu(self, query: str) -> dict[str, Any]:
        if not isinstance(query, str):
            raise CartError("query must be a string")
        # Ask for one extra match so we know whether the list was cut short.
        found = self.retriever.search(query, k=SEARCH_LIMIT + 1)
        return {
            "matches": [_item_view(item) for item in found[:SEARCH_LIMIT]],
            "truncated": len(found) > SEARCH_LIMIT,
        }

    def _add_item(
        self,
        item_id: str,
        size: str | None = None,
        quantity: int = 1,
        meal: bool = False,
        modifiers: list[str] | None = None,
    ) -> dict[str, Any]:
        line = self.order.add(
            item_id, size=size, quantity=quantity, meal=meal, modifiers=modifiers or ()
        )
        return {"added": self._line_view(line), **self._order_summary()}

    def _update_item(
        self,
        line_id: int,
        size: str | None = None,
        quantity: int | None = None,
        meal: bool | None = None,
        modifiers: list[str] | None = None,
    ) -> dict[str, Any]:
        line = self.order.update(
            line_id, size=size, quantity=quantity, meal=meal, modifiers=modifiers
        )
        return {"updated": self._line_view(line), **self._order_summary()}

    def _remove_item(self, line_id: int) -> dict[str, Any]:
        line = self.order.remove(line_id)
        return {"removed": self._line_view(line), **self._order_summary()}

    def _get_order(self) -> dict[str, Any]:
        return self._order_summary()

    def _order_summary(self) -> dict[str, Any]:
        return {
            "lines": [self._line_view(line) for line in self.order.lines()],
            "total": format_cents(self.order.total_cents()),
            "total_cents": self.order.total_cents(),
        }

    def _line_view(self, line: LineItem) -> dict[str, Any]:
        item = self.order.menu.get(line.item_id)
        unit = self.order.unit_price_cents(line)
        total = self.order.line_total_cents(line)
        return {
            "line_id": line.line_id,
            "item_id": line.item_id,
            "name": item.name,
            "size": line.size,
            "quantity": line.quantity,
            "meal": line.meal,
            "modifiers": [
                {"id": m, "name": _modifier_name(item, m)} for m in line.modifiers
            ],
            "unit_price": format_cents(unit),
            "line_total": format_cents(total),
            "line_total_cents": total,
        }


def _modifier_name(item: MenuItem, modifier_id: str) -> str:
    modifier = item.modifier(modifier_id)
    assert modifier is not None, f"unchecked modifier {modifier_id!r}"
    return modifier.name


def _item_view(item: MenuItem) -> dict[str, Any]:
    return {
        "item_id": item.id,
        "name": item.name,
        "category": item.category,
        "sizes": {size: format_cents(c) for size, c in item.sizes.items()},
        "meal_sizes": {size: format_cents(c) for size, c in item.meal_sizes.items()},
        "modifiers": [
            {"id": m.id, "name": m.name, "price": format_cents(m.price_cents)}
            for m in item.modifiers
        ],
    }
