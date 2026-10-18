"""The high-volume live-demo seed keeps every screen inspectable and hits the
requested targets (doctors, customers, distributors, medicines, stock, orders,
bills). One end-to-end run through the real command bus."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from rxpharma.contexts.customer.projectors import CustUdharRow
from rxpharma.contexts.inventory.projectors import BatchLotRow, ProductRow
from rxpharma.contexts.inventory.seed import seed_demo
from rxpharma.contracts.envelopes import Query
from rxpharma.tools.sample_data import seed_workflow_samples


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    """Seed one full dataset and share it across the assertions in this module."""
    from rxpharma.api import build_container

    tmp = tmp_path_factory.mktemp("bigseed")
    container = build_container(f"sqlite:///{(tmp / 'big.db').as_posix()}")
    seed_demo(container, with_udhar=True)
    counts = seed_workflow_samples(container)
    return container, counts


def _q(container, name, params=None):  # noqa: ANN001, ANN201
    return container["query_bus"].dispatch(Query(name=name, params=params or {})).data


def test_seed_hits_requested_volumes(big):
    container, counts = big

    assert counts == {
        "doctors": 10, "customers": 50, "distributors": 20,
        "medicines": 200, "batches": 500, "orders": 120, "bills": 94,
    }

    # doctors master
    assert len(_q(container, "doctor.list")) == 10

    # customers directory (>= 50; baseline adds a few) with doctor + address resolved
    customers = _q(container, "customer.list")
    assert len(customers) >= 50
    linked = [c for c in customers if c["doctorName"] and c["address"]]
    assert len(linked) >= 50

    # distributors master
    assert len(_q(container, "distributor.getMaster")) >= 20

    # 120 purchase orders remain incoming (placed before any goods close them)
    assert len(_q(container, "order.getIncoming")) >= 120

    # ~100 bills settled today
    assert _q(container, "report.dayBook")["count"] >= 90


def test_seed_medicines_and_stock_counts(big):
    container, _ = big
    with container["db"].session() as s:
        n_products = s.execute(select(func.count()).select_from(ProductRow)).scalar()
        n_batches = s.execute(select(func.count()).select_from(BatchLotRow)).scalar()
        n_addressed = s.execute(
            select(func.count()).select_from(CustUdharRow).where(CustUdharRow.address.is_not(None))
        ).scalar()
    assert n_products >= 200
    assert n_batches >= 500           # distinct stock entries, not one lot with a big qty
    assert n_addressed >= 50


def test_seed_has_no_duplicate_identities(big):
    """Catalogue dedup means the same medicine spelt two ways is one product:
    "Crocin 650" and "Crocin 650mg" collapse to a single medId (merge existing)."""
    container, _ = big
    with container["db"].session() as s:
        keys = [k for (k,) in s.execute(select(ProductRow.canonical_key)).all()]
    assert keys and len(keys) == len(set(keys))          # no two products share an identity
    best1 = _q(container, "inventory.resolveProduct", {"name": "Crocin 650mg"})["best"]
    best2 = _q(container, "inventory.resolveProduct", {"name": "Crocin 650"})["best"]
    assert best1 and best2 and best1["productId"] == best2["productId"]


def test_seed_keeps_lifecycle_states(big):
    container, _ = big
    returns = {r["status"] for r in _q(container, "inventory.getReturns")}
    assert {"prepared", "dispatched", "accepted"} <= returns

    deliveries = {d["status"] for d in _q(container, "delivery.getAll")}
    assert {"scheduled", "dispatched", "settled"} <= deliveries

    assert len(_q(container, "compliance.getRegister")) >= 10   # scheduled (H1) prescriptions
    assert len(_q(container, "messaging.getJobs")) >= 1
    assert len(_q(container, "notifications.list")) >= 1
