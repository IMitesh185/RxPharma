"""Expiry sweep (Module 02 §5, INV-13) — a background job that transitions lots
Saleable -> ShortDated -> Expired against the app clock, OFF the request path.
Each transition is a command with a fixed per-batch correlation, so a re-run on
any day is idempotent (replay), and the transitions are events, so replay-safe.
"""
from __future__ import annotations

from datetime import date, timedelta

from ...contracts.envelopes import Command, Query
from ...kernel.buses import CommandBus, QueryBus
from ...kernel.clock import Clock


class ExpirySweepService:
    def __init__(self, command_bus: CommandBus, query_bus: QueryBus, clock: Clock, short_days: int = 90) -> None:
        self._cb = command_bus
        self._qb = query_bus
        self._clock = clock
        self._short_days = short_days

    def sweep_once(self, today: str | None = None) -> dict:
        today = today or self._clock.wall_iso()[:10]
        short_cutoff = (date.fromisoformat(today) + timedelta(days=self._short_days)).isoformat()
        batches = self._qb.dispatch(Query(name="inventory.getExpiring", params={})).data

        expired = 0
        short_dated = 0
        for b in batches:
            if b["status"] == "expired":
                continue
            if b["exp"] < today:
                r = self._cb.dispatch(Command(
                    name="inventory.markExpired", payload={"batchId": b["batchId"]},
                    correlation=f"sweep-exp-{b['batchId']}",
                ))
                if not r.replayed:
                    expired += 1
            elif b["status"] == "saleable" and b["exp"] <= short_cutoff:
                r = self._cb.dispatch(Command(
                    name="inventory.markShortDated", payload={"batchId": b["batchId"]},
                    correlation=f"sweep-sd-{b['batchId']}",
                ))
                if not r.replayed:
                    short_dated += 1
        return {"expired": expired, "shortDated": short_dated}
