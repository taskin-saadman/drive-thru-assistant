from pathlib import Path

import pytest

from drivethru.cart import CartError, Order
from drivethru.menu import load_menu

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


@pytest.fixture
def order() -> Order:
    """Return an empty `Order` backed by the sample menu fixture."""
    return Order(load_menu(FIXTURE))


def test_empty_order_totals_zero(order):
    """An empty order has no lines and a total of zero cents.

    Must hold:
    - `lines()` returns an empty tuple.
    - `total_cents()` returns 0.
    """
    assert order.lines() == ()
    assert order.total_cents() == 0


def test_add_a_la_carte_single_size_item(order):
    """Adding a single-size item without a size uses the `regular` size.

    Must hold:
    - The line's size is "regular", quantity is 1 and meal is False.
    - The order total is the item's à la carte price (Big Mac, 855 cents).
    """
    line = order.add("big-mac")
    assert (line.size, line.quantity, line.meal) == ("regular", 1, False)
    assert order.total_cents() == 855


def test_add_meal_uses_meal_price(order):
    """A meal line is priced from the meal size, not the à la carte price.

    Must hold:
    - With meal=True and size "medium", the unit price is the Big Mac medium
      meal price (1430 cents), not the à la carte price (855 cents).
    - The order total equals the unit price for quantity 1.
    """
    line = order.add("big-mac", size="medium", meal=True)
    assert order.unit_price_cents(line) == 1430
    assert order.total_cents() == 1430


def test_add_sized_item_uses_size_price(order):
    """A multi-size item is priced from the size chosen.

    Must hold:
    - Coke in size "large" costs 530 cents, and the order total matches.
    """
    order.add("coke", size="large")
    assert order.total_cents() == 530


def test_quantity_multiplies_line_total(order):
    """The line total is the unit price multiplied by quantity.

    Must hold:
    - Three small fries (355 cents each) give a line total of 1065 cents.
    - The order total equals that line total.
    """
    line = order.add("fries", size="small", quantity=3)
    assert order.line_total_cents(line) == 3 * 355
    assert order.total_cents() == 1065


def test_modifiers_add_surcharge_per_unit(order):
    """Modifier surcharges are added to the unit price, then multiplied by quantity.

    Must hold:
    - Bacon (+200) and extra cheese (+150) on a Big Mac raise the unit price
      to 855 + 200 + 150 cents.
    - With quantity 2, the order total is twice the unit price.
    """
    line = order.add("big-mac", modifiers=["bacon", "extra-cheese"], quantity=2)
    assert order.unit_price_cents(line) == 855 + 200 + 150
    assert order.total_cents() == 2 * (855 + 200 + 150)


def test_meal_with_modifier_adds_to_meal_price(order):
    """A modifier on a meal is added to the meal price, not the à la carte price.

    Must hold:
    - A large cheeseburger meal with bacon totals 1175 + 200 cents.
    - The line records meal=True.
    """
    line = order.add("cheeseburger", size="large", meal=True, modifiers=["bacon"])
    assert order.total_cents() == 1175 + 200
    assert line.meal is True


def test_line_ids_are_unique_and_increase(order):
    """Each new line gets a line id larger than the one before it.

    Must hold:
    - The second line's `line_id` is greater than the first's, so ids are
      never reused while the order is open.
    """
    a = order.add("fries", size="small")
    b = order.add("apple-slices")
    assert b.line_id > a.line_id


def test_update_quantity_keeps_other_fields(order):
    """Changing only the quantity leaves size and other fields unchanged.

    Must hold:
    - After updating quantity to 2, the size stays "medium" and quantity is 2.
    - The order total is two medium Coke prices (455 cents each).
    """
    line = order.add("coke", size="medium", quantity=1)
    updated = order.update(line.line_id, quantity=2)
    assert (updated.size, updated.quantity) == ("medium", 2)
    assert order.total_cents() == 2 * 455


def test_update_size(order):
    """Changing the size reprices the line at the new size.

    Must hold:
    - Updating a small Coke to large makes the order total the large price (530 cents).
    """
    line = order.add("coke", size="small")
    order.update(line.line_id, size="large")
    assert order.total_cents() == 530


def test_update_modifiers_replaces_list(order):
    """Passing modifiers on update replaces the old list, it does not add to it.

    Must hold:
    - After replacing bacon with extra patty, the line holds only "extra-patty".
    - The order total reflects the Big Mac price plus the extra patty (855 + 220).
    """
    line = order.add("big-mac", modifiers=["bacon"])
    order.update(line.line_id, modifiers=["extra-patty"])
    assert order.get_line(line.line_id).modifiers == ("extra-patty",)
    assert order.total_cents() == 855 + 220


def test_turning_meal_on_resolves_size_for_meal(order):
    """Turning a line into a meal with a size given prices it at that meal size.

    Must hold:
    - After `meal=True, size="large"`, the line is a meal.
    - The order total is the Big Mac large meal price (1530 cents).
    """
    line = order.add("big-mac")
    updated = order.update(line.line_id, meal=True, size="large")
    assert updated.meal is True
    assert order.total_cents() == 1530


def test_turning_meal_off_resolves_to_a_la_carte_size(order):
    """Turning a meal back into an à la carte item re-resolves to its single size.

    Must hold:
    - A large Big Mac meal, switched to meal=False with no size, becomes the
      "regular" size with meal=False.
    - The order total is the à la carte price (855 cents).
    """
    line = order.add("big-mac", size="large", meal=True)
    updated = order.update(line.line_id, meal=False)
    assert (updated.size, updated.meal) == ("regular", False)
    assert order.total_cents() == 855


def test_turning_meal_on_without_size_is_rejected_when_size_ambiguous(order):
    """Turning a line into a meal without a size is rejected when several meal sizes exist.

    Must hold:
    - Big Mac has three meal sizes, so `update(meal=True)` with no size raises
      a `CartError` containing "needs a size".
    - The rejected update leaves the line unchanged, with meal=False.
    """
    # Big Mac has one à la carte size but three meal sizes, so a meal needs a size.
    line = order.add("big-mac")
    with pytest.raises(CartError, match="needs a size"):
        order.update(line.line_id, meal=True)
    # The line is unchanged after a rejected update.
    assert order.get_line(line.line_id).meal is False


def test_remove_drops_line_and_total(order):
    """Removing a line returns it and drops its price from the total.

    Must hold:
    - `remove` returns the removed line with its item id.
    - The order total is only the remaining line (apple slices, 395 cents).
    """
    a = order.add("fries", size="small")
    order.add("apple-slices")
    removed = order.remove(a.line_id)
    assert removed.item_id == "fries"
    assert order.total_cents() == 395


def test_unknown_item_rejected(order):
    """Adding an item id that is not on the menu raises `CartError`.

    Must hold:
    - `add("unicorn-nuggets")` raises a `CartError` containing "no menu item".
    """
    with pytest.raises(CartError, match="no menu item"):
        order.add("unicorn-nuggets")


def test_missing_size_for_multi_size_item_rejected(order):
    """A multi-size item added without a size raises `CartError`.

    Must hold:
    - `add("coke")` with no size raises a `CartError` containing "needs a size".
    """
    with pytest.raises(CartError, match="needs a size"):
        order.add("coke")


def test_unknown_size_rejected(order):
    """A size the item does not have raises `CartError`.

    Must hold:
    - `add("coke", size="huge")` raises a `CartError` naming the bad size.
    """
    with pytest.raises(CartError, match="no size 'huge'"):
        order.add("coke", size="huge")


def test_meal_on_item_without_meal_rejected(order):
    """An item with no meal prices cannot be ordered as a meal.

    Must hold:
    - `add("apple-slices", meal=True)` raises a `CartError` containing
      "cannot be ordered as a meal".
    """
    with pytest.raises(CartError, match="cannot be ordered as a meal"):
        order.add("apple-slices", meal=True)


def test_meal_with_a_la_carte_only_size_rejected(order):
    """A size that exists only for à la carte items cannot be used for a meal.

    Must hold:
    - Fries have sizes but no meal sizes, so `add("fries", size="small", meal=True)`
      raises a `CartError` containing "cannot be ordered as a meal".
    """
    # Fries have small, medium and large but no meal prices.
    with pytest.raises(CartError, match="cannot be ordered as a meal"):
        order.add("fries", size="small", meal=True)


def test_unknown_modifier_rejected(order):
    """A modifier id the item does not offer raises `CartError`.

    Must hold:
    - `add("big-mac", modifiers=["gold-leaf"])` raises a `CartError` naming
      the bad modifier.
    """
    with pytest.raises(CartError, match="no modifier 'gold-leaf'"):
        order.add("big-mac", modifiers=["gold-leaf"])


def test_repeated_modifier_rejected(order):
    """The same modifier listed twice on one line raises `CartError`.

    Must hold:
    - `add("big-mac", modifiers=["bacon", "bacon"])` raises a `CartError`
      containing "more than once".
    """
    with pytest.raises(CartError, match="more than once"):
        order.add("big-mac", modifiers=["bacon", "bacon"])


@pytest.mark.parametrize("bad", [0, -1, 1.5, "2", True, 100, 10**12])
def test_bad_quantity_rejected(order, bad):
    """Quantity must be a whole number from 1 to 99; anything else raises `CartError`.

    Must hold, for each parametrised value (0, -1, 1.5, "2", True, 100, 10**12):
    - `add(..., quantity=bad)` raises a `CartError` containing "quantity".
    - Booleans are rejected even though `bool` is a subclass of `int`.
    - Values above 99 are rejected, so a line total cannot grow without limit.
    """
    with pytest.raises(CartError, match="quantity"):
        order.add("apple-slices", quantity=bad)


def test_quantity_at_cap_is_accepted(order):
    """A quantity of exactly 99 is allowed.

    Must hold:
    - `add(..., quantity=99)` succeeds and the line total is 99 times the unit price.
    """
    line = order.add("apple-slices", quantity=99)
    assert order.line_total_cents(line) == 99 * 395


def test_update_quantity_above_cap_rejected(order):
    """Updating a line to more than 99 is rejected and leaves the line unchanged.

    Must hold:
    - `update(line_id, quantity=100)` raises a `CartError` containing "quantity".
    - The line keeps its previous quantity of 1.
    """
    line = order.add("apple-slices")
    with pytest.raises(CartError, match="quantity"):
        order.update(line.line_id, quantity=100)
    assert order.get_line(line.line_id).quantity == 1


def test_non_boolean_meal_rejected(order):
    """The meal flag must be a real boolean; a string raises `CartError`.

    Must hold:
    - `add(..., meal="yes")` raises a `CartError` containing "meal must be".
    """
    with pytest.raises(CartError, match="meal must be"):
        order.add("big-mac", size="regular", meal="yes")


def test_rejected_add_leaves_order_unchanged(order):
    """A failed add does not add a line or change the total.

    Must hold:
    - After a successful add, a rejected add of coke (no size) raises `CartError`.
    - The order still has exactly one line and a total of 395 cents.
    """
    order.add("apple-slices")
    with pytest.raises(CartError):
        order.add("coke")
    assert len(order.lines()) == 1
    assert order.total_cents() == 395


def test_operations_on_missing_line_rejected(order):
    """Updating or removing a line id that does not exist raises `CartError`.

    Must hold:
    - `update(99, ...)` and `remove(99)` both raise a `CartError` containing
      "no order line".
    """
    with pytest.raises(CartError, match="no order line"):
        order.update(99, quantity=2)
    with pytest.raises(CartError, match="no order line"):
        order.remove(99)


def test_boolean_line_id_rejected(order):
    """A boolean is not a line id, even though `True == 1` in Python.

    Must hold:
    - `update(True, ...)` raises a `CartError` containing "line_id must be".
    - Line 1 is left unchanged, so the boolean cannot silently edit it.
    """
    line = order.add("apple-slices")
    with pytest.raises(CartError, match="line_id must be"):
        order.update(True, quantity=3)
    assert order.get_line(line.line_id).quantity == 1


def test_string_modifiers_rejected(order):
    """Modifiers must be a list of ids; a bare string is not split into letters.

    Must hold:
    - `add(..., modifiers="bacon")` raises a `CartError` containing
      "modifiers must be a list".
    - The order stays empty.
    """
    with pytest.raises(CartError, match="modifiers must be a list"):
        order.add("cheeseburger", modifiers="bacon")
    assert order.lines() == ()
