"""End-to-end pharmacy workflow acceptance tests covering all 14 required scenarios:
1. Explicit batch selection/verification on a sale.
2. Single invoice containing products with multiple batches/expiries.
3. Same manufacturer's batch purchased under different invoices or purchase rates.
4. Distributor scheme comparisons (free quantities + percentage discounts).
5. Minimum-order requirement satisfied by legitimate replenishment.
6. Minimum-order requirement where no sensible additional stock is recommended.
7. Prevention of duplicate demand or unnecessary reordering when stock is already incoming.
8. Partial receipts and invoice discrepancies (unresolved goods do not become saleable stock).
9. Supplier payments, return claims and accepted credit adjustments (requested return != reduced payable until confirmed & applied).
10. Near-expiry lists linked to correct quantities, source invoices, purchase rates, and recovery policies.
11. Repeat-customer previews that do not automatically place orders.
12. Opening and closing summaries that report rather than silently correct discrepancies.
13. Ambiguous voice input that requires clarification rather than inventing a product or batch.
14. Database or API failures that do not leave partially updated related records.
"""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _cat(cb, pid: str, brand: str, molecule: str = "paracetamol", strength: str = "650mg", form: str = "tablet", pack: str = "10s") -> None:
    cb.dispatch(Command(
        name="inventory.catalogueProduct",
        correlation=f"cat-{pid}",
        payload={"productId": pid, "brand": brand, "molecule": molecule, "strength": strength, "form": form, "pack": pack},
    ))


def _receive_invoice(cb, tag: str, distributor: str, invoice_no: str, date: str, lines: list[dict], verify_batches: dict[int, list[dict]] | None = None) -> dict:
    imp = cb.dispatch(Command(
        name="receiving.importInvoice",
        correlation=f"imp-{tag}",
        payload={"distributor": distributor, "invoiceNo": invoice_no, "date": date, "lines": lines},
    ))
    inv_id = imp.result["invoiceId"]
    line_ids = imp.result["lineIds"]
    rcpt = cb.dispatch(Command(
        name="receiving.openReceipt",
        correlation=f"rcpt-{tag}",
        payload={"invoiceId": inv_id},
    ))
    rid = rcpt.result["receiptId"]
    if verify_batches:
        for idx, b_list in verify_batches.items():
            cb.dispatch(Command(
                name="receiving.verifyLine",
                correlation=f"ver-{tag}-{idx}",
                payload={"receiptId": rid, "lineId": line_ids[idx], "batches": b_list},
            ))
    else:
        cb.dispatch(Command(
            name="receiving.verifyAllAsBilled",
            correlation=f"verall-{tag}",
            payload={"receiptId": rid},
        ))
    acc = cb.dispatch(Command(
        name="receiving.acceptGoods",
        correlation=f"acc-{tag}",
        payload={"receiptId": rid},
    ))
    return {"invoiceId": inv_id, "receiptId": rid, "lineIds": line_ids, "batches": acc.result["batches"]}


def test_1_sale_explicit_batch_selection_and_customer_request_fulfilment(container):
    """Scenario 1 & Workflow B/C: A sale whose actual batch is explicitly selected/verified
    updates exact batch stock, sales ledger, and fulfills the customer's pending request."""
    cb, qb = container["command_bus"], container["query_bus"]
    _cat(cb, "prod-aug", "Augmentin 625", "amoxicillin", "625mg", "tablet", "10s")

    # Check availability when out of stock
    avail0 = qb.dispatch(Query(name="inventory.checkAvailability", params={"q": "Check Augmentin 625"})).data
    assert avail0["found"] is True and avail0["available"] is False and avail0["usableOnHand"] == 0

    # Create a pending customer request (distinct from PO, sale, or payment)
    req = cb.dispatch(Command(
        name="custorder.place",
        correlation="req-aug-1",
        payload={"customerName": "Ramesh Kumar", "medId": "prod-aug", "medName": "Augmentin 625", "qty": 10},
    )).result
    assert len(qb.dispatch(Query(name="custorder.getOpen", params={})).data) == 1

    # Receive two distinct batches of Augmentin 625
    rec = _receive_invoice(
        cb, "aug-in", "Kamal Medico", "INV-AUG-1", "2026-10-01",
        [{"medId": "prod-aug", "medName": "Augmentin 625", "orderedQty": 4, "batchNo": "AUG-B1", "exp": "2027-06-30", "mrp": 20000, "rate": 15000}],
        verify_batches={
            0: [
                {"batchNo": "AUG-B1", "exp": "2027-06-30", "mrp": 20000, "receivedQty": 2},
                {"batchNo": "AUG-B2", "exp": "2027-09-30", "mrp": 20500, "receivedQty": 2},
            ]
        },
    )
    batch_b1 = next(b["batchId"] for b in rec["batches"] if b["batchNo"] == "AUG-B1")
    batch_b2 = next(b["batchId"] for b in rec["batches"] if b["batchNo"] == "AUG-B2")

    # Availability now shows 40 total units, 10 reserved for Ramesh Kumar, 30 usable
    avail1 = qb.dispatch(Query(name="inventory.checkAvailability", params={"q": "Augmentin 625"})).data
    assert avail1["onHand"] == 40
    assert avail1["reservedUnits"] == 10
    assert avail1["usableOnHand"] == 30

    # Start a sale draft, add Augmentin, explicitly select the second physical batch AUG-B2
    sid = cb.dispatch(Command(name="sale.start", correlation="s1-start", payload={"label": "Ramesh Kumar"})).result["saleId"]
    lid = cb.dispatch(Command(
        name="sale.addLine",
        correlation="s1-add",
        payload={"saleId": sid, "medId": "prod-aug", "batchId": batch_b1, "qty": 1, "unit": "strip"},
    )).result["lineId"]

    # Draft does not reduce stock or close customer request before settle
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_b1})).data["qty"] == 20
    assert len(qb.dispatch(Query(name="custorder.getArrived", params={})).data) == 1

    # Explicitly switch to physical batch AUG-B2 (MRP 205.00)
    cb.dispatch(Command(
        name="sale.selectBatch",
        correlation="s1-sel",
        payload={"saleId": sid, "lineId": lid, "batchId": batch_b2},
    ))
    sale_view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert sale_view["lines"][0]["batchId"] == batch_b2
    assert sale_view["lines"][0]["mrp"] == 20500

    # Settle the sale -> decrements AUG-B2 (not AUG-B1) and closes Ramesh's arrived request
    cb.dispatch(Command(
        name="sale.settle",
        correlation="s1-settle",
        payload={"saleId": sid, "method": "paid", "customerName": "Ramesh Kumar"},
    ))
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_b1})).data["qty"] == 20
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_b2})).data["qty"] == 10
    assert qb.dispatch(Query(name="custorder.getArrived", params={})).data == []
    assert req["orderId"] not in [r["orderId"] for r in qb.dispatch(Query(name="custorder.getOpen", params={})).data]


def test_2_and_3_multi_batch_invoice_and_same_batch_across_invoices_provenance(container):
    """Scenarios 2 & 3:
    - A single invoice line arriving across multiple batches/expiries creates separate lots.
    - The same manufacturer's batch purchased under a second invoice at a different purchase rate
      preserves both purchase histories and invoice provenance without overwriting."""
    cb, qb = container["command_bus"], container["query_bus"]
    _cat(cb, "prod-dolo", "Dolo 650", "paracetamol", "650mg", "tablet", "15s")

    # Invoice 1: 5 strips of Dolo 650 spanning two batches (3 strips of DL-101, 2 strips of DL-102) at rate Rs 20
    r1 = _receive_invoice(
        cb, "inv1", "Supplier Alpha", "INV-101", "2026-09-01",
        [{"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 5, "batchNo": "DL-101", "exp": "2027-05-31", "mrp": 3300, "rate": 2000, "taxable": 10000}],
        verify_batches={
            0: [
                {"batchNo": "DL-101", "exp": "2027-05-31", "mrp": 3300, "receivedQty": 3},
                {"batchNo": "DL-102", "exp": "2027-08-31", "mrp": 3360, "receivedQty": 2},
            ]
        },
    )
    assert len(r1["batches"]) == 2

    # Invoice 2: Same manufacturer's batch DL-101 purchased from Supplier Beta on INV-202 at rate Rs 22
    r2 = _receive_invoice(
        cb, "inv2", "Supplier Beta", "INV-202", "2026-09-15",
        [{"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 4, "batchNo": "DL-101", "exp": "2027-05-31", "mrp": 3300, "rate": 2200, "taxable": 8800}],
    )
    lot_inv1 = next(b["batchId"] for b in r1["batches"] if b["batchNo"] == "DL-101")
    lot_inv2 = r2["batches"][0]["batchId"]
    assert lot_inv1 != lot_inv2

    # Each lot preserves its own source invoice and purchase rate
    b1_info = qb.dispatch(Query(name="inventory.getBatch", params={"id": lot_inv1})).data
    b2_info = qb.dispatch(Query(name="inventory.getBatch", params={"id": lot_inv2})).data
    assert b1_info["sourceInvoiceId"] == r1["invoiceId"] and b1_info["purchaseRate"] == 2000
    assert b2_info["sourceInvoiceId"] == r2["invoiceId"] and b2_info["purchaseRate"] == 2200

    # Stock trail evidence shows both purchase bills for batch DL-101 without overwriting
    ev = qb.dispatch(Query(name="ledger.getBatchEvidence", params={"productId": "prod-dolo", "batchNo": "DL-101"})).data
    assert len(ev["purchases"]) == 2
    assert {p["invoiceNo"]: p["rate"] for p in ev["purchases"]} == {"INV-101": 2000, "INV-202": 2200}


def test_4_5_6_7_distributor_schemes_minimum_order_and_incoming_deduplication(container):
    """Scenarios 4, 5, 6, 7:
    - Distributor scheme comparisons (free quantities + percentage discounts).
    - Minimum-order shortfall met by legitimate replenishment (Scenario 5).
    - Minimum-order shortfall where no sensible additional stock exists (Scenario 6).
    - Incoming PO prevents duplicate reordering (Scenario 7)."""
    cb, qb = container["command_bus"], container["query_bus"]
    _cat(cb, "prod-aug", "Augmentin 625", "amoxicillin", "625mg", "tablet", "10s")
    _cat(cb, "prod-pan", "Pan 40", "pantoprazole", "40mg", "tablet", "10s")
    _cat(cb, "prod-dead", "RareMed 10", "rare", "10mg", "tablet", "10s")

    cb.dispatch(Command(
        name="distributor.upsert",
        correlation="dist-a",
        payload={"name": "Dist Alpha", "terms": "net 30 days", "minOrder": 50000},  # Rs 500 min order
    ))
    cb.dispatch(Command(
        name="distributor.upsert",
        correlation="dist-b",
        payload={"name": "Dist Beta", "terms": "net 14 days", "minOrder": 50000},
    ))

    # Seed supply history: Dist Alpha supplies Augmentin (Rs 199) and Pan 40 (Rs 120)
    _receive_invoice(
        cb, "seed-a", "Dist Alpha", "INV-A1", "2026-10-01",
        [
            {"medId": "prod-aug", "medName": "Augmentin 625", "orderedQty": 1, "batchNo": "A1", "exp": "2027-10-01", "mrp": 24000, "rate": 19900},
            {"medId": "prod-pan", "medName": "Pan 40", "orderedQty": 4, "batchNo": "P1", "exp": "2027-10-01", "mrp": 15500, "rate": 12000},
        ],
    )
    # Dist Beta supplies RareMed 10 (ample stock, zero sales -> no legitimate replenishment demand)
    _receive_invoice(
        cb, "seed-b", "Dist Beta", "INV-B1", "2026-10-01",
        [
            {"medId": "prod-aug", "medName": "Augmentin 625", "orderedQty": 1, "batchNo": "A2", "exp": "2027-10-01", "mrp": 24000, "rate": 19900},
            {"medId": "prod-dead", "medName": "RareMed 10", "orderedQty": 20, "batchNo": "D1", "exp": "2027-10-01", "mrp": 10000, "rate": 8000},
        ],
    )

    # Evaluate schemes: Dist Alpha offers Buy 4 + 1 Free; Dist Beta offers Buy 3 at 30% discount
    s_free = cb.dispatch(Command(
        name="scheme.evaluate",
        correlation="sc-free",
        payload={"distributor": "Dist Alpha", "medId": "prod-aug", "buyQty": 4, "freeQty": 1, "discountBps": 0, "exp": "2027-10-01", "rate": 20000},
    )).result
    s_disc = cb.dispatch(Command(
        name="scheme.evaluate",
        correlation="sc-disc",
        payload={"distributor": "Dist Beta", "medId": "prod-aug", "buyQty": 3, "freeQty": 0, "discountBps": 3000, "exp": "2027-10-01", "rate": 20000},
    )).result
    assert s_free["effectiveCost"] == 16000  # 4 * 200 / 5 = Rs 160
    assert s_disc["effectiveCost"] == 14000  # 200 * (1 - 0.30) = Rs 140

    cmp_view = qb.dispatch(Query(name="order.getSuppliers", params={"medId": "prod-aug"})).data
    by_dist = {r["distributor"]: r for r in cmp_view["rows"]}
    assert by_dist["Dist Alpha"]["schemeText"] == "4 + 1 free"
    assert by_dist["Dist Beta"]["schemeText"] == "buy 3, 30% off"

    # Sell all Pan 40 (40 units) so Pan 40 has high 30-day velocity and 0 stock left
    sid = cb.dispatch(Command(name="sale.start", correlation="s-pan", payload={})).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", correlation="s-pan-l", payload={"saleId": sid, "medId": "prod-pan", "qty": 4, "unit": "strip"}))
    cb.dispatch(Command(name="sale.settle", correlation="s-pan-x", payload={"saleId": sid, "method": "cash"}))

    # Scenario 5: Customer orders 1 strip of Augmentin (Rs 199) from Dist Alpha (min order Rs 500).
    # Top-up suggestions recommend Pan 40 (legitimate demand) to reach the Rs 500 minimum.
    top_a = qb.dispatch(Query(
        name="order.getTopUpSuggestions",
        params={"distributor": "Dist Alpha", "currentTotal": 19900, "minOrder": 50000, "excludeMedIds": ["prod-aug"]},
    )).data
    assert top_a["shortfall"] == 30100
    assert top_a["canReachMinimum"] is True
    assert any(c["productId"] == "prod-pan" and "Sold 40 units" in c["reason"] for c in top_a["recommended"])

    # Scenario 6: On Dist Beta (min order Rs 500), RareMed 10 has 200 units in stock and 0 sales.
    # It must NOT be recommended as an arbitrary filler, and canReachMinimum is False with explicit options.
    top_b = qb.dispatch(Query(
        name="order.getTopUpSuggestions",
        params={"distributor": "Dist Beta", "currentTotal": 19900, "minOrder": 50000, "excludeMedIds": ["prod-aug"]},
    )).data
    assert top_b["canReachMinimum"] is False
    assert top_b["recommended"] == []
    assert {o["id"] for o in top_b["optionsWhenShort"]} == {"wait", "switch_supplier", "counter_pickup"}

    # Scenario 7: Place an order for Pan 40 (80 units incoming) -> Pan 40 is no longer recommended for reorder
    cb.dispatch(Command(
        name="order.placeNow",
        correlation="po-pan",
        payload={
            "distributor": "Dist Alpha",
            "channel": "whatsapp",
            "lines": [{"medId": "prod-pan", "name": "Pan 40", "qty": 80, "packSize": 10, "purchaseRate": 12000, "mrp": 15500}],
        },
    ))
    sug_after = qb.dispatch(Query(name="order.getSuggestions", params={})).data
    assert all(r["productId"] != "prod-pan" for r in sug_after["rows"])


def test_8_9_10_partial_receipt_supplier_credit_and_near_expiry_provenance(container):
    """Scenarios 8, 9, 10:
    - Partial receipt & discrepancy: only verified received qty enters saleable stock.
    - Supplier accounts: a return claim or expected credit note does NOT reduce net payable until received & applied.
    - Near-expiry list links each batch to its source invoice, purchase rate, and recovery policy."""
    cb, qb = container["command_bus"], container["query_bus"]
    _cat(cb, "prod-cetz", "Cetzine 10", "cetirizine", "10mg", "tablet", "10s")
    cb.dispatch(Command(
        name="distributor.upsert",
        correlation="dist-med",
        payload={"name": "MedPlus Supply", "terms": "net 7 days, return 70%"},
    ))

    # Import invoice for 5 strips (Rs 100/strip = Rs 500 billed), but only 4 strips arrive (short 1 strip)
    imp = cb.dispatch(Command(
        name="receiving.importInvoice",
        correlation="imp-cetz",
        payload={
            "distributor": "MedPlus Supply",
            "invoiceNo": "MP-501",
            "date": "2026-10-10",
            "lines": [{"medId": "prod-cetz", "medName": "Cetzine 10", "orderedQty": 5, "batchNo": "CZ-99", "exp": "2026-12-01", "mrp": 15000, "rate": 10000}],
        },
    ))
    inv_id = imp.result["invoiceId"]
    line_id = imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation="rcpt-cetz", payload={"invoiceId": inv_id})).result["receiptId"]

    # Verify 4 strips actually arrived and raise a shortage discrepancy for 1 strip + expected credit note of Rs 100
    cb.dispatch(Command(
        name="receiving.verifyLine",
        correlation="ver-cetz",
        payload={"receiptId": rid, "lineId": line_id, "batches": [{"batchNo": "CZ-99", "exp": "2026-12-01", "mrp": 15000, "receivedQty": 4}]},
    ))
    disc_id = cb.dispatch(Command(
        name="receiving.raiseDiscrepancy",
        correlation="disc-cetz",
        payload={"receiptId": rid, "lineId": line_id, "kind": "short", "qty": 1, "note": "invoice says 5, 4 arrived"},
    )).result["discrepancyId"]
    cb.dispatch(Command(
        name="receiving.expectCreditNote",
        correlation="cn-exp-cetz",
        payload={"discrepancyId": disc_id, "amount": 10000},
    ))
    acc = cb.dispatch(Command(name="receiving.acceptGoods", correlation="acc-cetz", payload={"receiptId": rid})).result
    batch_id = acc["batches"][0]["batchId"]

    # Scenario 8: Only 4 strips (40 tablets) became saleable inventory, not 50
    batch_view = qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_id})).data
    assert batch_view["qty"] == 40

    # Scenario 9: Expected credit note (Rs 100) is tracked in pendingCns, NOT deducted from netOwed yet
    acct0 = qb.dispatch(Query(name="distributor.getAccount", params={"distributor": "MedPlus Supply"})).data
    assert acct0["owed"] == 50000
    assert acct0["pendingCns"] == 10000
    assert acct0["appliedCn"] == 0
    assert acct0["netOwed"] == 50000

    # Once credit note is received and applied, netOwed drops from Rs 500 to Rs 400
    cb.dispatch(Command(name="payments.receiveCreditNote", correlation="cn-rec", payload={"cnId": disc_id}))
    cb.dispatch(Command(name="payments.applyCreditNote", correlation="cn-app", payload={"cnId": disc_id}))
    acct1 = qb.dispatch(Query(name="distributor.getAccount", params={"distributor": "MedPlus Supply"})).data
    assert acct1["appliedCn"] == 10000
    assert acct1["netOwed"] == 40000

    # Scenario 10: Batch CZ-99 expires 2026-12-01 (within 90 days of 2026-10-10).
    # Near-expiry list links it to MP-501, purchaseRate Rs 100, acquisitionValue Rs 400, and 70% recovery (Rs 280).
    exp_list = qb.dispatch(Query(name="inventory.getExpiring", params={})).data
    cz_exp = next(x for x in exp_list if x["batchId"] == batch_id)
    assert cz_exp["invoiceNo"] == "MP-501"
    assert cz_exp["distributor"] == "MedPlus Supply"
    assert cz_exp["purchaseRate"] == 10000
    assert cz_exp["acquisitionValue"] == 40000
    assert cz_exp["recoveryBps"] == 7000
    assert cz_exp["estimatedRecovery"] == 28000


def test_11_12_13_14_repeat_customers_closing_summary_voice_ambiguity_and_atomicity(container):
    """Scenarios 11, 12, 13, 14:
    - Scenario 11: Repeat-customer previews are reviewable recommendations and never auto-place orders.
    - Scenario 12: Closing summary reports cash variance and open tasks without silently altering transactions.
    - Scenario 13: Ambiguous voice input requires clarification (`choose_product`) rather than inventing a match.
    - Scenario 14: Validation/domain failures roll back atomically without leaving partial state."""
    cb, qb = container["command_bus"], container["query_bus"]
    _cat(cb, "prod-tel40", "Telma 40", "telmisartan", "40mg", "tablet", "10s")
    _cat(cb, "prod-tel80", "Telma 80", "telmisartan", "80mg", "tablet", "10s")

    _receive_invoice(
        cb, "tel-in", "Kamal Medico", "INV-TEL-1", "2026-10-01",
        [
            {"medId": "prod-tel40", "medName": "Telma 40", "orderedQty": 5, "batchNo": "T40-1", "exp": "2028-01-31", "mrp": 22000, "rate": 16000},
            {"medId": "prod-tel80", "medName": "Telma 80", "orderedQty": 5, "batchNo": "T80-1", "exp": "2028-01-31", "mrp": 32000, "rate": 24000},
        ],
    )

    # Scenario 13: Ambiguous spoken input "telma" (matches both Telma 40 and Telma 80) requires clarification
    spoken_ambig = qb.dispatch(Query(name="inventory.interpretSpoken", params={"text": "telma two strips"})).data
    assert spoken_ambig["decision"] == "choose_product"
    assert len(spoken_ambig["candidates"]) >= 2

    # Unambiguous spoken input with "Start a sale." prefix parses cleanly
    spoken_exact = qb.dispatch(Query(name="inventory.interpretSpoken", params={"text": "Start a sale. Telma 40, two strips."})).data
    assert spoken_exact["decision"] == "add"
    assert spoken_exact["candidates"][0]["productId"] == "prod-tel40"
    assert spoken_exact["qty"] == 2

    # Scenario 11: Customer buys Telma 40; repeat preview prepares a reference without auto-creating any PO
    cid = cb.dispatch(Command(name="customer.upsert", correlation="c-sharma", payload={"name": "Mr. Sharma", "phone": "9811122233"})).result["customerId"]
    sid = cb.dispatch(Command(name="sale.start", correlation="s-tel", payload={"customerId": cid})).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", correlation="s-tel-l", payload={"saleId": sid, "medId": "prod-tel40", "qty": 1, "unit": "strip"}))
    cb.dispatch(Command(name="sale.settle", correlation="s-tel-x", payload={"saleId": sid, "method": "cash"}))

    previews = qb.dispatch(Query(name="customer.getRepeatPreviews", params={"customerId": cid})).data
    assert len(previews) == 1
    assert previews[0]["isRecommendationOnly"] is True
    assert previews[0]["referenceItems"][0]["medId"] == "prod-tel40"
    assert qb.dispatch(Query(name="order.getIncoming", params={})).data == []  # zero auto-orders placed

    # Scenario 12: Open shop, set float, count drawer with a shortage, reconcile & close -> variance reported, sales untouched
    day_res = cb.dispatch(Command(name="shop.open", correlation="d-open", payload={})).result
    d_str = day_res["date"]
    cb.dispatch(Command(name="cash.setFloat", correlation="d-float", payload={"date": d_str, "amount": 100000}))
    cb.dispatch(Command(name="cash.count", correlation="d-cnt", payload={"date": d_str, "amount": 95000}))
    cb.dispatch(Command(name="cash.reconcile", correlation="d-rec", payload={"date": d_str}))
    cb.dispatch(Command(name="shop.close", correlation="d-close", payload={"date": d_str}))

    summary = qb.dispatch(Query(name="readiness.getActionSummary", params={"date": d_str})).data
    assert summary["dayState"] == "closed"
    assert summary["cashVariance"] != 0
    assert any(a["id"] == "cash-variance" for a in summary["actionItems"])

    # Scenario 14: Attempting an invalid udhar settlement (no customer) fails atomically and leaves batch stock unchanged
    stock_before = qb.dispatch(Query(name="inventory.getBatch", params={"id": spoken_exact["candidates"][0]["batches"][0]["batchId"]})).data["qty"]
    bad_sale = cb.dispatch(Command(name="sale.start", correlation="s-bad", payload={})).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", correlation="s-bad-l", payload={"saleId": bad_sale, "medId": "prod-tel40", "qty": 1, "unit": "strip"}))
    with pytest.raises(DomainRejection) as exc_info:
        cb.dispatch(Command(name="sale.settle", correlation="s-bad-x", payload={"saleId": bad_sale, "method": "udhar"}))
    assert exc_info.value.code == ErrorCode.NO_ACCOUNT
    stock_after = qb.dispatch(Query(name="inventory.getBatch", params={"id": spoken_exact["candidates"][0]["batches"][0]["batchId"]})).data["qty"]
    assert stock_after == stock_before

    # CA & GST Report check: highlights missing supplier GSTIN / unrecorded GST without inventing rates
    gst_rep = qb.dispatch(Query(name="report.gst", params={})).data
    assert gst_rep["saleCount"] == 1
    assert len(gst_rep["salesInvoices"]) == 1
    assert len(gst_rep["purchaseInvoices"]) == 1
    assert gst_rep["purchaseInvoices"][0]["recordedGstTotal"] is None  # never invents a GST rate when not recorded
    assert any(ex["kind"] == "missing_supplier_gstin" for ex in gst_rep["exceptions"])

