"""Counting a delivery with several devices: each counts its own crates, the line's
total is the sum, and a recount after checking is never silently accepted."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.event_store import EventStore

_EXP = "2028-04-30"


@pytest.fixture
def bill(container):
    cb = container["command_bus"]
    for pid, brand, strength in (("prod-dolo", "Dolo 650", "650mg"), ("prod-pan", "Pan 40", "40mg")):
        cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"ct-cat-{pid}", payload={
            "productId": pid, "brand": brand, "molecule": "m", "strength": strength, "form": "tablet"}))
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation="ct-imp", payload={
        "distributor": "Medico", "invoiceNo": "INV-CT", "date": "2026-10-01", "lines": [
            {"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 30, "batchNo": "DL650A12",
             "exp": _EXP, "mrp": 3360, "rate": 2300},
            {"medId": "prod-pan", "medName": "Pan 40", "orderedQty": 10, "batchNo": "PN40X",
             "exp": "2027-11-30", "mrp": 15500, "rate": 11000},
        ]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation="ct-open",
                              payload={"invoiceId": r.result["invoiceId"]})).result["receiptId"]
    return container, rid, r.result["lineIds"]


def _count(cb, rid, line, batch, qty, device, corr):  # noqa: ANN001
    return cb.dispatch(Command(name="receiving.setCount", correlation=corr, device=device,
                               payload={"receiptId": rid, "lineId": line, "batchNo": batch, "qty": qty}))


def _confirm(cb, rid, line, corr, base=None):  # noqa: ANN001
    payload = {"receiptId": rid, "lineId": line}
    if base is not None:
        payload["baseVersion"] = base
    return cb.dispatch(Command(name="receiving.confirmLine", correlation=corr, payload=payload)).result


def test_two_phones_counting_one_line_add_up(bill):
    container, rid, (dolo, _) = bill
    cb, qb = container["command_bus"], container["query_bus"]
    _count(cb, rid, dolo, "DL650A12", 10, "phone-A", "ct-1")       # crate 1
    _count(cb, rid, dolo, "DL650A12", 20, "phone-B", "ct-2")       # crate 2
    _count(cb, rid, dolo, "DL650A12", 12, "phone-A", "ct-3")       # phone A recounts its own crate
    assert _confirm(cb, rid, dolo, "ct-c1")["receivedQty"] == 32

    receipt = qb.dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data
    assert sorted((c["deviceId"], c["qty"]) for c in receipt["counts"]) == [("phone-A", 12), ("phone-B", 20)]
    line = receipt["invoice"]["lines"][0]
    assert line["verified"] and line["receivedQty"] == 32
    with container["db"].session() as s:
        checked = [e for e in EventStore.stream(s, "receipt", rid) if e.type == "LineVerified"][-1]
    assert '"phone-A":12' in checked.payload and '"phone-B":20' in checked.payload   # who counted what, kept


def test_only_a_batch_someone_has_seen_can_be_counted(bill):
    container, rid, (dolo, _) = bill
    cb = container["command_bus"]
    with pytest.raises(DomainRejection) as e:
        _count(cb, rid, dolo, "DL650B07", 5, "phone-A", "ct-unk")
    assert e.value.code == ErrorCode.INVALID_BATCH

    cb.dispatch(Command(name="receiving.recordScan", correlation="scan-ct-s1", payload={
        "scanId": "scan-ct-s1", "receiptId": rid, "text": "DOLO 650\nB.No. DL650B07\nEXP. 06/2028"}))
    cb.dispatch(Command(name="receiving.confirmScan", correlation="ct-cs1", payload={
        "receiptId": rid, "scanId": "scan-ct-s1", "lineId": dolo, "batchNo": "DL650B07", "exp": "06/28"}))
    _count(cb, rid, dolo, "DL650B07", 5, "phone-A", "ct-b07")
    _count(cb, rid, dolo, "DL650A12", 25, "phone-A", "ct-a12")
    done = _confirm(cb, rid, dolo, "ct-c2")
    assert (done["receivedQty"], done["batches"]) == (30, 2)        # one line, two batches


def test_a_recount_after_checking_must_be_checked_again(bill):
    container, rid, (dolo, pan) = bill
    cb = container["command_bus"]
    _count(cb, rid, dolo, "DL650A12", 30, "phone-A", "ct-r1")
    _count(cb, rid, pan, "PN40X", 10, "phone-A", "ct-r2")
    _confirm(cb, rid, dolo, "ct-rc1")
    _confirm(cb, rid, pan, "ct-rc2")
    _count(cb, rid, dolo, "DL650A12", 29, "phone-B", "ct-r3")      # someone found more in another crate
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="ct-acc1", payload={"receiptId": rid}))
    assert e.value.code == ErrorCode.STALE_VERSION
    assert _confirm(cb, rid, dolo, "ct-rc3")["receivedQty"] == 59
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation="ct-acc2", payload={"receiptId": rid}))
    assert sorted(b["packs"] for b in r.result["batches"]) == [10, 59]      # strips on the bill


def test_confirming_from_an_old_view_of_the_line_is_refused(bill):
    container, rid, (dolo, _) = bill
    cb = container["command_bus"]
    _count(cb, rid, dolo, "DL650A12", 30, "phone-A", "ct-v1")
    _confirm(cb, rid, dolo, "ct-vc1", base=0)
    with pytest.raises(DomainRejection) as e:
        _confirm(cb, rid, dolo, "ct-vc2", base=0)
    assert e.value.code == ErrorCode.STALE_VERSION


def test_the_signature_summary_says_what_is_open_short_and_different(bill):
    container, rid, (dolo, pan) = bill
    cb, qb = container["command_bus"], container["query_bus"]
    _count(cb, rid, dolo, "DL650A12", 28, "phone-A", "ct-s1")
    _confirm(cb, rid, dolo, "ct-sc1")
    summary = qb.dispatch(Query(name="receiving.getSummary", params={"receiptId": rid})).data
    assert (summary["checked"], summary["notChecked"], summary["ready"]) == (1, 1, False)
    assert summary["short"] == [{"lineId": dolo, "medName": "Dolo 650", "ordered": 30, "received": 28, "qty": 2}]

    _confirm(cb, rid, pan, "ct-sc2")                                 # nothing counted: it did not come
    summary = qb.dispatch(Query(name="receiving.getSummary", params={"receiptId": rid})).data
    assert summary["ready"] is True and [s["lineId"] for s in summary["short"]] == [dolo, pan]
