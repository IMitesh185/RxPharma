from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def start(container):
    return container["command_bus"].dispatch(Command(name="sale.start", payload={}, correlation="start")).result["saleId"]


def test_explicit_batch_must_belong_to_the_product(seeded):
    sale_id = start(seeded)
    with pytest.raises(DomainRejection) as raised:
        seeded["command_bus"].dispatch(Command(name="sale.addLine", correlation="wrong-product",
            payload={"saleId": sale_id, "medId": "prod-crocin", "batchId": "batch-dolo-b", "qty": 1}))
    assert raised.value.code == ErrorCode.VALIDATION_FAILED


def test_explicit_batch_checks_expiry_even_before_the_sweep(seeded, monkeypatch):
    sale_id = start(seeded)
    monkeypatch.setattr(seeded["clock"], "wall_iso", lambda: "2026-09-09T12:00:00Z")
    with pytest.raises(DomainRejection) as raised:
        seeded["command_bus"].dispatch(Command(name="sale.addLine", correlation="expired",
            payload={"saleId": sale_id, "medId": "prod-dolo", "batchId": "batch-dolo-a", "qty": 1}))
    assert raised.value.code == ErrorCode.BATCH_NOT_SALEABLE


def test_adding_another_scan_cannot_merge_into_a_now_expired_batch(seeded):
    sale_id = start(seeded)
    commands = seeded["command_bus"]
    payload = {"saleId": sale_id, "medId": "prod-dolo", "batchId": "batch-dolo-b", "qty": 1}
    commands.dispatch(Command(name="sale.addLine", correlation="first", payload=payload))
    commands.dispatch(Command(name="inventory.markExpired", correlation="expire", payload={"batchId": "batch-dolo-b"}))
    with pytest.raises(DomainRejection) as raised:
        commands.dispatch(Command(name="sale.addLine", correlation="second", payload=payload))
    assert raised.value.code == ErrorCode.BATCH_NOT_SALEABLE
    sale = seeded["query_bus"].dispatch(Query(name="sale.getSale", params={"id": sale_id})).data
    assert sale["lines"][0]["qty"] == 1


def test_scanning_scheduled_medicine_still_requires_register_fields(seeded):
    sale_id = start(seeded)
    with pytest.raises(DomainRejection) as raised:
        seeded["command_bus"].dispatch(Command(name="sale.addLine", correlation="h1",
            payload={"saleId": sale_id, "medId": "prod-alprax", "batchId": "batch-alprax", "qty": 1}))
    assert raised.value.code == ErrorCode.REGISTER_REQUIRED