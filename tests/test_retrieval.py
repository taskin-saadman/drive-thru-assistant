"""Tests for the keyword retriever, run over the real 15-item fixture.

The ranking tests use the phrasings a customer is likely to say aloud.
"""

from pathlib import Path

import pytest

from drivethru.menu import Menu, MenuItem, load_menu
from drivethru.retrieval import BM25Retriever, Retriever

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "menu_sample.json"


@pytest.fixture(scope="module")
def retriever() -> BM25Retriever:
    return BM25Retriever(load_menu(FIXTURE))


def ids(items: tuple[MenuItem, ...]) -> list[str]:
    return [item.id for item in items]


def test_bm25_satisfies_retriever_protocol(retriever):
    assert isinstance(retriever, Retriever)


@pytest.mark.parametrize(
    ("query", "expected"),
    [("a small coke", ["coke"]), ("a large fries", ["fries"]), ("large big mac meal", ["big-mac"])],
)
def test_size_words_do_not_bring_in_other_items(retriever, query, expected):
    """Items that share only a size or "meal" with the query are left out.

    The model has added such items to the order when it was shown them.
    """
    assert ids(retriever.search(query)) == expected


def test_size_only_query_still_matches_items_sold_in_that_size(retriever):
    """With no item named ("make it large"), size matches are still returned."""
    assert "coke" in ids(retriever.search("make it large", k=15))


def test_large_fries_returns_fries_first(retriever):
    """The Phase M3 done criterion: "large fries" ranks the fries item first.

    Must hold:
    - The first result for "large fries" is the fries item.
    """
    assert ids(retriever.search("large fries"))[0] == "fries"


@pytest.mark.parametrize(
    ("query", "expected_first"),
    [
        ("big mac", "big-mac"),
        ("cheese burger", "cheeseburger"),
        ("nuggets", "chicken-mcnuggets-6"),
        ("mcnuggets", "chicken-mcnuggets-6"),
        ("quarter pounder", "quarter-pounder"),
        ("double quarter pounder", "double-quarter-pounder"),
        ("filet o fish", "filet-o-fish"),
        ("fish fillet", "filet-o-fish"),
        ("mcflurry", "oreo-mcflurry"),
        ("chocolate shake", "chocolate-shake"),
        ("apple pie", "hot-apple-pie"),
        ("fry", "fries"),
        ("fries", "fries"),
    ],
)
def test_spoken_phrasings_rank_expected_item_first(retriever, query, expected_first):
    results = retriever.search(query)
    assert results, f"no results for {query!r}"
    assert results[0].id == expected_first


def test_single_quarter_pounder_beats_double_for_its_own_name(retriever):
    assert ids(retriever.search("quarter pounder"))[:2] == ["quarter-pounder", "double-quarter-pounder"]


def test_category_query_returns_items_in_that_category(retriever):
    results = retriever.search("drinks", k=10)
    assert {"coke", "sprite", "chocolate-shake"} <= set(ids(results))
    assert all(item.category == "drinks" for item in results)


def test_two_items_in_one_utterance_both_returned(retriever):
    results = ids(retriever.search("a big mac and a coke"))
    assert "big-mac" in results[:2]
    assert "coke" in results[:2]


def test_unknown_words_return_nothing(retriever):
    assert retriever.search("pizza") == ()


def test_blank_query_returns_nothing(retriever):
    assert retriever.search("   ") == ()
    assert retriever.search("") == ()


def test_only_filler_words_return_nothing(retriever):
    assert retriever.search("I would like a") == ()


def test_k_limits_the_result_count(retriever):
    assert len(retriever.search("regular", k=3)) == 3
    assert len(retriever.search("regular", k=50)) == 11


def test_k_below_one_is_rejected(retriever):
    with pytest.raises(ValueError, match="at least 1"):
        retriever.search("fries", k=0)


def test_ties_keep_menu_order():
    """Items that score the same come back in menu order.

    Must hold:
    - Two identical items return in the order they were listed.
    """
    twin_a = MenuItem(id="a", name="Widget", category="c", sizes={"regular": 1})
    twin_b = MenuItem(id="b", name="Widget", category="c", sizes={"regular": 1})
    retriever = BM25Retriever(Menu((twin_a, twin_b)))
    assert ids(retriever.search("widget")) == ["a", "b"]


def test_mc_prefix_is_optional_in_queries(retriever):
    """"chicken" finds both McChicken and the McNuggets item.

    Must hold:
    - "chicken" returns McChicken and the McNuggets item.
    """
    found = ids(retriever.search("chicken", k=10))
    assert "mcchicken" in found
    assert "chicken-mcnuggets-6" in found


@pytest.mark.parametrize("query", ["pie", "pies", "apple pies"])
def test_pie_singular_and_plural_both_match(retriever, query):
    """"pie" and "pies" both find Hot Apple Pie.

    Must hold:
    - The first result for each query is hot-apple-pie.
    """
    assert retriever.search(query)[0].id == "hot-apple-pie"


def test_accents_are_ignored():
    """"creme" finds "Crème Brûlée", and "brulee" does too.

    Must hold:
    - Both unaccented queries return the item first.
    """
    item = MenuItem(id="creme-brulee", name="Crème Brûlée", category="desserts", sizes={"regular": 1})
    retriever = BM25Retriever(Menu((item,)))
    assert ids(retriever.search("creme"))[0] == "creme-brulee"
    assert ids(retriever.search("brulee"))[0] == "creme-brulee"
