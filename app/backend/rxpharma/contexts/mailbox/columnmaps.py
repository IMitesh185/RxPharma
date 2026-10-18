"""Confirmed column mappings, kept per export format.

When a bill's columns can only be guessed, a person confirms them once ("this column is the batch, that one
the expiry"). The confirmation is saved against the header fingerprint of that export, so every later bill
from the same billing software - whoever sent it - is read the same way without asking again.
"""
from __future__ import annotations

import json

from pydantic import BaseModel, Field
from sqlalchemy import String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base, Database
from ...kernel.event_store import EventRow, NewEvent
from .tabular import LABELS, REQUIRED


class ColumnMapRow(Base):
    __tablename__ = "mail_column_maps"

    fingerprint: Mapped[str] = mapped_column(String, primary_key=True)
    headers_json: Mapped[str] = mapped_column(String, default="{}")       # normalised label -> attribute
    distributor: Mapped[str] = mapped_column(String, default="")          # who it was first confirmed for (display only)
    saved_at: Mapped[str] = mapped_column(String, default="")


class SaveColumnMapInput(BaseModel):
    fingerprint: str = Field(min_length=8, max_length=64)
    headers: dict[str, str]                       # header label -> attribute ("" = not used)
    distributor: str = Field(default="", max_length=120)


class SaveColumnMapHandler:
    name = "mailbox.saveColumnMap"
    context = "mailbox"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SaveColumnMapInput(**(payload or {}))
        chosen = {label: attr for label, attr in data.headers.items() if attr}
        unknown = sorted({a for a in chosen.values() if a not in LABELS})
        if unknown:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "columns", f"unknown column kind: {', '.join(unknown)}")
        missing = [a for a in REQUIRED if a not in chosen.values()]
        if missing:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "columns",
                                  "choose the medicine and quantity columns: " + ", ".join(LABELS[a] for a in missing))
        from .tabular import norm
        ev = NewEvent("mailbox", f"colmap-{data.fingerprint}", "ColumnMapSaved", {
            "fingerprint": data.fingerprint, "headers": {norm(k): v for k, v in chosen.items()},
            "distributor": data.distributor,
        })
        return HandlerResult(events=[ev], result={"ok": True, "fingerprint": data.fingerprint})


class ColumnMapProjector:
    name = "mail_column_maps"
    context = "mailbox"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "ColumnMapSaved"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(ColumnMapRow, p["fingerprint"])
        if row is None:
            row = ColumnMapRow(fingerprint=p["fingerprint"])
            session.add(row)
        row.headers_json = json.dumps(p["headers"])
        row.distributor = p.get("distributor", "")
        row.saved_at = ev.wall

    def reset(self, session: Session) -> None:
        session.execute(delete(ColumnMapRow))


class ColumnMapStore:
    """Read side for the parser: the saved mapping for an export format, if a person confirmed one."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def lookup(self, fingerprint: str) -> dict[str, str] | None:
        with self._db.session() as s:
            row = s.get(ColumnMapRow, fingerprint)
            return json.loads(row.headers_json) if row is not None else None
