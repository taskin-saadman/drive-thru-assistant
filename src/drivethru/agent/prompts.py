"""Prompts sent to the model. Replies to the customer are written in code, so
these prompts only ask for tool calls and one-word labels."""

from collections.abc import Sequence

from drivethru.menu.models import MenuItem

ORDER_SYSTEM_PROMPT = """You take drive-thru orders by calling tools.
- Change the order only with the tools. Use the item ids listed below.
- Never state or guess prices or totals.
- When the customer says they are finished ordering, call end_items.
- Do not write a reply to the customer; the app speaks for you."""

CLASSIFY_SYSTEM_PROMPT = """You label one customer answer. Reply with exactly one word:
yes, no or unsure.
Question: {question}"""

MORE_ITEMS_QUESTION = (
    "Does the customer want to add more items to the order? "
    "yes = wants more items; no = finished ordering."
)
CONFIRM_QUESTION = (
    "Is the customer confirming the order as it was read back? "
    "yes = confirms; no = wants a change or a correction."
)


def menu_context(items: Sequence[MenuItem]) -> str:
    """List the retrieved items for the model. Prices are left out on purpose."""
    if not items:
        return "No menu items matched this request. Use search_menu with other words."
    lines = ["Menu items for this request:"]
    for item in items:
        sizes = ", ".join(item.sizes)
        parts = [f"id={item.id}", f"name={item.name}", f"sizes={sizes}"]
        if item.meal_available:
            parts.append(f"meal sizes={', '.join(item.meal_sizes)}")
        if item.modifiers:
            mods = ", ".join(f"{m.id} ({m.name})" for m in item.modifiers)
            parts.append(f"modifiers={mods}")
        lines.append("- " + "; ".join(parts))
    return "\n".join(lines)
