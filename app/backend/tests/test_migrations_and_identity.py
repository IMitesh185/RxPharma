"""Columns added after a shop's database was made, the distributor GSTIN in the duplicate check, and one
distributor never carrying two spellings."""
from __future__ import annotations

import pytest
from sqlalchemy import text

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.db import Database
from rxpharma.kernel.ports import FetchedBill

from test_bill_import_medica import CSV, _medica_in_receiving
from test_mailbox import _allow, _configure, _service


def test_a_database_made_by_an_older_build_gets_the_new_columns_and_keeps_its_rows(tmp_path):
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    db = Database(url)
    db.create_all()
    with db.begin() as s:
        s.execute(text("INSERT INTO rcv_purchase_invoices (invoice_id, distributor, invoice_no, date, amount, status, source, vendor_gstin)"
                       " VALUES ('i1', 'Kamal', 'S-1', '2026-10-12', 100, 'imported', 'manual', 'X')"))
        s.execute(text("ALTER TABLE rcv_purchase_invoices DROP COLUMN vendor_gstin"))      # what an older build had
    again = Database(url)
    again.create_all()
    with again.session() as s:
        row = s.execute(text("SELECT invoice_id, distributor, vendor_gstin FROM rcv_purchase_invoices")).one()
    assert tuple(row) == ("i1", "Kamal", "")                      # the old row survives; the new column is empty, not missing
    assert again.add_missing_columns() == []                      # and nothing is added twice


def _line():
    return {"medName": "Dolo 650", "orderedQty": 1, "batchNo": "B1", "exp": "2028-01-31", "mrp": 3350, "rate": 2500}


def _import(cb, corr, distributor, gstin="", date="2026-10-12"):  # noqa: ANN001
    return cb.dispatch(Command(name="receiving.importInvoice", correlation=corr, payload={
        "distributor": distributor, "invoiceNo": "S-/1", "date": date, "vendorGstin": gstin, "lines": [_line()]}))


def test_two_distributors_that_number_bills_alike_are_not_duplicates_when_their_gstins_differ(container):
    cb = container["command_bus"]
    _import(cb, "g1", "Kamal Medico", gstin="27AAACK6801E1ZV")
    _import(cb, "g2", "Kamal Medico", gstin="27BBBBB1111B1Z5")           # same name and number, another firm
    with pytest.raises(DomainRejection) as e:
        _import(cb, "g3", "Kamal Medico", gstin="27aaack6801e1zv")      # the first again (case does not matter)
    assert e.value.code == ErrorCode.DUPLICATE_INVOICE


def test_a_bill_without_a_gstin_still_matches_by_name_number_and_date(container):
    cb = container["command_bus"]
    _import(cb, "n1", "Kamal Medico")
    with pytest.raises(DomainRejection) as e:
        _import(cb, "n2", "Kamal Medico", gstin="27AAACK6801E1ZV")
    assert e.value.code == ErrorCode.DUPLICATE_INVOICE


def test_the_csv_and_the_pdf_of_one_bill_are_the_same_bill_whatever_the_spelling(container):
    cb = container["command_bus"]
    _import(cb, "s1", "KAMAL MEDICO PVT. LTD.")
    with pytest.raises(DomainRejection) as e:
        _import(cb, "s2", "KAMAL MEDICO PVT LTD")
    assert e.value.code == ErrorCode.DUPLICATE_INVOICE


def test_gstin_is_kept_on_the_invoice_and_survives_a_rebuild(container):
    cb, qb, db, projections = (container[k] for k in ("command_bus", "query_bus", "db", "projections"))
    inv = _import(cb, "r1", "Kamal Medico", gstin="27AAACK6801E1ZV").result["invoiceId"]
    from rxpharma.contexts.receiving.projectors import InvoiceRow
    projector = next(p for p in projections.projectors if p.name == "rcv_purchase_invoices")
    with db.begin() as s:
        projections.rebuild(s, projector)
    with db.session() as s:
        assert s.get(InvoiceRow, inv).vendor_gstin == "27AAACK6801E1ZV"


def test_a_bill_from_a_known_sender_takes_the_distributors_name_from_the_master(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb, name="Kamal Medico", email="sales@kamalmedico.in")        # how the shop spells this distributor
    svc, fetch_id = _medica_in_receiving(container, tmp_path)           # the file prints "KAMAL MEDICO PVT. LTD."
    assert svc.bring_in(fetch_id)["ok"]
    inbound = qb.dispatch(Query(name="receiving.getInbound", params={})).data
    assert [i["distributor"] for i in inbound] == ["Kamal Medico"]


def test_a_printed_name_that_matches_a_master_entry_on_letters_takes_the_masters_spelling(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb, name="Kamal Medico Pvt Ltd", email="someone-else@example.com")     # sender unknown, name matches
    content = open(CSV, "rb").read()
    fetched = FetchedBill(uid="m2::medica.csv", sender="Other <someone-else@example.com>", subject="Invoice",
                          received_at="2026-10-12T15:00:00", filename="medica.csv", fmt="csv", content=content)
    svc, _ = _service(container, [fetched], tmp_path)
    svc.fetch_once()
    fetch_id = qb.dispatch(Query(name="mailbox.getInbound", params={})).data[0]["fetchId"]
    assert svc.bring_in(fetch_id)["ok"]
    assert [i["distributor"] for i in qb.dispatch(Query(name="receiving.getInbound", params={})).data] == ["Kamal Medico Pvt Ltd"]
