"""Customer orders when the goods arrive (task 7.2): set aside, tell the customer, show it at the counter."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection

import pytest

MED = "prod-arr"
EXP = "2028-04-30"


def _catalogue(cb, med=MED, brand="Azithral 500"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"ar-cat-{med}", payload={
        "productId": med, "brand": brand, "molecule": "azithromycin", "strength": "500mg", "form": "tablet", "pack": "5s"}))


def _customer(cb, tag, phone="9820012345", opt_in=True, name="Ramesh"):  # noqa: ANN001
    return cb.dispatch(Command(name="customer.upsert", correlation=f"ar-cust-{tag}", payload={
        "name": name, "phone": phone, "remindOptIn": opt_in})).result["customerId"]


def _order(cb, tag, customer_id=None, name="Ramesh", qty=10, med=MED, med_name="Azithral 500"):  # noqa: ANN001
    """qty is in base units (tablets), as customer orders are everywhere; 5 tablets make a strip here."""
    return cb.dispatch(Command(name="custorder.place", correlation=f"ar-ord-{tag}", payload={
        "customerId": customer_id, "customerName": name, "medId": med, "medName": med_name, "qty": qty})).result["orderId"]


def _bill_and_accept(cb, tag, qty=10, batch="AZ1001", med=MED, name="Azithral 500"):  # noqa: ANN001
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"ar-{tag}-imp", payload={
        "distributor": "Kamal Medico", "invoiceNo": f"AR-{tag}", "date": "2026-10-12",
        "lines": [{"medId": med, "medName": name, "orderedQty": qty, "batchNo": batch, "exp": EXP, "mrp": 20000,
                   "rate": 14000, "taxable": qty * 13000}]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"ar-{tag}-open",
                              payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation=f"ar-{tag}-all", payload={"receiptId": rid}))
    return cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"ar-{tag}-acc", payload={"receiptId": rid})).result


def _arrived(qb):  # noqa: ANN001
    return qb.dispatch(Query(name="custorder.getArrived", params={})).data


def _jobs(qb):  # noqa: ANN001
    return qb.dispatch(Query(name="messaging.getJobs", params={})).data


def test_an_order_waits_until_its_goods_are_accepted_and_is_then_set_aside(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    cid = _customer(cb, "a")
    oid = _order(cb, "a", cid, qty=10)
    assert _arrived(qb) == []
    result = _bill_and_accept(cb, "a")
    [arrived] = _arrived(qb)
    assert arrived["orderId"] == oid and arrived["status"] == "arrived"
    assert (arrived["reservedPacks"], arrived["wantedPacks"], arrived["reservedUnits"], arrived["reservedBatchNo"]) == (2, 2, 10, "AZ1001")
    assert arrived["reservedBatchId"] in [b["batchId"] for b in result["batches"]]
    assert qb.dispatch(Query(name="custorder.getOpen", params={})).data == []


def test_a_customer_who_agreed_to_messages_is_told_and_the_message_names_the_medicine(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _order(cb, "b", _customer(cb, "b"), qty=5)
    _bill_and_accept(cb, "b")
    [job] = _jobs(qb)
    assert (job["to"], job["kind"], job["status"]) == ("9820012345", "order_arrived", "queued")
    assert "Azithral 500" in job["body"] and "1 strip" in job["body"] and "Ramesh" in job["body"]
    assert _arrived(qb)[0]["told"] == "queued"


def test_a_customer_without_consent_or_a_phone_is_not_messaged_and_the_screen_says_to_tell_them(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _order(cb, "c1", _customer(cb, "c1", opt_in=False, name="Sita"), name="Sita")
    _order(cb, "c2", None, name="Walk-in")
    _order(cb, "c3", _customer(cb, "c3", phone=None, name="Gopal"), name="Gopal")
    _bill_and_accept(cb, "c")
    assert _jobs(qb) == []
    assert {o["customerName"]: o["told"] for o in _arrived(qb)} == {"Sita": "not_opted_in", "Walk-in": "in_person", "Gopal": "in_person"}


def test_the_oldest_order_is_served_first_and_a_short_delivery_is_shared_out_honestly(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    first = _order(cb, "d1", None, name="First", qty=15)
    second = _order(cb, "d2", None, name="Second", qty=15)
    _bill_and_accept(cb, "d", qty=4)                           # 4 strips (20 tablets) arrive for 30 wanted
    got = {o["orderId"]: o["reservedPacks"] for o in _arrived(qb)}
    assert got == {first: 3, second: 1}


def test_an_order_for_something_else_is_left_alone(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _catalogue(cb, med="prod-other", brand="Other 10")
    _order(cb, "e", None, med="prod-other", med_name="Other 10")
    _bill_and_accept(cb, "e")
    assert _arrived(qb) == []
    assert len(qb.dispatch(Query(name="custorder.getOpen", params={})).data) == 1


def test_an_order_already_sent_to_the_distributor_is_matched_too(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    oid = _order(cb, "f", None)
    cb.dispatch(Command(name="custorder.close", correlation="ar-f-close", payload={"orderId": oid, "outcome": "ordered"}))
    assert qb.dispatch(Query(name="custorder.getOpen", params={})).data == []
    _bill_and_accept(cb, "f")
    assert [o["orderId"] for o in _arrived(qb)] == [oid]


def test_what_is_set_aside_is_shown_at_the_counter_and_never_blocks_a_sale(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _order(cb, "g", None, name="Ramesh", qty=10)
    _bill_and_accept(cb, "g", qty=3)
    [batch] = qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": MED, "merge": True})).data
    assert (batch["reservedUnits"], batch["reservedFor"], batch["qty"]) == (10, ["Ramesh"], 15)
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="ar-g-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": MED, "qty": 15, "batchId": batch["batchId"]}, correlation="ar-g-a"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="ar-g-x"))      # sold it all: allowed
    assert _arrived(qb)[0]["reservedUnits"] == 10                                                                   # the note stands until the order is closed


def test_collecting_or_cancelling_closes_an_arrived_order_and_clears_the_note(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    oid = _order(cb, "h", None)
    _bill_and_accept(cb, "h", qty=4)
    cb.dispatch(Command(name="custorder.close", correlation="ar-h-close", payload={"orderId": oid, "outcome": "collected"}))
    assert _arrived(qb) == []
    [batch] = qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": MED})).data
    assert batch["reservedUnits"] == 0 and batch["reservedFor"] == []
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="custorder.close", correlation="ar-h-again", payload={"orderId": oid, "outcome": "cancelled"}))


def test_the_arrival_survives_a_rebuild_of_the_read_models(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb)
    _order(cb, "i", None)
    _bill_and_accept(cb, "i")
    projector = next(p for p in container["projections"].projectors if p.name == "proc_customer_orders")
    with container["db"].begin() as s:
        container["projections"].rebuild(s, projector)
    [arrived] = _arrived(qb)
    assert arrived["reservedUnits"] == 10 and arrived["reservedBatchNo"] == "AZ1001"
