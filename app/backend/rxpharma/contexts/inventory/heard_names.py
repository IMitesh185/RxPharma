"""What the pharmacist confirmed for the words a speech engine produced (a learned "heard as").

A speech engine mishears the same brand the same way, speaker after speaker: "ditor" for Dytor, every time.
Each spoken request ends with a decision (see `voice.recordOutcome`). When the pharmacist accepted a medicine, or
picked it from the choices, for exactly these words, the next request with the same words offers that medicine
as a sure match - still shown as "heard -> understood" and still waiting for Enter, never added by itself.

It learns only from decisions, and only a clear winner counts: two different choices for the same words
cancel out, and a medicine merely accepted needs two acceptances (a picked one needs one), so a slip of the
Enter key does not stick. It forgets nothing silently: the rows are rebuilt from the events like every
other read model.
"""
from __future__ import annotations

import json

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow
from .spoken import parse_request


class HeardNameRow(Base):
    __tablename__ = "inv_heard_names"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(String, primary_key=True)
    accepted: Mapped[int] = mapped_column(Integer, default=0)       # the understood medicine was accepted
    picked: Mapped[int] = mapped_column(Integer, default=0)         # picked from the choices instead


def heard_key(text: str) -> str:
    """The name part of a request, in Latin letters ("डायटर 5" and "dayatar 5" are one key)."""
    return " ".join(parse_request(text).name.lower().split())


class HeardNameProjector:
    name = "inv_heard_names"
    context = "inventory"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "VoiceOutcomeRecorded"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if p.get("outcome") not in ("added", "chose_other") or not p.get("productId") or not p.get("heard"):
            return
        key = heard_key(p["heard"])
        if not key:
            return
        row = session.get(HeardNameRow, (key, p["productId"]))
        if row is None:
            row = HeardNameRow(key=key, product_id=p["productId"], accepted=0, picked=0)
            session.add(row)
        if p["outcome"] == "added":
            row.accepted = (row.accepted or 0) + 1
        else:
            row.picked = (row.picked or 0) + 1

    def reset(self, session: Session) -> None:
        session.execute(delete(HeardNameRow))


def learned_product_id(session: Session, name: str) -> str | None:
    key = " ".join((name or "").lower().split())
    if not key:
        return None
    rows = list(session.execute(select(HeardNameRow).where(HeardNameRow.key == key)).scalars())
    if not rows:
        return None
    weight = {r.product_id: (r.accepted or 0) + (r.picked or 0) for r in rows}
    winner = max(rows, key=lambda r: (weight[r.product_id], r.product_id))
    others = sum(w for pid, w in weight.items() if pid != winner.product_id)
    if weight[winner.product_id] <= others:
        return None
    if (winner.picked or 0) < 1 and (winner.accepted or 0) < 2:
        return None
    return winner.product_id
