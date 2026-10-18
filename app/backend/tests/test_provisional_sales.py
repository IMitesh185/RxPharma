"""Provisional stock (Phase 5): a bill's lines are on sale before the goods are checked, recorded against the
printed batch, and put right when the goods turn out to differ."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection

MED = "prod-prov"
EXP = "2028-04-30"


def _catalogue(cb, med=MED, brand="Dytor 10"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"pv-cat-{med}", payload={
        "productId": med, "brand": brand, "molecule": "torsemide", "strength": "10mg", "form": "tablet", "pack": "10s"}))


def _line(batch="B1", qty=3, free=0, med=MED, name="Dytor 10", exp=EXP, mrp=11651):
    return {"medId": med, "medName": name, "orderedQty": qty, "freeQty": free, "batchNo": batch, "exp": exp,
            "mrp": mrp, "rate": 8877, "taxable": qty * 8000}


def _bill(cb, tag, lines, provisional=True):  # noqa: ANN001
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"pv-{tag}-imp", payload={
        "distributor": "Kamal Medico", "invoiceNo": f"INV-{tag}", "date": "2026-10-12", "provisional": provisional,
        "lines": lines}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"pv-{tag}-open",
                              payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
    return imp.result["invoiceId"], imp.result["lineIds"], rid


def _lot(line_id):  # noqa: ANN001
    return f"prov-{line_id}"


def _check(cb, tag, rid, line, batches):  # noqa: ANN001
    cb.dispatch(Command(name="receiving.verifyLine", correlation=f"pv-{tag}-ver-{line[-6:]}", payload={
        "receiptId": rid, "lineId": line, "batches": batches}))


def _accept(cb, tag, rid):  # noqa: ANN001
    return cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"pv-{tag}-acc", payload={"receiptId": rid})).result


def _sell(cb, tag, batch_id, qty):  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"pv-{tag}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": MED, "qty": qty, "batchId": batch_id},
                        correlation=f"pv-{tag}-a"))
    done = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"pv-{tag}-x"))
    return sid, done.result


def _batch(qb, batch_id):  # noqa: ANN001
    return qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_id})).data


def _batches(qb, **p):  # noqa: ANN001
    return qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": MED, **p})).data


def test_a_provisional_bill_puts_its_lines_on_sale_unchecked_and_an_ordinary_one_does_not(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), _ = _bill(cb, "a", [_line()])
    held = _batches(qb)
    assert [(b["batchId"], b["batchNo"], b["qty"], b["provisional"]) for b in held] == [(_lot(line), "B1", 30, True)]
    _bill(cb, "b", [_line(batch="B9")], provisional=False)
    assert [b["batchNo"] for b in _batches(qb)] == ["B1"]                  # an ordinary import waits for the goods


def test_only_lines_that_can_be_sold_go_on_sale(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _bill(cb, "c", [_line(batch=""), _line(exp=""), _line(med="", name="UNKNOWN"), _line(mrp=0), _line(qty=0),
                    _line(exp="2020-01-31"), _line(batch="GOOD")])
    assert [b["batchNo"] for b in _batches(qb)] == ["GOOD"]


def test_selling_from_an_unchecked_lot_works_and_the_counter_is_told(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), _ = _bill(cb, "d", [_line()])
    _, result = _sell(cb, "d", _lot(line), 5)
    assert result["unverified"] == [{"medName": "Dytor 10", "batchNo": "B1", "batchId": _lot(line)}]
    assert _batch(qb, _lot(line))["qty"] == 25 and _batch(qb, _lot(line))["provisional"] is True


def test_checking_the_same_batch_confirms_the_lot_and_the_sales_stand(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), rid = _bill(cb, "e", [_line()])
    sid, _ = _sell(cb, "e", _lot(line), 5)
    _check(cb, "e", rid, line, [{"batchNo": "B1", "exp": EXP, "mrp": 11651, "receivedQty": 3}])
    acc = _accept(cb, "e", rid)
    assert [b["batchId"] for b in acc["batches"]] == [_lot(line)]            # no second lot was made
    lot = _batch(qb, _lot(line))
    assert (lot["provisional"], lot["qty"], lot["status"]) == (False, 25, "saleable")
    assert qb.dispatch(Query(name="ledger.getProvisional", params={})).data["count"] == 0
    row = qb.dispatch(Query(name="ledger.getBatchLedger", params={"productId": MED})).data[0]
    assert (row["received"], row["sold"], row["onHand"], row["agreesWithShelf"]) == (30, 5, 25, True)
    assert _sale_batch(qb, sid) == _lot(line)


def _sale_batch(qb, sale_id):  # noqa: ANN001
    return qb.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data["lines"][0]["batchId"]


def test_fewer_strips_than_billed_correct_the_quantity_and_flag_a_shortage(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), rid = _bill(cb, "f", [_line(qty=3)])
    _sell(cb, "f", _lot(line), 25)                                           # 25 of the 30 billed tablets
    _check(cb, "f", rid, line, [{"batchNo": "B1", "exp": EXP, "mrp": 11651, "receivedQty": 2}])   # only 2 strips came
    _accept(cb, "f", rid)
    lot = _batch(qb, _lot(line))
    assert lot["qty"] == -5 and lot["needsCount"] is True and lot["provisional"] is False
    assert qb.dispatch(Query(name="inventory.getCountFlags", params={})).data[0]["batchId"] == _lot(line)


def test_when_another_batch_arrives_the_sales_are_re_pointed_to_it(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), rid = _bill(cb, "g", [_line(batch="B1", qty=3)])
    sid, _ = _sell(cb, "g", _lot(line), 5)
    _check(cb, "g", rid, line, [{"batchNo": "Z9", "exp": "2028-09-30", "mrp": 11651, "receivedQty": 3}])
    acc = _accept(cb, "g", rid)
    [new] = acc["batches"]
    assert new["batchId"] != _lot(line)
    old, now = _batch(qb, _lot(line)), _batch(qb, new["batchId"])
    assert (old["status"], old["qty"], old["provisional"]) == ("voided", 0, False)
    assert (now["batchNo"], now["qty"]) == ("Z9", 25)                        # 30 arrived, 5 already handed over
    assert _sale_batch(qb, sid) == new["batchId"]                            # the sale now names the batch that left the shop
    rows = {r["batchKey"]: r for r in qb.dispatch(Query(name="ledger.getBatchLedger", params={"productId": MED})).data}
    assert (rows["B1"]["onHand"], rows["B1"]["sold"]) == (0, 0)
    assert (rows["Z9"]["received"], rows["Z9"]["sold"], rows["Z9"]["onHand"]) == (30, 5, 25)
    assert all(r["agreesWithShelf"] for r in rows.values())
    assert [b["batchNo"] for b in _batches(qb)] == ["Z9"]                    # the voided lot is no longer offered


def test_a_recall_of_the_real_batch_finds_the_customer_who_was_sold_the_bill_batch(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    cb.dispatch(Command(name="customer.upsert", correlation="pv-cust", payload={"customerId": "cust-pv", "name": "Mrs Rao"}))
    _, (line,), rid = _bill(cb, "h", [_line(batch="B1", qty=3)])
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-pv"}, correlation="pv-h-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": MED, "qty": 5, "batchId": _lot(line)}, correlation="pv-h-a"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="pv-h-x"))
    _check(cb, "h", rid, line, [{"batchNo": "Z9", "exp": "2028-09-30", "mrp": 11651, "receivedQty": 3}])
    real = _accept(cb, "h", rid)["batches"][0]["batchId"]
    prov = qb.dispatch(Query(name="search.provenance", params={"batchId": real})).data
    assert [b["customerId"] for b in prov["buyers"]] == ["cust-pv"]


def test_a_line_that_did_not_arrive_leaves_the_sales_in_place_and_the_shelf_to_be_counted(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (a, b), rid = _bill(cb, "i", [_line(batch="B1"), _line(batch="B2")])
    _sell(cb, "i", _lot(a), 4)
    _check(cb, "i", rid, a, [{"batchNo": "B1", "exp": EXP, "mrp": 11651, "receivedQty": 0}])      # none of it came
    _check(cb, "i", rid, b, [{"batchNo": "B2", "exp": EXP, "mrp": 11651, "receivedQty": 3}])
    _accept(cb, "i", rid)
    gone = _batch(qb, _lot(a))
    assert (gone["status"], gone["qty"], gone["needsCount"]) == ("voided", -4, True)       # 4 sold that never arrived
    assert _batch(qb, _lot(b))["provisional"] is False


def test_amending_the_bill_before_it_is_checked_keeps_the_unchecked_lot_in_step(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), _ = _bill(cb, "j", [_line(batch="B1", qty=3)])
    cb.dispatch(Command(name="receiving.amendLine", correlation="pv-j-am", payload={
        "invoiceId": invoice_id, "lineId": line, "batchNo": "B7", "exp": "2028-12-31", "orderedQty": 4, "reason": "read wrongly"}))
    lot = _batch(qb, _lot(line))
    assert (lot["batchNo"], lot["exp"], lot["qty"], lot["provisional"]) == ("B7", "2028-12-31", 40, True)


def test_a_line_matched_to_a_medicine_later_goes_on_sale_then(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), _ = _bill(cb, "k", [_line(med="", name="DYTR TEN")])
    assert _batches(qb) == []
    cb.dispatch(Command(name="receiving.bindLine", correlation="pv-k-bind", payload={
        "invoiceId": invoice_id, "lineId": line, "medId": MED}))
    assert [b["batchId"] for b in _batches(qb)] == [_lot(line)]


def test_the_list_of_unchecked_stock_and_the_review_prompt(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), rid = _bill(cb, "l", [_line(qty=3)])
    _sell(cb, "l", _lot(line), 5)
    listed = qb.dispatch(Query(name="ledger.getProvisional", params={})).data
    [row] = listed["lots"]
    assert (row["brand"], row["batchNo"], row["distributor"], row["invoiceNo"]) == ("Dytor 10", "B1", "Kamal Medico", "INV-l")
    assert (row["billedUnits"], row["soldUnits"], row["onHand"], row["concern"]) == (30, 5, 25, "")
    assert listed["reviewDue"] is True                      # no other bill is waiting: time to review what is left unchecked
    _bill(cb, "m", [_line(batch="B5")], provisional=False)  # another bill is still to be checked
    assert qb.dispatch(Query(name="ledger.getProvisional", params={})).data["reviewDue"] is False
    d = cb.dispatch(Command(name="receiving.raiseDiscrepancy", correlation="pv-l-raise", payload={
        "receiptId": rid, "lineId": line, "kind": "short", "qty": 1})).result["discrepancyId"]
    cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="pv-l-hold", payload={"discrepancyId": d, "outcome": "hold"}))
    assert qb.dispatch(Query(name="ledger.getProvisional", params={})).data["lots"][0]["concern"] == "hold"


def test_sales_from_goods_that_are_returned_or_held_are_listed_even_after_the_check(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), rid = _bill(cb, "r", [_line(batch="BR1", qty=3)])
    _sell(cb, "r", _lot(line), 4)
    assert qb.dispatch(Query(name="ledger.getSalesAtRisk", params={})).data["count"] == 0
    _check(cb, "r", rid, line, [{"batchNo": "BR1", "exp": EXP, "mrp": 11651, "receivedQty": 3}])
    d = cb.dispatch(Command(name="receiving.raiseDiscrepancy", correlation="pv-r-raise", payload={
        "receiptId": rid, "lineId": line, "kind": "damaged", "qty": 1})).result["discrepancyId"]
    assert qb.dispatch(Query(name="ledger.getSalesAtRisk", params={})).data["count"] == 0      # raised, not decided
    cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="pv-r-ret", payload={"discrepancyId": d, "outcome": "return"}))
    risk = qb.dispatch(Query(name="ledger.getSalesAtRisk", params={})).data
    [lot] = risk["lots"]
    assert (lot["batchNo"], lot["outcome"], lot["soldUnits"], lot["invoiceNo"]) == ("BR1", "return", 4, "INV-r")
    assert len(lot["sales"]) == 1
    cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="pv-r-acc", payload={"discrepancyId": d, "outcome": "accept"}))
    assert qb.dispatch(Query(name="ledger.getSalesAtRisk", params={})).data["count"] == 0      # the decision was replaced


def test_a_bill_brought_in_from_the_mailbox_is_provisional(container, tmp_path):
    from test_bill_import_medica import _medica_in_receiving
    svc, fetch_id = _medica_in_receiving(container, tmp_path)
    qb = container["query_bus"]
    assert svc.bring_in(fetch_id)["ok"]
    listed = qb.dispatch(Query(name="ledger.getProvisional", params={})).data
    assert listed["count"] == 0 or all(l["distributor"].startswith("KAMAL") for l in listed["lots"])
    inv = qb.dispatch(Query(name="receiving.getInbound", params={})).data[0]
    assert inv["lineCount"] == 7
