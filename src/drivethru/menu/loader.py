"""Load and validate the menu file (JSON, decision D8)."""

import json
from pathlib import Path
from typing import Any

from drivethru.menu.models import Menu, MenuError, Modifier, MenuItem

SUPPORTED_VERSION = 1
DEFAULT_MENU = Path("data/fixtures/menu_sample.json")  # relative to the repo root


def load_menu(path: Path) -> Menu:
    """Read the menu JSON at `path` and return a validated `Menu`.

    Raises `MenuError` for unreadable, malformed or inconsistent data.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise MenuError(f"cannot read menu file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise MenuError(f"menu file {path} is not valid JSON: {exc}") from exc

    if not isinstance(data, dict) or data.get("version") != SUPPORTED_VERSION:
        raise MenuError(f"menu file must be an object with version {SUPPORTED_VERSION}")
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        raise MenuError("menu file needs an 'items' list")
    return Menu(tuple(_parse_item(raw) for raw in raw_items))


def _parse_item(raw: Any) -> MenuItem:
    """
    Parse a raw menu item from the JSON file into a `MenuItem` object.
    """
    if not isinstance(raw, dict):
        raise MenuError("each menu item must be an object")
    item_id = raw.get("id", "<missing id>")
    try:
        modifiers = tuple(_parse_modifier(m, item_id) for m in raw.get("modifiers", []))
        return MenuItem(
            id=raw["id"],
            name=raw["name"],
            category=raw["category"],
            sizes=dict(raw["sizes"]),
            meal_sizes=dict(raw.get("meal_sizes", {})),
            modifiers=modifiers,
        )
    except KeyError as exc:
        raise MenuError(f"item {item_id!r} is missing {exc.args[0]!r}") from None
    except (TypeError, ValueError) as exc:
        raise MenuError(f"item {item_id!r} is malformed: {exc}") from None


def _parse_modifier(raw: Any, item_id: Any) -> Modifier:
    """
    Parse a raw modifier from the JSON file into a `Modifier` object.
    `item_id` is only used to give error messages item context.
    """
    if not isinstance(raw, dict):
        raise MenuError(f"item {item_id!r} has a modifier that is not an object")
    try:
        return Modifier(
            id=raw["id"], name=raw["name"], price_cents=raw["price_cents"]
        )
    except KeyError as exc:
        raise MenuError(
            f"item {item_id!r} modifier is missing {exc.args[0]!r}"
        ) from None
