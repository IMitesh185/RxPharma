"""M6 — Expiry & Returns (W6). Proves the three fates of a short-dated lot: it can
be returned to its distributor for credit within the return window (INV-13), or
(once expired) disposed lawfully and never returned to saleable (INV-4/CON-9);
the return window is computed coherently from expiry (O-7); the return credit
flows into the payable ledger."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _catalogue(cb, pid: str) -> None:
    cb.dispatch(Command(
        name="inventory.catalogueProduct",
        payload={"productId": pid, "brand": "B", "molecule": "m", "strength": "10mg", "form": "tablet"},
        correlation=f"cat-{pid}",
    ))


def _receive_place(cb, corr, exp, med, ordered=50, rate=1400) -> str:
    imp = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": "DistCo", "invoiceNo": f"R-{corr}", "date": "2025-01-10",
        "lines": [{"medId": med, "orderedQty": ordered, "batchNo": f"B{corr}", "exp": exp, "mrp": 2000, "rate": rate}],
    }, correlation=f"{corr}-imp"))
    invoice_id, line_id = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation=f"{corr}-open")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": f"B{corr}", "exp": exp, "mrp": 2000, "receivedQty": ordered,
    }, correlation=f"{corr}-ver"))
    bid = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid},
                              correlation=f"{corr}-acc")).result["batches"][0]["batchId"]
    cb.dispatch(Command(name="inventory.place", payload={"batchId": bid, "locationId": "A1"}, correlation=f"{corr}-place"))
    return bid


def _today(container) -> str:
    return container["clock"].wall_iso()[:10]


def test_short_dated_lot_returned_for_distributor_credit(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-r")
    exp_in = (date.fromisoformat(_today(container)) + timedelta(days=30)).isoformat()  # inside return window
    bid = _receive_place(cb, "ret", exp_in, "prod-r", ordered=50, rate=1400)

    assert qb.dispatch(Query(name="payments.getTrueNet", params={"distributor": "DistCo"})).data["gross"] == 50 * 1400

    rid = cb.dispatch(Command(name="inventory.prepareReturn", payload={"batchId": bid}, correlation="prep")).result["returnId"]
    cb.dispatch(Command(name="inventory.dispatchReturn", payload={"returnId": rid}, correlation="disp"))
    cb.dispatch(Command(name="return.accept", payload={"returnId": rid, "credit": 30 * 1400}, correlation="acc"))

    b = qb.dispatch(Query(name="inventory.getBatch", params={"id": bid})).data
    assert b["status"] == "returned" and b["qty"] == 0                      # left the shelf
    assert qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-r"})).data is None

    cns = qb.dispatch(Query(name="payments.getPendingCreditNotes", params={"distributor": "DistCo"})).data
    assert any(c["cnId"] == rid and c["status"] == "received" for c in cns)  # the return credit entered the ledger
    cb.dispatch(Command(name="payments.applyCreditNote", payload={"cnId": rid}, correlation="applyret"))
    tn = qb.dispatch(Query(name="payments.getTrueNet", params={"distributor": "DistCo"})).data
    assert tn["appliedCn"] == 30 * 1400 and tn["trueNet"] == 50 * 1400 - 30 * 1400


def test_return_window_eligibility(container):
    cb = container["command_bus"]
    _catalogue(cb, "prod-w")
    far = (date.fromisoformat(_today(container)) + timedelta(days=200)).isoformat()   # not yet in window
    bid = _receive_place(cb, "win", far, "prod-w")

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="inventory.prepareReturn", payload={"batchId": bid}, correlation="prep-far"))
    assert e.value.code == ErrorCode.NOT_RETURNABLE   # keep selling, not in window

    cb.dispatch(Command(name="inventory.markExpired", payload={"batchId": bid}, correlation="mx"))
    with pytest.raises(DomainRejection) as e2:
        cb.dispatch(Command(name="inventory.prepareReturn", payload={"batchId": bid}, correlation="prep-exp"))
    assert e2.value.code == ErrorCode.NOT_RETURNABLE  # expired -> dispose, not return


def test_expired_lot_is_disposed_and_never_saleable(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-d")
    exp_in = (date.fromisoformat(_today(container)) + timedelta(days=30)).isoformat()
    bid = _receive_place(cb, "dis", exp_in, "prod-d")

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="inventory.dispose", payload={"batchId": bid}, correlation="dis-early"))
    assert e.value.code == ErrorCode.NOT_DISPOSABLE   # a saleable lot is not disposed

    cb.dispatch(Command(name="inventory.markExpired", payload={"batchId": bid}, correlation="mx2"))
    cb.dispatch(Command(name="inventory.dispose", payload={"batchId": bid}, correlation="dispose"))
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": bid})).data["status"] == "disposed"
    assert qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-d"})).data is None
