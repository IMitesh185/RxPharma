"""M3 — Opening / Closing / Cash / Cold-chain (W1/W10). Proves: opening is gated
on cold-chain integrity (O-2); a silent sensor is honest "no record"; the opening
float starts blank and the close variance derives from a real count (O-10); the
expiry sweep transitions lots Saleable->ShortDated->Expired (idempotent) and FEFO
skips expired lots; a dated readiness receipt is filed at open and close."""
from __future__ import annotations

import pytest

from rxpharma.contexts.inventory.sweep import ExpirySweepService
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


# --- Cold-chain open-gate (O-2) ------------------------------------------------

def test_open_blocked_by_excursion_then_unblocked(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    cb.dispatch(Command(name="coldchain.recordReading", payload={"tempC": 14.0}, correlation="c-exc"))
    assert qb.dispatch(Query(name="inventory.getColdState", params={})).data["state"] == "excursion"

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="shop.open", payload={}, correlation="c-open1"))
    assert e.value.code == ErrorCode.OPEN_BLOCKED

    cb.dispatch(Command(name="coldchain.disposition",
                        payload={"disposition": "disposed", "note": "discarded"}, correlation="c-disp"))
    assert qb.dispatch(Query(name="inventory.getColdState", params={})).data["state"] == "intact"
    assert cb.dispatch(Command(name="shop.open", payload={}, correlation="c-open2")).result["date"]


def test_silent_sensor_is_honest_no_record(seeded):
    cb, qb, clock = seeded["command_bus"], seeded["query_bus"], seeded["clock"]
    cold = qb.dispatch(Query(name="inventory.getColdState", params={})).data
    assert cold["hasRecord"] is False and cold["state"] == "intact"

    date = clock.wall_iso()[:10]
    cb.dispatch(Command(name="shop.open", payload={}, correlation="s-open"))
    status = qb.dispatch(Query(name="readiness.status", params={"date": date})).data
    open_receipt = next(r for r in status["receipts"] if r["kind"] == "open")
    assert open_receipt["coldHasRecord"] is False
    assert "no overnight" in open_receipt["coldNote"]


def test_in_range_reading_keeps_intact(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    cb.dispatch(Command(name="coldchain.recordReading", payload={"tempC": 5.0}, correlation="ir"))
    cold = qb.dispatch(Query(name="inventory.getColdState", params={})).data
    assert cold["state"] == "intact" and cold["hasRecord"] is True and cold["lastReading"]["inRange"] is True


# --- Cash reconciliation (O-10) ------------------------------------------------

def test_open_float_blank_and_variance_from_count(seeded):
    cb, qb, clock = seeded["command_bus"], seeded["query_bus"], seeded["clock"]
    date = clock.wall_iso()[:10]

    cb.dispatch(Command(name="shop.open", payload={}, correlation="d-open"))
    recon = qb.dispatch(Query(name="cash.getReconciliation", params={"date": date})).data
    assert recon["status"] == "opened" and recon["floatAmount"] == 0  # blank float (O-10)

    cb.dispatch(Command(name="cash.setFloat", payload={"date": date, "amount": 200000}, correlation="d-float"))
    for corr in ("s1", "s2"):
        sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"{corr}-start")).result["saleId"]
        cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1},
                            correlation=f"{corr}-add"))
        cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"{corr}-settle"))

    recon = qb.dispatch(Query(name="cash.getReconciliation", params={"date": date})).data
    assert recon["takings"] == 2 * 305  # two Dolo tablets (per-tablet = 3050 / 10)

    cb.dispatch(Command(name="cash.count", payload={"date": date, "amount": 200000 + 610 + 100}, correlation="d-count"))
    r = cb.dispatch(Command(name="cash.reconcile", payload={"date": date}, correlation="d-recon"))
    assert r.result["variance"] == 100  # drawer over by ₹1 vs float + takings

    cb.dispatch(Command(name="shop.close", payload={"date": date}, correlation="d-close"))
    status = qb.dispatch(Query(name="readiness.status", params={"date": date})).data
    assert status["dayState"] == "closed"
    assert status["reconciliation"]["variance"] == 100
    assert {r["kind"] for r in status["receipts"]} == {"open", "close"}


def test_close_requires_reconcile(seeded):
    cb, clock = seeded["command_bus"], seeded["clock"]
    date = clock.wall_iso()[:10]
    cb.dispatch(Command(name="shop.open", payload={}, correlation="cr-open"))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="shop.close", payload={"date": date}, correlation="cr-close"))
    assert e.value.code == ErrorCode.NOT_RECONCILED


# --- Expiry sweep (INV-13) -----------------------------------------------------

def test_expiry_sweep_transitions_and_is_idempotent(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    svc = ExpirySweepService(cb, qb, seeded["clock"])

    # As of 2026-10-15: dolo-a (exp 2026-05-31) is expired; alprax (2026-12-31) is
    # within 90 days -> short-dated; dolo-b (2027-01-31) is still plainly saleable.
    r1 = svc.sweep_once(today="2026-10-15")
    assert r1 == {"expired": 1, "shortDated": 1}

    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["status"] == "expired"
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-alprax"})).data["status"] == "short_dated"

    # FEFO skips the expired lot and dispenses the next; short-dated is still dispensable
    assert qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-dolo"})).data["batchId"] == "batch-dolo-b"
    assert qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-alprax"})).data["batchId"] == "batch-alprax"

    r2 = svc.sweep_once(today="2026-10-15")
    assert r2 == {"expired": 0, "shortDated": 0}  # idempotent
