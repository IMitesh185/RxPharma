"""The same batch number received on two bills (P4): one batch at the counter, several lots in the books."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query

MED = "prod-two-bills"
EXP = "2028-04-30"


def _catalogue(cb):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="tb-cat", payload={
        "productId": MED, "brand": "Dytor 10", "molecule": "torsemide", "strength": "10mg", "form": "tablet", "pack": "10s"}))


def _receive(cb, tag, batch, packs, exp=EXP):  # noqa: ANN001
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"tb-{tag}-imp", payload={
        "distributor": f"Dist {tag}", "invoiceNo": f"INV-{tag}", "date": "2026-10-12",
        "lines": [{"medId": MED, "medName": "Dytor 10", "orderedQty": packs, "batchNo": batch, "exp": exp, "mrp": 11651, "rate": 8877}]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"tb-{tag}-open",
                              payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", correlation=f"tb-{tag}-ver", payload={
        "receiptId": rid, "lineId": imp.result["lineIds"][0], "batchNo": batch, "exp": exp, "mrp": 11651, "receivedQty": packs}))
    return cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"tb-{tag}-acc", payload={"receiptId": rid})).result["batches"][0]["batchId"]


def _held(qb, **p):  # noqa: ANN001
    return qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": MED, **p})).data


def test_the_same_batch_from_two_bills_is_one_row_in_the_picker(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    first = _receive(cb, "a", "AB-123", 3, exp="2028-04-30")
    second = _receive(cb, "b", "AB123", 2, exp="2028-06-30")
    other = _receive(cb, "c", "ZZ-9", 1)
    assert sorted(b["batchNo"] for b in _held(qb)) == ["AB-123", "AB123", "ZZ-9"]                # three lots, as before
    merged = _held(qb, merge=True)
    assert sorted(b["batchNo"] for b in merged) == ["AB-123", "ZZ-9"]                            # two batches
    row = next(b for b in merged if b["batchNo"].replace("-", "") == "AB123")
    assert (row["qty"], row["batchId"], row["exp"]) == (50, first, "2028-04-30")        # 5 strips of 10, earliest lot first
    assert [l["batchId"] for l in row["lots"]] == [first, second]
    assert next(b for b in merged if b["batchId"] == other)["qty"] == 10


def test_a_quantity_is_drawn_from_the_earliest_lot_and_spills_into_the_next(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    first = _receive(cb, "a", "AB-123", 3, exp="2028-04-30")        # 30 tablets
    second = _receive(cb, "b", "AB123", 2, exp="2028-06-30")        # 20 tablets
    ask = lambda qty: qb.dispatch(Query(name="inventory.allocateBatch", params={"batchId": first, "qty": qty})).data   # noqa: E731
    assert ask(12) == {"parts": [{"batchId": first, "qty": 12, "provisional": False}], "short": 0, "batchNo": "AB-123"}
    spilled = ask(40)
    assert [(p["batchId"], p["qty"]) for p in spilled["parts"]] == [(first, 30), (second, 10)] and spilled["short"] == 0
    over = ask(60)                                                       # more than both hold: nothing is refused, the rest is said
    assert [(p["batchId"], p["qty"]) for p in over["parts"]] == [(first, 30), (second, 20)] and over["short"] == 10
    assert qb.dispatch(Query(name="inventory.allocateBatch", params={"batchId": "no-such", "qty": 5})).data is None


def test_a_spoken_batch_that_is_in_two_lots_is_one_answer_not_a_question(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    first = _receive(cb, "a", "AB-1142", 3, exp="2028-04-30")
    _receive(cb, "b", "AB1142", 2, exp="2028-06-30")
    found = qb.dispatch(Query(name="inventory.matchSpokenBatch", params={"medId": MED, "heard": "eleven forty two"})).data
    assert (found["reason"], found["batchId"]) == ("unique", first)


def test_two_different_batches_that_both_end_in_what_was_said_are_still_a_question(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _receive(cb, "a", "AB-1142", 3)
    _receive(cb, "b", "CD-1142", 2)
    found = qb.dispatch(Query(name="inventory.matchSpokenBatch", params={"medId": MED, "heard": "eleven forty two"})).data
    assert found["reason"] == "ambiguous" and found["batchId"] is None
