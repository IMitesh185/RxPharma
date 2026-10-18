import pytest

from rxpharma.contracts.envelopes import Command
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def test_scheduled_line_requires_register(seeded):
    cb = seeded["command_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="r-start")).result["saleId"]
    with pytest.raises(DomainRejection) as ei:
        cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-alprax", "qty": 1}, correlation="r-add"))
    assert ei.value.code == ErrorCode.REGISTER_REQUIRED  # INV-2


def test_settle_empty_cart_rejected(seeded):
    cb = seeded["command_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="e-start")).result["saleId"]
    with pytest.raises(DomainRejection) as ei:
        cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="e-settle"))
    assert ei.value.code == ErrorCode.NOTHING_TO_SETTLE


def test_scheduled_sale_settles_with_register(seeded):
    cb = seeded["command_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"}, correlation="sc-start")).result["saleId"]
    cb.dispatch(Command(
        name="sale.addLine",
        payload={"saleId": sid, "medId": "prod-alprax", "qty": 1, "patient": "Mrs. Mehta", "prescriber": "Dr. Rao"},
        correlation="sc-add",
    ))
    r = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="sc-settle"))
    assert r.result["total"] == 850
