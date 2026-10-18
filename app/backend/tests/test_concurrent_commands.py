"""Several devices write at once.

With phones and other PCs sending commands, the backend runs commands on parallel
threads. Every command must land exactly once, and every read model must see every
committed event: a sale settled at one counter while another counter is also selling
must still take its strips off the shelf.
"""
from __future__ import annotations

import threading

from sqlalchemy import func, select

from rxpharma.contexts.billing.projectors import SaleRow
from rxpharma.contexts.inventory.projectors import HoldingRow
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import ErrorCode, InfraError
from rxpharma.kernel.event_store import EventStore


def _sell_from_threads(seeded, threads: int, sales_each: int) -> tuple[list[str], list[str]]:
    cb = seeded["command_bus"]
    sale_ids: list[str] = []
    errors: list[str] = []
    lock = threading.Lock()
    start = threading.Barrier(threads)

    def sell(t: int) -> None:
        start.wait()
        for i in range(sales_each):
            try:
                sid = cb.dispatch(Command(name="sale.start", payload={},
                                          correlation=f"par-{t}-{i}-start")).result["saleId"]
                cb.dispatch(Command(name="sale.addLine", payload={
                    "saleId": sid, "medId": "prod-dolo", "qty": 1, "batchId": "batch-dolo-b",
                }, correlation=f"par-{t}-{i}-add"))
                cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"},
                                    correlation=f"par-{t}-{i}-settle"))
                with lock:
                    sale_ids.append(sid)
            except Exception as exc:  # noqa: BLE001 - the assertion reports every failure
                with lock:
                    errors.append(repr(exc))

    workers = [threading.Thread(target=sell, args=(t,)) for t in range(threads)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    return sale_ids, errors


def test_parallel_sales_all_land_and_every_sale_reaches_stock(seeded):
    threads, sales_each = 6, 5
    sale_ids, errors = _sell_from_threads(seeded, threads, sales_each)

    assert errors == []
    assert len(sale_ids) == threads * sales_each

    qb = seeded["query_bus"]
    for sid in sale_ids:
        assert qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["status"] == "settled"

    with seeded["db"].session() as s:
        decrements = [e for e in EventStore.stream(s, "batchlot", "batch-dolo-b") if e.type == "StockDecremented"]
        holding = s.get(HoldingRow, "batch-dolo-b")
        settled_rows = s.scalar(select(func.count()).select_from(SaleRow).where(
            SaleRow.sale_id.in_(sale_ids), SaleRow.status == "settled"))
    assert len(decrements) == threads * sales_each           # every sale took its strip once
    assert holding.qty == 200 - threads * sales_each           # and the shelf saw every one
    assert settled_rows == threads * sales_each                # and so did the counter board


def test_a_conflicting_write_is_retried_not_reported(seeded, monkeypatch):
    """Two devices writing the same record at the same instant: the loser is run
    again on fresh state instead of showing the person an error."""
    es = seeded["event_store"]
    real_append = es.append
    calls = {"n": 0}

    def flaky_append(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise InfraError(ErrorCode.AGGREGATE_CONFLICT, "simulated clash", retriable=True)
        return real_append(*args, **kwargs)

    monkeypatch.setattr(es, "append", flaky_append)
    r = seeded["command_bus"].dispatch(Command(name="sale.start", payload={}, correlation="retry-1"))
    assert r.result["saleId"] and calls["n"] == 2
