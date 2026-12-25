from pathlib import Path

import pytest

from drivethru.cart import CartError, Order
from drivethru.menu import load_menu

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


@pytest.fixture
def order() -> Order:
    return Order(load_menu(FIXTURE))


def test_empty_order_totals_zero(order):
    assert order.lines() == ()
    assert order.total_cents() == 0


def test_add_a_la_carte_single_size_item(order):
    line = order.add("big-mac")
    assert (line.size, line.quantity, line.meal) == ("regular", 1, False)
    assert order.total_cents() == 855


def test_add_meal_uses_meal_price(order):
    line = order.add("big-mac", size="medium", meal=True)
    assert order.unit_price_cents(line) == 1430
    assert order.total_cents() == 1430


def test_add_sized_item_uses_size_price(order):
    order.add("coke", size="large")
    assert order.total_cents() == 530


def test_quantity_multiplies_line_total(order):
    line = order.add("fries", size="small", quantity=3)
    assert order.line_total_cents(line) == 3 * 355
    assert order.total_cents() == 1065


def test_modifiers_add_surcharge_per_unit(order):
    line = order.add("big-mac", modifiers=["bacon", "extra-cheese"], quantity=2)
    assert order.unit_price_cents(line) == 855 + 200 + 150
    assert order.total_cents() == 2 * (855 + 200 + 150)


def test_meal_with_modifier_adds_to_meal_price(order):
    line = order.add("cheeseburger", size="large", meal=True, modifiers=["bacon"])
    assert order.total_cents() == 1175 + 200
    assert line.meal is True


def test_line_ids_are_unique_and_increase(order):
    a = order.add("fries", size="small")
    b = order.add("apple-slices")
    assert b.line_id > a.line_id


def test_update_quantity_keeps_other_fields(order):
    line = order.add("coke", size="medium", quantity=1)
    updated = order.update(line.line_id, quantity=2)
    assert (updated.size, updated.quantity) == ("medium", 2)
    assert order.total_cents() == 2 * 455


def test_update_size(order):
    line = order.add("coke", size="small")
    order.update(line.line_id, size="large")
    assert order.total_cents() == 530


def test_update_modifiers_replaces_list(order):
    line = order.add("big-mac", modifiers=["bacon"])
    order.update(line.line_id, modifiers=["extra-patty"])
    assert order.get_line(line.line_id).modifiers == ("extra-patty",)
    assert order.total_cents() == 855 + 220


def test_turning_meal_on_resolves_size_for_meal(order):
    line = order.add("big-mac")
    updated = order.update(line.line_id, meal=True, size="large")
    assert updated.meal is True
    assert order.total_cents() == 1530


def test_turning_meal_off_resolves_to_a_la_carte_size(order):
    line = order.add("big-mac", size="large", meal=True)
    updated = order.update(line.line_id, meal=False)
    assert (updated.size, updated.meal) == ("regular", False)
    assert order.total_cents() == 855


def test_turning_meal_on_without_size_is_rejected_when_size_ambiguous(order):
    # Big Mac has one à la carte size but three meal sizes, so a meal needs a size.
    line = order.add("big-mac")
    with pytest.raises(CartError, match="needs a size"):
        order.update(line.line_id, meal=True)
    # The line is unchanged after a rejected update.
    assert order.get_line(line.line_id).meal is False


def test_remove_drops_line_and_total(order):
    a = order.add("fries", size="small")
    order.add("apple-slices")
    removed = order.remove(a.line_id)
    assert removed.item_id == "fries"
    assert order.total_cents() == 395


def test_unknown_item_rejected(order):
    with pytest.raises(CartError, match="no menu item"):
        order.add("unicorn-nuggets")


def test_missing_size_for_multi_size_item_rejected(order):
    with pytest.raises(CartError, match="needs a size"):
        order.add("coke")


def test_unknown_size_rejected(order):
    with pytest.raises(CartError, match="no size 'huge'"):
        order.add("coke", size="huge")


def test_meal_on_item_without_meal_rejected(order):
    with pytest.raises(CartError, match="cannot be ordered as a meal"):
        order.add("apple-slices", meal=True)


def test_meal_with_a_la_carte_only_size_rejected(order):
    # Fries have small, medium and large but no meal prices.
    with pytest.raises(CartError, match="cannot be ordered as a meal"):
        order.add("fries", size="small", meal=True)


def test_unknown_modifier_rejected(order):
    with pytest.raises(CartError, match="no modifier 'gold-leaf'"):
        order.add("big-mac", modifiers=["gold-leaf"])


def test_repeated_modifier_rejected(order):
    with pytest.raises(CartError, match="more than once"):
        order.add("big-mac", modifiers=["bacon", "bacon"])


@pytest.mark.parametrize("bad", [0, -1, 1.5, "2", True])
def test_bad_quantity_rejected(order, bad):
    with pytest.raises(CartError, match="quantity"):
        order.add("apple-slices", quantity=bad)


def test_non_boolean_meal_rejected(order):
    with pytest.raises(CartError, match="meal must be"):
        order.add("big-mac", size="regular", meal="yes")


def test_rejected_add_leaves_order_unchanged(order):
    order.add("apple-slices")
    with pytest.raises(CartError):
        order.add("coke")
    assert len(order.lines()) == 1
    assert order.total_cents() == 395


def test_operations_on_missing_line_rejected(order):
    with pytest.raises(CartError, match="no order line"):
        order.update(99, quantity=2)
    with pytest.raises(CartError, match="no order line"):
        order.remove(99)
