"""M1 tail — the bill-print outbox (DP-14). Settling enqueues a print job
POST-COMMIT (never inside the four-knots tx); a drain worker prints it off the
command path; a down printer retries then fails without ever losing the bill or
blocking the counter. Notifications surface what is waiting."""
from __future__ import annotations

from rxpharma.contexts.printing.adapters import FilePrinter
from rxpharma.contexts.printing.service import PrintService
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.kernel.event_store import EventStore
from rxpharma.kernel.ports import StubDocumentPrinter


def _sell(cb, tag: str, method: str = "cash") -> str:
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"{tag}-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1}, correlation=f"{tag}-add"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": method}, correlation=f"{tag}-settle"))
    return sid


def test_settle_enqueues_job_but_settle_stays_four_knots(seeded):
    """The bill is queued post-commit; the settle transaction itself contains only
    the four knots (no print event pollutes the log)."""
    cb, qb, db = seeded["command_bus"], seeded["query_bus"], seeded["db"]
    sid = _sell(cb, "p")

    jobs = qb.dispatch(Query(name="printing.getJobs", params={})).data
    assert len(jobs) == 1
    assert jobs[0]["saleId"] == sid
    assert jobs[0]["status"] == "queued"
    assert jobs[0]["attempts"] == 0

    with db.session() as s:
        types = [e.type for e in EventStore.all_ordered(s)]
    assert "SaleSettled" in types
    assert "BillPrinted" not in types and "BillPrintQueued" not in types  # outbox is read-model, not events


def test_drain_prints_the_job(seeded, tmp_path):
    cb, qb, db = seeded["command_bus"], seeded["query_bus"], seeded["db"]
    _sell(cb, "d")
    svc = PrintService(db, FilePrinter(str(tmp_path / "prn")))

    assert svc.drain_once() == 1
    jobs = qb.dispatch(Query(name="printing.getJobs", params={})).data
    assert jobs[0]["status"] == "printed"
    assert jobs[0]["attempts"] == 1
    assert svc.drain_once() == 0  # nothing left queued

    artifacts = list((tmp_path / "prn").glob("*.txt"))
    assert len(artifacts) == 1  # a real bill artifact was produced


def test_paid_sale_is_reported_and_queued_for_print(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = _sell(cb, "paid", method="paid")

    sale = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert sale["status"] == "settled"
    assert sale["method"] == "paid"

    jobs = qb.dispatch(Query(name="printing.getJobs", params={})).data
    assert len(jobs) == 1
    assert jobs[0]["saleId"] == sid
    assert jobs[0]["method"] == "paid"

    book = qb.dispatch(Query(name="report.dayBook", params={})).data
    assert book["byMethod"]["paid"] == sale["total"]


def test_settle_idempotent_no_duplicate_job(seeded):
    """A retried settle (same correlation) is a replay — it must not enqueue a
    second bill."""
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="ip-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1}, correlation="ip-add"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="ip-settle"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="ip-settle"))  # retry

    jobs = qb.dispatch(Query(name="printing.getJobs", params={})).data
    assert len(jobs) == 1


def test_printer_down_retries_then_fails_without_losing_bill(seeded):
    cb, qb, db = seeded["command_bus"], seeded["query_bus"], seeded["db"]
    _sell(cb, "dn")
    svc = PrintService(db, StubDocumentPrinter())  # enqueue() -> False (device down)

    for _ in range(5):
        assert svc.drain_once() == 0  # never prints while down

    jobs = qb.dispatch(Query(name="printing.getJobs", params={})).data
    assert jobs[0]["status"] == "failed"
    assert jobs[0]["attempts"] == 5  # the bill is not lost — it is a surfaced failure


def test_notifications_surface_print_queue_and_parked(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "n")  # a queued bill

    sid2 = cb.dispatch(Command(name="sale.start", payload={}, correlation="n2-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid2, "medId": "prod-dolo", "qty": 1}, correlation="n2-add"))
    cb.dispatch(Command(name="sale.park", payload={"saleId": sid2}, correlation="n2-park"))

    notes = qb.dispatch(Query(name="notifications.list", params={})).data
    ids = {n["id"] for n in notes}
    assert "print-queued" in ids
    assert "parked" in ids
