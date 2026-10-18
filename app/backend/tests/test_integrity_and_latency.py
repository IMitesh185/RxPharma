"""Start-up stays fast as the shop's history grows, without giving up fail-closed;
and the counter's speed is watched against its budget."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import ErrorCode, InfraError
from rxpharma.kernel.event_store import EventRow
from rxpharma.kernel.metrics import LatencyTracker


def _bad_row(event_id: str, hlc: str) -> EventRow:
    return EventRow(event_id=event_id, aggregate="t", aggregate_id=event_id, seq=1, type="E",
                    payload="{}", hlc=hlc, wall="0", correlation="c", schema_ver=1, checksum="WRONG")


def test_start_up_checks_only_what_was_written_since_last_time(container):
    guard, cb = container["integrity"], container["command_bus"]
    cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-1"))
    cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-2"))
    assert guard.verify_new() == 2
    assert guard.verify_new() == 0                    # nothing new since the last check
    cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-3"))
    assert guard.verify_new() == 1


def test_a_tampered_new_event_stops_start_up_and_every_write(container):
    guard, db, cb = container["integrity"], container["db"], container["command_bus"]
    with db.begin() as s:
        s.add(_bad_row("bad-new", "9999999999999.000000.zz"))
    with pytest.raises(InfraError) as e:
        guard.verify_new()
    assert e.value.code == ErrorCode.INTEGRITY_FAILURE
    with pytest.raises(InfraError) as e2:
        cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-blocked"))
    assert e2.value.code == ErrorCode.INTEGRITY_FAILURE


def test_the_background_check_catches_tampering_with_old_history(container):
    """The start-up check skips what it verified before; the full background check
    does not, and stops writes the moment it finds a mismatch."""
    guard, db, cb, qb = container["integrity"], container["db"], container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-old-1"))
    guard.verify_new()
    with db.begin() as s:
        s.add(_bad_row("bad-old", "0000000000000.000000.aa"))   # sorts before the checkpoint
    assert guard.verify_new() == 0
    with pytest.raises(InfraError):
        guard.verify_all()

    with pytest.raises(InfraError) as e:
        cb.dispatch(Command(name="sale.start", payload={}, correlation="ig-old-2"))
    assert e.value.code == ErrorCode.INTEGRITY_FAILURE
    notes = qb.dispatch(Query(name="notifications.list", params={})).data
    assert notes[0]["id"] == "integrity-failed" and notes[0]["severity"] == "critical"


def test_counter_actions_are_timed_and_mark_the_counter_busy(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    cb.dispatch(Command(name="sale.start", payload={}, correlation="lat-1"))
    snap = qb.dispatch(Query(name="system.getLatency", params={})).data
    assert snap["counterBusy"] is True
    assert snap["commands"]["sale.start"]["count"] == 1
    assert snap["counterP95Ms"] is None                     # too few timings to judge yet


def test_the_owner_is_told_when_the_counter_is_slow(seeded):
    tracker: LatencyTracker = seeded["latency"]
    for _ in range(30):
        tracker.record("sale.addLine", 400.0)
    notes = seeded["query_bus"].dispatch(Query(name="notifications.list", params={})).data
    slow = next(n for n in notes if n["id"] == "counter-slow")
    assert slow["severity"] == "warning" and "400 ms" in slow["title"]


def test_a_quiet_counter_is_not_busy():
    now = [100.0]
    tracker = LatencyTracker(clock=lambda: now[0])
    tracker.record("sale.start", 10.0)
    assert tracker.counter_busy()
    now[0] += 60
    assert not tracker.counter_busy()
    tracker.record("receiving.verifyLine", 10.0)          # receiving work is not the counter
    assert not tracker.counter_busy()
