"""M0 walking-skeleton catalogue entries.

Only the reference command `admin.ping` exists at M0 — it proves the seam
UI -> bus -> domain -> event -> projection -> UI (Build Plan M0). Real module
catalogues (API §11) are added as each milestone lands.
"""
from __future__ import annotations

from pydantic import BaseModel


class PingPayload(BaseModel):
    """Payload of `admin.ping`."""

    note: str = "ping"


class PingedPayload(BaseModel):
    """Payload of the `Pinged` domain event (the record of truth)."""

    note: str


class PingView(BaseModel):
    """Read DTO returned by `admin.getPings`."""

    id: str
    seq: int
    note: str
    hlc: str
    at: str
