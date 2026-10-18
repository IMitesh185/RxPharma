"""Frozen IPC envelopes (API Contract §4-§6).

The command/query/event shapes the UI and the buses exchange. These are pure
Pydantic models — no behaviour. The `actor`/`role` on a command are resolved
**server-side from the session** (API §8.3); the client never asserts them as
authoritative (M0 accepts an optional actor for the plumbing reference command).
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class Command(BaseModel):
    """Write-side request envelope (API §4.1)."""

    name: str                                   # e.g. "admin.ping"
    payload: dict[str, Any] = Field(default_factory=dict)
    correlation: str                            # client-minted idempotency key (API §8.2)
    causation: Optional[str] = None
    actor: Optional[str] = None                 # resolved from session server-side (API §8.3)
    device: Optional[str] = None


class CommandResult(BaseModel):
    """Write-side success response (API §4.2). Result is computed from the
    produced events, never from a possibly-lagging projection."""

    ok: bool = True
    correlation: str
    events: list[str] = Field(default_factory=list)   # produced event ids, in order
    result: dict[str, Any] = Field(default_factory=dict)
    replayed: bool = False                            # true on idempotent replay


class Rejection(BaseModel):
    """Write-side rejection response (API §4.3) — a rule fired, not a crash."""

    ok: bool = False
    code: str
    rule: str
    message: str = ""


class Query(BaseModel):
    """Read-side request envelope (API §5.1)."""

    name: str
    params: dict[str, Any] = Field(default_factory=dict)
    actor: Optional[str] = None


class QueryResult(BaseModel):
    """Read-side response (API §5.1) — carries freshness (`asOfHlc`)."""

    data: Any = None
    asOfHlc: Optional[str] = None
