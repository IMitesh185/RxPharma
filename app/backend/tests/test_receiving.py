"""M2 — Receiving & Inventory (W3) + U2 provenance. Proves the goods-in chain:
OCR-import stays a draft until human verify; acceptGoods is the only doorway that
turns verified lines into invoice-backed BatchLots; a partial receipt keeps its
shortfall open as a Discrepancy + expected Credit Note (O-8); the batch->invoice
FK is structural (O-17); and provenance (U2) answers origin + buyers for a lot."""
from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _catalogue(cb, pid: str, brand: str = "Test Med", mol: str = "testmol") -> None:
    cb.dispatch(Command(
        name="inventory.catalogueProduct",
        payload={"productId": pid, "brand": brand, "molecule": mol, "strength": "10mg", "form": "tablet"},
        correlation=f"cat-{pid}",
    ))


def _import(cb, corr: str, invoice_no: str, med: str, ordered: int, mrp: int, rate: int,
            batch_no: str = "BX-1", exp: str = "2027-01-31", distributor: str = "DistCo") -> tuple[str, str]:
    r = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": distributor, "invoiceNo": invoice_no, "date": "2025-01-10", "source": "ocr",
        "lines": [{"medId": med, "medName": "X", "orderedQty": ordered, "batchNo": batch_no,
                   "exp": exp, "mrp": mrp, "rate": rate}],
    }, correlation=corr))
    return r.result["invoiceId"], r.result["lineIds"][0]


def test_import_verify_accept_makes_saleable_and_place_records_the_shelf(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-x", brand="Xbrand")
    invoice_id, line_id = _import(cb, "imp-1", "INV-1", "prod-x", 50, 1000, 700)
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation="open-1")).result["receiptId"]

    # gate: no verified line -> nothing to accept (OCR draft never auto-becomes stock)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="acc-early"))
    assert e.value.code == ErrorCode.NOTHING_TO_ACCEPT

    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": "BX-1", "exp": "2027-01-31",
        "mrp": 1000, "receivedQty": 50,
    }, correlation="ver-1"))
    acc = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="acc-1"))
    assert len(acc.result["batches"]) == 1 and acc.result["withDiscrepancy"] is False
    batch_id = acc.result["batches"][0]["batchId"]

    b = qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_id})).data
    # the bill counts 50 strips; stock is kept in tablets (this product's strip is 10 tablets by default)
    assert b["qty"] == 500 and b["sourceInvoiceId"] == invoice_id and b["status"] == "saleable"
    assert b["purchaseRate"] == 700
    # checked goods are on sale at every counter at once; the shelf is recorded later
    fb = qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-x"})).data
    assert fb is not None and fb["batchId"] == batch_id and fb["locationId"] is None

    cb.dispatch(Command(name="inventory.place", payload={"batchId": batch_id, "locationId": "A1"},
                        correlation="place-1"))
    fb = qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-x"})).data
    assert fb is not None and fb["batchId"] == batch_id and fb["locationId"] == "A1"
    assert fb["purchaseRate"] == 700 and fb["qty"] == 500

    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    assert inv["status"] == "accepted"  # the invoice is now the immutable purchase record


def test_o8_partial_receipt_keeps_discrepancy_and_credit_note(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-y", brand="Ybrand")
    invoice_id, line_id = _import(cb, "imp-2", "INV-2", "prod-y", 100, 2000, 1400, batch_no="BY-1", exp="2027-06-30")
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation="open-2")).result["receiptId"]
    # only 60 of 100 arrived
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": "BY-1", "exp": "2027-06-30",
        "mrp": 2000, "receivedQty": 60,
    }, correlation="ver-2"))
    disc = cb.dispatch(Command(name="receiving.raiseDiscrepancy", payload={
        "receiptId": rid, "lineId": line_id, "kind": "short", "qty": 40,
    }, correlation="disc-2")).result["discrepancyId"]
    cb.dispatch(Command(name="receiving.expectCreditNote", payload={"discrepancyId": disc, "amount": 40 * 1400},
                        correlation="cn-2"))

    acc = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="acc-2"))
    assert acc.result["withDiscrepancy"] is True
    batch_id = acc.result["batches"][0]["batchId"]
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_id})).data["qty"] == 600  # accept what came: 60 strips x 10

    receipt = qb.dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data
    assert receipt["status"] == "accepted_with_discrepancy"
    ds = qb.dispatch(Query(name="receiving.getDiscrepancies", params={"receiptId": rid})).data
    assert len(ds) == 1 and ds[0]["status"] == "cn_expected" and ds[0]["expectedCn"] == 40 * 1400


def test_o17_batch_cannot_reference_missing_invoice(container):
    """Structural prevention of the dangling-reference class: the DB FK refuses a
    batchlot whose source invoice does not exist."""
    from rxpharma.contexts.inventory.projectors import BatchLotRow

    db = container["db"]
    with pytest.raises(IntegrityError):
        with db.begin() as s:
            s.add(BatchLotRow(
                batch_id="b-dangling", product_id="p", batch_no="X", exp="2030-01-01",
                mrp=100, status="received", source_invoice_id="does-not-exist",
            ))


def test_duplicate_invoice_is_rejected(container):
    cb = container["command_bus"]
    _catalogue(cb, "prod-z")
    payload = {
        "distributor": "D", "invoiceNo": "DUP-1", "date": "2025-01-01",
        "lines": [{"medId": "prod-z", "orderedQty": 1, "batchNo": "B", "exp": "2027-01-01", "mrp": 100, "rate": 70}],
    }
    cb.dispatch(Command(name="receiving.importInvoice", payload=payload, correlation="dup-a"))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.importInvoice", payload=payload, correlation="dup-b"))
    assert e.value.code == ErrorCode.DUPLICATE_INVOICE


def test_accept_is_idempotent_and_terminal(container):
    cb = container["command_bus"]
    _catalogue(cb, "prod-w")
    invoice_id, line_id = _import(cb, "w-imp", "W-1", "prod-w", 10, 500, 350, batch_no="BW", exp="2027-01-01")
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation="w-open")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": "BW", "exp": "2027-01-01", "mrp": 500, "receivedQty": 10,
    }, correlation="w-ver"))
    r1 = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="w-acc"))
    r2 = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="w-acc"))  # retry
    assert r1.replayed is False and r2.replayed is True
    assert len(r1.result["batches"]) == 1
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation="w-acc-2"))
    assert e.value.code == ErrorCode.ILLEGAL_TRANSITION


def test_provenance_answers_origin_and_buyers(seeded):
    """U2: pivot from a lot to its origin invoice/distributor and the buyers."""
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"},
                              correlation="pv-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 5},
                        correlation="pv-add"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="pv-settle"))

    prov = qb.dispatch(Query(name="search.provenance", params={"batch": "batch-dolo-a"})).data
    assert prov["origin"]["invoiceId"] == "inv-seed"
    assert prov["origin"]["distributor"] == "MediSupply Distributors"
    assert any(b["customerId"] == "cust-mehta" and b["qty"] == 5 for b in prov["buyers"])


def test_expired_on_arrival_cannot_be_verified(container):
    cb = container["command_bus"]
    _catalogue(cb, "prod-e")
    invoice_id, line_id = _import(cb, "e-imp", "E-1", "prod-e", 10, 500, 350, batch_no="BE", exp="2000-01-01")
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation="e-open")).result["receiptId"]
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.verifyLine", payload={
            "receiptId": rid, "lineId": line_id, "batchNo": "BE", "exp": "2000-01-01",
            "mrp": 500, "receivedQty": 10,
        }, correlation="e-ver"))
    assert e.value.code == ErrorCode.INVALID_EXPIRY
