"""M4 — Compliance & Readiness (W9). Proves: a recall is batch-scoped (O-4) and
reaches the full buyer set folded from sale events (O-12); a withdrawn lot is
blocked from the Counter (INV-20); inspector produce is read-only and reconstructs
the retained record without mutating it (O-3); licence status is computed against
the clock."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.event_store import EventStore


def test_recall_is_batch_scoped_with_full_buyer_trace(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    # a settled sale of Dolo (FEFO -> batch-dolo-a) to cust-mehta
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"}, correlation="r-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 3}, correlation="r-add"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="r-settle"))

    rid = cb.dispatch(Command(name="recall.issue", payload={"batchId": "batch-dolo-a", "reason": "contamination"},
                              correlation="r-issue")).result["recallId"]
    exp = cb.dispatch(Command(name="recall.computeExposure", payload={"recallId": rid}, correlation="r-exp"))
    assert exp.result["buyerCount"] == 1

    ex = qb.dispatch(Query(name="recall.getExposure", params={"recallId": rid})).data
    assert any(b["customerId"] == "cust-mehta" and b["qty"] == 3 for b in ex["buyers"])

    cb.dispatch(Command(name="recall.withdraw", payload={"recallId": rid}, correlation="r-wd"))
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["status"] == "recalled"
    # batch-scoped (O-4): the sibling lot of the SAME product is untouched
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-b"})).data["status"] == "saleable"
    assert qb.dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-dolo"})).data["batchId"] == "batch-dolo-b"


def test_withdrawn_batch_is_blocked_from_the_counter(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    rid = cb.dispatch(Command(name="recall.issue", payload={"batchId": "batch-dolo-a", "reason": "x"},
                              correlation="w-issue")).result["recallId"]
    cb.dispatch(Command(name="recall.withdraw", payload={"recallId": rid}, correlation="w-wd"))

    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="w-start")).result["saleId"]
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="sale.addLine",
                            payload={"saleId": sid, "medId": "prod-dolo", "batchId": "batch-dolo-a", "qty": 1},
                            correlation="w-add"))
    assert e.value.code == ErrorCode.BATCH_NOT_SALEABLE

    # a normal add falls through to the next saleable lot (FEFO skips the recalled one)
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1}, correlation="w-add2"))
    sale = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert sale["lines"][0]["batchId"] == "batch-dolo-b"


def test_inspector_produce_is_read_only(seeded):
    cb, qb, db = seeded["command_bus"], seeded["query_bus"], seeded["db"]
    with db.session() as s:
        before = len(EventStore.all_ordered(s))
    reg_before = qb.dispatch(Query(name="compliance.getRegister", params={})).data

    r = cb.dispatch(Command(name="compliance.produce", payload={"kind": "register"}, correlation="p-reg"))
    assert r.result["kind"] == "register"
    assert r.result["artifact"] == reg_before  # reconstructs the retained record

    with db.session() as s:
        after = len(EventStore.all_ordered(s))
    assert after == before + 1  # only the inspection-log event; audited records untouched (O-3)
    assert qb.dispatch(Query(name="compliance.getRegister", params={})).data == reg_before

    ins = qb.dispatch(Query(name="compliance.getInspections", params={})).data
    assert len(ins) == 1 and ins[0]["kind"] == "register"


def test_produce_unknown_kind_rejected(seeded):
    cb = seeded["command_bus"]
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="compliance.produce", payload={"kind": "nonsense"}, correlation="p-bad"))
    assert e.value.code == ErrorCode.UNKNOWN_ARTIFACT


def test_licence_status_computed_against_clock(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    lic = qb.dispatch(Query(name="compliance.getLicence", params={})).data
    assert lic["number"] == "DL-KA-12345" and lic["status"] == "valid"

    cb.dispatch(Command(name="licence.checkStatus",
                        payload={"number": "DL-KA-12345", "holder": "RxPharma Medicals", "validTill": "2020-01-01"},
                        correlation="lic-check"))
    assert qb.dispatch(Query(name="compliance.getLicence", params={})).data["status"] == "lapsed"
