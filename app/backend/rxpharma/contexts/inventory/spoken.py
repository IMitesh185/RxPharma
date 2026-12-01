"""A spoken (or typed) counter request, turned into candidates from this shop's own stock.

The universe is closed -- only medicines this shop catalogues, only batches it holds --
so recognition never has to be exact. A mis-heard name only has to land near a real one,
and anything that is not an exact brand is shown as a choice, never added by itself.

`inventory.interpretSpoken`  "dolo 650 two strips"  ->  product candidates + qty/unit + the
                             saleable batches of each, and what to do next.
`inventory.matchSpokenBatch` "eleven forty two"     ->  which of a product's batches was meant.

Nothing here picks a batch for the pharmacist: with more than one saleable batch the answer
is `batchChoice: "choose"` and the counter must ask. There is no expiry-order default.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from .identity import brand_root, pack_known, score_match, strengths, strips_per_box
from . import name_index
from .indic import NUMBER_WORDS, fold_hundreds, has_devanagari, to_latin_tokens
from .name_index import phonetic, skeleton
from .projectors import BatchLotRow, HoldingRow, ProductRow

# ---- words -> numbers -----------------------------------------------------------------------

_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    # spoken Hindi numbers, as they are said across a counter
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

_UNITS = {
    "strip": "strip", "strips": "strip", "patta": "strip", "patte": "strip", "pattey": "strip",
    "pattay": "strip", "pata": "strip",
    "tablet": "tab", "tablets": "tab", "tab": "tab", "tabs": "tab", "goli": "tab", "golis": "tab", "goliyan": "tab",
    "box": "box", "boxes": "box", "carton": "box", "cartons": "box", "dabba": "box", "dabbe": "box",
    # whole items (syrup, injection...). For tablets "pack" is ambiguous (a strip? a box?) and is refused.
    "bottle": "unit", "bottles": "unit", "pack": "unit", "packs": "unit",
    "vial": "unit", "vials": "unit", "unit": "unit", "units": "unit", "piece": "unit", "pieces": "unit",
}
_FILLER = {"please", "give", "me", "de", "dena", "dijiye", "dedo", "chahiye", "add", "want", "need", "i", "a", "an",
           "of", "the", "and", "dya", "pahije", "hava", "mala", "ani", "aur", "mujhe"}
_BATCH_FILLER = {"batch", "number", "no", "is", "the", "it", "says", "and"}

_MAX_QTY = 99      # a bigger number is a strength ("650"), not how many strips

_HUNDREDS = ("hundred", "sau", "shambhar")
_INDIC_TENS = {w for w, v in NUMBER_WORDS.items() if v in (30, 40, 50, 60, 70, 80, 90)}


def _small(tokens: list[str], i: int) -> tuple[int, int] | None:
    """A number below 100 read from `tokens[i:]` -> (value, next index)."""
    t = tokens[i]
    if t in _TENS:
        value = _TENS[t]
        if i + 1 < len(tokens) and 1 <= _ONES.get(tokens[i + 1], 0) <= 9:
            return value + _ONES[tokens[i + 1]], i + 2
        return value, i + 1
    if t in _ONES:
        return _ONES[t], i + 1
    if t in NUMBER_WORDS:                       # Hindi and Marathi: eleven to ninety are single words
        return NUMBER_WORDS[t], i + 1
    return None


def merge_numbers(tokens: list[str]) -> list[str]:
    """Number words -> digit tokens: "six hundred fifty" -> "650", "twenty five" -> "25"."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        small = None if t.isdigit() else _small(tokens, i)
        if small is None:
            out.append(t)
            i += 1
            continue
        value, j = small
        if 1 <= value <= 9 and j < len(tokens) and (tokens[j] in _TENS or tokens[j] in _INDIC_TENS):
            tens = _small(tokens, j)                       # "six fifty" is said for 650
            value, j = value * 100 + tens[0], tens[1]
        elif j < len(tokens) and tokens[j] in _HUNDREDS:
            value *= 100
            j += 1
            rest = _small(tokens, j) if j < len(tokens) else None
            if rest:
                value, j = value + rest[0], rest[1]
        out.append(str(value))
        i = j
    return out


# ---- the request ------------------------------------------------------------------------------

@dataclass
class Segment:
    """One "<qty> <unit> [batch]" part of a request: "ten strips ABC123"."""
    qty: int
    unit: str | None = None         # "strip" | "tab" | "box" | "unit" | None (not said)
    batch: str = ""                 # what was said after the unit, to be matched to the batches held


@dataclass
class Request:
    name: str                       # what is left to match against brands
    qty: int = 1
    unit: str | None = None         # the first segment's unit, as said
    maybe_qty: int | None = None    # a lone trailing number: strength or quantity, decided by the match
    segments: list[Segment] = field(default_factory=list)


def _tokens(text: str) -> list[str]:
    text = re.sub(r"दे\s+दो", " ", text or "")                      # "give" in Devanagari, not the number two
    text = re.sub(r"\bde\s+do\b", " ", text.lower())                # "give (me)" in Hindi, not the number two
    text = re.sub(r"^\s*(?:start\s+(?:a\s+)?sale|new\s+sale|open\s+(?:a\s+)?sale)\b[.,:;!\s]*", " ", text)
    if has_devanagari(text):
        return fold_hundreds(merge_numbers(to_latin_tokens(text)))
    text = re.sub(r"(?<=\d)\.(?=\d)", "\u0001", text)               # keep 0.5
    text = re.sub(r"[^a-z0-9\u0001]+", " ", text).replace("\u0001", ".")
    return fold_hundreds(merge_numbers(text.split()))


def _is_count(token: str) -> bool:
    return token.isdigit() and 1 <= int(token) <= _MAX_QTY


def parse_request(text: str) -> Request:
    """"dolo 650 ten strips ABC123" -> name "dolo 650", one segment (10, strip, "abc123").
    "dolo 650 five strips ABC123 five strips ABC124" -> two segments. The batch is whatever follows
    a quantity and its unit; a quantity needs its unit word before anything after it is read as a batch."""
    all_tokens = _tokens(text)
    k = next((i for i, t in enumerate(all_tokens) if t in _UNITS), None)
    if k is not None:
        counted = k > 0 and _is_count(all_tokens[k - 1])
        start = k - 1 if counted else k
        name = " ".join(t for t in all_tokens[:start] if t not in _FILLER)
        if not name:                       # quantity first: "three strips of crocin 650"
            name = " ".join(t for t in all_tokens[k + 1:] if t not in _FILLER)
            return Request(name=name, qty=int(all_tokens[k - 1]) if counted else 1, unit=_UNITS[all_tokens[k]],
                           segments=[Segment(qty=int(all_tokens[k - 1]) if counted else 1, unit=_UNITS[all_tokens[k]])])
        segments = [Segment(qty=int(all_tokens[k - 1]) if counted else 1, unit=_UNITS[all_tokens[k]])]
        batch: list[str] = []
        i = k + 1
        while i < len(all_tokens):
            if _is_count(all_tokens[i]) and i + 1 < len(all_tokens) and all_tokens[i + 1] in _UNITS:
                segments[-1].batch = " ".join(batch)
                batch = []
                segments.append(Segment(qty=int(all_tokens[i]), unit=_UNITS[all_tokens[i + 1]]))
                i += 2
                continue
            batch.append(all_tokens[i])
            i += 1
        segments[-1].batch = " ".join(batch)
        return Request(name=name, qty=segments[0].qty, unit=segments[0].unit, segments=segments)

    toks = [t for t in all_tokens if t not in _FILLER]
    qty, maybe = 1, None
    numeric = [i for i, t in enumerate(toks) if t.isdigit()]
    if numeric:
        last = numeric[-1]
        value = int(toks[last])
        if len(numeric) >= 2 and 1 <= value <= _MAX_QTY:
            qty = value
            toks = toks[:last] + toks[last + 1:]
        elif last == len(toks) - 1 and 1 <= value <= _MAX_QTY:
            maybe = value
    return Request(name=" ".join(toks), qty=qty, unit=None, maybe_qty=maybe, segments=[Segment(qty=qty)])


# ---- matching to the catalogue ---------------------------------------------------------------

def _score(query: str, p) -> float:  # noqa: ANN001
    """0..1. 0.9+ only for the exact brand; fuzzy and phonetic neighbours stay below 0.8, so a
    mis-heard name is a suggestion and can never add itself."""
    base, _ = score_match(query, p.brand, p.molecule, p.strength)
    if base > 0:
        return base
    qroot, broot = brand_root(query), brand_root(p.brand)
    if len(qroot) < 3 or not broot:
        return 0.0
    ratio = max(SequenceMatcher(None, qroot, broot).ratio(),
                SequenceMatcher(None, phonetic(qroot), phonetic(broot)).ratio())
    qk, bk = skeleton(qroot), skeleton(broot)
    if len(qk) >= 3 and len(bk) >= 3:                              # same consonants, vowels differ ("डायटर" for Dytor)
        ratio = max(ratio, SequenceMatcher(None, qk, bk).ratio() * 0.88)
    if len(qroot) >= 4 and broot.startswith(qroot):
        ratio = max(ratio, 0.85)                                   # a brand clipped short
    if ratio < 0.72:
        return 0.0
    qs, ps = strengths(query), strengths(p.brand) | strengths(p.strength)
    factor = 1.0 if qs & ps else 0.9 if not qs or not ps else 0.6
    return round(min(0.8, ratio * 0.8) * factor, 3)


def _rank(query: str, products) -> list[tuple[float, object]]:  # noqa: ANN001
    scored = [(_score(query, p), p) for p in products]
    return sorted(((s, p) for s, p in scored if s >= 0.5), key=lambda sp: (-sp[0], sp[1].product_id))


def _batch_dict(b: BatchLotRow, h: HoldingRow) -> dict:
    key = re.sub(r"[^A-Z0-9]", "", b.batch_no.upper())
    tail = key[-4:] if key else b.batch_no
    month = f"{b.exp[5:7]}/{b.exp[2:4]}" if len(b.exp) >= 7 else b.exp
    return {"batchId": b.batch_id, "batchNo": b.batch_no, "tail": tail, "exp": b.exp, "expLabel": month,
            "mrp": b.mrp, "qty": h.qty, "status": b.status, "label": f"{tail} · {month}", "empty": h.qty <= 0,
            "provisional": bool(b.provisional)}


def saleable_batches(session: Session, product_ids: list[str], include_empty: bool = False) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {pid: [] for pid in product_ids}
    if not product_ids:
        return out
    stmt = (
        select(BatchLotRow, HoldingRow)
        .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
        .where(BatchLotRow.product_id.in_(product_ids),
               BatchLotRow.status.in_(("saleable", "short_dated")),
               HoldingRow.saleable.is_(True))
        .order_by(BatchLotRow.exp, BatchLotRow.batch_no)
    )
    if not include_empty:
        stmt = stmt.where(HoldingRow.qty > 0)
    for batch, holding in session.execute(stmt).all():
        out[batch.product_id].append(_batch_dict(batch, holding))
    from ..procurement import reservations        # imported here: procurement reads inventory tables too

    held = reservations(session, [b["batchId"] for lots in out.values() for b in lots])
    for lots in out.values():
        for b in lots:
            r = held.get(b["batchId"])
            b["reservedUnits"] = r["units"] if r else 0
            b["reservedFor"] = list(r["for"]) if r else []
    return out


def resolve_quantity(said: str | None, qty: int, pack: int, per_box: int) -> dict:
    """The one conversion rule, used for everything spoken: tablets are the base unit.

    strips  -> qty x tablets-per-strip      tablets -> qty      boxes -> qty x strips-per-box strips
    no unit -> strips for a tablet/capsule product, whole units for syrup, injection, cream...
    Refused (never guessed): a box with no recorded box size, "pack" or "bottle" said for tablets.
    """
    loose = pack > 1
    unit = said or ("strip" if loose else "unit")
    out = {"said": said, "assumed": said is None, "error": None}
    if not loose:
        if unit == "box":
            return {**out, "unit": "unit", "qty": qty, "base": qty,
                    "error": "this medicine is sold whole - there is no box of strips"}
        return {**out, "unit": "unit", "qty": qty, "base": qty}
    if unit == "unit":
        return {**out, "unit": "strip", "qty": qty, "base": 0,
                "error": "for tablets say strips, tablets or boxes - a pack could be either"}
    if unit == "box":
        if per_box <= 0:
            return {**out, "unit": "strip", "qty": qty, "base": 0,
                    "error": "no box size is recorded for this medicine - say strips or tablets"}
        return {**out, "unit": "strip", "qty": qty * per_box, "base": qty * per_box * pack, "boxes": qty}
    if unit == "strip":
        return {**out, "unit": "strip", "qty": qty, "base": qty * pack}
    return {**out, "unit": "tab", "qty": qty, "base": qty}


def plan_lines(segments: list[Segment], pack: int, per_box: int, batches: list[dict]) -> dict:
    """What a request means for this medicine and its batches, without choosing anything.

    states:  ready       every line names a batch that holds enough (or the only batch there is)
             choose      a line did not name a batch (or named more than one that fits) and there are several
             unknown     a batch was named that is not held for this medicine
             short       a named batch holds less than asked: `shortBase` tablets more are needed from elsewhere
             unit_error  the unit cannot be converted safely (see `error`)
    """
    lines = []
    for seg in segments:
        q = resolve_quantity(seg.unit, seg.qty, pack, per_box)
        line = {"qty": q["qty"], "unit": q["unit"], "base": q["base"], "saidUnit": q["said"],
                "assumedUnit": q["assumed"], "boxes": q.get("boxes"), "error": q["error"],
                "batchHeard": spoken_alnum(seg.batch), "batchState": "unsaid", "batchId": None, "fits": []}
        if line["batchHeard"]:
            m = match_batch(seg.batch, batches)
            line["batchState"] = {"unique": "unique", "ambiguous": "ambiguous", "none": "unknown"}[m["reason"]]
            line["batchId"] = m["batchId"]
            line["fits"] = [b["batchId"] for b in m["candidates"]]
        elif len(batches) == 1:
            line["batchState"], line["batchId"] = "implied", batches[0]["batchId"]
        lines.append(line)

    error = next((ln["error"] for ln in lines if ln["error"]), None)
    if error:
        return {"state": "unit_error", "error": error, "lines": lines, "shortBase": 0, "shortBatchId": None}
    if any(ln["batchState"] == "unknown" for ln in lines):
        return {"state": "unknown", "error": None, "lines": lines, "shortBase": 0, "shortBatchId": None}
    if any(ln["batchState"] in ("unsaid", "ambiguous") for ln in lines):
        return {"state": "choose", "error": None, "lines": lines, "shortBase": 0, "shortBatchId": None}

    held = {b["batchId"]: b["qty"] for b in batches}
    need: dict[str, int] = {}
    for ln in lines:
        need[ln["batchId"]] = need.get(ln["batchId"], 0) + ln["base"]
    for batch_id, wanted in need.items():
        if wanted > held.get(batch_id, 0):
            return {"state": "short", "error": None, "lines": lines, "shortBase": wanted - held.get(batch_id, 0),
                    "shortBatchId": batch_id}
    return {"state": "ready", "error": None, "lines": lines, "shortBase": 0, "shortBatchId": None}


class InterpretSpokenQuery:
    """`inventory.interpretSpoken {text, alternatives?}`. A speech engine offers several readings of what it heard;
    when they are given, each is tried and the engine's first is kept unless another matches stock clearly better
    (`alternative` says which one was used, 0 being the first)."""
    name = "inventory.interpretSpoken"

    _CLEARLY_BETTER = 0.05

    def read(self, params: dict, session: Session) -> dict:
        text = str(params.get("text") or "").strip()
        others = params.get("alternatives")
        readings = [str(a).strip() for a in others[:5]] if isinstance(others, list) else []
        readings = [a for a in dict.fromkeys(readings) if a and a != text]
        first = self._interpret(text, session)
        first["alternative"] = 0
        if not readings:
            return first
        best, best_score = first, self._best_score(first)
        for i, reading in enumerate(readings, start=1):
            result = self._interpret(reading, session)
            score = self._best_score(result)
            if score >= best_score + self._CLEARLY_BETTER - 1e-9:
                best, best_score = {**result, "alternative": i}, score
        return best

    @staticmethod
    def _best_score(result: dict) -> float:
        return max((c["score"] for c in result["candidates"]), default=0.0)

    def _interpret(self, text: str, session: Session) -> dict:
        empty = {"heard": text, "qty": 1, "unit": None, "decision": "no_match", "candidates": []}
        req = parse_request(text)
        if not req.name:
            return empty
        index = name_index.get_index(session)

        def shortlist(name: str) -> list:
            return index.products if index.size <= name_index.SCORE_ALL_UP_TO else index.candidates(name)

        name_read = req.name
        ranked = _rank(name_read, shortlist(name_read))
        qty = req.qty
        segments = req.segments
        if req.maybe_qty is not None:
            # "dolo 650" -- the 650 is a strength; "dolo 2" -- the 2 is how many. Whichever
            # reading names a stocked medicine better wins; a tie goes to the quantity.
            name_less = re.sub(rf"\b{req.maybe_qty}\b\s*$", "", req.name).strip()
            without = _rank(name_less, shortlist(name_less))
            kept_top = ranked[0][0] if ranked else 0.0
            dropped_top = without[0][0] if without else 0.0
            if dropped_top > 0 and kept_top < dropped_top + 0.05:
                ranked, qty, name_read = without, req.maybe_qty, name_less
                segments = [Segment(qty=qty)]
        from .heard_names import learned_product_id          # lazily: it reads this module's parser
        learned_id = learned_product_id(session, name_read)
        if learned_id:
            # What the pharmacist confirmed for these very words before: shown as a sure match, still previewed
            known = index.get(learned_id)
            if known is not None:
                ranked = sorted([(s, p) for s, p in ranked if p.product_id != learned_id] + [(0.92, known)],
                                key=lambda sp: (-sp[0], sp[1].product_id))
        if not ranked:
            return {**empty, "qty": qty, "unit": req.unit}

        top = ranked[:4]
        batches = saleable_batches(session, [p.product_id for _, p in top])
        candidates = []
        for score, p in top:
            bl = batches[p.product_id]
            candidates.append({
                "productId": p.product_id, "brand": p.brand, "molecule": p.molecule, "strength": p.strength,
                "form": p.form, "schedule": p.schedule, "packSize": p.pack_size, "score": round(score, 3),
                "stripsPerBox": strips_per_box(p.form, p.pack), "packKnown": pack_known(p.form, p.pack),
                "inStock": bool(bl), "batches": bl,
                "batchChoice": "none" if not bl else "single" if len(bl) == 1 else "choose",
                "plan": plan_lines(segments, p.pack_size, strips_per_box(p.form, p.pack), bl),
                "learned": p.product_id == learned_id,
            })
        second = candidates[1]["score"] if len(candidates) > 1 else 0.0
        if candidates[0]["score"] >= 0.9 and candidates[0]["score"] - second >= 0.1:
            decision = "add" if candidates[0]["inStock"] else "out_of_stock"
        else:
            decision = "choose_product"
            # among names nearly as good as the best, what is on the rack comes first
            floor = candidates[0]["score"] - 0.05
            candidates.sort(key=lambda c: (c["score"] < floor, not c["inStock"]))
        return {"heard": text, "qty": qty, "unit": segments[0].unit, "decision": decision, "candidates": candidates}


# ---- which batch was meant -------------------------------------------------------------------

def spoken_alnum(text: str) -> str:
    """What was said as batch characters: "eleven forty two" and "one one four two" -> "1142",
    "double one" -> "11", "b e c 1142" -> "BEC1142"."""
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: list[str] = []
    i, repeat = 0, 1
    while i < len(toks):
        t = toks[i]
        if t in ("double", "dabal"):
            repeat, i = 2, i + 1
            continue
        if t == "triple":
            repeat, i = 3, i + 1
            continue
        if t in _BATCH_FILLER:
            i += 1
            continue
        if t == "oh":
            piece, i = "0", i + 1
        elif any(c.isdigit() for c in t):
            piece, i = t.upper(), i + 1
        else:
            small = _small(toks, i)
            if small:
                piece, i = str(small[0]), small[1]
            elif len(t) <= 4:
                piece, i = t.upper(), i + 1
            else:
                i += 1
                continue
        out.append(piece * repeat)
        repeat = 1
    return "".join(out)


_MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december")
_MONTHS = {**{name: i for i, name in enumerate(_MONTH_NAMES, 1)},
           **{name[:3]: i for i, name in enumerate(_MONTH_NAMES, 1)}, "sept": 9}
_RUPEE_WORDS = {"rupees", "rupee", "rs", "rupaye", "rupaya"}
_MRP_MARKERS = {"mrp", "rate", "price"}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _year(token: str) -> int | None:
    """A year said as 28 or 2028; anything else is not a year (it is part of a batch number)."""
    if not token.isdigit():
        return None
    value = int(token)
    if len(token) == 2 and 20 <= value <= 45:
        return 2000 + value
    return value if len(token) == 4 and 2000 <= value <= 2099 else None


def batch_attributes(heard: str) -> dict:
    """What was said about a batch other than its number: "mrp 35", "35 rupees", "april 2028", "04/28".
    -> {"mrp": 35.0, "exp": (2028, 4), "rest": "what is left over"}. Only what was clearly said is returned."""
    text = (heard or "").lower().replace("\u20b9", " rupees ")
    out: dict = {}
    m = re.search(r"(?<![\d.])(0?[1-9]|1[0-2])\s*[/-]\s*(\d{4}|\d{2})(?!\d)", text)
    if m and _year(m.group(2)):
        out["exp"] = (_year(m.group(2)), int(m.group(1)))
        text = text[:m.start()] + " " + text[m.end():]
    tokens = merge_numbers(re.findall(r"[a-z]+|\d+(?:\.\d+)?", text))
    rest: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        following = tokens[i + 1] if i + 1 < len(tokens) else ""
        if t in _MONTHS and "exp" not in out and len(t) >= 3 and (t != "may" or _year(following)):
            year = _year(following)
            out["exp"] = (year, _MONTHS[t])
            i += 2 if year else 1
        elif t in _MRP_MARKERS | _RUPEE_WORDS and _NUMBER.fullmatch(following):
            value = float(following)
            i += 2
            paise = tokens[i] if i < len(tokens) else ""
            if "." not in following and paise.isdigit() and len(paise) == 2:      # "thirty five ninety two"
                value += int(paise) / 100
                i += 1
            out["mrp"] = value
        elif _NUMBER.fullmatch(t) and following in _RUPEE_WORDS:
            out["mrp"] = float(t)
            i += 2
        elif t in _MRP_MARKERS | _RUPEE_WORDS | {"exp", "expiry", "expires", "expiring"}:
            i += 1
        else:
            rest.append(t)
            i += 1
    out["rest"] = " ".join(rest)
    return out


def _mrp_fits(paise: int, said: float) -> bool:
    rupees = paise / 100
    return abs(rupees - said) < 0.005 or (said == int(said) and int(rupees) == int(said))


def _exp_fits(exp: str, year: int | None, month: int) -> bool:
    return len(exp) >= 7 and int(exp[5:7]) == month and (year is None or int(exp[:4]) == year)


def _by_characters(heard: str, batches: list[dict]) -> dict:
    """The one batch whose number ends with (or contains) what was said, or the ones that all
    fit when it was not enough to tell them apart. Never guesses between two."""
    key = spoken_alnum(heard)
    digits = re.sub(r"\D", "", key)
    keyed = [(re.sub(r"[^A-Z0-9]", "", b["batchNo"].upper()), b) for b in batches]
    for needle, test in ((key, str.endswith), (key, str.__contains__), (digits, str.endswith), (digits, str.__contains__)):
        if len(needle) < 2:
            continue
        hits = [b for k, b in keyed if test(k, needle)]
        # the same batch received on two bills is two lots but one batch: it is not an ambiguity
        if len(hits) == 1 or len({k for k, _ in keyed if test(k, needle)}) == 1 and hits:
            return {"heard": key, "reason": "unique", "batchId": hits[0]["batchId"], "candidates": hits}
        if hits:
            return {"heard": key, "reason": "ambiguous", "batchId": None, "candidates": hits}
    return {"heard": key, "reason": "none", "batchId": None, "candidates": []}


def match_batch(heard: str, batches: list[dict]) -> dict:
    """Which batch was meant: by what is printed on the pack (MRP, expiry) when that was said, with any
    characters of the number narrowing it further; otherwise by the end of the batch number. Where
    several fit, all of them are returned and the pharmacist picks. Nothing is guessed."""
    attrs = batch_attributes(heard)
    if "mrp" in attrs or "exp" in attrs:
        fit = [b for b in batches
               if ("mrp" not in attrs or _mrp_fits(b["mrp"], attrs["mrp"]))
               and ("exp" not in attrs or _exp_fits(b["exp"], *attrs["exp"]))]
        if len(re.sub(r"[^A-Za-z0-9]", "", attrs["rest"])) >= 2 and fit:
            narrowed = _by_characters(attrs["rest"], fit)
            if narrowed["reason"] != "none":
                return narrowed
        if fit:
            names = {re.sub(r"[^A-Z0-9]", "", b["batchNo"].upper()) for b in fit}
            reason = "unique" if len(names) == 1 else "ambiguous"
            return {"heard": str(heard), "reason": reason, "batchId": fit[0]["batchId"] if reason == "unique" else None,
                    "candidates": fit}
    return _by_characters(heard, batches)


class MatchSpokenBatchQuery:
    name = "inventory.matchSpokenBatch"

    def read(self, params: dict, session: Session) -> dict:
        med_id = str(params.get("medId") or "")
        batches = saleable_batches(session, [med_id], include_empty=bool(params.get("includeEmpty"))).get(med_id, [])
        return match_batch(str(params.get("heard") or ""), batches)
