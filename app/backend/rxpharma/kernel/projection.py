"""Projection framework (Database §5). Projections are opinions derived from
facts — rebuildable at will. Each projector writes only its own context's tables
and is idempotent by `event_id`; a checkpoint lets it fast-forward on startup.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from sqlalchemy import Integer, String, event, false, select, text, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, Database
from .event_store import EventRow, EventStore

_HELD = "rx.projection.held"


@event.listens_for(Session, "transient_to_pending")
def _hold_rows_added_by_projectors(session: Session, instance: object) -> None:
    """Keep every row a projector adds alive until its session ends. The session
    only holds saved rows weakly, so a lot inserted for BatchLotReceived was
    dropped once written and fetched back from disk for its BatchMarkedSaleable a
    moment later - once per lot, for every read model."""
    held = session.info.get(_HELD)
    if held is not None:
        held.append(instance)


class CheckpointRow(Base):
    __tablename__ = "sys_projection_checkpoints"

    projection: Mapped[str] = mapped_column(String, primary_key=True)
    last_event_id: Mapped[str | None] = mapped_column(String, nullable=True)
    hlc: Mapped[str | None] = mapped_column(String, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


def stored(session: Session, model: type, key: str) -> bool:
    """Whether an insert projector already holds this row (its idempotency check),
    without first writing out every row added so far in this batch. A plain
    `session.get` autoflushes, which turned a 100-line bill into hundreds of
    single-row writes while every counter waited."""
    with session.no_autoflush:
        return session.get(model, key) is not None


@runtime_checkable
class Projector(Protocol):
    name: str
    context: str
    version: int

    def handles(self, event_type: str) -> bool: ...
    def apply(self, session: Session, ev: EventRow) -> None: ...   # idempotent by event_id
    def reset(self, session: Session) -> None: ...                 # drop own rows (for rebuild)


def _apply_events(session: Session, projector: Projector, events: list[EventRow]) -> None:
    """Apply the events a projector handles, skipping any already covered by its
    checkpoint watermark (`hlc`). This makes folding projectors (e.g. stock
    decrements) idempotent under re-dispatch and keeps insert projectors safe."""
    relevant = [ev for ev in events if projector.handles(ev.type)]
    if not relevant:
        return  # most commands touch a few projections; the rest need no read at all
    session.info.setdefault(_HELD, [])
    cp = session.get(CheckpointRow, projector.name)
    watermark = cp.hlc if cp is not None else None
    last: EventRow | None = None
    for ev in relevant:
        if watermark is not None and ev.hlc <= watermark:
            continue  # already applied
        projector.apply(session, ev)
        last = ev
    if last is None:
        return
    if cp is None:
        session.add(
            CheckpointRow(
                projection=projector.name,
                last_event_id=last.event_id,
                hlc=last.hlc,
                version=projector.version,
            )
        )
    else:
        cp.last_event_id = last.event_id
        cp.hlc = last.hlc
        cp.version = projector.version


class ProjectionRegistry:
    def __init__(self) -> None:
        self._own: dict[str, list[Projector]] = {}
        self._all: list[Projector] = []

    def register(self, p: Projector) -> None:
        self._all.append(p)
        self._own.setdefault(p.context, []).append(p)

    @property
    def projectors(self) -> list[Projector]:
        return list(self._all)

    def own(self, context: str) -> list[Projector]:
        return self._own.get(context, [])

    def apply_in_tx(self, session: Session, context: str, events: list[EventRow]) -> None:
        """Update the writing context's OWN projections inside the command tx
        (Backend §1). Cross-context reactions are dispatched post-commit."""
        for p in self.own(context):
            _apply_events(session, p, events)

    def dispatch_after_commit(self, db: Database, writing_context: str, events: list[EventRow]) -> None:
        """In-process event bus (Backend §1): after a command commits, apply the
        committed events to OTHER contexts' projectors (reactions). Idempotent via
        the checkpoint watermark, so a later catch-up/rebuild is safe."""
        others = [p for p in self._all if p.context != writing_context]
        if not others:
            return
        with db.begin() as session:
            for p in others:
                _apply_events(session, p, events)

    def rebuild(self, session: Session, projector: Projector) -> None:
        """Drop + replay from the event store (Database §13.5). Deterministic:
        a rebuilt projection is byte-identical to the original."""
        projector.reset(session)
        cp = session.get(CheckpointRow, projector.name)
        if cp is not None:
            session.delete(cp)
            session.flush()
        _apply_events(session, projector, EventStore.all_ordered(session))

    def rebuild_outdated(self, db: Database) -> list[str]:
        """Rebuild every projection whose code changed since it was built - its
        `version` differs from the one on its checkpoint. A read model picks up a
        new rule this way (stock that may go below zero is refolded from every sale
        ever made) without a hand-written migration. Never-built projections have
        no checkpoint and are left to fill normally."""
        with db.session() as s:
            built = {cp.projection: cp.version for cp in s.execute(select(CheckpointRow)).scalars()}
            stale = [p for p in self._all if built.get(p.name, p.version) != p.version]
            # A read model added after the shop already has history asks to be filled from it
            # once. Only when old events exist (an empty shop has nothing to fill from).
            wants = [p for p in self._all if getattr(p, "backfill", False) and p.name not in built]
            if wants and s.execute(select(EventRow.event_id).limit(1)).first() is not None:
                stale += wants
        if not stale:
            return []
        with db.begin() as session:
            # Open the write transaction first so the pragma below applies to it:
            # foreign keys (batchlots -> invoices) are checked at commit, by which
            # time every dropped row has been replayed back.
            session.execute(update(CheckpointRow).where(false()).values(version=CheckpointRow.version))
            session.execute(text("PRAGMA defer_foreign_keys = ON"))
            for p in stale:
                self.rebuild(session, p)
        return [p.name for p in stale]
