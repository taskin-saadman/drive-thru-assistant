"""Order state: line items, sizes, meals, modifiers and totals, computed in code.

The cart is the only source of truth for what the customer has ordered
(PLAN D6). Prices come from the `Menu`; nothing here trusts a price
supplied by the model.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from drivethru.menu import Menu, MenuError
from drivethru.menu.models import MenuItem


MAX_QUANTITY = 99  # most units of one line a customer can order at once


class CartError(Exception):
    """A request the cart cannot honour: unknown line, bad size, bad option."""


@dataclass(frozen=True)
class LineItem:
    """One line in the order. `size` is a menu size; `meal` selects the meal price."""

    line_id: int
    item_id: str
    size: str
    quantity: int
    meal: bool
    modifiers: tuple[str, ...]


class Order:
    """The customer's cart, backed by a `Menu` for every price and option check."""

    def __init__(self, menu: Menu) -> None:
        self._menu = menu
        self._lines: dict[int, LineItem] = {}
        self._next_line_id = 1

    @property
    def menu(self) -> Menu:
        return self._menu

    def lines(self) -> tuple[LineItem, ...]:
        return tuple(self._lines.values())

    def snapshot(self) -> tuple[dict[int, LineItem], int]:
        """Capture the lines and the next line id, so a failed turn can be undone."""
        return dict(self._lines), self._next_line_id

    def restore(self, state: tuple[dict[int, LineItem], int]) -> None:
        """Put back a state captured by `snapshot`."""
        lines, next_line_id = state
        self._lines = dict(lines)
        self._next_line_id = next_line_id

    def get_line(self, line_id: int) -> LineItem:
        # bool is an int subclass and True == 1, so reject it before the lookup.
        if isinstance(line_id, bool) or not isinstance(line_id, int):
            raise CartError("line_id must be a whole number")
        try:
            return self._lines[line_id]
        except KeyError:
            raise CartError(f"no order line with id {line_id}") from None

    def add(
        self,
        item_id: str,
        size: str | None = None,
        quantity: int = 1,
        meal: bool = False,
        modifiers: Iterable[str] = (),
    ) -> LineItem:
        """Add a line and return it. Raises `CartError` if any option is invalid."""
        resolved_size, resolved_mods = self._validate(
            item_id, size, quantity, meal, _modifier_ids(modifiers)
        )
        line = LineItem(
            line_id=self._next_line_id,
            item_id=item_id,
            size=resolved_size,
            quantity=quantity,
            meal=meal,
            modifiers=resolved_mods,
        )
        self._lines[line.line_id] = line
        self._next_line_id += 1
        return line

    def update(
        self,
        line_id: int,
        *,
        size: str | None = None,
        quantity: int | None = None,
        meal: bool | None = None,
        modifiers: Iterable[str] | None = None,
    ) -> LineItem:
        """Change fields on an existing line. Omitted fields keep their value.

        Switching `meal` without giving a size re-resolves the size, so a
        size that is valid only for the other mode is rejected.
        """
        current = self.get_line(line_id)
        new_meal = current.meal if meal is None else meal
        if size is None and meal is not None and meal != current.meal:
            new_size: str | None = None  # re-resolve against the new mode
        else:
            new_size = current.size if size is None else size
        new_qty = current.quantity if quantity is None else quantity
        new_mods = current.modifiers if modifiers is None else _modifier_ids(modifiers)

        resolved_size, resolved_mods = self._validate(
            current.item_id, new_size, new_qty, new_meal, new_mods
        )
        updated = replace(
            current,
            size=resolved_size,
            quantity=new_qty,
            meal=new_meal,
            modifiers=resolved_mods,
        )
        self._lines[line_id] = updated
        return updated

    def remove(self, line_id: int) -> LineItem:
        line = self.get_line(line_id)
        del self._lines[line_id]
        return line

    def unit_price_cents(self, line: LineItem) -> int:
        """Price of one unit: the meal or à la carte price plus modifier surcharges."""
        item = self._menu.get(line.item_id)
        base = item.meal_sizes[line.size] if line.meal else item.sizes[line.size]
        return base + sum(_modifier_cents(item, m) for m in line.modifiers)

    def line_total_cents(self, line: LineItem) -> int:
        return self.unit_price_cents(line) * line.quantity

    def total_cents(self) -> int:
        return sum(self.line_total_cents(line) for line in self._lines.values())

    def _validate(
        self,
        item_id: str,
        size: str | None,
        quantity: int,
        meal: bool,
        modifiers: tuple[str, ...],
    ) -> tuple[str, tuple[str, ...]]:
        """Check every option and return the resolved size and modifiers."""
        try:
            item = self._menu.get(item_id)
        except MenuError as exc:
            raise CartError(str(exc)) from None
        if (
            isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or not 1 <= quantity <= MAX_QUANTITY
        ):
            raise CartError(f"quantity must be a whole number from 1 to {MAX_QUANTITY}")
        if not isinstance(meal, bool):
            raise CartError("meal must be true or false")
        resolved_size = _resolve_size(item, size, meal)
        _check_modifiers(item, modifiers)
        return resolved_size, modifiers


def _resolve_size(item: MenuItem, size: str | None, meal: bool) -> str:
    if meal and not item.meal_available:
        raise CartError(f"{item.name} cannot be ordered as a meal")
    allowed = item.meal_sizes if meal else item.sizes
    if size is None:
        if len(allowed) == 1:
            return next(iter(allowed))
        options = ", ".join(allowed)
        raise CartError(f"{item.name} needs a size: one of {options}")
    if size not in allowed:
        options = ", ".join(allowed)
        raise CartError(f"{item.name} has no size {size!r}; choose one of {options}")
    return size


def _modifier_ids(value: Iterable[str]) -> tuple[str, ...]:
    # A plain string is iterable, so tuple("bacon") would split it into letters.
    if isinstance(value, str):
        raise CartError("modifiers must be a list of modifier ids")
    return tuple(value)


def _check_modifiers(item: MenuItem, modifiers: tuple[str, ...]) -> None:
    if len(set(modifiers)) != len(modifiers):
        raise CartError("a modifier was given more than once")
    for modifier_id in modifiers:
        if item.modifier(modifier_id) is None:
            raise CartError(f"{item.name} has no modifier {modifier_id!r}")


def _modifier_cents(item: MenuItem, modifier_id: str) -> int:
    # Only called for modifiers already checked by `_check_modifiers`.
    modifier = item.modifier(modifier_id)
    assert modifier is not None, f"unchecked modifier {modifier_id!r}"
    return modifier.price_cents
