"""M5 — Procurement & Payments (W4/W5). Proves: a shortage claim from Receiving
seeds a credit note that lowers the payable true-net once applied (O-5); a
short-dated scheme is recommended for decline (CON-5); a placed PO is closed by
the receipt; recorded payments reduce the due."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _catalogue(cb, pid: str) -> None:
    cb.dispatch(Command(
        name="inventory.catalogueProduct",
        payload={"productId": pid, "brand": "B", "molecule": "m", "strength": "10mg", "form": "tablet"},
        correlation=f"cat-{pid}",
    ))


def _receive_partial(cb, corr, invoice_no, med, ordered, received, rate):
    imp = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": "DistCo", "invoiceNo": invoice_no, "date": "2025-01-10",
        "lines": [{"medId": med, "orderedQty": ordered, "batchNo": "BP", "exp": "2027-06-30", "mrp": 2000, "rate": rate}],
    }, correlation=f"{corr}-imp"))
    invoice_id, line_id = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation=f"{corr}-open")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": "BP", "exp": "2027-06-30", "mrp": 2000, "receivedQty": received,
    }, correlation=f"{corr}-ver"))
    disc = cb.dispatch(Command(name="receiving.raiseDiscrepancy", payload={
        "receiptId": rid, "lineId": line_id, "kind": "short", "qty": ordered - received,
    }, correlation=f"{corr}-disc")).result["discrepancyId"]
    cb.dispatch(Command(name="receiving.expectCreditNote", payload={"discrepancyId": disc, "amount": (ordered - received) * rate},
                        correlation=f"{corr}-cn"))
    cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation=f"{corr}-acc"))
    return disc


def test_o5_shortage_claim_lowers_true_net(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    po = cb.dispatch(Command(name="order.compose",
                             payload={"distributor": "DistCo", "lines": [{"medId": "prod-p", "qty": 100}]},
                             correlation="po-compose")).result["poId"]
    cb.dispatch(Command(name="order.place", payload={"poId": po}, correlation="po-place"))

    disc = _receive_partial(cb, "o5", "DC-1", "prod-p", ordered=100, received=60, rate=1400)

    tn = qb.dispatch(Query(name="payments.getTrueNet", params={"distributor": "DistCo"})).data
    assert tn["gross"] == 100 * 1400            # the invoice bills the full order
    assert tn["appliedCn"] == 0 and tn["trueNet"] == 100 * 1400
    assert tn["pendingCns"] == 40 * 1400        # the shortage claim is pending (O-5)
    assert qb.dispatch(Query(name="order.get", params={"id": po})).data["status"] == "received"  # PO closed by receipt

    cb.dispatch(Command(name="payments.receiveCreditNote", payload={"cnId": disc}, correlation="rcv"))
    cb.dispatch(Command(name="payments.applyCreditNote", payload={"cnId": disc}, correlation="apply"))

    tn = qb.dispatch(Query(name="payments.getTrueNet", params={"distributor": "DistCo"})).data
    assert tn["appliedCn"] == 40 * 1400
    assert tn["trueNet"] == 60 * 1400 and tn["due"] == 60 * 1400 and tn["pendingCns"] == 0

    cb.dispatch(Command(name="payments.record", payload={"distributor": "DistCo", "amount": 60 * 1400}, correlation="pay"))
    assert qb.dispatch(Query(name="payments.getTrueNet", params={"distributor": "DistCo"})).data["due"] == 0


def test_apply_requires_a_received_credit_note(container):
    cb = container["command_bus"]
    _catalogue(cb, "prod-q")
    disc = _receive_partial(cb, "cn", "DC-2", "prod-q", ordered=10, received=8, rate=1400)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="payments.applyCreditNote", payload={"cnId": disc}, correlation="apply-early"))
    assert e.value.code == ErrorCode.CN_NOT_RECEIVED


def test_scheme_evaluation_declines_short_dated_bait(container):
    cb, qb = container["command_bus"], container["query_bus"]
    bait = cb.dispatch(Command(name="scheme.evaluate", payload={
        "distributor": "DistCo", "medId": "prod-x", "buyQty": 10, "freeQty": 2, "exp": "2026-08-15", "rate": 3000,
    }, correlation="ev-bait"))
    assert bait.result["expiryRisk"] == "high" and bait.result["recommendation"] == "decline"
    assert bait.result["effectiveCost"] == (10 * 3000) // 12   # discounted by the free goods
    cb.dispatch(Command(name="scheme.decline", payload={"schemeId": bait.result["schemeId"], "reason": "short-dated"},
                        correlation="ev-decl"))

    good = cb.dispatch(Command(name="scheme.evaluate", payload={
        "distributor": "DistCo", "medId": "prod-x", "buyQty": 10, "freeQty": 2, "exp": "2028-01-01", "rate": 3000,
    }, correlation="ev-good"))
    assert good.result["expiryRisk"] == "low" and good.result["recommendation"] == "accept"
    cb.dispatch(Command(name="scheme.accept", payload={"schemeId": good.result["schemeId"], "qty": 10},
                        correlation="ev-acc"))

    active = {s["schemeId"]: s["status"] for s in qb.dispatch(Query(name="scheme.getActive", params={})).data}
    assert active.get(good.result["schemeId"]) == "accepted"
    assert bait.result["schemeId"] not in active   # a declined bait is not active


def test_purchase_order_cannot_be_placed_twice(container):
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="distributor.upsert", payload={"name": "DistCo", "terms": "net 30"}, correlation="du"))
    _catalogue(cb, "prod-o")
    po = cb.dispatch(Command(name="order.compose",
                             payload={"distributor": "DistCo", "lines": [{"medId": "prod-o", "qty": 50}]},
                             correlation="oc")).result["poId"]
    assert qb.dispatch(Query(name="order.get", params={"id": po})).data["status"] == "draft"
    cb.dispatch(Command(name="order.place", payload={"poId": po}, correlation="op"))
    assert any(p["poId"] == po and p["status"] == "placed"
               for p in qb.dispatch(Query(name="order.getIncoming", params={})).data)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="order.place", payload={"poId": po}, correlation="op2"))
    assert e.value.code == ErrorCode.ILLEGAL_TRANSITION
