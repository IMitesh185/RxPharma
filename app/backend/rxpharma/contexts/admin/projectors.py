"""Admin projections — the `adm_ping` read model, rebuilt from `Pinged` events."""
from __future__ import annotations

import json

from sqlalchemy import Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow


class PingRow(Base):
    __tablename__ = "adm_ping"

    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    seq: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String)
    hlc: Mapped[str] = mapped_column(String)
    at: Mapped[str] = mapped_column(String)


class PingProjector:
    name = "adm_ping"
    context = "admin"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "Pinged"

    def apply(self, session: Session, ev: EventRow) -> None:
        # idempotent by event_id: applying the same event twice is a no-op.
        if session.get(PingRow, ev.event_id) is not None:
            return
        payload = json.loads(ev.payload)
        session.add(PingRow(event_id=ev.event_id, seq=ev.seq, note=payload["note"], hlc=ev.hlc, at=ev.wall))

    def reset(self, session: Session) -> None:
        session.execute(delete(PingRow))
