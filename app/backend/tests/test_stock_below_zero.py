"""Two counters sell the last strip at once.

Both sales stand - the strips were handed over - so the record goes below zero and
asks for the shelf to be counted, instead of quietly stopping at zero and hiding
that more was sold than the record held.
"""
from __future__ import annotations

from sqlalchemy import update

from rxpharma.contexts.inventory.projectors import HoldingRow
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.kernel.projection import CheckpointRow


def _sell(cb, corr: str, batch_id: str, qty: int) -> None:  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"{corr}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", correlation=f"{corr}-a", payload={
        "saleId": sid, "medId": "prod-dolo", "qty": qty, "batchId": batch_id}))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"{corr}-x"))


def test_selling_more_than_the_record_held_asks_for_a_count(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "over-1", "batch-dolo-b", 120)
    _sell(cb, "over-2", "batch-dolo-b", 81)          # 201 sold from a record of 200

    batch = qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-b"})).data
    assert batch["qty"] == -1 and batch["needsCount"] is True

    flags = qb.dispatch(Query(name="inventory.getCountFlags", params={})).data
    assert [(f["batchId"], f["qty"], f["batchNo"]) for f in flags] == [("batch-dolo-b", -1, "DL650-2411")]

    notes = qb.dispatch(Query(name="notifications.list", params={})).data
    note = next(n for n in notes if n["id"] == "count-shelf")
    assert note["severity"] == "warning" and "DL650-2411" in note["title"]

    # the short batch is never offered for sale
    fefo = qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-dolo"})).data
    assert fefo is None or fefo["batchId"] != "batch-dolo-b"


def test_a_batch_the_record_thinks_is_finished_can_still_be_offered_and_sold(seeded):
    """A strip is in the pharmacist's hand whose batch the record says is empty. Nothing is
    enforced at the counter: the batch can be shown, the sale goes through, the shelf is flagged."""
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "empty-1", "batch-dolo-b", 200)                     # the record now shows none
    held = lambda **p: qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": "prod-dolo", **p})).data  # noqa: E731
    assert "batch-dolo-b" not in [b["batchId"] for b in held()]                     # not in the usual list
    shown = {b["batchId"]: b for b in held(includeEmpty=True)}
    assert shown["batch-dolo-b"]["empty"] is True and shown["batch-dolo-b"]["qty"] == 0
    assert all(b["empty"] is False for b in held())
    found = qb.dispatch(Query(name="inventory.matchSpokenBatch", params={
        "medId": "prod-dolo", "heard": "two four one one", "includeEmpty": True})).data
    assert found["batchId"] == "batch-dolo-b"
    plain = qb.dispatch(Query(name="inventory.matchSpokenBatch", params={"medId": "prod-dolo", "heard": "two four one one"})).data
    assert plain["batchId"] is None
    _sell(cb, "empty-2", "batch-dolo-b", 1)                                          # sold anyway
    batch = qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-b"})).data
    assert batch["qty"] == -1 and batch["needsCount"] is True


def test_counting_the_shelf_clears_the_flag(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "cnt-1", "batch-dolo-b", 201)
    cb.dispatch(Command(name="inventory.adjust", correlation="cnt-adj",
                        payload={"batchId": "batch-dolo-b", "delta": 1, "reason": "shelf counted: 0 left"}))
    assert qb.dispatch(Query(name="inventory.getCountFlags", params={})).data == []
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-b"})).data["qty"] == 0


def test_a_read_model_with_new_rules_is_refolded_at_start_up(seeded):
    """Stock written by the old rule (floored at zero) is rebuilt from every sale
    when the backend starts with the new rule."""
    cb, db, proj = seeded["command_bus"], seeded["db"], seeded["projections"]
    _sell(cb, "fold-1", "batch-dolo-b", 201)
    with db.begin() as s:   # what an older build would have stored
        s.execute(update(HoldingRow).where(HoldingRow.batch_id == "batch-dolo-b").values(qty=0))
        s.execute(update(CheckpointRow).where(CheckpointRow.projection == "inv_holdings").values(version=1))

    assert proj.rebuild_outdated(db) == ["inv_holdings"]
    with db.session() as s:
        assert s.get(HoldingRow, "batch-dolo-b").qty == -1
        assert s.get(CheckpointRow, "inv_holdings").version == next(p for p in proj.projectors if p.name == "inv_holdings").version
    assert proj.rebuild_outdated(db) == []                  # once only
