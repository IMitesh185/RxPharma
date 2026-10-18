"""The Medica Ultimate bill (Kamal Medico invoice S-/233396) in its CSV and legacy .xls forms.

Both files are the same bill: 7 lines, 19 strips, payable 2332.90 (2333 after round-off).
"""
from __future__ import annotations

import json
import os

import pytest
from sqlalchemy import select

from rxpharma.contexts.mailbox.parser import FileBillParser, _clean_batch, _norm_exp
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.event_store import EventRow
from rxpharma.kernel.ports import FetchedBill

from test_mailbox import _allow, _configure, _service

DATA = os.path.join(os.path.dirname(__file__), "data")
CSV = os.path.join(DATA, "medica_S-233396.csv")
XLS = os.path.join(DATA, "medica_S-233396.xls")

# name, batch, qty, mrp (paise), pack
EXPECTED = [
    ("DYTOR-10 TAB", "6GK0547", 3, 11651, "15 S"),
    ("DYTOR-5 TAB", "6SN1370", 4, 8135, "15 S"),
    ("PRADAXA 75 CAP", "505099", 1, 67300, "10 S"),
    ("ATORFIT-CV-10 CAP", "S26051E", 2, 33656, "15 S"),
    ("TG-TOR-5 TAB(DPCO)", "DGA726001A", 3, 9618, "10 S"),
    ("FERTYL TAB", "AFTL2601", 3, 9420, "10 S"),
    ("MARVELLA LP TAB", "MAP2603", 3, 17100, "10 S"),
]


@pytest.mark.parametrize("path,fmt", [(CSV, "csv"), (XLS, "xls")])
def test_medica_bill_is_read_in_full(path, fmt):
    bill = FileBillParser().parse(path, fmt)
    assert bill.status == "parsed"
    assert bill.invoice_no == "S-/233396"
    assert bill.distributor == "KAMAL MEDICO PVT. LTD."
    assert bill.total_items == 19
    assert [(l.name, l.batch, l.qty, l.mrp, l.pack) for l in bill.lines] == EXPECTED
    # line amounts are the net payable (after discount and GST) and add up to the invoice
    assert sum(l.amount for l in bill.lines) == 233290


def test_xls_and_csv_read_the_same_bill():
    csv_bill = FileBillParser().parse(CSV, "csv")
    xls_bill = FileBillParser().parse(XLS, "xls")
    assert [(l.name, l.batch, l.qty, l.mrp, l.rate, l.amount, l.pack) for l in xls_bill.lines] == \
           [(l.name, l.batch, l.qty, l.mrp, l.rate, l.amount, l.pack) for l in csv_bill.lines]


def test_a_numeric_batch_keeps_its_digits():
    # a spreadsheet stores 505099 as a number; it must not become "505099.00"
    assert _clean_batch("505099.00") == "505099"
    assert _clean_batch("6GK0547") == "6GK0547"
    assert _clean_batch("12E3") == "12E3"
    assert _clean_batch("0012") == "0012"


def test_an_unreadable_xls_says_so(tmp_path):
    broken = tmp_path / "broken.xls"
    broken.write_bytes(b"not a spreadsheet")
    assert FileBillParser().parse(str(broken), "xls").status == "unreadable"


def test_the_bill_carries_what_the_cost_needs():
    bill = FileBillParser().parse(CSV, "csv")
    by_batch = {l.batch: l for l in bill.lines}
    dytor = by_batch["6GK0547"]
    assert (dytor.gst_bps, dytor.hsn, dytor.product_code, dytor.free) == (500, "30049079", "4369", 0)
    # net 271.24 less 2 x 6.46 GST = the value before tax
    assert dytor.taxable == 25832
    # FERTYL: a printed scheme discount plus the cash discount make it cheaper than rate x qty
    fertyl = by_batch["AFTL2601"]
    assert fertyl.taxable == 17409 and fertyl.taxable < fertyl.rate * fertyl.qty
    assert bill.vendor_gstin == "27AAACK6801E1ZV" and bill.buyer_gstin == "27ACAPS4364F1ZK"
    assert bill.warnings == []                      # the sample bill is internally consistent


def test_expiry_is_read_as_month_and_year():
    # the export prints a full date; the strip prints MM/YY, and receiving needs MM/YY
    assert _norm_exp("31/05/2028") == "05/28"
    assert _norm_exp("05/28") == "05/28"
    assert _norm_exp("2028-05-31") == "05/28"
    assert _norm_exp("") == ""
    assert [l.exp for l in FileBillParser().parse(CSV, "csv").lines][:2] == ["05/28", "06/29"]


def test_a_bill_that_does_not_add_up_says_so(tmp_path):
    rows = open(CSV, encoding="utf-8").read().splitlines()
    head, first = rows[0].split(","), rows[1].split(",")
    first[head.index("INetAmt")] = "999.99"          # one line altered
    bad = tmp_path / "bad.csv"
    bad.write_text("\n".join([rows[0], ",".join(first), *rows[2:]]), encoding="utf-8")
    bill = FileBillParser().parse(str(bad), "csv")
    assert bill.status == "parsed"
    assert any("add up" in w for w in bill.warnings)


def test_missing_batch_numbers_are_flagged(tmp_path):
    rows = open(CSV, encoding="utf-8").read().splitlines()
    head, first = rows[0].split(","), rows[1].split(",")
    first[head.index("BatchNo")] = ""
    bad = tmp_path / "nobatch.csv"
    bad.write_text("\n".join([rows[0], ",".join(first), *rows[2:]]), encoding="utf-8")
    assert any("without a batch number" in w for w in FileBillParser().parse(str(bad), "csv").warnings)


def _medica_in_receiving(container, tmp_path):  # noqa: ANN001
    cb = container["command_bus"]
    _configure(cb)
    _allow(cb, name="KAMAL MEDICO PVT. LTD.", email="sales@kamalmedico.in")
    content = open(CSV, "rb").read()
    fetched = FetchedBill(uid="m1::medica.csv", sender="Kamal <sales@kamalmedico.in>", subject="Invoice S-233396",
                          received_at="2026-10-12T15:00:00", filename="medica.csv", fmt="csv", content=content)
    svc, _ = _service(container, [fetched], tmp_path)
    svc.fetch_once()
    fetch_id = container["query_bus"].dispatch(Query(name="mailbox.getInbound", params={})).data[0]["fetchId"]
    return svc, fetch_id


def test_the_medica_bill_reaches_receiving_with_real_dates_and_extras(container, tmp_path):
    svc, fetch_id = _medica_in_receiving(container, tmp_path)
    r = svc.bring_in(fetch_id)
    assert r["ok"] and r["lines"] == 7
    with container["db"].session() as s:
        ev = s.execute(select(EventRow).where(EventRow.type == "InvoiceImported")).scalars().one()
    p = json.loads(ev.payload)
    assert p["date"] == "2026-10-12" and p["buyerGstin"] == "27ACAPS4364F1ZK"
    first = p["lines"][0]
    assert first["exp"] == "2028-05-31"               # a real date, not blank
    assert (first["batchNo"], first["orderedQty"], first["gstRateBps"], first["hsn"], first["taxable"]) == \
           ("6GK0547", 3, 500, "30049079", 25832)


def test_a_bill_addressed_to_another_shop_is_called_out(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="printing.saveSettings", correlation="shop-gst",
                        payload={"version": 0, "pharmacy": {"name": "Other Chemist", "gstin": "27ZZZZZ9999Z1Z9"}}))
    _, fetch_id = _medica_in_receiving(container, tmp_path)
    bill = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data
    assert "not to this shop" in bill["warnings"][0]
    # the right GSTIN gives no such warning
    cb.dispatch(Command(name="printing.saveSettings", correlation="shop-gst-2",
                        payload={"version": 1, "pharmacy": {"name": "Sneh", "gstin": "27ACAPS4364F1ZK"}}))
    bill = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data
    assert bill["warnings"] == []


def test_the_same_invoice_number_in_a_new_year_is_not_a_duplicate(container):
    cb = container["command_bus"]
    line = {"medName": "Dolo 650", "orderedQty": 1, "batchNo": "B1", "exp": "2028-01-31", "mrp": 3350, "rate": 2500}
    base = {"distributor": "KAMAL MEDICO PVT. LTD.", "invoiceNo": "S-/1", "lines": [line]}
    cb.dispatch(Command(name="receiving.importInvoice", payload={**base, "date": "2026-04-02"}, correlation="y1"))
    cb.dispatch(Command(name="receiving.importInvoice", payload={**base, "date": "2027-04-03"}, correlation="y2"))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.importInvoice", payload={**base, "date": "2027-04-03"}, correlation="y3"))
    assert e.value.code == ErrorCode.DUPLICATE_INVOICE
