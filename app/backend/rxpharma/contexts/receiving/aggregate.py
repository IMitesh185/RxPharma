"""Receiving aggregate folds (Module 01 §5 state machines). Pure functions over
an event stream — the handlers fold to decide, never trusting a read model for a
guard. Invoice: Imported->Verified->Accepted(immutable). Goods Receipt:
Opened->Verifying->(Accepted|AcceptedWithDiscrepancy). Discrepancy:
Raised->CreditNoteExpected->Resolved."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ...kernel.event_store import EventRow


@dataclass
class InvoiceLineState:
    lineId: str
    medId: str
    medName: str
    orderedQty: int
    batchNo: str
    exp: str
    mrp: int
    rate: int
    confidence: float = 1.0
    gstRateBps: int | None = None
    freeQty: int = 0
    taxable: int = 0                 # paise, whole line, 0 = not stated
    hsn: str = ""
    mfr: str = ""


@dataclass
class InvoiceState:
    exists: bool = False
    invoiceId: str = ""
    distributor: str = ""
    invoiceNo: str = ""
    date: str = ""
    source: str = "manual"
    status: str = "imported"
    provisional: bool = False        # its lines were put on sale before the goods were checked
    lines: dict[str, InvoiceLineState] = field(default_factory=dict)


_AMENDABLE = ("orderedQty", "freeQty", "batchNo", "exp", "mrp", "rate", "taxable", "gstRateBps")


def fold_invoice(events: list[EventRow]) -> InvoiceState:
    st = InvoiceState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "InvoiceImported":
            st.exists = True
            st.invoiceId = p["invoiceId"]
            st.distributor = p["distributor"]
            st.invoiceNo = p["invoiceNo"]
            st.date = p["date"]
            st.source = p.get("source", "manual")
            st.provisional = bool(p.get("provisional", False))
            st.status = "imported"
            for ln in p["lines"]:
                st.lines[ln["lineId"]] = InvoiceLineState(
                    lineId=ln["lineId"], medId=ln["medId"], medName=ln.get("medName", ""),
                    orderedQty=ln["orderedQty"], batchNo=ln.get("batchNo", ""), exp=ln.get("exp", ""),
                    mrp=ln.get("mrp", 0), rate=ln.get("rate", 0), confidence=ln.get("confidence", 1.0),
                    gstRateBps=ln.get("gstRateBps"), freeQty=ln.get("freeQty", 0) or 0,
                    taxable=ln.get("taxable", 0) or 0,
                    hsn=ln.get("hsn", "") or "", mfr=ln.get("mfr", "") or "",
                )
        elif ev.type == "LineBound":
            line = st.lines.get(p["lineId"])
            if line is not None:
                line.medId = p["medId"]
        elif ev.type == "LineAmended":
            line = st.lines.get(p["lineId"])
            if line is not None:
                for key, value in p.get("actual", {}).items():
                    if key in _AMENDABLE:
                        setattr(line, key, value)
    return st


@dataclass
class LotState:
    """A provisional stock lot, folded from its own events."""
    exists: bool = False
    batchNo: str = ""
    exp: str = ""
    mrp: int = 0
    received: int = 0            # units the bill said, plus corrections made since
    packSize: int = 1
    confirmed: bool = False
    closed: bool = False

    @property
    def open(self) -> bool:
        return self.exists and not self.confirmed and not self.closed


def fold_lot(events: list[EventRow]) -> LotState:
    st = LotState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "BatchLotReceived":
            st.exists, st.batchNo, st.exp, st.mrp = True, p["batchNo"], p["exp"], p["mrp"]
            st.received, st.packSize = int(p["qty"]), int(p.get("packSize", 1) or 1)
            st.confirmed = not p.get("provisional", False)
        elif ev.type == "BatchLotCorrected":
            st.batchNo, st.exp, st.mrp = p.get("batchNo", st.batchNo), p.get("exp", st.exp), p.get("mrp", st.mrp)
        elif ev.type == "LotQuantityCorrected":
            st.received += int(p["delta"])
        elif ev.type == "BatchLotConfirmed":
            st.confirmed = True
        elif ev.type == "ProvisionalLotClosed":
            st.closed = True
    return st


@dataclass
class ReceiptState:
    exists: bool = False
    receiptId: str = ""
    invoiceId: str = ""
    status: str = "opened"
    # lineId -> [{batchNo, exp, mrp, receivedQty}, ...] — a line can arrive as
    # several batches, so the verified truth is always a list.
    verified: dict[str, list[dict]] = field(default_factory=dict)
    # Optimistic concurrency for several devices on one receipt: the receipt
    # version moves with every event recorded on it, a line version with every
    # confirmation of that line.
    version: int = 0
    line_versions: dict[str, int] = field(default_factory=dict)
    # Scans from devices: scanId -> {status, lineId, verdict, device}; and the
    # batches people confirmed from scans, per line (distinct by batch number).
    scans: dict[str, dict] = field(default_factory=dict)
    scanned: dict[str, list[dict]] = field(default_factory=dict)
    # Counts: lineId -> batch key -> device -> quantity. Each device keeps its own
    # count of what it handled (crate 1 and crate 2); the line's total is the sum.
    counts: dict[str, dict[str, dict[str, int]]] = field(default_factory=dict)
    # Lines whose counts changed after they were last checked: they must be checked again.
    recounted: set[str] = field(default_factory=set)

    @property
    def undecided(self) -> list[str]:
        return [sid for sid, s in self.scans.items() if s["status"] == "proposed"]

    def total(self, line_id: str, batch_no: str) -> int:
        return sum(self.counts.get(line_id, {}).get(_batch_key(batch_no), {}).values())


def _batch_key(batch_no: str) -> str:
    return "".join(ch for ch in (batch_no or "").upper() if ch.isalnum())


def fold_receipt(events: list[EventRow]) -> ReceiptState:
    st = ReceiptState()
    for ev in events:
        st.version = max(st.version, ev.seq)
        p = json.loads(ev.payload)
        if ev.type == "GoodsReceiptOpened":
            st.exists = True
            st.receiptId = p["receiptId"]
            st.invoiceId = p["invoiceId"]
            st.status = "opened"
        elif ev.type == "LineVerified":
            # Verifying a line again RESTATES it whole, so a correction never
            # leaves half of the previous reading behind.
            st.verified[p["lineId"]] = p.get("batches") or [{
                "batchNo": p["batchNo"], "exp": p["exp"], "mrp": p["mrp"], "receivedQty": p["receivedQty"],
            }]
            st.line_versions[p["lineId"]] = st.line_versions.get(p["lineId"], 0) + 1
            st.recounted.discard(p["lineId"])
            if st.status == "opened":
                st.status = "verifying"
        elif ev.type == "CountRecorded":
            per_batch = st.counts.setdefault(p["lineId"], {}).setdefault(_batch_key(p["batchNo"]), {})
            per_batch[p.get("deviceId") or ev.device or "this-pc"] = int(p["qty"])
            if p["lineId"] in st.verified:
                st.recounted.add(p["lineId"])
        elif ev.type == "ScanProposed":
            st.scans[p["scanId"]] = {"status": "proposed", "lineId": p.get("lineId", ""),
                                     "verdict": p.get("verdict", ""), "device": ev.device or "",
                                     "proposal": p.get("proposal") or {}}
        elif ev.type == "ScanConfirmed":
            scan = st.scans.setdefault(p["scanId"], {"verdict": "", "device": ev.device or ""})
            scan.update(status="confirmed", lineId=p["lineId"])
            batches = st.scanned.setdefault(p["lineId"], [])
            if not any(_batch_key(b["batchNo"]) == _batch_key(p["batchNo"]) for b in batches):
                batches.append({"batchNo": p["batchNo"], "exp": p["exp"], "mrp": p["mrp"]})
        elif ev.type == "ScanDiscarded":
            if p["scanId"] in st.scans:
                st.scans[p["scanId"]]["status"] = "discarded"
        elif ev.type == "GoodsAccepted":
            st.status = "accepted_with_discrepancy" if p.get("withDiscrepancy") else "accepted"
    return st


@dataclass
class DiscrepancyState:
    exists: bool = False
    status: str = "raised"
    receipt_id: str = ""
    qty: int = 0


def fold_discrepancy(events: list[EventRow]) -> DiscrepancyState:
    st = DiscrepancyState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "DiscrepancyRaised":
            st.exists = True
            st.status = "raised"
            st.receipt_id = p.get("receiptId", "")
            st.qty = p.get("qty", 0)
        elif ev.type == "CreditNoteExpected":
            st.status = "cn_expected"
        elif ev.type == "DiscrepancyResolved":
            st.status = "resolved"
    return st
