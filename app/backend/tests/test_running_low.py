"""inventory.getRunningLow — the reorder signal: medicines the shop carries that
are finished or at/under the reorder level. Catalogued-but-never-stocked items
are not "running out"."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query


def _running_low(container):  # noqa: ANN001, ANN201
    return container["query_bus"].dispatch(Query(name="inventory.getRunningLow", params={})).data


def _adjust(container, batch_id: str, delta: int) -> None:
    container["command_bus"].dispatch(Command(
        name="inventory.adjust",
        payload={"batchId": batch_id, "delta": delta, "reason": "test"},
        correlation=f"adj-{batch_id}-{delta}",
    ))


def test_running_low_flags_low_then_finished(seeded):
    data = _running_low(seeded)
    assert data["count"] == 0                       # dolo 300, alprax 50 — both healthy

    _adjust(seeded, "batch-alprax", -45)            # alprax -> 5 (at/under level 10)
    data = _running_low(seeded)
    assert data["low"] >= 1
    assert any(r["productId"] == "prod-alprax" and r["onHand"] == 5 for r in data["rows"])

    _adjust(seeded, "batch-alprax", -5)             # alprax -> 0 (finished)
    data = _running_low(seeded)
    assert data["finished"] >= 1
    assert any(r["productId"] == "prod-alprax" and r["onHand"] == 0 for r in data["rows"])
    assert data["count"] == data["finished"] + data["low"]


def test_running_low_ignores_never_stocked(seeded):
    # Crocin & Calpol are catalogued but never bought — not a reorder signal.
    rows = _running_low(seeded)["rows"]
    assert not any(r["productId"] in ("prod-crocin", "prod-calpol") for r in rows)
