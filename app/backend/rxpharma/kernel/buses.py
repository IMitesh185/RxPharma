"""Command & Query buses — CQRS at the boundary (ADR-008, Backend §1).

Command flow: idempotency gate (dedupe by `correlation`) -> handler -> ONE tx
{ append events -> update own projection -> write command_log } -> result built
from the produced events. Query flow: handler -> read model -> DTO + asOfHlc.

Commands from several devices arrive on parallel threads, so the command bus admits
one writer at a time (see `CommandBus._write_lock`) and runs a command again when it
lost a race for the same record, instead of reporting the clash to the person.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from sqlalchemy import String, Text, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..contracts.envelopes import Command, CommandResult, Query, QueryResult
from ..contracts.errors import ErrorCode, InfraError
from .clock import Clock, IdGen
from .db import Base, Database
from .event_store import EventRow, EventStore, NewEvent
from .projection import ProjectionRegistry

if TYPE_CHECKING:
    from .changes import ChangeFeed
    from .integrity import IntegrityGuard
    from .metrics import LatencyTracker


class CommandLogRow(Base):
    __tablename__ = "sys_command_log"

    correlation: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    result_json: Mapped[str] = mapped_column(Text)
    hlc: Mapped[str] = mapped_column(String)


class HandlerContext:
    """What a command handler is given: a fold-loader, injected time/identity, and
    a **query-bus reader** for cross-context reads (never a foreign repo/table)."""

    def __init__(self, session: Session, event_store: EventStore, clock: Clock, idgen: IdGen,
                 query_bus: "QueryBus") -> None:
        self.session = session
        self.event_store = event_store
        self.clock = clock
        self.idgen = idgen
        self._query_bus = query_bus

    def load(self, aggregate: str, aggregate_id: str) -> list[EventRow]:
        return EventStore.stream(self.session, aggregate, aggregate_id)

    def query(self, name: str, params: dict | None = None) -> object:
        """Read another context's read model via the query bus (Repository Design
        §4: cross-context reads go through the bus, never a foreign table). Runs on
        this command's own session: no extra connection per read, and the read sees
        exactly what this command sees."""
        return self._query_bus.read(name, params or {}, session=self.session)


@dataclass
class HandlerResult:
    events: list[NewEvent]
    result: dict = field(default_factory=dict)


class CommandHandler(Protocol):
    name: str
    context: str

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult: ...


class QueryHandler(Protocol):
    name: str

    def read(self, params: dict, session: Session) -> object: ...


_ATTEMPTS = 4          # a lost race is run again on fresh state, up to this many times
_BACKOFF_S = 0.02      # wait before re-running after the database itself was busy


def _database_busy(exc: OperationalError) -> bool:
    return "database is locked" in str(getattr(exc, "orig", exc)).lower()


class CommandBus:
    def __init__(self, db: Database, event_store: EventStore, projections: ProjectionRegistry,
                 clock: Clock, idgen: IdGen, query_bus: "QueryBus", *,
                 latency: "LatencyTracker | None" = None, integrity: "IntegrityGuard | None" = None,
                 changes: "ChangeFeed | None" = None) -> None:
        self._db = db
        self._es = event_store
        self._proj = projections
        self._clock = clock
        self._idgen = idgen
        self._query_bus = query_bus
        self._latency = latency
        self._integrity = integrity
        self._changes = changes
        self._handlers: dict[str, CommandHandler] = {}
        # One writer at a time, held across the transaction AND the post-commit
        # fan-out. SQLite admits a single writer anyway; holding this keeps event
        # time (HLC), commit order and projection order identical. Without it, two
        # devices writing at once can commit out of HLC order, and a projector's
        # watermark then silently skips the earlier command's events (a settled sale
        # that never leaves the shelf).
        self._write_lock = threading.RLock()

    def register(self, handler: CommandHandler) -> None:
        self._handlers[handler.name] = handler

    def _replay_of(self, correlation: str) -> CommandResult | None:
        with self._db.session() as s:
            existing = s.get(CommandLogRow, correlation)
            if existing is None:
                return None
            data = json.loads(existing.result_json)
            data["replayed"] = True
            return CommandResult(**data)

    def dispatch(self, command: Command) -> CommandResult:
        started = time.perf_counter()
        try:
            return self._dispatch(command)
        finally:
            if self._latency is not None:   # includes waiting for the writer slot: what the person feels
                self._latency.record(command.name, (time.perf_counter() - started) * 1000)

    def _dispatch(self, command: Command) -> CommandResult:
        with self._write_lock:
            # 1. idempotency (API §8.2) — a retry returns the original, never re-posts.
            replay = self._replay_of(command.correlation)
            if replay is not None:
                return replay

            handler = self._handlers.get(command.name)
            if handler is None:
                raise InfraError(ErrorCode.UNKNOWN_COMMAND, command.name)
            if self._integrity is not None:
                self._integrity.check_writable()   # a tampered log stops every write

            for attempt in range(1, _ATTEMPTS + 1):
                try:
                    return self._run(handler, command)
                except InfraError as exc:
                    if exc.code != ErrorCode.AGGREGATE_CONFLICT or attempt == _ATTEMPTS:
                        raise
                except OperationalError as exc:
                    if not _database_busy(exc) or attempt == _ATTEMPTS:
                        raise
                    time.sleep(_BACKOFF_S * attempt)
            raise AssertionError("unreachable")  # the loop either returns or raises

    def _run(self, handler: CommandHandler, command: Command) -> CommandResult:
        """One attempt: the handler folds fresh state, so a re-run decides again
        on whatever the winning writer committed."""
        try:
            with self._db.begin() as s:  # one Unit of Work — all-or-nothing
                ctx = HandlerContext(s, self._es, self._clock, self._idgen, self._query_bus)
                hr = handler.handle(command.payload, ctx)
                rows = self._es.append(
                    s, hr.events,
                    correlation=command.correlation,
                    causation=command.causation,
                    actor=command.actor,
                    device=command.device,
                )
                self._proj.apply_in_tx(s, handler.context, rows)
                result = CommandResult(
                    correlation=command.correlation,
                    events=[r.event_id for r in rows],
                    result=hr.result,
                    replayed=False,
                )
                s.add(CommandLogRow(
                    correlation=command.correlation,
                    name=command.name,
                    result_json=result.model_dump_json(),
                    hlc=rows[-1].hlc if rows else self._clock.hlc(),
                ))
            # committed — fan the events out to other contexts' projectors
            self._proj.dispatch_after_commit(self._db, handler.context, rows)
            if self._changes is not None and rows:
                self._changes.publish(rows)   # live notices, in commit order (still under the writer slot)
            return result
        except IntegrityError:
            # A concurrent identical correlation committed first: return its result.
            replay = self._replay_of(command.correlation)
            if replay is not None:
                return replay
            raise


class QueryBus:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._handlers: dict[str, QueryHandler] = {}

    def register(self, handler: QueryHandler) -> None:
        self._handlers[handler.name] = handler

    def dispatch(self, query: Query) -> QueryResult:
        handler = self._handlers.get(query.name)
        if handler is None:
            raise InfraError(ErrorCode.UNKNOWN_QUERY, query.name)
        with self._db.session() as s:
            data = handler.read(query.params, s)
            as_of = s.execute(select(func.max(EventRow.hlc))).scalar()
        return QueryResult(data=data, asOfHlc=as_of)

    def read(self, name: str, params: dict, session: Session | None = None) -> object:
        """The data alone, for a read made from inside a command handler: no
        freshness stamp (nobody inside a command looks at it) and, when a session
        is given, no new connection."""
        handler = self._handlers.get(name)
        if handler is None:
            raise InfraError(ErrorCode.UNKNOWN_QUERY, name)
        if session is not None:
            return handler.read(params, session)
        with self._db.session() as s:
            return handler.read(params, s)
