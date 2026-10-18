"""Event-log integrity: fail closed, without making start-up slower every month.

Every event carries a SHA-256 over its immutable fields (Database §12). Re-checking
the whole log at every start-up grows with the shop's history (about 60 ms per
1,000 events on a laptop - tens of seconds within a year), and a server restart at
peak hour keeps every counter waiting for it. So start-up checks only what was
written since the last verified point, and the whole log is re-checked in the
background. Either check finding a mismatch stops all writes.
"""
from __future__ import annotations

import threading

from sqlalchemy import Integer, String, and_, or_, select
from sqlalchemy.orm import Mapped, mapped_column

from ..contracts.errors import ErrorCode, InfraError
from .db import Base, Database
from .event_store import EventRow, _checksum

_CHUNK = 5000


class IntegrityCheckpointRow(Base):
    __tablename__ = "sys_integrity_checkpoint"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="main")
    hlc: Mapped[str] = mapped_column(String, default="")
    event_id: Mapped[str] = mapped_column(String, default="")
    verified: Mapped[int] = mapped_column(Integer, default=0)


def _mismatch(row: EventRow) -> bool:
    expected = _checksum(row.event_id, row.aggregate, row.aggregate_id, row.seq, row.type,
                         row.payload, row.hlc, row.wall, row.correlation)
    return expected != row.checksum


class IntegrityGuard:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._lock = threading.Lock()
        self.failure: str | None = None

    def check_writable(self) -> None:
        if self.failure:
            raise InfraError(ErrorCode.INTEGRITY_FAILURE, self.failure)

    def _fail(self, row: EventRow) -> None:
        self.failure = f"checksum mismatch on {row.event_id}"
        raise InfraError(ErrorCode.INTEGRITY_FAILURE, self.failure)

    def verify_new(self) -> int:
        """Start-up check: every event after the last verified point. Raises (and
        stops writes) on a mismatch. Returns how many events it checked."""
        with self._lock, self._db.session() as s:
            cp = s.get(IntegrityCheckpointRow, "main")
            after = (cp.hlc, cp.event_id) if cp is not None and cp.hlc else None
            checked, last = 0, None
            while True:
                stmt = select(EventRow).order_by(EventRow.hlc, EventRow.event_id).limit(_CHUNK)
                if after is not None:
                    stmt = stmt.where(or_(EventRow.hlc > after[0],
                                          and_(EventRow.hlc == after[0], EventRow.event_id > after[1])))
                rows = list(s.execute(stmt).scalars())
                if not rows:
                    break
                for row in rows:
                    if _mismatch(row):
                        self._fail(row)
                checked += len(rows)
                last = rows[-1]
                after = (last.hlc, last.event_id)
                s.expunge_all()
            if last is not None:
                with self._db.begin() as w:
                    row = w.get(IntegrityCheckpointRow, "main") or IntegrityCheckpointRow(id="main")
                    row.hlc, row.event_id = last.hlc, last.event_id
                    row.verified = (row.verified or 0) + checked
                    w.merge(row)
            return checked

    def verify_all(self) -> int:
        """Background check of the whole log. A mismatch stops all writes (the
        start-up check only covers what is new). Returns how many it checked."""
        checked = 0
        with self._db.session() as s:
            after: tuple[str, str] | None = None
            while True:
                stmt = select(EventRow).order_by(EventRow.hlc, EventRow.event_id).limit(_CHUNK)
                if after is not None:
                    stmt = stmt.where(or_(EventRow.hlc > after[0],
                                          and_(EventRow.hlc == after[0], EventRow.event_id > after[1])))
                rows = list(s.execute(stmt).scalars())
                if not rows:
                    return checked
                for row in rows:
                    if _mismatch(row):
                        self._fail(row)
                checked += len(rows)
                after = (rows[-1].hlc, rows[-1].event_id)
                s.expunge_all()


class GetIntegrityQuery:
    """`system.getIntegrity` — whether writes are allowed (the log passed its checks)."""

    name = "system.getIntegrity"

    def __init__(self, guard: IntegrityGuard) -> None:
        self._guard = guard

    def read(self, params: dict, session) -> dict:  # noqa: ANN001
        return {"ok": self._guard.failure is None, "failure": self._guard.failure}
