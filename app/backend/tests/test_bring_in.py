"""Taking a bill that arrived by mail into receiving.

Until this runs, a parsed bill is only a document: the medicines it names cannot be
verified and cannot become stock. This is the seam between the two, and the point
where a printed "04/28" has to become a date the system can compare against today.
"""
from __future__ import annotations

from rxpharma.contexts.mailbox.service import _iso_date, _iso_expiry
from rxpharma.contracts.envelopes import Query

from test_mailbox import _allow, _configure, _csv_bill, _service


def _bring_in(container, tmp_path):  # noqa: ANN001
    cb = container["command_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_csv_bill()], tmp_path)
    svc.fetch_once()
    inbound = container["query_bus"].dispatch(Query(name="mailbox.getInbound", params={})).data
    return svc, inbound[0]["fetchId"]


def test_a_read_bill_becomes_an_invoice_with_an_open_receipt(container, tmp_path):
    """The medicines the bill named arrive in receiving, ready to verify."""
    svc, fetch_id = _bring_in(container, tmp_path)
    qb = container["query_bus"]

    r = svc.bring_in(fetch_id)
    assert r["ok"] and r["lines"] == 3

    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": r["invoiceId"]})).data
    assert inv["invoiceNo"] == "INV-2045" and inv["distributor"] == "AMI Enterprises"
    assert [(l["medName"], l["orderedQty"], l["batchNo"]) for l in inv["lines"]] == [
        ("Dolo 650", 10, "DL650-A"), ("Crocin 650", 6, "CR650-B"), ("Digene Bottle", 2, "DG-01"),
    ]

    receipt = qb.dispatch(Query(name="receiving.getReceipt", params={"id": r["receiptId"]})).data
    assert receipt["status"] == "opened"


def test_the_bill_leaves_the_inbox_once_taken_in(container, tmp_path):
    """A bill already in receiving must not sit in the queue inviting a second go."""
    svc, fetch_id = _bring_in(container, tmp_path)
    qb = container["query_bus"]

    svc.bring_in(fetch_id)
    assert qb.dispatch(Query(name="mailbox.getInbound", params={})).data == []
    bill = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data
    assert bill["broughtIn"] is True


def test_taking_the_same_bill_in_twice_does_not_duplicate_it(container, tmp_path):
    """Pressing the button again re-opens the same receipt rather than importing
    the goods a second time."""
    svc, fetch_id = _bring_in(container, tmp_path)
    first, second = svc.bring_in(fetch_id), svc.bring_in(fetch_id)
    assert first["invoiceId"] == second["invoiceId"]
    assert first["receiptId"] == second["receiptId"]


def test_an_unread_bill_is_refused_rather_than_half_imported(container, tmp_path):
    """A scanned bill nobody could read has no medicines to bring in, and inventing
    an empty invoice would be worse than saying so."""
    svc, _ = _bring_in(container, tmp_path)
    assert svc.bring_in("no-such-bill") == {"ok": False, "reason": "not_read"}


def test_a_printed_expiry_becomes_the_last_day_of_that_month():
    """Medicine expires at the END of its stated month; receiving needs a real date."""
    assert _iso_expiry("04/28") == "2028-04-30"
    assert _iso_expiry("02/28") == "2028-02-29"        # a leap year, counted properly
    assert _iso_expiry("12/27") == "2027-12-31"
    assert _iso_expiry("") == "" and _iso_expiry("13/27") == ""   # never a made-up date


def test_a_bill_date_is_read_day_first():
    """Indian bills print DD/MM/YYYY - reading 25/07 as a month would be a year out."""
    assert _iso_date("25/07/2026") == "2026-07-25"
    assert _iso_date("2026-07-25") == "2026-07-25"
    assert _iso_date("") == ""
