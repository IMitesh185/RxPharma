"""The batch ledger (Phase 3): received - sold +/- adjustments = on hand, per product and batch,
pooled across the distributors that supplied it, with a weighted-average cost."""
from __future__ import annotations

from rxpharma.contexts.ledger import batch_key
from rxpharma.contracts.envelopes import Command, Query

MED = "prod-ledger"
EXP = "2028-04-30"


def _catalogue(cb):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="ldg-cat", payload={
        "productId": MED, "brand": "Dytor 10", "molecule": "torsemide", "strength": "10mg",
        "form": "tablet", "pack": "15s"}))


def _bill(cb, tag, distributor, billed, free, received, taxable, batch_no, batch_as_received=None):  # noqa: ANN001
    """One purchase bill with a single line, checked and accepted into stock."""
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"ldg-{tag}-imp", payload={
        "distributor": distributor, "invoiceNo": f"INV-{tag}", "date": "2026-10-12",
        "lines": [{"medId": MED, "medName": "Dytor 10", "orderedQty": billed, "freeQty": free, "batchNo": batch_no,
                   "exp": EXP, "mrp": 11651, "rate": 8877, "taxable": taxable, "gstRateBps": 500}]}))
    invoice_id, line_id = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"ldg-{tag}-open",
                              payload={"invoiceId": invoice_id})).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", correlation=f"ldg-{tag}-ver", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": batch_as_received or batch_no, "exp": EXP,
        "mrp": 11651, "receivedQty": received}))
    acc = cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"ldg-{tag}-acc", payload={"receiptId": rid}))
    return invoice_id, acc.result["batches"][0]["batchId"]


def _sell(cb, tag, qty, customer=None):  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": customer} if customer else {},
                              correlation=f"ldg-{tag}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": MED, "qty": qty}, correlation=f"ldg-{tag}-a"))
    return cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"ldg-{tag}-x"))


def _ledger(qb, **params):  # noqa: ANN001
    return qb.dispatch(Query(name="ledger.getBatchLedger", params={"productId": MED, **params})).data


def test_batch_keys_ignore_case_and_punctuation():
    assert batch_key("ab-123") == batch_key("AB 123") == batch_key("AB123") == "AB123"


def test_one_batch_from_two_distributors_is_one_ledger_row(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    _bill(cb, "b", "Mahavir Agencies", billed=2, free=1, received=3, taxable=4400, batch_no="AB123")
    rows = _ledger(qb)
    assert len(rows) == 1
    row = rows[0]
    assert (row["batchKey"], row["packSize"]) == ("AB123", 15)
    assert row["received"] == 6 * 15 and row["onHand"] == 90 and (row["strips"], row["looseUnits"]) == (6, 0)
    assert sorted(b["distributor"] for b in row["bills"]) == ["Kamal Medico", "Mahavir Agencies"]
    assert len(row["lots"]) == 2 and row["agreesWithShelf"]


def test_sales_and_adjustments_keep_the_arithmetic_true(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    _, lot = _bill(cb, "b", "Mahavir Agencies", billed=2, free=1, received=3, taxable=4400, batch_no="AB-123")
    _sell(cb, "one", 20)                           # loose tablets, more than a strip
    cb.dispatch(Command(name="inventory.adjust", correlation="ldg-adj", payload={
        "batchId": lot, "delta": -4, "reason": "broken strip"}))
    row = _ledger(qb)[0]
    assert (row["received"], row["sold"], row["adjusted"], row["onHand"]) == (90, 20, -4, 66)
    assert (row["strips"], row["looseUnits"]) == (4, 6)              # four whole strips and six loose tablets
    assert row["agreesWithShelf"] and not row["needsCount"]


def test_cost_is_the_weighted_average_of_net_taxable_per_strip(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")      # 2200 a strip
    _bill(cb, "b", "Mahavir Agencies", billed=2, free=1, received=3, taxable=4400, batch_no="AB-123")  # 4400 / 3 free-inclusive
    row = _ledger(qb)[0]
    assert row["costBasis"] == "taxable"
    assert row["costPerPack"] == 1833                              # (3 x 2200 + 3 x 1466.67) / 6
    assert round(row["costPerUnit"], 2) == round(1833 / 15, 2)


def test_cost_falls_back_to_the_listed_rate_and_says_so(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=2, free=0, received=2, taxable=0, batch_no="AB-123")
    row = _ledger(qb)[0]
    assert (row["costBasis"], row["costPerPack"]) == ("rate", 8877)


def test_evidence_lists_the_bills_the_sales_and_the_adjustments(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    sold = _sell(cb, "one", 5)
    ev = qb.dispatch(Query(name="ledger.getBatchEvidence", params={"productId": MED, "batchNo": "ab123"})).data
    assert [p["invoiceNo"] for p in ev["purchases"]] == ["INV-a"] and ev["purchases"][0]["taxable"] == 6600
    assert [s["qty"] for s in ev["sales"]] == [-5] and ev["sales"][0]["doc"] == sold.result["billNo"]
    assert ev["onHand"] == 40
    assert qb.dispatch(Query(name="ledger.getBatchEvidence", params={"productId": MED, "batchNo": "NOPE"})).data is None


def test_a_shop_with_history_gets_its_ledger_filled_once(container):
    """The ledger arrives after the shop already has stock and sales: it fills itself from
    that history, and only once."""
    from rxpharma.kernel.projection import CheckpointRow
    cb, qb, db, projections = (container[k] for k in ("command_bus", "query_bus", "db", "projections"))
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    _sell(cb, "one", 5)
    before = _ledger(qb)
    ledger = next(p for p in projections.projectors if p.name == "ldg_ledger")
    with db.begin() as s:                              # as if the shop had never had a ledger
        ledger.reset(s)
        s.delete(s.get(CheckpointRow, "ldg_ledger"))
    assert _ledger(qb) == []
    assert "ldg_ledger" in projections.rebuild_outdated(db)
    assert _ledger(qb) == before
    assert projections.rebuild_outdated(db) == []      # not again on the next start


def test_sale_return_evidence_shows_our_records_and_decides_nothing(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    cb.dispatch(Command(name="customer.upsert", correlation="ldg-cust", payload={"customerId": "cust-ret", "name": "Mrs Rao"}))
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    first = _sell(cb, "one", 15, customer="cust-ret")
    second = _sell(cb, "two", 15, customer="cust-ret")
    ask = lambda **p: qb.dispatch(Query(name="ledger.getSaleReturnEvidence", params=p)).data   # noqa: E731

    ev = ask(billNo=second.result["billNo"], medId=MED, batchNo="ab123")
    assert ev["bill"]["billNo"] == second.result["billNo"] and ev["bill"]["lines"][0]["qty"] == 15
    assert ev["evidence"]["onThisBill"] is True and ev["evidence"]["batchEverReceived"] is True
    assert ev["evidence"]["receivedFrom"] == ["Kamal Medico"] and ev["evidence"]["receivedQty"] == 45
    assert [b["billNo"] for b in ev["evidence"]["customerBoughtBefore"]] == [second.result["billNo"], first.result["billNo"]]

    other = ask(billNo=second.result["billNo"], medId=MED, batchNo="ZZ999")     # a batch this shop never received
    assert other["evidence"]["onThisBill"] is False and other["evidence"]["batchEverReceived"] is False
    assert other["evidence"]["receivedFrom"] == []

    unknown = ask(billNo="NO-SUCH-BILL", medId=MED, batchNo="AB123")             # no bill of ours: say so, nothing more
    assert unknown["bill"] is None and unknown["evidence"]["onThisBill"] is None and unknown["evidence"]["batchEverReceived"] is True


def test_a_returned_batch_leaves_nothing_on_hand(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, lot = _bill(cb, "a", "Kamal Medico", billed=2, free=0, received=2, taxable=4400, batch_no="AB-123")
    cb.dispatch(Command(name="inventory.markExpired", correlation="ldg-exp", payload={"batchId": lot}))
    cb.dispatch(Command(name="inventory.dispose", correlation="ldg-disp", payload={"batchId": lot, "reason": "expired"}))
    row = _ledger(qb)[0]
    assert (row["received"], row["withdrawn"], row["onHand"]) == (30, 30, 0) and row["agreesWithShelf"]
    assert _ledger(qb, onlyOnHand=True) == []


def _coded_bill(cb, tag, distributor, name, code, bind_to=None):  # noqa: ANN001
    """A bill with one line carrying the distributor's own item code. Optionally a person binds
    the line to a product; the line is then checked and the goods accepted."""
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"ldg-{tag}-imp", payload={
        "distributor": distributor, "invoiceNo": f"INV-{tag}", "date": "2026-10-12",
        "lines": [{"medName": name, "orderedQty": 2, "batchNo": f"B-{tag}", "exp": EXP, "mrp": 11651, "rate": 8877,
                   "taxable": 17000, "productCode": code}]}))
    invoice_id, line_id = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"ldg-{tag}-open",
                              payload={"invoiceId": invoice_id})).result["receiptId"]
    if bind_to:
        cb.dispatch(Command(name="receiving.bindLine", correlation=f"ldg-{tag}-bind",
                            payload={"invoiceId": invoice_id, "lineId": line_id, "medId": bind_to}))
        cb.dispatch(Command(name="receiving.verifyLine", correlation=f"ldg-{tag}-ver", payload={
            "receiptId": rid, "lineId": line_id, "batchNo": f"B-{tag}", "exp": EXP, "mrp": 11651, "receivedQty": 2}))
        cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"ldg-{tag}-acc", payload={"receiptId": rid}))
    return invoice_id


def _line_med(qb, invoice_id):  # noqa: ANN001
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    return inv["lines"][0]["medId"]


def test_a_distributor_code_confirmed_once_is_recognised_next_time(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    resolve = lambda d, c: qb.dispatch(Query(name="ledger.resolveProductCode",   # noqa: E731
                                              params={"distributor": d, "code": c})).data
    first = _coded_bill(cb, "c1", "Kamal Medico Pvt. Ltd.", "DYTR TEN TABLET", "4369")
    assert _line_med(qb, first) == ""                      # a name nothing in the catalogue matches
    assert resolve("Kamal Medico Pvt. Ltd.", "4369") is None
    _coded_bill(cb, "c2", "Kamal Medico Pvt. Ltd.", "DYTR TEN TABLET", "4369", bind_to=MED)   # a person binds and checks it
    assert resolve("KAMAL MEDICO PVT LTD", "4369") == {"productId": MED, "seen": 1}              # same distributor, spelt differently
    assert resolve("Mahavir Agencies", "4369") is None                                         # another distributor's code means nothing here
    third = _coded_bill(cb, "c3", "Kamal Medico Pvt. Ltd.", "SOMETHING ELSE ENTIRELY", "4369")
    assert _line_med(qb, third) == MED                     # recognised by the code alone, whatever the name says


def test_a_code_nobody_checked_teaches_nothing(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _coded_bill(cb, "u1", "Kamal Medico", "Dytor 10", "4369")           # name matches the catalogue, never checked
    assert qb.dispatch(Query(name="ledger.resolveProductCode", params={"distributor": "Kamal Medico", "code": "4369"})).data is None


def test_offer_history_compares_distributors_by_net_cost(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")
    _bill(cb, "b", "Mahavir Agencies", billed=2, free=1, received=3, taxable=4400, batch_no="CD-456")
    hist = qb.dispatch(Query(name="ledger.getOfferHistory", params={"productId": MED})).data
    by = {h["distributor"]: h["latest"] for h in hist}
    assert by["Kamal Medico"]["netPerPack"] == 2200 and by["Kamal Medico"]["discountBps"] == round((1 - 2200 / 8877) * 10000)
    assert by["Mahavir Agencies"]["netPerPack"] == 1467 and by["Mahavir Agencies"]["freePacks"] == 1


def test_ordering_compares_distributors_on_what_their_bills_say_a_strip_really_cost(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=3, free=0, received=3, taxable=6600, batch_no="AB-123")          # 2200 a strip
    _bill(cb, "b", "Mahavir Agencies", billed=2, free=1, received=3, taxable=4400, batch_no="CD-456")      # 1467 a strip, one free
    view = qb.dispatch(Query(name="order.getSuppliers", params={"medId": MED})).data
    assert [r["distributor"] for r in view["rows"]] == ["Mahavir Agencies", "Kamal Medico"]                 # cheapest real cost first
    mahavir, kamal = view["rows"]
    assert (mahavir["billNetPerStrip"], mahavir["billFreePacks"], mahavir["effectiveCost"]) == (1467, 1, 1467)
    assert (kamal["billNetPerStrip"], kamal["perStripCost"], kamal["effectiveCost"]) == (2200, 8877, 2200)    # the list rate is not what was paid
    assert mahavir["billedOn"] == "2026-10-12" and mahavir["billCount"] == 1 and mahavir["billDiscountBps"] > 0


def test_a_bill_with_no_taxable_value_leaves_the_list_rate_in_charge(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=2, free=0, received=2, taxable=0, batch_no="AB-123")
    [row] = qb.dispatch(Query(name="order.getSuppliers", params={"medId": MED})).data["rows"]
    assert (row["billNetPerStrip"], row["effectiveCost"], row["perStripCost"]) == (0, 8877, 8877)


def test_a_distributor_known_only_from_an_imported_bill_is_still_offered(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    cb.dispatch(Command(name="receiving.importInvoice", correlation="ldg-imp-only", payload={
        "distributor": "Imported Only", "invoiceNo": "IO-1", "date": "2026-10-10", "provisional": False,
        "lines": [{"medId": MED, "medName": "Dytor 10", "orderedQty": 4, "batchNo": "X1", "exp": EXP,
                   "mrp": 11651, "rate": 8877, "taxable": 20000}]}))
    rows = qb.dispatch(Query(name="order.getSuppliers", params={"medId": MED})).data["rows"]
    assert [(r["distributor"], r["billNetPerStrip"]) for r in rows] == [("Imported Only", 5000)]


def _rebuild_all(container):  # noqa: ANN001
    """Refold every read model from the events, the way a shop upgrading to this version has it done for it."""
    from sqlalchemy import false, text, update
    from rxpharma.kernel.projection import CheckpointRow
    with container["db"].begin() as s:
        s.execute(update(CheckpointRow).where(false()).values(version=CheckpointRow.version))
        s.execute(text("PRAGMA defer_foreign_keys = ON"))
        for p in container["projections"].projectors:
            container["projections"].rebuild(s, p)


def test_stock_with_no_bill_behind_it_is_marked_as_opening_stock_and_counted(container):
    """Stock that was on the shelf before bills were kept here is not passed off as something a bill supports."""
    from rxpharma.kernel.event_store import NewEvent
    cb, qb, db, es, projections = (container[k] for k in ("command_bus", "query_bus", "db", "event_store", "projections"))
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=2, free=0, received=2, taxable=4000, batch_no="AB-123")
    with db.begin() as s:                              # a lot with no invoice: it was simply on the shelf
        es.append(s, [NewEvent("batchlot", "lot-opening", "BatchLotReceived", {
            "batchId": "lot-opening", "productId": MED, "batchNo": "OLD-77", "mfg": "", "exp": EXP, "mrp": 11651, "qty": 45})],
            correlation="ldg-open")
        es.append(s, [NewEvent("batchlot", "lot-opening", "BatchMarkedSaleable", {"batchId": "lot-opening", "locationId": None})],
                  correlation="ldg-open-sale")
    _rebuild_all(container)
    rows = {r["batchKey"]: r for r in _ledger(qb)}
    opening, billed = rows["OLD77"], rows["AB123"]
    assert (opening["openingUnits"], opening["hasBill"], opening["onHand"]) == (45, False, 45)
    assert [b["opening"] for b in opening["bills"]] == [True] and opening["bills"][0]["distributor"] == ""
    assert (billed["openingUnits"], billed["hasBill"]) == (0, True)
    assert [r["batchKey"] for r in _ledger(qb, openingOnly=True)] == ["OLD77"]
    _sell(cb, "o", 5)                                  # selling from it works as ever; the arithmetic still holds
    assert {r["batchKey"]: r["agreesWithShelf"] for r in _ledger(qb)} == {"OLD77": True, "AB123": True}


def test_a_batch_part_billed_and_part_opening_says_how_much_is_which(container):
    from rxpharma.kernel.event_store import NewEvent
    cb, qb, db, es, projections = (container[k] for k in ("command_bus", "query_bus", "db", "event_store", "projections"))
    _catalogue(cb)
    _bill(cb, "a", "Kamal Medico", billed=2, free=0, received=2, taxable=4000, batch_no="AB-123")        # 30 tablets, billed
    with db.begin() as s:
        es.append(s, [NewEvent("batchlot", "lot-open2", "BatchLotReceived", {
            "batchId": "lot-open2", "productId": MED, "batchNo": "ab123", "mfg": "", "exp": EXP, "mrp": 11651, "qty": 10})], correlation="ldg-open2")
    _rebuild_all(container)
    [row] = _ledger(qb)
    assert (row["received"], row["openingUnits"], row["hasBill"]) == (40, 10, True)


def test_names_seen_on_bills_but_not_in_the_catalogue_are_listed(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _coded_bill(cb, "n1", "Kamal Medico", "ZZ NEW BRAND 5 TAB", "9001")
    _coded_bill(cb, "n2", "Kamal Medico", "ZZ NEW BRAND 5 TAB", "9001")
    names = qb.dispatch(Query(name="ledger.getUnmatchedNames", params={})).data
    assert [(n["name"], n["productCode"], n["bills"]) for n in names] == [("ZZ NEW BRAND 5 TAB", "9001", 2)]
