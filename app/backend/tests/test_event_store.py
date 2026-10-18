from __future__ import annotations

import pytest
from sqlalchemy import text

from rxpharma.contracts.errors import ErrorCode, InfraError
from rxpharma.kernel.event_store import EventRow, EventStore, NewEvent, verify_integrity


def test_append_assigns_sequential_seq(container):
    db, es = container["db"], container["event_store"]
    with db.begin() as s:
        rows = es.append(
            s,
            [NewEvent("t", "a", "E", {"n": 1}), NewEvent("t", "a", "E", {"n": 2})],
            correlation="c1",
        )
    assert [r.seq for r in rows] == [1, 2]
    with db.session() as s:
        assert len(EventStore.stream(s, "t", "a")) == 2


def test_update_is_blocked(container):
    db, es = container["db"], container["event_store"]
    with db.begin() as s:
        es.append(s, [NewEvent("t", "a", "E", {})], correlation="c1")
    with pytest.raises(Exception):
        with db.begin() as s:
            s.execute(text("UPDATE sys_event_store SET type='X'"))


def test_delete_is_blocked(container):
    db, es = container["db"], container["event_store"]
    with db.begin() as s:
        es.append(s, [NewEvent("t", "a", "E", {})], correlation="c1")
    with pytest.raises(Exception):
        with db.begin() as s:
            s.execute(text("DELETE FROM sys_event_store"))


def test_unique_seq_constraint(container):
    db, es = container["db"], container["event_store"]
    with db.begin() as s:
        es.append(s, [NewEvent("t", "a", "E", {})], correlation="c1")
    with pytest.raises(Exception):
        with db.begin() as s:
            s.add(EventRow(
                event_id="dup", aggregate="t", aggregate_id="a", seq=1, type="E",
                payload="{}", hlc="0", wall="0", correlation="c2", schema_ver=1, checksum="z",
            ))


def test_integrity_detects_tamper(container):
    db = container["db"]
    with db.begin() as s:  # INSERT is allowed; a wrong checksum must be caught
        s.add(EventRow(
            event_id="bad", aggregate="t", aggregate_id="a", seq=1, type="E",
            payload="{}", hlc="0", wall="0", correlation="c", schema_ver=1, checksum="WRONG",
        ))
    with pytest.raises(InfraError) as ei:
        with db.session() as s:
            verify_integrity(s)
    assert ei.value.code == ErrorCode.INTEGRITY_FAILURE
