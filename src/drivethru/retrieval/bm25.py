"""Keyword retrieval over menu items with BM25 scoring (stdlib only).

Each item is indexed once from its name, category, size names, meal flag
and modifier names. Spoken words are matched against that index with a
few light normalisation steps so that "cheese burger", "nuggets" and
"fries" find the right items.
"""

import math
import re
import unicodedata
from collections import Counter

from drivethru.menu.models import Menu, MenuItem

NAME_WEIGHT = 3.0  # a word in the item name counts more than one elsewhere
K1 = 1.5
B = 0.75

_WORD = re.compile(r"[a-z0-9]+")

# Filler words that carry no menu meaning. "o" is here so that "Filet-O-Fish"
# and "filet o fish" both reduce to "filet" and "fish".
# These words are usually used by customers when ordering, but they don't help us find the right menu item.
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "the", "i", "id", "of", "o", "or", "to", "for", "with",
        "can", "could", "would", "please", "get", "want", "like", "it", "is",
        "my", "some", "just", "that", "me", "no", "yes", "sure",
        "this", "these", "those", "its",
    }
)  # fmt: skip


def _stem(word: str) -> str:
    """Reduce words to one form so that plurals and spellings match.

    "burgers" -> "burger", "fries" and "fry" -> "fry", "pies" and "pie" -> "py".
    The same rule runs on items and queries, so any consistent mapping works.
    """
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 2 and word.endswith("ie"):
        return word[:-2] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _fold(text: str) -> str:
    """Lower-case `text` and strip accents, so "Crème" matches "creme"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _words(text: str) -> list[str]:
    """Lower-case words of `text`, without filler words and with plurals reduced."""
    return [_stem(w) for w in _WORD.findall(_fold(text)) if w not in _STOPWORDS]


def _add_word(counts: Counter[str], word: str, weight: float) -> None:
    """Count `word`, plus the form without a "Mc" prefix ("mcnugget" -> "nugget")."""
    counts[word] += weight
    if word.startswith("mc") and len(word) > 2:
        counts[word[2:]] += weight


def _index_terms(item: MenuItem) -> Counter[str]:
    """Weighted term counts for one item: the document BM25 scores against."""
    counts: Counter[str] = Counter()
    for word in _words(item.name):
        _add_word(counts, word, NAME_WEIGHT)
    fields = [item.category, *item.sizes, *item.meal_sizes, *(m.name for m in item.modifiers)]
    for text in fields:
        for word in _words(text):
            _add_word(counts, word, 1.0)
    if item.meal_available:
        counts["meal"] += 1.0
    return counts


def _option_terms(items: tuple[MenuItem, ...]) -> frozenset[str]:
    """Words that describe how an item is sold (its sizes, "meal"), not which item it is."""
    sizes = (size for item in items for size in (*item.sizes, *item.meal_sizes))
    return frozenset({"meal", *(word for size in sizes for word in _words(size))})


def _query_terms(query: str) -> set[str]:
    """Words of the query, plus each adjacent pair joined ("cheese burger" -> "cheeseburger")."""
    words = _words(query)
    terms = set(words)
    terms.update(first + second for first, second in zip(words, words[1:]))
    return terms


class BM25Retriever:
    """A `Retriever` that ranks items by BM25 over their indexed text.

    The index is built once, when the retriever is created. With a menu of
    tens of items a linear scan per query is fast enough.
    """

    def __init__(self, menu: Menu, k1: float = K1, b: float = B) -> None:
        self._items = menu.items
        self._docs = [_index_terms(item) for item in self._items]
        self._lengths = [sum(doc.values()) for doc in self._docs]
        self._avg_length = (sum(self._lengths) / len(self._lengths)) if self._lengths else 1.0
        self._doc_freq: Counter[str] = Counter()
        for doc in self._docs:
            self._doc_freq.update(doc.keys())
        self._option_terms = _option_terms(self._items)
        self._k1 = k1
        self._b = b

    def search(self, query: str, k: int = 5) -> tuple[MenuItem, ...]:
        """Return up to `k` matching items, best match first.

        Items that match only on a size or "meal" are dropped when another item
        matches on more than that, so "a small coke" does not also return the
        fries. A query of only such words ("make it large") still returns them.
        """
        if k < 1:
            raise ValueError("k must be at least 1")
        scores = [0.0] * len(self._items)
        named: set[int] = set()  # items matched on more than a size or "meal"
        n = len(self._items)
        for term in _query_terms(query):
            df = self._doc_freq.get(term, 0)
            if df == 0:
                continue
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            for index, doc in enumerate(self._docs):
                tf = doc.get(term, 0.0)
                if tf:
                    norm = self._k1 * (1 - self._b + self._b * self._lengths[index] / self._avg_length)
                    if term not in self._option_terms:
                        named.add(index)
                    scores[index] += idf * tf * (self._k1 + 1) / (tf + norm)
        # Sort by score, then menu order, so ties are deterministic.
        matches = named or {i for i in range(n) if scores[i] > 0}
        ranked = sorted(matches, key=lambda i: (-scores[i], i))
        return tuple(self._items[i] for i in ranked[:k])
