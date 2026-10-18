"""What a strip read on a phone most likely is, on THIS bill - a proposal, never a decision.

A phone sends what it read (the text) stamped with the bill the photo was taken for.
Matching runs only against that bill's lines: knowing the bill turns "which of the
shop's thousands of batches is this" into a choice among a handful, which is what
lets a poor read still land on the right line - and lets a strip from the wrong crate
be noticed instead of forced onto the nearest line.

Every outcome is a proposal a person confirms (ADR-016/017). The ``verdict`` says how
much attention it needs:

* ``match``      batch and expiry agree with a line exactly; one tap to confirm.
* ``check``      a line was found but something differs (batch, expiry, MRP, an
                 unlinked line) - the differences are listed in ``flags``.
* ``ambiguous``  more than one line fits; the person picks.
* ``not_on_bill`` the medicine or batch is not on this bill (another open bill that
                 has it is offered, if any).
* ``unread``     neither the medicine nor a batch could be read - pick from the bill
                 or type it.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field

from .strip import Candidate, _key, _month_key, decide, read_strip


def iso_expiry(text: str) -> str:
    """An expiry as the LAST day of its month, ISO. Accepts what a strip prints
    (``04/28``, ``APR 2028``) or an ISO date; empty when it cannot be read, so the
    verify gate stops it rather than inventing a date."""
    raw = (text or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", raw)
    if m:
        return raw
    key = _month_key(raw)
    if not key:
        return ""
    year, month = int(key[:4]), int(key[5:])
    return f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"


@dataclass
class BillLine:
    line_id: str
    med_id: str
    med_name: str
    batch_no: str
    exp: str               # ISO date as billed
    mrp: int               # paise
    ordered_qty: int
    confirmed: list[dict] = field(default_factory=list)   # batches already confirmed on this line


@dataclass
class Proposal:
    verdict: str = "unread"
    reason: str = ""
    line_id: str = ""
    med_id: str = ""
    med_name: str = ""
    batch_no: str = ""        # as read off the strip
    exp: str = ""             # as read, MM/YY
    mrp: int = 0              # as read, paise
    mfg: str = ""
    flags: list[str] = field(default_factory=list)
    choices: list[str] = field(default_factory=list)       # line ids, when ambiguous
    elsewhere: dict | None = None                          # another open bill that has it
    near_batch: str = ""      # the line's batch this read nearly is: a misread, or truly another batch

    def as_dict(self) -> dict:
        return {
            "verdict": self.verdict, "reason": self.reason, "lineId": self.line_id,
            "medId": self.med_id, "medName": self.med_name, "batchNo": self.batch_no,
            "exp": self.exp, "mrp": self.mrp, "mfg": self.mfg, "flags": list(self.flags),
            "choices": list(self.choices), "elsewhere": self.elsewhere, "nearBatch": self.near_batch,
        }


def _candidates(lines: list[BillLine]) -> list[Candidate]:
    out: list[Candidate] = []
    for line in lines:
        seen = set()
        for i, b in enumerate([{"batchNo": line.batch_no, "exp": line.exp, "mrp": line.mrp}] + line.confirmed):
            key = _key(b.get("batchNo", ""))
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(Candidate(batch_id=f"{line.line_id}|{i}", batch_no=b["batchNo"],
                                 exp=b.get("exp", ""), mrp=int(b.get("mrp") or 0)))
    return out


def _line_of(candidate_id: str) -> str:
    return candidate_id.split("|", 1)[0]


def propose(text: str, lines: list[BillLine], identified: dict, today: str) -> Proposal:
    """The proposal for one read. ``identified`` is the catalogue's answer for which
    medicine the text names (inventory.identifyFromText); ``today`` is ISO."""
    read = read_strip(text)
    out = Proposal(batch_no=read.batch, exp=read.exp, mrp=read.mrp, mfg=read.mfg)
    med_id = identified.get("productId", "") if identified.get("confident") else ""
    if med_id:
        out.med_id, out.med_name = med_id, identified.get("brand", "")

    if not med_id and not _key(read.batch):
        out.verdict, out.reason = "unread", "neither the medicine nor a batch number could be read"
        return out

    pool = lines
    if med_id:
        same_med = [l for l in lines if l.med_id == med_id]
        unlinked = [l for l in lines if not l.med_id]
        if same_med:
            pool = same_med
        elif unlinked:
            pool = unlinked
            out.flags.append("line_unlinked")
        else:
            out.verdict = "not_on_bill"
            out.reason = f"{out.med_name or 'this medicine'} is not on this bill"
            return out

    decision = decide(read, _candidates(pool))
    if decision.verdict == "ambiguous":
        tied = sorted({_line_of(c.batch_id) for c in _candidates(pool)
                       if _key(c.batch_no) == _key(decision.batch_no)})
        if len(tied) != 1:
            out.verdict, out.reason = "ambiguous", decision.reason or "more than one line fits - which one?"
            out.choices = tied or [l.line_id for l in pool]
            return out
        line_id = tied[0]
    elif decision.batch_id:
        line_id = _line_of(decision.batch_id)
    elif med_id and len(pool) == 1:
        line_id = pool[0].line_id            # the medicine decides even when the batch does not
    elif med_id:
        out.verdict, out.reason = "ambiguous", "this medicine is on more than one line - which one?"
        out.choices = [l.line_id for l in pool]
        return out
    else:
        out.verdict, out.reason = "not_on_bill", "this batch is not on this bill"
        return out

    line = next(l for l in pool if l.line_id == line_id)
    out.line_id = line.line_id
    out.med_id = out.med_id or line.med_id
    out.med_name = out.med_name or line.med_name
    if not line.med_id and "line_unlinked" not in out.flags:
        out.flags.append("line_unlinked")

    # Expiry and MRP are compared with the batch actually read: a different batch
    # naturally has a different expiry, and that is already flagged as batch_differs.
    known = [{"batchNo": line.batch_no, "exp": line.exp, "mrp": line.mrp}] + line.confirmed
    same_batch = next((b for b in known if _key(read.batch) and _key(b.get("batchNo", "")) == _key(read.batch)), None)
    if not _key(read.batch):
        out.flags.append("batch_unread")
    elif same_batch is None:
        out.flags.append("batch_differs")
        if decision.batch_id and _line_of(decision.batch_id) == line.line_id:
            out.near_batch = decision.batch_no      # one or two characters off: the person looks at the strip
    reference = same_batch if same_batch is not None else (None if _key(read.batch) else known[0])
    if not read.exp:
        out.flags.append("expiry_unread")
    elif reference is not None and _month_key(reference.get("exp", "")) \
            and _month_key(read.exp) != _month_key(reference.get("exp", "")):
        out.flags.append("expiry_differs")
    if _month_key(read.exp) and _month_key(read.exp) < today[:7]:
        out.flags.append("expired")
    billed_mrp = int((reference or known[0]).get("mrp") or 0)
    if read.mrp and billed_mrp and read.mrp != billed_mrp:
        out.flags.append("mrp_differs")

    if decision.verdict == "confident" and not out.flags:
        out.verdict, out.reason = "match", "batch and expiry match the bill"
    else:
        out.verdict = "check"
        out.reason = "check this strip against the bill line"
    return out
