"""Product identity normalisation (Module 02 · no AI yet).

The pharmacist's rule: "Crocin 650" and "Crocin 650mg" are one and the same
medicine. So identity is not the raw brand string -- it is a **canonical key**
built from the normalised brand + strength + form. Catalogue uses this key to
refuse to mint a second product for a medicine it already has; Receiving uses the
same normalisation to bind a purchase-bill line to the product that already
exists instead of spawning a duplicate.

This is deterministic and explainable (not a black box). A fuzzier / AI resolver
can land behind ``rank`` later without changing callers.

Key rule: a strength written with no unit ("650") is read as milligrams
("650mg"), so ``canonical_key("Crocin 650") == canonical_key("Crocin 650mg")``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# A strength token: a number with an optional unit -- the unit is optional on
# purpose, so a bare "650" defaults to mg below (that is the whole point).
_STRENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(mcg|mg|ml|gm|g|iu|%)?", re.IGNORECASE)
_WS = re.compile(r"\s+")
_KEEP = re.compile(r"[^a-z0-9.%\s]")

# Dosage-form / packaging words that are noise for identity (a "tablet" suffix
# does not make it a different medicine). Units are stripped as strengths.
_STOP = {
    "tablet", "tablets", "tab", "tabs", "tabsule", "capsule", "capsules", "cap", "caps", "capules",
    "syrup", "syp", "suspension", "susp", "injection", "inj", "drops", "drop",
    "cream", "ointment", "oint", "gel", "solution", "soln", "sachet", "sachets",
    "strip", "strips", "bottle", "vial", "tube", "jar", "of", "x", "pack", "pk", "the", "and",
    "dpco", "small", "sml", "mini", "large", "lrg", "big", "std", "regular",
    "mcg", "mg", "ml", "gm", "g", "iu",
}


def _clean(s: str) -> str:
    s = (s or "").lower().strip()
    s = _KEEP.sub(" ", s)          # punctuation -> space
    return _WS.sub(" ", s).strip()


def strengths(s: str) -> set[str]:
    """Every strength in a name, canonicalised (unit defaults to mg, gm->g).

    "Crocin 650" -> {"650mg"}; "650 mg" -> {"650mg"}; "5ml" -> {"5ml"}.
    """
    out: set[str] = set()
    for num, unit in _STRENGTH.findall(_clean(s)):
        u = unit.lower()
        if u == "gm":
            u = "g"
        if u == "":
            u = "mg"
        if "." in num:
            num = num.rstrip("0").rstrip(".")
        out.add(f"{num}{u}")
    return out


def brand_root(name: str) -> str:
    """The bare brand with strengths, units and form words removed.

    "Crocin 650mg tablet" -> "crocin"; "Dolo 650" -> "dolo".
    """
    cleaned = _STRENGTH.sub(" ", _clean(name))
    toks = [t for t in cleaned.split() if t not in _STOP]
    return " ".join(toks)


def canonical_key(brand: str, strength: str = "", form: str = "") -> str:
    """The identity of a medicine: brand-root + strength (mg default) + form.

    ``canonical_key("Crocin 650", "650mg", "tablet")``
    ``== canonical_key("Crocin 650mg", "650mg", "tablet") == "crocin|650mg|tablet"``.
    Pack size is deliberately *not* part of identity here -- a different unit
    spelling is the same medicine, which is the discrepancy we must absorb.
    """
    root = brand_root(brand)
    st = "+".join(sorted(strengths(brand) or strengths(strength)))
    return f"{root}|{st}|{_clean(form)}"


def scan_identity_matches(printed: str, brand: str, strength: str, form: str) -> bool:
    expected = strengths(strength) or strengths(brand)
    if not expected or strengths(printed) != expected or brand_root(printed) != brand_root(brand):
        return False
    forms = {
        "tablet": {"tablet", "tablets", "tab", "tabs"},
        "capsule": {"capsule", "capsules", "cap", "caps"},
        "syrup": {"syrup", "syp"},
        "suspension": {"suspension", "susp"},
        "injection": {"injection", "inj", "vial"},
        "cream": {"cream"}, "ointment": {"ointment", "oint"},
        "gel": {"gel"}, "drops": {"drops", "drop"},
        "solution": {"solution", "soln"}, "sachet": {"sachet", "sachets"},
    }
    words = set(_clean(printed).split())
    explicit = {name for name, aliases in forms.items() if words & aliases}
    expected_form = next((name for name, aliases in forms.items() if _clean(form) in aliases), _clean(form))
    return not explicit or explicit == {expected_form}


def display_name(brand: str, strength: str = "") -> str:
    """One CONSISTENT name for every product: the brand plus the dose NUMBER, with
    the unit dropped -- "Crocin 650", "Dolo 650", "Alprax 0.5" -- never a mix of
    "Crocin 650" and "Crocin 50mg". The unit lives with the molecule in the meta
    ("paracetamol 650 mg"), so a bare "mg" in a name can never be mistaken for a
    salt abbreviation like "Mg" (magnesium).

    Safety: we strip from the brand ONLY the number that IS the product's strength,
    then re-append that number. A stray number that is part of the name
    ("Vitamin B12") or a salt abbreviation is left untouched.
    """
    dose_nums = {num for num, _unit in _STRENGTH.findall(strength)}

    def _drop(m: "re.Match[str]") -> str:
        return " " if m.group(1) in dose_nums else m.group(0)

    base = _WS.sub(" ", _STRENGTH.sub(_drop, brand)).strip()
    num = "+".join(sorted(dose_nums, key=lambda n: float(n)))
    if not num:
        return base or brand.strip()
    return f"{base} {num}".strip()


_LOOSE_FORMS = {"tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps"}

_PACK_NX = re.compile(r"(\d+)\s*[x\u00d7*]\s*(\d+)", re.IGNORECASE)
_PACK_STRIPS = re.compile(r"(\d+)\s*strips?\b", re.IGNORECASE)
_PACK_STRIP_OF = re.compile(r"\bstrip\s*of\s*(\d+)", re.IGNORECASE)
_PACK_UNITS = re.compile(r"(\d+)\s*(?:'?s\b|tabs?\b|tablets?\b|caps?\b|capsules?\b)", re.IGNORECASE)


def parse_pack(form: str, pack: str) -> tuple[int, int]:
    """(tablets per strip, strips per box) read from the pack text; 0 means not stated.

    "10s" -> (10, 0); "2x10" -> (10, 2): a box of 2 strips of 10, never a strip of 2;
    "1x15" -> (15, 1); "box of 2 strips x 10 tabs" -> (10, 2); "box of 2 strips" -> (0, 2).
    Products sold whole (syrup, injection, cream...) have no strips: (1, 0).
    """
    if _clean(form) not in _LOOSE_FORMS:
        return 1, 0
    text = pack or ""
    both = _PACK_NX.search(text)
    if both:
        return int(both.group(2)), int(both.group(1))
    strips = _PACK_STRIPS.search(text)
    tabs = _PACK_UNITS.search(text) or _PACK_STRIP_OF.search(text)
    if tabs:
        return int(tabs.group(1)), int(strips.group(1)) if strips else 0
    if strips:
        return 0, int(strips.group(1))
    bare = re.fullmatch(r"\s*(\d+)\s*", text)
    return (int(bare.group(1)), 0) if bare else (0, 0)


def pack_known(form: str, pack: str) -> bool:
    """False when a loose product's tablets-per-strip is not in its pack text and has been assumed."""
    return parse_pack(form, pack)[0] > 0


def pack_size(form: str, pack: str) -> int:
    """Units per pack, for per-unit pricing and base-unit stock. Tablets & capsules
    sell loose, so their pack size is the strip count ("30s" -> 30, "2x10" -> 10);
    everything else (syrup, injection, cream, sachet...) is sold whole -> 1.
    An unstated size is assumed to be 10 (see `pack_known`); never read "2x10" as 2.
    """
    tabs, _strips = parse_pack(form, pack)
    if _clean(form) not in _LOOSE_FORMS:
        return 1
    return tabs if tabs > 0 else 10


def strips_per_box(form: str, pack: str) -> int:
    """Strips in one outer box, or 0 when the pack text does not say."""
    return parse_pack(form, pack)[1]


def score_match(query_name: str, brand: str, molecule: str = "", strength: str = "") -> tuple[float, str]:
    """Score how well a raw bill name matches a catalogued product (0..1) with a
    reason. 1.0 = same brand & strength; 0.9 = same brand, strength not stated;
    0.8 = matched by salt/molecule; ~0.6-0.8 = similar wording; 0 = no match."""
    qroot = brand_root(query_name)
    broot = brand_root(brand)
    if not qroot:
        return 0.0, ""
    qstr = strengths(query_name)
    pstr = strengths(brand) | strengths(strength)
    hit = qstr & pstr
    strength_unknown = (not qstr) or (not pstr)

    if broot and qroot == broot:
        if hit:
            return 1.0, f"same brand & strength ({qroot} {sorted(hit)[0]})"
        if strength_unknown:
            return 0.9, f"same brand ({qroot}); strength not stated"
        return 0.5, f"same brand ({qroot}) but a different strength"

    # bill printed the composition instead of the brand ("Paracetamol 650")
    mroot = brand_root(molecule)
    if mroot and qroot == mroot and (hit or strength_unknown):
        return 0.8, f"matched by salt ({mroot})"

    # minor spelling / word-order differences
    qt, bt = set(qroot.split()), set(broot.split())
    if qt and bt:
        jac = len(qt & bt) / len(qt | bt)
        if jac >= 0.6 and (hit or strength_unknown):
            return round(0.55 + 0.25 * jac, 3), f"similar name ({broot})"
    if qroot and broot and (hit or strength_unknown):
        sim = SequenceMatcher(None, qroot, broot).ratio()
        if sim >= 0.80:
            return round(0.65 + 0.20 * sim, 3), f"close spelling ({broot})"
    return 0.0, ""


@dataclass
class ProductMatch:
    productId: str
    brand: str
    molecule: str
    strength: str
    form: str
    score: float
    reason: str


def rank(query_name: str, products) -> list[ProductMatch]:  # noqa: ANN001
    """Rank catalogued products (rows with .product_id/.brand/.molecule/.strength/
    .form) against a raw bill name, best first."""
    out: list[ProductMatch] = []
    for p in products:
        sc, reason = score_match(query_name, p.brand, p.molecule, p.strength)
        if sc > 0:
            out.append(ProductMatch(
                productId=p.product_id, brand=p.brand, molecule=p.molecule,
                strength=p.strength, form=p.form, score=sc, reason=reason,
            ))
    out.sort(key=lambda c: (-c.score, c.productId))
    return out
