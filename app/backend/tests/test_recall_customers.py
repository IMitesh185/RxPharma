"""Recall by batch (task 9.2): every lot of the batch, the buyers with names, phones and bills, the messages, and who
is still unreached."""
from __future__ import annotations

import pytest

from rxpharma.contexts.inventory.seed import seed_demo
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection

MED = "prod-dolo"


@pytest.fixture
def shop(container):
    seed_demo(container)
    return container["command_bus"], container["query_bus"]


def _customer(cb, tag, name, phone="9820011111", opt_in=True):  # noqa: ANN001
    return cb.dispatch(Command(name="customer.upsert", correlation=f"rc-cust-{tag}", payload={
        "name": name, "phone": phone, "remindOptIn": opt_in})).result["customerId"]


def _sell(cb, tag, batch_id, qty, customer=None):  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": customer} if customer else {}, correlation=f"rc-{tag}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": MED, "qty": qty, "batchId": batch_id}, correlation=f"rc-{tag}-a"))
    return sid, cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"rc-{tag}-x")).result["billNo"]


def _recall(cb, batch_id="batch-dolo-b", reason="contamination"):  # noqa: ANN001
    rid = cb.dispatch(Command(name="recall.issue", payload={"batchId": batch_id, "reason": reason}, correlation=f"rc-issue-{batch_id}")).result["recallId"]
    cb.dispatch(Command(name="recall.computeExposure", payload={"recallId": rid}, correlation=f"rc-exp-{rid}"))
    return rid


def _exposure(qb, rid):  # noqa: ANN001
    return qb.dispatch(Query(name="recall.getExposure", params={"recallId": rid})).data


def _jobs(qb):  # noqa: ANN001
    return qb.dispatch(Query(name="messaging.getJobs", params={})).data


def test_the_buyer_list_names_the_customer_the_bill_the_date_and_how_to_reach_them(shop):
    cb, qb = shop
    ramesh = _customer(cb, "r", "Ramesh")
    _, bill = _sell(cb, "a", "batch-dolo-b", 3, customer=ramesh)
    ex = _exposure(qb, _recall(cb))
    [buyer] = ex["buyers"]
    assert (buyer["customerName"], buyer["phone"], buyer["optIn"], buyer["qty"], buyer["billNo"]) == ("Ramesh", "9820011111", True, 3, bill)
    assert buyer["soldAt"] and buyer["customerId"] == ramesh
    assert ex["summary"]["buyers"] == 1 and ex["summary"]["unreached"] == 1


def test_a_recall_takes_every_lot_of_the_batch_number_and_only_that_batch(shop):
    cb, qb = shop
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="rc-cat", payload={
        "productId": "prod-two", "brand": "Two Lots 10", "molecule": "x", "strength": "10mg", "form": "tablet", "pack": "10s"}))
    lots = []
    for tag in ("a", "b"):
        imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"rc-two-{tag}", payload={
            "distributor": "Kamal", "invoiceNo": f"T-{tag}", "date": "2026-10-10",
            "lines": [{"medId": "prod-two", "medName": "Two Lots 10", "orderedQty": 2, "batchNo": "ZZ-100" if tag == "a" else "ZZ100",
                       "exp": "2028-01-31", "mrp": 5000, "rate": 3000}]}))
        rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"rc-two-o{tag}", payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
        cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation=f"rc-two-v{tag}", payload={"receiptId": rid}))
        lots.append(cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"rc-two-c{tag}", payload={"receiptId": rid})).result["batches"][0]["batchId"])
    other = cb.dispatch(Command(name="receiving.importInvoice", correlation="rc-two-x", payload={
        "distributor": "Kamal", "invoiceNo": "T-x", "date": "2026-10-10",
        "lines": [{"medId": "prod-two", "medName": "Two Lots 10", "orderedQty": 2, "batchNo": "ZZ-200", "exp": "2028-01-31", "mrp": 5000, "rate": 3000}]}))
    rid2 = cb.dispatch(Command(name="receiving.openReceipt", correlation="rc-two-ox", payload={"invoiceId": other.result["invoiceId"]})).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation="rc-two-vx", payload={"receiptId": rid2}))
    different = cb.dispatch(Command(name="receiving.acceptGoods", correlation="rc-two-cx", payload={"receiptId": rid2})).result["batches"][0]["batchId"]

    issued = cb.dispatch(Command(name="recall.issue", payload={"batchId": lots[0], "reason": "x"}, correlation="rc-two-issue")).result
    assert issued["lots"] == 2
    cb.dispatch(Command(name="recall.withdraw", payload={"recallId": issued["recallId"]}, correlation="rc-two-wd"))
    status = lambda b: qb.dispatch(Query(name="inventory.getBatch", params={"id": b})).data["status"]  # noqa: E731
    assert (status(lots[0]), status(lots[1]), status(different)) == ("recalled", "recalled", "saleable")
    [view] = qb.dispatch(Query(name="recall.getRecalls", params={})).data
    assert (view["lotCount"], view["brand"]) == (2, "Two Lots 10")


def test_buyers_from_both_lots_are_found_and_one_sale_is_one_row(shop):
    cb, qb = shop
    # two lots of the same batch number: add a second lot with the same number by receiving it
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="rc-c2", payload={
        "productId": "prod-pair", "brand": "Pair 5", "molecule": "x", "strength": "5mg", "form": "tablet", "pack": "10s"}))
    lot_ids = []
    for tag in ("a", "b"):
        imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"rc-p-{tag}", payload={
            "distributor": "Kamal", "invoiceNo": f"P-{tag}", "date": "2026-10-10",
            "lines": [{"medId": "prod-pair", "medName": "Pair 5", "orderedQty": 5, "batchNo": "PP-77", "exp": "2028-01-31", "mrp": 5000, "rate": 3000}]}))
        rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"rc-p-o{tag}", payload={"invoiceId": imp.result["invoiceId"]})).result["receiptId"]
        cb.dispatch(Command(name="receiving.verifyAllAsBilled", correlation=f"rc-p-v{tag}", payload={"receiptId": rid}))
        lot_ids.append(cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"rc-p-c{tag}", payload={"receiptId": rid})).result["batches"][0]["batchId"])
    sids = []
    for tag, lot in zip(("a", "b"), lot_ids):
        sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"rc-ps-{tag}")).result["saleId"]
        cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-pair", "qty": 4, "batchId": lot}, correlation=f"rc-pa-{tag}"))
        cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"rc-px-{tag}"))
        sids.append(sid)
    ex = _exposure(qb, _recall(cb, lot_ids[0]))
    assert sorted(b["saleId"] for b in ex["buyers"]) == sorted(sids)                  # buyers from both lots, each once
    assert all(b["billNo"] for b in ex["buyers"])


def test_messages_are_queued_only_for_customers_who_agreed_and_the_rest_are_listed_to_be_reached_otherwise(shop):
    cb, qb = shop
    yes = _customer(cb, "y", "Yes Kumar")
    no = _customer(cb, "n", "No Consent", phone="9820022222", opt_in=False)
    nophone = _customer(cb, "p", "No Phone", phone=None)
    for tag, who in (("y", yes), ("n", no), ("p", nophone), ("w", None)):
        _sell(cb, tag, "batch-dolo-b", 2, customer=who)
    rid = _recall(cb, reason="contamination")
    done = cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-notify")).result
    assert done == {"queued": 1, "not_opted_in": 1, "no_phone": 1, "no_customer": 1}
    [job] = _jobs(qb)
    assert job["to"] == "9820011111" and job["kind"] == "recall" and job["status"] == "queued"
    assert "Yes Kumar" in job["body"] and "DL650-2411" in job["body"] and "contamination" in job["body"] and "bill " in job["body"]
    ex = _exposure(qb, rid)
    by = {b["customerName"] or "(walk-in)": b["told"] for b in ex["buyers"]}
    assert by == {"Yes Kumar": "queued", "No Consent": "not_opted_in", "No Phone": "no_phone", "(walk-in)": "no_customer"}
    s = ex["summary"]
    assert (s["buyers"], s["messaged"], s["toCall"], s["noRecord"], s["reached"], s["unreached"]) == (4, 1, 1, 2, 1, 3)


def test_notifying_again_does_not_message_the_same_customer_twice_unless_asked(shop):
    cb, qb = shop
    _sell(cb, "t", "batch-dolo-b", 2, customer=_customer(cb, "t", "Twice"))
    rid = _recall(cb)
    cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-n1"))
    again = cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-n2")).result
    assert again["queued"] == 0 and len(_jobs(qb)) == 1
    cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid, "again": True, "message": "Please call us."}, correlation="rc-n3"))
    assert [j["body"] for j in _jobs(qb)].count("Please call us.") == 1 and len(_jobs(qb)) == 2


def test_the_pharmacist_can_mark_who_was_reached_another_way_and_the_list_shows_it(shop):
    cb, qb = shop
    no = _customer(cb, "n", "No Consent", opt_in=False)
    _sell(cb, "n", "batch-dolo-b", 2, customer=no)
    _, bill = _sell(cb, "w", "batch-dolo-b", 1)
    rid = _recall(cb)
    cb.dispatch(Command(name="recall.markContacted", payload={"recallId": rid, "customerId": no, "how": "phone"}, correlation="rc-m1"))
    walk = next(b for b in _exposure(qb, rid)["buyers"] if not b["customerId"])
    cb.dispatch(Command(name="recall.markContacted", payload={"recallId": rid, "saleId": walk["saleId"], "how": "in_person"}, correlation="rc-m2"))
    ex = _exposure(qb, rid)
    assert {b["contacted"] for b in ex["buyers"]} == {"phone", "in_person"}
    assert (ex["summary"]["reached"], ex["summary"]["unreached"], ex["summary"]["toCall"], ex["summary"]["noRecord"]) == (2, 0, 0, 0)
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="recall.markContacted", payload={"recallId": rid, "saleId": "nope", "how": "phone"}, correlation="rc-m3"))
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="recall.markContacted", payload={"recallId": rid, "how": "phone"}, correlation="rc-m4"))


def test_counting_the_buyers_again_keeps_who_was_told_and_who_was_reached(shop):
    cb, qb = shop
    _sell(cb, "k", "batch-dolo-b", 2, customer=_customer(cb, "k", "Kept"))
    rid = _recall(cb)
    cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-k1"))
    _sell(cb, "late", "batch-dolo-b", 1)                                # a sale after the first count
    cb.dispatch(Command(name="recall.computeExposure", payload={"recallId": rid}, correlation="rc-k2"))
    ex = _exposure(qb, rid)
    assert len(ex["buyers"]) == 2
    assert {b["customerName"]: b["told"] for b in ex["buyers"]}["Kept"] == "queued"


def test_a_recall_read_model_is_rebuilt_with_everything_on_it(shop, container):
    cb, qb = shop
    _sell(cb, "rb", "batch-dolo-b", 2, customer=_customer(cb, "rb", "Rebuilt"))
    rid = _recall(cb)
    cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-rb"))
    projector = next(p for p in container["projections"].projectors if p.name == "inv_recalls")
    with container["db"].begin() as s:
        container["projections"].rebuild(s, projector)
    [buyer] = _exposure(qb, rid)["buyers"]
    assert (buyer["customerName"], buyer["told"], buyer["billNo"] != "") == ("Rebuilt", "queued", True)


def test_notifying_before_anyone_has_been_counted_is_refused(shop):
    cb, _ = shop
    rid = cb.dispatch(Command(name="recall.issue", payload={"batchId": "batch-dolo-b", "reason": "x"}, correlation="rc-early")).result["recallId"]
    with pytest.raises(DomainRejection, match="work out who bought it"):
        cb.dispatch(Command(name="recall.notifyCustomers", payload={"recallId": rid}, correlation="rc-early-n"))
