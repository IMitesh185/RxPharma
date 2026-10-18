"""Receiving without the camera: the distributor's bill is the expected list, the pharmacist
checks it against the goods by eye, changes what differs and marks it checked."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode

EXP = "2028-04-30"


def _catalogue(cb, med="prod-bc", brand="Dytor 10", pack="15s"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"bc-cat-{med}", payload={
        "productId": med, "brand": brand, "molecule": "torsemide", "strength": "10mg", "form": "tablet", "pack": pack}))
    return med


def _line(med="prod-bc", name="Dytor 10", qty=3, free=0, batch="B1", exp=EXP, mrp=11651, rate=8877, taxable=0):
    return {"medId": med, "medName": name, "orderedQty": qty, "freeQty": free, "batchNo": batch, "exp": exp,
            "mrp": mrp, "rate": rate, "taxable": taxable}


def _bill(cb, tag, lines, distributor="Kamal Medico"):  # noqa: ANN001
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"bc-{tag}-imp", payload={
        "distributor": distributor, "invoiceNo": f"INV-{tag}", "date": "2026-10-12", "lines": lines}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"bc-{tag}-open",
                              payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
    return imp.result["invoiceId"], imp.result["lineIds"], rid


def test_verify_all_takes_every_line_as_billed_including_free_goods(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, lines, rid = _bill(cb, "a", [_line(qty=3, free=1, batch="B1"), _line(qty=2, batch="B2")])
    r = cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-a-all", payload={"receiptId": rid}))
    assert r.result["verified"] == lines and r.result["skipped"] == []
    acc = cb.dispatch(Command(name="receiving.acceptGoods", correlation="bc-a-acc", payload={"receiptId": rid})).result
    assert sorted(b["packs"] for b in acc["batches"]) == [2, 4]            # 3 billed + 1 free, and 2
    assert sorted(b["qty"] for b in acc["batches"]) == [30, 60]            # tablets: 15 to a strip


def test_a_line_that_cannot_be_taken_as_billed_is_left_for_a_person_and_says_why(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (ok, no_batch, unknown), rid = _bill(cb, "b", [
        _line(batch="B1"), _line(batch=""), _line(med="", name="SOME NEW BRAND", batch="B3")])
    r = cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-b-all", payload={"receiptId": rid})).result
    assert r["verified"] == [ok]
    assert {s["lineId"]: s["reason"] for s in r["skipped"]} == {
        no_batch: "the bill has no batch number", unknown: "not matched to a medicine yet"}
    with pytest.raises(DomainRejection) as e:                              # nothing reaches stock until every line is said for
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="bc-b-acc", payload={"receiptId": rid}))
    assert e.value.code == ErrorCode.LINE_NOT_VERIFIED
    # the person fixes the two lines, then checks the rest in one go
    cb.dispatch(Command(name="receiving.amendLine", correlation="bc-b-am", payload={
        "invoiceId": invoice_id, "lineId": no_batch, "batchNo": "B2", "reason": "batch number is on the strip"}))
    cb.dispatch(Command(name="receiving.bindLine", correlation="bc-b-bind",
                        payload={"invoiceId": invoice_id, "lineId": unknown, "medId": "prod-bc"}))
    again = cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-b-all2", payload={"receiptId": rid})).result
    assert sorted(again["verified"]) == sorted([no_batch, unknown]) and again["skipped"] == []
    assert cb.dispatch(Command(name="receiving.acceptGoods", correlation="bc-b-acc2", payload={"receiptId": rid})).ok


def test_lines_already_checked_by_hand_are_not_overwritten(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (first, second), rid = _bill(cb, "c", [_line(batch="B1", qty=3), _line(batch="B2", qty=3)])
    cb.dispatch(Command(name="receiving.verifyLine", correlation="bc-c-ver", payload={
        "receiptId": rid, "lineId": first, "batchNo": "B1", "exp": EXP, "mrp": 11651, "receivedQty": 2}))   # one short
    r = cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-c-all", payload={"receiptId": rid})).result
    assert r["verified"] == [second]
    receipt = qb.dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data
    assert {l["lineId"]: l["receivedQty"] for l in receipt["invoice"]["lines"]} == {first: 2, second: 3}


def test_an_amendment_keeps_what_the_bill_said_who_changed_it_and_why(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), rid = _bill(cb, "d", [_line(qty=3, rate=8877, taxable=17000, batch="B1")])
    cb.dispatch(Command(name="receiving.amendLine", correlation="bc-d-am", actor="mitesh", payload={
        "invoiceId": invoice_id, "lineId": line, "rate": 8000, "taxable": 15000, "reason": "scheme not applied on the bill"}))
    [am] = qb.dispatch(Query(name="receiving.getAmendments", params={"invoiceId": invoice_id})).data
    assert am["original"] == {"rate": 8877, "taxable": 17000} and am["actual"] == {"rate": 8000, "taxable": 15000}
    assert (am["reason"], am["by"], am["noteRaised"]) == ("scheme not applied on the bill", "mitesh", False)
    cb.dispatch(Command(name="receiving.markAmendmentNote", correlation="bc-d-note", payload={
        "invoiceId": invoice_id, "amendmentId": am["amendmentId"]}))
    assert qb.dispatch(Query(name="receiving.getAmendments", params={"invoiceId": invoice_id})).data[0]["noteRaised"] is True
    cb.dispatch(Command(name="receiving.markAmendmentNote", correlation="bc-d-note2", payload={
        "invoiceId": invoice_id, "amendmentId": am["amendmentId"], "raised": False}))
    assert qb.dispatch(Query(name="receiving.getAmendments", params={"invoiceId": invoice_id})).data[0]["noteRaised"] is False
    assert am["amountChange"] == (8000 - 8877) * 3 and am["taxableChange"] == -2000
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    assert inv["lines"][0]["rate"] == 8000 and inv["amount"] == 8000 * 3           # the bill's value follows its lines


def test_cost_follows_an_amendment(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), rid = _bill(cb, "e", [_line(qty=3, taxable=6600, batch="B1")])
    cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-e-all", payload={"receiptId": rid}))
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="bc-e-acc", payload={"receiptId": rid}))
    cost = lambda: qb.dispatch(Query(name="ledger.getBatchLedger", params={"productId": "prod-bc"})).data[0]["costPerPack"]  # noqa: E731
    assert cost() == 2200
    cb.dispatch(Command(name="receiving.amendLine", correlation="bc-e-am", payload={
        "invoiceId": invoice_id, "lineId": line, "taxable": 5700, "reason": "cash discount missed"}))      # still allowed in stock
    assert cost() == 1900


def test_once_in_stock_only_price_fields_can_still_be_corrected(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), rid = _bill(cb, "f", [_line(qty=3, batch="B1")])
    cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="bc-f-all", payload={"receiptId": rid}))
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="bc-f-acc", payload={"receiptId": rid}))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.amendLine", correlation="bc-f-am", payload={
            "invoiceId": invoice_id, "lineId": line, "orderedQty": 5, "reason": "typo"}))
    assert e.value.code == ErrorCode.ILLEGAL_TRANSITION


def test_an_amendment_that_changes_nothing_or_names_nothing_is_refused(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    invoice_id, (line,), _ = _bill(cb, "g", [_line(qty=3, batch="B1")])
    for payload in ({"invoiceId": invoice_id, "lineId": line, "reason": "x"},                          # nothing given
                    {"invoiceId": invoice_id, "lineId": line, "orderedQty": 3, "reason": "x"},          # already says that
                    {"invoiceId": invoice_id, "lineId": line, "exp": "04/28", "reason": "x"}):         # not a date
        with pytest.raises(DomainRejection):
            cb.dispatch(Command(name="receiving.amendLine", correlation=f"bc-g-{len(payload)}-{payload.get('orderedQty', 0)}"
                                                                             f"-{payload.get('exp', '')}", payload=payload))
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="receiving.amendLine", correlation="bc-g-nol", payload={
            "invoiceId": invoice_id, "lineId": "ghost", "orderedQty": 4, "reason": "x"}))


def test_the_pharmacists_decision_on_a_discrepancy_is_recorded_not_imposed(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _, (line,), rid = _bill(cb, "h", [_line(qty=3, batch="B1")])
    d = cb.dispatch(Command(name="receiving.raiseDiscrepancy", correlation="bc-h-raise", payload={
        "receiptId": rid, "lineId": line, "kind": "short", "qty": 1})).result["discrepancyId"]
    get = lambda: qb.dispatch(Query(name="receiving.getDiscrepancies", params={"receiptId": rid})).data[0]  # noqa: E731
    assert (get()["status"], get()["outcome"]) == ("raised", "")
    cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="bc-h-d1", payload={
        "discrepancyId": d, "outcome": "hold", "note": "waiting for the distributor"}))
    assert (get()["status"], get()["outcome"], get()["outcomeNote"]) == ("raised", "hold", "waiting for the distributor")
    cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="bc-h-d2", payload={
        "discrepancyId": d, "outcome": "accept"}))                         # deciding again replaces the earlier decision
    assert (get()["status"], get()["outcome"]) == ("resolved", "accept")
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="receiving.decideDiscrepancy", correlation="bc-h-d3", payload={
            "discrepancyId": "ghost", "outcome": "return"}))
