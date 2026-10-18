"""O-1: the four-knots settle commits stock + sale + register + udhar in ONE
transaction, and is idempotent by correlation."""
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.kernel.event_store import EventStore


def test_four_knots_atomic_scheduled_udhar(seeded):
    cb, qb, db = seeded["command_bus"], seeded["query_bus"], seeded["db"]
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"}, correlation="k-start")).result["saleId"]
    cb.dispatch(Command(
        name="sale.addLine",
        payload={"saleId": sid, "medId": "prod-alprax", "qty": 2, "patient": "Mrs. Mehta", "prescriber": "Dr. Rao"},
        correlation="k-add",
    ))
    r = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "udhar"}, correlation="k-settle"))
    assert r.result["udharBalance"] == 2 * 850

    with db.session() as s:
        types = [e.type for e in EventStore.all_ordered(s)]
    for knot in ("SaleSettled", "StockDecremented", "ScheduledRegisterEntryClosed", "UdharExtended"):
        assert knot in types, f"missing knot {knot}"

    # every projection reflects the settle
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-alprax"})).data["qty"] == 48
    assert qb.dispatch(Query(name="customer.get", params={"id": "cust-mehta"})).data["udharBalance"] == 1700
    reg = qb.dispatch(Query(name="compliance.getRegister", params={})).data
    assert len(reg) == 1 and reg[0]["closed"] is True


def test_settle_idempotent_no_double_decrement(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="i-start")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 3}, correlation="i-add"))
    r1 = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="i-settle"))
    r2 = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="i-settle"))
    assert r1.replayed is False and r2.replayed is True
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == 97  # decremented once
