"""Doctor master + the Customers directory join (customer.list resolves the
doctor a customer visits from the Doctor master via the query bus)."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query


def _cmd(container, name, payload):  # noqa: ANN001, ANN201
    return container["command_bus"].dispatch(Command(name=name, payload=payload, correlation=f"t-{name}-{payload.get('name', '')}")).result


def _q(container, name, params=None):  # noqa: ANN001, ANN201
    return container["query_bus"].dispatch(Query(name=name, params=params or {})).data


def test_doctor_upsert_lists_and_gets(container):
    did = _cmd(container, "doctor.upsert", {
        "doctorId": "doc-a", "name": "Dr. Rao", "phone": "9800000000",
        "address": "12 MG Road, Pune", "speciality": "Cardiology", "regNo": "MCI-11111",
    })["doctorId"]
    assert did == "doc-a"

    listed = _q(container, "doctor.list")
    assert any(d["doctorId"] == "doc-a" and d["speciality"] == "Cardiology" for d in listed)

    one = _q(container, "doctor.get", {"id": "doc-a"})
    assert one["name"] == "Dr. Rao" and one["address"] == "12 MG Road, Pune"


def test_customer_directory_resolves_doctor_and_balance(container):
    _cmd(container, "doctor.upsert", {
        "doctorId": "doc-b", "name": "Dr. Iyer", "address": "5 Lake View, Chennai", "speciality": "Chest",
    })
    _cmd(container, "customer.upsert", {
        "customerId": "cust-x", "name": "Meena Nair", "phone": "9811111111",
        "address": "44 Green Park, Chennai", "isPatient": True, "remindOptIn": True, "doctorId": "doc-b",
    })
    # put some udhar on the book so the outstanding balance shows on the directory row
    _cmd(container, "udhar.extend", {"customerId": "cust-x", "amount": 25000, "reason": "medicines"})

    rows = _q(container, "customer.list")
    row = next(r for r in rows if r["customerId"] == "cust-x")
    assert row["name"] == "Meena Nair"
    assert row["address"] == "44 Green Park, Chennai"
    assert row["doctorId"] == "doc-b"
    assert row["doctorName"] == "Dr. Iyer"
    assert row["doctorAddress"] == "5 Lake View, Chennai"
    assert row["balance"] == 25000
    assert row["isPatient"] is True


def test_customer_without_doctor_lists_cleanly(container):
    _cmd(container, "customer.upsert", {
        "customerId": "cust-y", "name": "Walk In", "phone": None, "address": None,
        "isPatient": False, "remindOptIn": False,
    })
    rows = _q(container, "customer.list")
    row = next(r for r in rows if r["customerId"] == "cust-y")
    assert row["doctorId"] is None and row["doctorName"] is None
    assert row["balance"] == 0
