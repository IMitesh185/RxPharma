"""The Event Store — the append-only source of truth (ADR-006, Database §4).

Guarantees:
  * append-only: no update/delete path is compiled into the repository, AND
    SQLite triggers RAISE(ABORT) on any UPDATE/DELETE (defence in depth).
  * optimistic concurrency: UNIQUE(aggregate, aggregate_id, seq); a clash raises
    AGGREGATE_CONFLICT (API §8.2).
  * integrity: every row carries a SHA-256 checksum over its immutable fields;
    startup verification fails closed on a mismatch (Database §12).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Sequence

from sqlalchemy import Integer, String, Text, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..contracts.errors import ErrorCode, InfraError
from .clock import Clock, IdGen
from .db import Base

EVENT_TABLE = "sys_event_store"


class EventRow(Base):
    __tablename__ = EVENT_TABLE

    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    aggregate: Mapped[str] = mapped_column(String, index=True)
    aggregate_id: Mapped[str] = mapped_column(String, index=True)
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String, index=True)
    payload: Mapped[str] = mapped_column(Text)          # canonical JSON
    hlc: Mapped[str] = mapped_column(String, index=True)
    wall: Mapped[str] = mapped_column(String)
    correlation: Mapped[str] = mapped_column(String, index=True)
    causation: Mapped[str | None] = mapped_column(String, nullable=True)
    actor: Mapped[str | None] = mapped_column(String, nullable=True)
    device: Mapped[str | None] = mapped_column(String, nullable=True)
    schema_ver: Mapped[int] = mapped_column(Integer, default=1)
    checksum: Mapped[str] = mapped_column(String)

    __table_args__ = (
        UniqueConstraint("aggregate", "aggregate_id", "seq", name="uq_agg_seq"),
    )


@dataclass
class NewEvent:
    """What a command handler emits (before it is minted into an EventRow)."""

    aggregate: str
    aggregate_id: str
    type: str
    payload: dict = field(default_factory=dict)
    schema_ver: int = 1


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _checksum(event_id, aggregate, aggregate_id, seq, type_, payload_json, hlc, wall, correlation) -> str:
    canonical = "\x1f".join(
        [event_id, aggregate, aggregate_id, str(seq), type_, payload_json, hlc, wall, correlation]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EventStore:
    def __init__(self, clock: Clock, idgen: IdGen) -> None:
        self._clock = clock
        self._idgen = idgen

    def append(
        self,
        session: Session,
        new_events: Sequence[NewEvent],
        *,
        correlation: str,
        causation: str | None = None,
        actor: str | None = None,
        device: str | None = None,
    ) -> list[EventRow]:
        """Append events within the caller's transaction. Returns the rows in order.

        One sequence lookup per aggregate type and one flush for the whole batch: a
        100-line bill added to stock writes 200+ events, and doing that row by row
        held the database long enough to stall every counter."""
        produced: list[EventRow] = []
        next_seq: dict[tuple[str, str], int] = {}
        wanted: dict[str, set[str]] = {}
        for ne in new_events:
            wanted.setdefault(ne.aggregate, set()).add(ne.aggregate_id)
        for aggregate, ids in wanted.items():
            found = dict(session.execute(
                select(EventRow.aggregate_id, func.max(EventRow.seq))
                .where(EventRow.aggregate == aggregate, EventRow.aggregate_id.in_(ids))
                .group_by(EventRow.aggregate_id)
            ).all())
            for aggregate_id in ids:
                next_seq[(aggregate, aggregate_id)] = (found.get(aggregate_id) or 0) + 1
        for ne in new_events:
            key = (ne.aggregate, ne.aggregate_id)
            seq = next_seq[key]
            next_seq[key] = seq + 1
            eid = self._idgen.uuid7()
            hlc = self._clock.hlc()
            wall = self._clock.wall_iso()
            payload_json = _canonical(ne.payload)
            produced.append(EventRow(
                event_id=eid,
                aggregate=ne.aggregate,
                aggregate_id=ne.aggregate_id,
                seq=seq,
                type=ne.type,
                payload=payload_json,
                hlc=hlc,
                wall=wall,
                correlation=correlation,
                causation=causation,
                actor=actor,
                device=device,
                schema_ver=ne.schema_ver,
                checksum=_checksum(eid, ne.aggregate, ne.aggregate_id, seq, ne.type, payload_json, hlc, wall, correlation),
            ))
        session.add_all(produced)
        try:
            session.flush()  # surface a UNIQUE(seq) clash now, inside the caller's tx
        except IntegrityError as exc:
            raise InfraError(ErrorCode.AGGREGATE_CONFLICT, "optimistic concurrency clash", retriable=True) from exc
        return produced

    @staticmethod
    def stream(session: Session, aggregate: str, aggregate_id: str) -> list[EventRow]:
        """Fold-load one aggregate's events in order."""
        return list(
            session.execute(
                select(EventRow)
                .where(EventRow.aggregate == aggregate, EventRow.aggregate_id == aggregate_id)
                .order_by(EventRow.seq)
            ).scalars()
        )

    @staticmethod
    def all_ordered(session: Session) -> list[EventRow]:
        """Global replay order (single-node total order by HLC, then id)."""
        return list(
            session.execute(select(EventRow).order_by(EventRow.hlc, EventRow.event_id)).scalars()
        )


def verify_integrity(session: Session) -> None:
    """Recompute every checksum; fail closed on a mismatch (Database §12)."""
    for row in EventStore.all_ordered(session):
        expected = _checksum(
            row.event_id, row.aggregate, row.aggregate_id, row.seq, row.type,
            row.payload, row.hlc, row.wall, row.correlation,
        )
        if expected != row.checksum:
            raise InfraError(ErrorCode.INTEGRITY_FAILURE, f"checksum mismatch on {row.event_id}")


def install_immutability(engine) -> None:  # noqa: ANN001
    """Append-only enforced at the storage layer (defence in depth)."""
    stmts = [
        f"CREATE TRIGGER IF NOT EXISTS {EVENT_TABLE}_no_update "
        f"BEFORE UPDATE ON {EVENT_TABLE} BEGIN "
        f"SELECT RAISE(ABORT, 'event_store is append-only'); END;",
        f"CREATE TRIGGER IF NOT EXISTS {EVENT_TABLE}_no_delete "
        f"BEFORE DELETE ON {EVENT_TABLE} BEGIN "
        f"SELECT RAISE(ABORT, 'event_store is append-only'); END;",
    ]
    from sqlalchemy import text

    with engine.begin() as conn:
        for s in stmts:
            conn.execute(text(s))
