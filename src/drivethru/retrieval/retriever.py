"""The `Retriever` interface; the v0.1 keyword ranker implements it."""

from typing import Protocol, runtime_checkable

from drivethru.menu.models import MenuItem


@runtime_checkable
class Retriever(Protocol):
    """Finds the menu items that match a customer's words."""

    def search(self, query: str, k: int = 5) -> tuple[MenuItem, ...]:
        """Return up to `k` matching items, best match first.

        Only items that match at least one query word are returned, so an
        empty tuple means nothing on the menu matched. A blank query returns
        an empty tuple.
        """
        ...
