"""A sound index over the shop's catalogue, so a spoken name finds its neighbours without scoring every product.

Scoring one name against one product is a few string comparisons, which is fine for a few thousand medicines
and far too slow for a catalogue of two lakh (about twelve seconds a request). The index finds a few hundred
likely neighbours first, by exact brand, salt, shared word, clipped brand, and shared pieces of the name's sound
(its consonant skeleton as well as its spelling, because a speech engine gets vowels wrong far more often
than consonants). Only those are scored, by the same scorer as before.

A catalogue small enough to score completely is still scored completely: the index only narrows a big one.

The index is kept in memory and rebuilt when a product is added, changed or removed.
"""
from __future__ import annotations

import bisect
import heapq
import itertools
import re
import threading
from collections import Counter, defaultdict, namedtuple

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session, object_session

from .identity import brand_root
from .projectors import ProductRow

ProductLite = namedtuple("ProductLite", "product_id brand molecule strength form pack schedule pack_size")

SCORE_ALL_UP_TO = 1500        # at or below this many products everything is scored, as it always was
CANDIDATES = 700              # the most neighbours taken from sound pieces
_BIG_POSTING = 5000           # a word shared by more products than this (e.g. "plus") says nothing about the name

_PHONETIC = (("ph", "f"), ("ck", "k"), ("ee", "i"), ("oo", "u"), ("ou", "u"), ("ai", "e"), ("ay", "e"),
             ("th", "t"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("dh", "d"), ("bh", "b"))
_LETTERS = str.maketrans("qwzyc", "kvjik")


def phonetic(s: str) -> str:
    """The sound of a name, roughly: "Crocin", "krosin" and "Crosin" meet; "Zerodol" and "jerodol" meet."""
    s = re.sub(r"[^a-z]", "", (s or "").lower())
    s = re.sub(r"c(?=[eiy])", "s", s)                       # a soft c: "cetzine" is said "setzine"
    for a, b in _PHONETIC:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s.translate(_LETTERS))


def skeleton(s: str) -> str:
    """The consonants of a name's sound: "dytor" and "dayatar" (Devanagari read letter by letter) are both "dtr"."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiou]", "", phonetic(s)))


def _keys(root: str) -> set[str]:
    p, k = phonetic(root), skeleton(root)
    keys = {"p" + p[i:i + 2] for i in range(max(1, len(p) - 1))}
    keys |= {"s" + k[i:i + 2] for i in range(max(1, len(k) - 1))}
    return keys


class NameIndex:
    def __init__(self, products: list[ProductLite]) -> None:
        self.products = products
        self.size = len(products)
        self.by_id = {p.product_id: i for i, p in enumerate(products)}
        self._exact: dict[str, list[int]] = defaultdict(list)
        self._molecule: dict[str, list[int]] = defaultdict(list)
        self._words: dict[str, list[int]] = defaultdict(list)
        self._grams: dict[str, list[int]] = defaultdict(list)
        self._len: list[int] = [0] * len(products)
        roots: list[tuple[str, int]] = []
        for i, p in enumerate(products):
            root = brand_root(p.brand)
            if root:
                self._len[i] = len(root)
                self._exact[root].append(i)
                for w in set(root.split()):
                    self._words[w].append(i)
                for k in _keys(root):
                    self._grams[k].append(i)
                roots.append((root, i))
            mol = brand_root(p.molecule)
            if mol:
                self._molecule[mol].append(i)
        roots.sort()
        self._roots = [r for r, _ in roots]
        self._root_ids = [i for _, i in roots]

    def candidates(self, query: str) -> list[ProductLite]:
        q = brand_root(query)
        if not q:
            return []
        found: dict[int, None] = {}
        found.update(dict.fromkeys(self._exact.get(q, ())))
        found.update(dict.fromkeys(self._molecule.get(q, ())))
        for w in q.split():
            posting = self._words.get(w)
            if posting and len(posting) <= _BIG_POSTING:
                found.update(dict.fromkeys(posting))
        if len(q) >= 4:                                     # a brand clipped short: "pantop" for "pantoprazole"
            lo = bisect.bisect_left(self._roots, q)
            hi = bisect.bisect_left(self._roots, q + "\uffff", lo)
            found.update(dict.fromkeys(self._root_ids[lo:min(hi, lo + 500)]))
        counts = Counter(itertools.chain.from_iterable(self._grams.get(k, ()) for k in _keys(q)))
        best = heapq.nsmallest(CANDIDATES, counts.items(), key=lambda kv: (-kv[1], abs(self._len[kv[0]] - len(q)), kv[0]))
        found.update(dict.fromkeys(i for i, _ in best))
        return [self.products[i] for i in found]

    def get(self, product_id: str) -> ProductLite | None:
        i = self.by_id.get(product_id)
        return self.products[i] if i is not None else None


# ---- keeping it current ----------------------------------------------------------------------

_lock = threading.Lock()
_version = 0
_cache: dict[int, tuple[tuple, NameIndex]] = {}


def _bump() -> None:
    global _version
    _version += 1


def _dirty(_mapper, _connection, target) -> None:  # noqa: ANN001
    s = object_session(target)
    if s is not None:
        s.info["products_changed"] = True
    _bump()


for _op in ("after_insert", "after_update", "after_delete"):
    event.listen(ProductRow, _op, _dirty)


@event.listens_for(Session, "after_commit")
def _committed(session) -> None:  # noqa: ANN001
    if session.info.pop("products_changed", False):
        _bump()                                             # a reader that looked mid-write must look again


@event.listens_for(Session, "after_rollback")
def _rolled_back(session) -> None:  # noqa: ANN001
    session.info.pop("products_changed", None)


def get_index(session: Session) -> NameIndex:
    engine = session.get_bind()
    count = session.execute(select(func.count()).select_from(ProductRow)).scalar_one()
    signature = (_version, count)
    with _lock:
        held = _cache.get(id(engine))
        if held and held[0] == signature:
            return held[1]
        rows = session.execute(select(
            ProductRow.product_id, ProductRow.brand, ProductRow.molecule, ProductRow.strength, ProductRow.form,
            ProductRow.pack, ProductRow.schedule, ProductRow.pack_size)).all()
        index = NameIndex([ProductLite(*r) for r in rows])
        if len(_cache) > 8:
            _cache.clear()                                  # engines of finished tests, or a restarted shop database
        _cache[id(engine)] = (signature, index)
        return index
