"""Extract label-anchored strip fields and compare them with stock candidates.

Similarity scores suggest candidates; they are not correctness probabilities.
Unknown batches may resemble recorded batches and share their expiry. Only
``decide`` applies the exact-batch and expiry rules for automatic selection.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

# Anchors, not positions. The label is the one thing every strip has in common.
_BATCH_RE = re.compile(
    r"(?:B\.?\s*N[Oo]|BATCH(?:\s*N[Oo])?|LOT)\.?\s*[:.]?\s*([A-Z0-9][A-Z0-9/-]{2,15})",
    re.I,
)
_DATE = r"[A-Z]{3}[\s.:]*\d{2,4}|\d{1,2}\s*[/\-.]\s*\d{2,4}"
_EXP_RE = re.compile(rf"(?:EXP|EXPIRY)[A-Z]*[\s.:]*(?:DT[\s.:]*)?({_DATE})", re.I)
_MFG_RE = re.compile(rf"(?:MFG|MFD|MANUFACTURED)[A-Z]*[\s.:]*(?:DT[\s.:]*)?({_DATE})", re.I)
# The price label and the price itself are not always adjacent ("MRP for 20 TABS.
# Rs.302.97"), so a little text is allowed between them. Requiring two decimals
# means an intervening pack count can never be mistaken for the price.
_MRP_RE = re.compile(
    r"(?:M\.?\s*R\.?\s*P|A\.?\s*S\.?\s*P).{0,30}?([\d,]+\s*[.\-]\s*\d{2})",
    re.I | re.S,
)
_PACK_RE = re.compile(r"(?:PER|FOR)\s*(\d+)\s*(TABLETS?|TABS?|CAPSULES?|CAPS?)", re.I)

_ACCEPT = 0.72      # a two-character slip in an eight-character batch still lands here
_MARGIN = 0.15      # the winner must be clear of the runner-up, or we refuse to choose


@dataclass
class StripRead:
    """What the strip itself says. Empty fields mean "not found", never a guess."""

    batch: str = ""
    exp: str = ""            # normalised MM/YY
    mfg: str = ""            # normalised MM/YY
    mrp: int = 0             # paise
    pack: str = ""           # as printed ("10 TABS")


@dataclass
class BatchMatch:
    """Which bill batch this strip is, and how sure we are.

    ``verdict`` is the whole point: *confident* may pass unattended, *ambiguous*
    and *unmatched* must reach a human — the second because two batches look
    alike, the third because this strip may not belong to this bill at all.
    """

    batch: str = ""
    score: float = 0.0
    runner_up: float = 0.0
    verdict: str = "unmatched"      # confident | ambiguous | unmatched


def _key(text: str) -> str:
    """A batch reduced to what OCR can be trusted about: letters and digits.
    Punctuation is dropped, so "T-19526V" and "T19526V" are the same batch."""
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def _norm_date(raw: str) -> str:
    """A printed date as MM/YY. Handles "12/23", "MAY 2019", "JUN.19", "OCT:20"."""
    text = (raw or "").strip().upper()
    m = re.match(r"([A-Z]{3})[\s.:]*(\d{2,4})", text)
    if m and m.group(1) in _MONTHS:
        month, year = _MONTHS[m.group(1)], m.group(2)
    else:
        m = re.match(r"(\d{1,2})\s*[/\-.]\s*(\d{2,4})", text)
        if not m:
            return ""
        month, year = int(m.group(1)), m.group(2)
    if not 1 <= month <= 12:
        return ""
    return f"{month:02d}/{year[-2:]}"


def _to_paise(raw: str) -> int:
    text = re.sub(r"[\s,]", "", raw or "").replace("-", ".")   # "355-00" prints the decimal as a hyphen
    try:
        return int(round(float(text) * 100))
    except ValueError:
        return 0


def read_strip(text: str) -> StripRead:
    """The facts overprinted on a strip, found by their labels."""
    out = StripRead()
    m = _BATCH_RE.search(text or "")
    if m:
        out.batch = m.group(1).strip(" .-/")
    m = _EXP_RE.search(text or "")
    if m:
        out.exp = _norm_date(m.group(1))
    m = _MFG_RE.search(text or "")
    if m:
        out.mfg = _norm_date(m.group(1))
    m = _MRP_RE.search(text or "")
    if m:
        out.mrp = _to_paise(m.group(1))
    m = _PACK_RE.search(text or "")
    if m:
        out.pack = f"{m.group(1)} {m.group(2).upper()}"
    return out


def match_batch(read: str, candidates: list[str]) -> BatchMatch:
    """Which of the bill's batches this read is — or an honest refusal.

    Scored against the closed candidate set rather than transcribed, so a poor
    read still resolves when the alternatives are far apart, and is refused when
    they are not.
    """
    key = _key(read)
    if not key or not candidates:
        return BatchMatch()
    scored = sorted(
        ((SequenceMatcher(None, key, _key(c)).ratio(), c) for c in candidates if _key(c)),
        reverse=True,
    )
    if not scored:
        return BatchMatch()
    best, batch = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if best < _ACCEPT:
        return BatchMatch(score=best, runner_up=second, verdict="unmatched")
    if best - second < _MARGIN:
        return BatchMatch(batch=batch, score=best, runner_up=second, verdict="ambiguous")
    return BatchMatch(batch=batch, score=best, runner_up=second, verdict="confident")


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, _key(a), _key(b)).ratio()


def _month_key(text: str) -> str:
    """Any printed expiry reduced to ``YYYY-MM``; empty when it cannot be read.

    A strip prints ``03/27`` while the shelf record holds ``2027-03-31``. Compared
    as strings those never agree, which would silently disable the one check that
    tells a misread apart from a genuinely different batch.
    """
    raw = (text or "").strip().upper()
    m = re.match(r"(\d{4})\s*[-/.]\s*(\d{1,2})", raw)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
    else:
        norm = _norm_date(raw)
        if not norm:
            return ""
        month, year = int(norm[:2]), 2000 + int(norm[3:])
    return f"{year:04d}-{month:02d}" if 1 <= month <= 12 else ""


def same_month(printed: str, recorded: str) -> bool | None:
    """Whether two expiries name the same month, or ``None`` when either is unknown.

    An expiry that could not be read is not agreement. Keeping that distinct from
    real disagreement is what lets the two-field rule refuse a half-read strip
    instead of trusting it.
    """
    a, b = _month_key(printed), _month_key(recorded)
    if not a or not b:
        return None
    return a == b


@dataclass
class Candidate:
    """One batch the shop is actually holding for this medicine."""

    batch_id: str = ""
    batch_no: str = ""
    exp: str = ""            # as recorded, "YYYY-MM-DD"
    mrp: int = 0             # paise
    qty: int = 0


@dataclass
class StripDecision:
    """Which shelf batch this strip is, and how far the evidence goes.

    ``verdict`` separates the four outcomes that need different handling:
    *confident* may pass unattended; *check* means one field agreed and the other
    did not, which is the shape of both an OCR slip and a wrongly supplied batch;
    *ambiguous* means two batches genuinely read alike; *unmatched* means this
    strip may not belong to this medicine at all.
    """

    read: StripRead = field(default_factory=StripRead)
    batch_id: str = ""
    batch_no: str = ""
    score: float = 0.0
    runner_up: float = 0.0
    expiry_agrees: str = "unknown"      # yes | no | unknown
    verdict: str = "unmatched"          # confident | check | ambiguous | unmatched
    reason: str = ""
    candidates: int = 0


_AGREEMENT = {True: "yes", False: "no", None: "unknown"}


def decide(read: StripRead, candidates: list[Candidate]) -> StripDecision:
    """Require an exact batch and matching expiry; fuzzy matches are suggestions."""
    out = StripDecision(read=read, candidates=len(candidates))
    usable = [candidate for candidate in candidates if _key(candidate.batch_no)]
    if not usable:
        out.reason = "no batches of this medicine are in stock"
        return out
    if not _key(read.batch):
        out.reason = "no batch number could be read off the strip"
        return out

    scored = sorted(
        ((_similar(read.batch, candidate.batch_no), candidate) for candidate in usable),
        key=lambda pair: pair[0],
        reverse=True,
    )
    best, winner = scored[0]
    out.score = best
    out.runner_up = scored[1][0] if len(scored) > 1 else 0.0

    exact = [candidate for candidate in usable if _key(candidate.batch_no) == _key(read.batch)]
    if exact:
        agreeing = [candidate for candidate in exact if same_month(read.exp, candidate.exp) is True]
        if len(agreeing) == 1:
            winner = agreeing[0]
            out.batch_id, out.batch_no = winner.batch_id, winner.batch_no
            out.expiry_agrees, out.verdict = "yes", "confident"
            out.reason = "exact batch and expiry match"
            return out
        if len(exact) > 1:
            out.batch_no = exact[0].batch_no
            out.verdict = "ambiguous"
            out.reason = "multiple stock records share this batch; select the verified stock record"
            return out
        winner = exact[0]
        agrees = same_month(read.exp, winner.exp)
        out.batch_id, out.batch_no = winner.batch_id, winner.batch_no
        out.expiry_agrees = _AGREEMENT[agrees]
        out.verdict = "check"
        out.reason = ("the batch matches but the strip's expiry does not" if agrees is False
                      else "the expiry could not be read, so only one field agrees")
        return out

    if best < _ACCEPT:
        out.reason = "this batch is not one of the batches held for this medicine"
        return out

    if best - out.runner_up < _MARGIN:
        tied = [candidate for score, candidate in scored if best - score < _MARGIN]
        agreeing = [candidate for candidate in tied if same_month(read.exp, candidate.exp) is True]
        if len(agreeing) != 1:
            out.batch_no = winner.batch_no
            out.verdict = "ambiguous"
            out.reason = f"{len(tied)} batches look alike; none matches the printed batch exactly"
            return out
        winner = agreeing[0]

    agrees = same_month(read.exp, winner.exp)
    out.batch_id, out.batch_no = winner.batch_id, winner.batch_no
    out.expiry_agrees = _AGREEMENT[agrees]
    out.verdict = "check"
    out.reason = "the printed batch differs from this candidate; verify the physical label"
    return out

