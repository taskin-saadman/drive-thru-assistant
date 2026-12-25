"""Menu model: items, sizes, meal prices and modifiers.

All money is integer cents. Prices come only from this model; the LLM
never supplies or states them (PLAN rule 7).
"""

from dataclasses import dataclass, field

REGULAR = "regular"  # size key for items sold in one size only


class MenuError(Exception):
    """Invalid menu data, or a lookup for an item that is not on the menu."""


def format_cents(cents: int) -> str:
    """Render integer cents as an AUD string, e.g. 855 -> "$8.55"."""
    return f"${cents // 100}.{cents % 100:02d}"


def _check_price(value: object, what: str) -> int:
    """
    Check that `value` is a non-negative integer number of cents, and return it.
    Raise `MenuError` if not.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MenuError(f"{what} must be a non-negative integer number of cents")
    return value


@dataclass(frozen=True)
class Modifier:
    """An optional extra or change on an item, with its surcharge in cents."""

    id: str
    name: str
    price_cents: int

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise MenuError("modifier needs a non-empty id and name")
        _check_price(self.price_cents, f"modifier {self.id!r} price")


@dataclass(frozen=True)
class MenuItem:
    """A product on the menu.

    `sizes` maps size name to the à la carte price. An item sold in one
    size uses the key `REGULAR`. `meal_sizes` maps meal size to the full
    meal price (main plus fries and drink); an empty mapping means the
    item cannot be ordered as a meal.
    """

    id: str
    name: str
    category: str
    # Dict fields are left out of the hash so MenuItem stays hashable.
    sizes: dict[str, int] = field(hash=False)
    meal_sizes: dict[str, int] = field(default_factory=dict, hash=False)
    modifiers: tuple[Modifier, ...] = ()

    def __post_init__(self) -> None:
        if not self.id or not self.name or not self.category:
            raise MenuError("menu item needs a non-empty id, name and category")
        if not self.sizes:
            raise MenuError(f"item {self.id!r} has no sizes")
        for size, cents in self.sizes.items():
            _check_price(cents, f"item {self.id!r} size {size!r} price")
        for size, cents in self.meal_sizes.items():
            _check_price(cents, f"item {self.id!r} meal size {size!r} price")
        seen: set[str] = set()
        for modifier in self.modifiers:
            if modifier.id in seen:
                raise MenuError(f"item {self.id!r} repeats modifier {modifier.id!r}")
            seen.add(modifier.id)

    @property
    def meal_available(self) -> bool:
        return bool(self.meal_sizes)

    def modifier(self, modifier_id: str) -> Modifier | None:
        for modifier in self.modifiers:
            if modifier.id == modifier_id:
                return modifier
        return None


@dataclass(frozen=True)
class Menu:
    """The set of items the agent may sell, indexed by item id."""

    items: tuple[MenuItem, ...]
    _by_id: dict[str, MenuItem] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        index: dict[str, MenuItem] = {}
        for item in self.items:
            if item.id in index:
                raise MenuError(f"duplicate menu item id {item.id!r}")
            index[item.id] = item
        object.__setattr__(self, "_by_id", index)

    def get(self, item_id: str) -> MenuItem:
        try:
            return self._by_id[item_id]
        except KeyError:
            raise MenuError(f"no menu item with id {item_id!r}") from None

    def search(self, query: str, limit: int = 10) -> tuple[MenuItem, ...]:
        """Items whose name or category contains `query` (case-insensitive).

        This is a plain substring match for v0.1.0. M3 replaces it with
        the `Retriever` interface.
        """
        needle = query.strip().lower()
        if not needle:
            return ()
        hits = [
            item
            for item in self.items
            if needle in item.name.lower() or needle in item.category.lower()
        ]
        return tuple(hits[:limit])
