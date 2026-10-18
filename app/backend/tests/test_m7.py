"""M7 — Customer Credit (Udhar, W7) & Home Delivery (W8). Proves honest ageing
with FIFO repayment, private/dignified reminders (opt-in enforced, no-phone
routed to "remind in person" — O-16), the offline WhatsApp queue that sends on
reconnect, and a blind delivery whose proxy handover is recorded distinct from
the patient (WF-32 / WF-34)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from rxpharma.contexts.messaging import MessagingService
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


class _OKCourier:
    def __init__(self) -> None:
        self.sent: list = []

    def send(self, to, message) -> bool:  # noqa: ANN001
        self.sent.append((to, message))
        return True


class _DownCourier:
    def send(self, to, message) -> bool:  # noqa: ANN001
        return False  # API down -> offline


def _upsert(cb, cid, name, phone, opt_in) -> None:  # noqa: ANN001
    cb.dispatch(Command(name="customer.upsert", payload={
        "customerId": cid, "name": name, "phone": phone, "isPatient": False, "remindOptIn": opt_in,
    }, correlation=f"up-{cid}"))


def test_two_customers_made_in_the_same_instant_are_two_customers(container):
    cb, qb = container["command_bus"], container["query_bus"]
    ids = {cb.dispatch(Command(name="customer.upsert", correlation=f"same-ms-{i}", payload={
        "name": f"Customer {i}", "phone": f"98200000{i:02d}", "remindOptIn": True})).result["customerId"] for i in range(25)}
    assert len(ids) == 25                                    # none shared an id, so none overwrote another
    names = {c["name"] for c in qb.dispatch(Query(name="customer.list", params={})).data}
    assert {f"Customer {i}" for i in range(25)} <= names


def test_udhar_ageing_and_fifo_repayment(container):
    cb, qb = container["command_bus"], container["query_bus"]
    today = date.fromisoformat(container["clock"].wall_iso()[:10])
    old = (today - timedelta(days=100)).isoformat()   # 60+
    mid = (today - timedelta(days=45)).isoformat()     # 31-60
    new = (today - timedelta(days=10)).isoformat()     # 0-30
    _upsert(cb, "age1", "Old Khata", None, False)
    for i, (at, amt) in enumerate([(old, 60000), (mid, 40000), (new, 25000)]):
        cb.dispatch(Command(name="udhar.extend", payload={"customerId": "age1", "amount": amt, "at": at},
                            correlation=f"ext-{i}"))

    me = _receivable(qb, "age1")
    assert me["balance"] == 125000
    assert (me["bucket60plus"], me["bucket31_60"], me["bucket0_30"]) == (60000, 40000, 25000)

    # a repayment consumes the OLDEST charge first (FIFO) -> the 60+ bucket clears
    cb.dispatch(Command(name="udhar.settle", payload={"customerId": "age1", "amount": 60000}, correlation="rep1"))
    me2 = _receivable(qb, "age1")
    assert me2["balance"] == 65000
    assert (me2["bucket60plus"], me2["bucket31_60"], me2["bucket0_30"]) == (0, 40000, 25000)

    # cannot repay more than is owed
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="udhar.settle", payload={"customerId": "age1", "amount": 999999}, correlation="rep2"))
    assert e.value.code == ErrorCode.INVALID_AMOUNT


def test_reminder_opt_in_and_offline_queue(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _upsert(cb, "r1", "Aarti", "9001112222", True)
    cb.dispatch(Command(name="udhar.extend", payload={"customerId": "r1", "amount": 50000}, correlation="r1-ext"))
    r = cb.dispatch(Command(name="udhar.remind", payload={"customerId": "r1"}, correlation="r1-rem"))
    assert r.result["outcome"] == "queued"

    jobs = qb.dispatch(Query(name="messaging.getJobs", params={})).data
    mine = [j for j in jobs if j["to"] == "9001112222"]
    assert len(mine) == 1 and mine[0]["status"] == "queued"

    # courier down -> message HOLDS in the offline queue (never dropped)
    assert MessagingService(container["db"], _DownCourier()).drain_once() == 0
    assert _job_status(qb, "9001112222") == "queued"

    # reconnect -> sends
    ok = _OKCourier()
    assert MessagingService(container["db"], ok).drain_once() == 1
    assert len(ok.sent) == 1 and ok.sent[0][0] == "9001112222"
    assert _job_status(qb, "9001112222") == "sent"


def test_reminder_no_phone_and_consent_gate_o16(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _upsert(cb, "nophone", "Ranga", None, False)          # verified no-phone
    cb.dispatch(Command(name="udhar.extend", payload={"customerId": "nophone", "amount": 1000}, correlation="np-ext"))
    r1 = cb.dispatch(Command(name="udhar.remind", payload={"customerId": "nophone"}, correlation="np-rem"))
    assert r1.result["outcome"] == "in_person"            # courier skipped honestly

    _upsert(cb, "noconsent", "Suresh", "9003334444", False)  # has phone, no consent
    cb.dispatch(Command(name="udhar.extend", payload={"customerId": "noconsent", "amount": 1000}, correlation="nc-ext"))
    r2 = cb.dispatch(Command(name="udhar.remind", payload={"customerId": "noconsent"}, correlation="nc-rem"))
    assert r2.result["outcome"] == "not_opted_in"

    # neither produced a WhatsApp job
    assert qb.dispatch(Query(name="messaging.getJobs", params={})).data == []


def test_delivery_proxy_handover_distinct_and_udhar_settle(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _upsert(cb, "d1", "Dave", "9005556666", True)
    sch = cb.dispatch(Command(name="delivery.schedule", payload={
        "customerId": "d1", "patientId": "pat-1",
        "items": [{"medId": "prod-dolo", "qty": 2, "price": 3000}], "byTime": "by 6pm",
    }, correlation="d-sch"))
    did = sch.result["deliveryId"]
    assert sch.result["total"] == 6000

    disp = cb.dispatch(Command(name="delivery.dispatch", payload={"deliveryId": did}, correlation="d-disp"))
    assert disp.result["nudged"] is True                   # opted-in + phone -> WhatsApp nudge

    cb.dispatch(Command(name="delivery.recordProxyHandover", payload={
        "deliveryId": did, "receiver": "neighbour Ram",
    }, correlation="d-proxy"))
    st = cb.dispatch(Command(name="delivery.settle", payload={"deliveryId": did, "method": "udhar"}, correlation="d-set"))
    assert st.result["total"] == 6000 and st.result["udharBalance"] == 6000

    dv = [d for d in qb.dispatch(Query(name="delivery.getAll", params={})).data if d["deliveryId"] == did][0]
    assert dv["status"] == "settled"
    assert dv["receiver"] == "neighbour Ram"               # proxy recorded, distinct from patientId "pat-1"
    assert dv["patientId"] == "pat-1"

    # the udhar knot moved the customer's running balance
    assert qb.dispatch(Query(name="customer.get", params={"id": "d1"})).data["udharBalance"] == 6000
    # dispatch queued a delivery WhatsApp nudge
    jobs = qb.dispatch(Query(name="messaging.getJobs", params={})).data
    assert any(j["kind"] == "delivery" and j["to"] == "9005556666" for j in jobs)


# --------------------------------------------------------------------------- #

def _receivable(qb, cid: str) -> dict:  # noqa: ANN001
    rows = qb.dispatch(Query(name="customer.getReceivables", params={})).data
    return next(r for r in rows if r["customerId"] == cid)


def _job_status(qb, to: str) -> str:  # noqa: ANN001
    jobs = qb.dispatch(Query(name="messaging.getJobs", params={})).data
    return next(j["status"] for j in jobs if j["to"] == to)
