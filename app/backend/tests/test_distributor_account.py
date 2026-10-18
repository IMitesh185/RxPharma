"""Distributor account (the ledger a shopkeeper reads). Proves the two composed
reads: `distributor.getDirectory` (who I owe + their latest bill + a pinned grand
total) and `distributor.getAccount` (every purchase bill, simply Paid or Unpaid).

Payment is bill-level and the pharmacist's choice: any bill can be paid in any
order (a newer one while an older stays open), several can be clubbed, or a whole
account cleared. A bounced cheque reopens a bill and adds a penalty to what's
owed. The honest invariant: owed == Σ the unpaid bills (amount + any penalty)."""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _catalogue(cb, pid: str) -> None:
    cb.dispatch(Command(
        name="inventory.catalogueProduct",
        payload={"productId": pid, "brand": "B", "molecule": "m", "strength": "10mg", "form": "tablet"},
        correlation=f"cat-{pid}",
    ))


def _receive_accept(cb, corr, distributor, invoice_no, day, med, qty, rate) -> str:
    """Import -> verify (full) -> accept one bill: the only doorway to a payable."""
    imp = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": distributor, "invoiceNo": invoice_no, "date": day,
        "lines": [{"medId": med, "orderedQty": qty, "batchNo": f"{invoice_no}-B",
                   "exp": "2027-06-30", "mrp": rate * 2, "rate": rate}],
    }, correlation=f"{corr}-imp"))
    invoice_id, line_id = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": invoice_id},
                              correlation=f"{corr}-open")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line_id, "batchNo": f"{invoice_no}-B",
        "exp": "2027-06-30", "mrp": rate * 2, "receivedQty": qty,
    }, correlation=f"{corr}-ver"))
    cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid}, correlation=f"{corr}-acc"))
    return invoice_id


def _account(qb, distributor):  # noqa: ANN001, ANN201
    return qb.dispatch(Query(name="distributor.getAccount", params={"distributor": distributor})).data


def test_pharmacist_pays_a_chosen_bill_others_stay_unpaid(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    _receive_accept(cb, "b1", "DistCo", "DC-1", "2026-07-10", "prod-p", qty=100, rate=1400)   # ₹1400 (older)
    new = _receive_accept(cb, "b2", "DistCo", "DC-2", "2026-07-20", "prod-p", qty=50, rate=1400)  # ₹700 (newer)
    old_amt, new_amt = 100 * 1400, 50 * 1400

    # pay the NEWER bill while the older stays open — no forced oldest-first
    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "DistCo", "invoiceIds": [new], "method": "cheque",
        "reference": "555001", "paidAt": "2026-07-22",
    }, correlation="pay-new"))

    acct = _account(qb, "DistCo")
    bills = {b["invoiceNo"]: b for b in acct["bills"]}
    assert bills["DC-2"]["paid"] is True and bills["DC-2"]["outstanding"] == 0
    assert bills["DC-2"]["method"] == "cheque" and bills["DC-2"]["reference"] == "555001"
    assert bills["DC-2"]["paidAt"] == "2026-07-22"
    assert bills["DC-1"]["paid"] is False and bills["DC-1"]["outstanding"] == old_amt   # older still open
    assert acct["owed"] == old_amt and acct["paidAmount"] == new_amt
    assert sum(b["outstanding"] for b in acct["bills"]) == acct["owed"]


def test_club_pay_all_unpaid_clears_the_account(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    a = _receive_accept(cb, "c1", "BulkCo", "BC-1", "2026-07-10", "prod-p", qty=100, rate=1400)
    b = _receive_accept(cb, "c2", "BulkCo", "BC-2", "2026-07-20", "prod-p", qty=50, rate=1400)

    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "BulkCo", "invoiceIds": [a, b], "method": "upi", "reference": "UPI-9",
    }, correlation="club"))

    acct = _account(qb, "BulkCo")
    assert acct["owed"] == 0 and all(x["paid"] for x in acct["bills"])


def test_no_payment_leaves_every_bill_unpaid(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-q")
    _receive_accept(cb, "u1", "PayLater Co", "PL-1", "2026-07-15", "prod-q", qty=20, rate=1000)
    acct = _account(qb, "PayLater Co")
    assert acct["owed"] == 20 * 1000
    assert all(b["paid"] is False for b in acct["bills"])
    assert acct["bills"][0]["outstanding"] == 20 * 1000


def test_bounced_cheque_reopens_bill_and_adds_penalty(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    bill = _receive_accept(cb, "x1", "BounceCo", "BN-1", "2026-07-10", "prod-p", qty=100, rate=1400)  # ₹1400
    amt = 100 * 1400

    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "BounceCo", "invoiceIds": [bill], "method": "cheque", "reference": "770",
    }, correlation="pay"))
    assert _account(qb, "BounceCo")["owed"] == 0

    # the cheque bounces: reopen with a ₹250 penalty
    cb.dispatch(Command(name="payments.reopenBill", payload={
        "invoiceId": bill, "penalty": 25000, "reason": "cheque bounced",
    }, correlation="bounce"))
    after = _account(qb, "BounceCo")
    b0 = after["bills"][0]
    assert b0["paid"] is False and b0["penalty"] == 25000
    assert b0["outstanding"] == amt + 25000
    assert after["owed"] == amt + 25000                    # bill + bounce charge

    # re-paying now settles the bill together with its penalty
    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "BounceCo", "invoiceIds": [bill], "method": "cash",
    }, correlation="repay"))
    done = _account(qb, "BounceCo")
    assert done["owed"] == 0 and done["bills"][0]["paid"] is True


def test_directory_owed_is_sum_of_unpaid_bills(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    _receive_accept(cb, "d1", "DistCo", "DC-1", "2026-07-10", "prod-p", qty=100, rate=1400)
    paid = _receive_accept(cb, "d2", "DistCo", "DC-2", "2026-07-20", "prod-p", qty=50, rate=1400)
    _receive_accept(cb, "d3", "Other Co", "OT-9", "2026-07-18", "prod-p", qty=10, rate=1400)

    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "DistCo", "invoiceIds": [paid], "method": "cash",
    }, correlation="pay-d2"))

    directory = qb.dispatch(Query(name="distributor.getDirectory", params={})).data
    rows = {r["name"]: r for r in directory["rows"]}
    assert rows["DistCo"]["owed"] == 100 * 1400            # only the unpaid bill
    assert rows["DistCo"]["lastBillNo"] == "DC-2"          # newest surfaced whether paid or not
    assert rows["DistCo"]["billCount"] == 2
    assert rows["Other Co"]["owed"] == 10 * 1400
    assert directory["totalOwed"] == sum(r["owed"] for r in directory["rows"])
    assert directory["totalOwed"] == 110 * 1400


def test_settling_rejects_wrong_distributor_and_already_paid(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-p")
    bill = _receive_accept(cb, "v1", "RealCo", "RC-1", "2026-07-10", "prod-p", qty=10, rate=1400)

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="payments.settleBills", payload={
            "distributor": "Imposter Co", "invoiceIds": [bill], "method": "cash",
        }, correlation="wrong-dist"))
    assert e.value.code == ErrorCode.VALIDATION_FAILED

    cb.dispatch(Command(name="payments.settleBills", payload={
        "distributor": "RealCo", "invoiceIds": [bill], "method": "cash",
    }, correlation="pay-once"))
    with pytest.raises(DomainRejection) as e2:                # nothing left to settle
        cb.dispatch(Command(name="payments.settleBills", payload={
            "distributor": "RealCo", "invoiceIds": [bill], "method": "cash",
        }, correlation="pay-twice"))
    assert e2.value.code == ErrorCode.NOTHING_TO_SETTLE
