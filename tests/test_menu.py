import json
from pathlib import Path

import pytest

from drivethru.menu import Menu, MenuError, MenuItem, Modifier, format_cents, load_menu

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


def write_menu(tmp_path: Path, items: list[dict], version: int = 1) -> Path:
    path = tmp_path / "menu.json"
    path.write_text(json.dumps({"version": version, "items": items}), encoding="utf-8")
    return path


def test_fixture_loads_fifteen_items():
    menu = load_menu(FIXTURE)
    assert len(menu.items) == 15
    assert menu.get("big-mac").meal_available
    assert menu.get("fries").sizes == {"small": 355, "medium": 440, "large": 550}


def test_fixture_big_mac_meal_prices_match_table():
    big_mac = load_menu(FIXTURE).get("big-mac")
    assert big_mac.sizes == {"regular": 855}
    assert big_mac.meal_sizes == {"small": 1330, "medium": 1430, "large": 1530}


def test_get_unknown_item_raises():
    with pytest.raises(MenuError, match="no menu item"):
        load_menu(FIXTURE).get("nope")


def test_search_matches_name_and_category_case_insensitively():
    menu = load_menu(FIXTURE)
    assert [i.id for i in menu.search("BIG MAC")] == ["big-mac"]
    assert "coke" in [i.id for i in menu.search("drinks")]


def test_search_blank_query_returns_nothing():
    assert load_menu(FIXTURE).search("   ") == ()


def test_search_respects_limit():
    assert len(load_menu(FIXTURE).search("s", limit=2)) == 2


def test_format_cents():
    assert format_cents(855) == "$8.55"
    assert format_cents(250) == "$2.50"
    assert format_cents(5) == "$0.05"


def test_duplicate_item_ids_rejected():
    item = MenuItem(id="a", name="A", category="c", sizes={"regular": 100})
    with pytest.raises(MenuError, match="duplicate"):
        Menu((item, item))


def test_item_needs_a_size():
    with pytest.raises(MenuError, match="no sizes"):
        MenuItem(id="a", name="A", category="c", sizes={})


def test_negative_or_non_integer_price_rejected():
    with pytest.raises(MenuError):
        MenuItem(id="a", name="A", category="c", sizes={"regular": -1})
    with pytest.raises(MenuError):
        MenuItem(id="a", name="A", category="c", sizes={"regular": 1.5})
    with pytest.raises(MenuError):
        MenuItem(id="a", name="A", category="c", sizes={"regular": True})


def test_duplicate_modifier_ids_rejected():
    mod = Modifier(id="bacon", name="Bacon", price_cents=200)
    with pytest.raises(MenuError, match="repeats modifier"):
        MenuItem(id="a", name="A", category="c", sizes={"regular": 1}, modifiers=(mod, mod))


def test_load_rejects_bad_json(tmp_path):
    path = tmp_path / "menu.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(MenuError, match="not valid JSON"):
        load_menu(path)


def test_load_rejects_missing_file(tmp_path):
    with pytest.raises(MenuError, match="cannot read"):
        load_menu(tmp_path / "missing.json")


def test_load_rejects_wrong_version(tmp_path):
    path = write_menu(tmp_path, [], version=2)
    with pytest.raises(MenuError, match="version 1"):
        load_menu(path)


def test_load_rejects_missing_field_with_item_context(tmp_path):
    path = write_menu(tmp_path, [{"id": "x", "name": "X", "sizes": {"regular": 1}}])
    with pytest.raises(MenuError, match="'x' is missing 'category'"):
        load_menu(path)


def test_load_rejects_non_object_item(tmp_path):
    path = write_menu(tmp_path, ["not an object"])
    with pytest.raises(MenuError, match="must be an object"):
        load_menu(path)


def test_load_rejects_bad_modifier(tmp_path):
    item = {
        "id": "x",
        "name": "X",
        "category": "c",
        "sizes": {"regular": 1},
        "modifiers": [{"id": "m", "name": "M"}],
    }
    with pytest.raises(MenuError, match="'price_cents'"):
        load_menu(write_menu(tmp_path, [item]))


def test_bad_modifier_error_names_its_item(tmp_path):
    """A modifier error says which item it belongs to.

    Must hold:
    - A modifier missing its name raises a `MenuError` that mentions item 'x'
      and the missing field, so the bad entry can be found in the file.
    """
    item = {
        "id": "x",
        "name": "X",
        "category": "c",
        "sizes": {"regular": 1},
        "modifiers": [{"id": "m", "price_cents": 1}],
    }
    with pytest.raises(MenuError, match="item 'x' modifier is missing 'name'"):
        load_menu(write_menu(tmp_path, [item]))


def test_menu_item_is_hashable():
    """Menu items can be hashed, so they work in sets and as dict keys.

    Must hold:
    - `hash(MenuItem)` does not raise, even though it holds dict fields.
    """
    item = MenuItem(id="a", name="A", category="c", sizes={"regular": 100})
    assert isinstance(hash(item), int)
