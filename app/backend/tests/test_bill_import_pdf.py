"""The text layer of a printed tax invoice (Kamal Medico S-/233396) read into lines.

The fixture is the table and totals text of the real PDF, without the bank and tax-portal
details the file also carries. It must agree with the same bill's CSV.
"""
from __future__ import annotations

import os

from rxpharma.contexts.mailbox.parser import FileBillParser, _lines_from_text

DATA = os.path.join(os.path.dirname(__file__), "data")
CSV = os.path.join(DATA, "medica_S-233396.csv")

PDF_TEXT = """\
30049079 DYTOR-10 TAB 15 S CP3 05/28 6GK0547 3 A36 116.51 88.77 266.31 3.00 258.32 2.5 6.46 2.5 6.46
30049079 DYTOR-5 TAB 15 S CIP 06/29 6SN1370 4 A46 81.35 61.98 247.92 3.00 240.48 2.5 6.01 2.5 6.01
30049099 PRADAXA 75 CAP 10 S BOE 08/28 505099 1 H53 673.00 538.40 538.40 3.00 522.25 2.5 13.06 2.5 13.06
30043190 ATORFIT-CV-10 CAP 15 S SAF 04/28 S26051E 2 J30 336.56 256.43 512.86 3.00 497.47 2.5 12.44 2.5 12.44
30049099 TG-TOR-5 TAB(DPCO) 10 S UNI 05/29 DGA726001A 3 K18 96.18 73.28 219.84 3.00 213.24 2.5 5.33 2.5 5.33
30043919 FERTYL TAB 10 S AR_ 09/30 AFTL2601 3 35.90 L24 94.20 71.79 215.37 3.00 174.09 2.5 4.35 2.5 4.35
21069099 FP-MARVELLA LP TAB 10 S PHA 05/29 MAP2603 3 65.15 S6 171.00 130.29 390.87 3.00 315.95 2.5 7.90 2.5 7.90
IRN : 01c6cf9467b1c81056248df61b62e44fd21c35de69234002546afdf8a0e29d57 GST LEGAL NAME : KAMAL MEDICO PVT LTD
2391.57 101.05 0.00 68.72 2221.80 0.00 2.50% 55.55 2.50% 55.55 2332.90
2391.57 101.05 0.00 68.72 2221.80 0.00 55.55 55.55 2332.90
2332.90
0.00
2333.00
No. Of Prod : 7 Total QTY : 19
"""


def test_the_rows_of_a_printed_invoice_are_read():
    bill = FileBillParser()._from_text(PDF_TEXT, confidence=0.6)
    assert bill.status == "parsed" and len(bill.lines) == 7 and bill.total_items == 19
    assert bill.distributor == "KAMAL MEDICO PVT LTD"
    # the invoice total is the 2333.00 round-off, not the 2391.57 gross or a column total
    assert bill.bill_value == 233300
    assert bill.warnings == []


def test_the_scheme_amount_is_not_mistaken_for_a_free_quantity():
    lines = {l.batch: l for l in _lines_from_text(PDF_TEXT)}
    fertyl = lines["AFTL2601"]
    assert (fertyl.qty, fertyl.free) == (3, 0)               # 35.90 under DISC is money, already in the taxable value
    assert fertyl.taxable == 17409 and fertyl.amount == 18279
    assert lines["6GK0547"].gst_bps == 500


def test_the_pdf_and_the_csv_of_one_bill_agree():
    pdf = {l.batch: l for l in _lines_from_text(PDF_TEXT)}
    csv_bill = FileBillParser().parse(CSV, "csv")
    assert set(pdf) == {l.batch for l in csv_bill.lines}
    for l in csv_bill.lines:
        p = pdf[l.batch]
        assert (p.qty, p.mrp, p.rate, p.amount, p.taxable, p.gst_bps, p.exp, p.pack, p.hsn) == \
               (l.qty, l.mrp, l.rate, l.amount, l.taxable, l.gst_bps, l.exp, l.pack, l.hsn)


def test_a_missing_row_is_called_out():
    short = "\n".join(PDF_TEXT.splitlines()[1:])               # the first medicine is lost
    bill = FileBillParser()._from_text(short, confidence=0.6)
    assert bill.status == "parsed" and len(bill.lines) == 6
    assert any("units" in w for w in bill.warnings)


def test_number_and_date_come_from_the_file_name_when_the_bill_has_none(tmp_path):
    parser = FileBillParser()
    bill = parser._from_text(PDF_TEXT, confidence=0.6)
    bill = parser._with_name_hints(bill, str(tmp_path / "x_SI_S-_233396_12102026.pdf"))
    assert (bill.invoice_no, bill.date) == ("S-/233396", "12/10/2026")
    assert "file name" in bill.warnings[0]
    other = parser._with_name_hints(parser._from_text(PDF_TEXT, 0.6), str(tmp_path / "invoice.pdf"))
    assert other.invoice_no == "" and other.warnings == []     # nothing guessed from an unhelpful name
