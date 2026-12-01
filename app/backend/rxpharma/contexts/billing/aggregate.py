"""Sale aggregate — reconstructed by folding its event stream (Backend §1).
Pure: no I/O, no persistence. Handlers fold to decide, then emit events."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ...kernel.event_store import EventRow


@dataclass
class Line:
    lineId: str
    medId: str
    medName: str
    batchId: str | None
    qty: int
    price: int
    mrp: int
    scheduled: bool
    packSize: int = 1
    saleUnit: str = "unit"
    discount: int = 0
    discount_mode: str = "inherit"
    discount_value: int = 0


@dataclass
class SaleState:
    saleId: str = ""
    bill_no: str | None = None
    exists: bool = False
    status: str = "open"           # open | parked | settled | void
    customerId: str | None = None
    patientId: str | None = None
    label: str | None = None
    buyer_name: str = ""
    patient_name: str = ""
    collector_name: str = ""
    payer_name: str = ""
    counter: int | None = None
    method: str | None = None
    lines: list[Line] = field(default_factory=list)
    bill_discount_mode: str = "amount"
    bill_discount_value: int = 0
    round_to: int = 0
    adjustment: int = 0
    register_open: bool = False
    register_entry_id: str | None = None


def fold_sale(events: list[EventRow]) -> SaleState:
    st = SaleState()
    for ev in events:
        p = json.loads(ev.payload)
        t = ev.type
        if t == "SaleStarted":
            st.exists = True
            st.saleId = p["saleId"]
            st.customerId = p.get("customerId")
            st.patientId = p.get("patientId")
            st.label = p.get("label")
            st.counter = p.get("counter")
        elif t == "SaleRelabeled":
            st.label = p.get("label")
        elif t == "SaleCustomerSet":
            st.customerId = p.get("customerId")
            st.buyer_name = p.get("buyerName", "") or ""
            st.patient_name = p.get("patientName", "") or ""
            st.collector_name = p.get("collectorName", "") or ""
            st.payer_name = p.get("payerName", "") or ""
            if p.get("label") is not None:
                st.label = p.get("label")
        elif t == "LineAdded":
            pack_size = p.get("packSize", 1)
            st.lines.append(Line(
                lineId=p["lineId"], medId=p["medId"], medName=p["medName"], batchId=p.get("batchId"),
                qty=p["qty"], price=p["price"], mrp=p["mrp"], scheduled=p.get("scheduled", False),
                packSize=pack_size, saleUnit=p.get("saleUnit", "tab" if pack_size > 1 else "unit"),
            ))
        elif t == "BatchSelected":
            for ln in st.lines:
                if ln.lineId == p["lineId"]:
                    ln.batchId = p["batchId"]
                    if "mrp" in p:
                        ln.mrp = p["mrp"]
                        ln.price = p.get("price", p["mrp"])
        elif t == "SaleBatchCorrected":            # the goods turned out to be another batch: the record follows
            for ln in st.lines:
                if ln.lineId == p["lineId"]:
                    ln.batchId = p["toBatchId"]
        elif t == "LineQuantityIncreased":
            for ln in st.lines:
                if ln.lineId == p["lineId"]:
                    ln.qty += p["addQty"]
                    ln.saleUnit = p.get("saleUnit", ln.saleUnit)
        elif t == "LineQuantitySet":
            for ln in st.lines:
                if ln.lineId == p["lineId"]:
                    ln.qty = p["qty"]
                    ln.saleUnit = p["saleUnit"]
        elif t == "LineDiscountSet":
            for ln in st.lines:
                if ln.lineId == p["lineId"]:
                    ln.discount = p["amount"]
                    ln.discount_mode = p.get("mode", "legacy")
                    ln.discount_value = p.get("value", p["amount"])
        elif t == "LineRemoved":
            st.lines = [ln for ln in st.lines if ln.lineId != p["lineId"]]
        elif t == "BillDiscountSet":
            st.bill_discount_mode = p["mode"]
            st.bill_discount_value = p["value"]
        elif t == "RoundOffSet":
            st.round_to = p["increment"]
        elif t == "BillAdjustmentSet":
            st.adjustment = p["amount"]
        elif t == "ScheduledRegisterEntryOpened":
            st.register_open = True
            st.register_entry_id = p["entryId"]
        elif t == "ScheduledRegisterEntryClosed":
            st.register_open = False
        elif t == "SaleParked":
            st.status = "parked"
        elif t == "SaleResumed":
            st.status = "open"
        elif t == "SaleSettled":
            st.status = "settled"
            st.method = p["method"]
            st.bill_no = p.get("billNo")
        elif t == "SaleVoided":
            st.status = "void"
    return st


def fold_udhar_balance(events: list[EventRow]) -> int:
    """The running udhar balance for a customer = the last UdharExtended balance."""
    bal = 0
    for ev in events:
        if ev.type == "UdharExtended":
            bal = json.loads(ev.payload)["balance"]
    return bal
