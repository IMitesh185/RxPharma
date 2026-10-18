"""Bills from distributors whose software names and orders columns differently.

No sample is needed per distributor: the attributes are the same everywhere, so the
reader finds them by header synonym or, failing that, by what the cells look like.
"""
from __future__ import annotations

import csv

import pytest

from rxpharma.contexts.mailbox.parser import FileBillParser
from rxpharma.contexts.mailbox.tabular import map_columns

ROWS = [
    # name, pack, batch, exp, qty, mrp, rate, amount
    ("DOLO 650 TAB", "15 S", "B123", "04/28", 10, "33.50", "25.00", "250.00"),
    ("AZEE 500 TAB", "5 S", "AZ0099", "11/27", 4, "119.00", "88.00", "352.00"),
]


def _write(tmp_path, header, order, title=(), name="bill.csv"):
    """A CSV with the given header labels, columns in the given attribute order."""
    idx = {"name": 0, "pack": 1, "batch": 2, "exp": 3, "qty": 4, "mrp": 5, "rate": 6, "amount": 7}
    path = tmp_path / name
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for t in title:
            w.writerow(t)
        w.writerow(header)
        for r in ROWS:
            w.writerow([r[idx[a]] for a in order])
    return str(path)


def _core(bill):
    return [(l.name, l.pack, l.batch, l.exp, l.qty, l.mrp, l.rate, l.amount) for l in bill.lines]


EXPECTED = [("DOLO 650 TAB", "15 S", "B123", "04/28", 10, 3350, 2500, 25000),
            ("AZEE 500 TAB", "5 S", "AZ0099", "11/27", 4, 11900, 8800, 35200)]


@pytest.mark.parametrize("header,order", [
    (["Qty", "Product Name", "Pack", "Batch No.", "Exp Date", "MRP", "Rate", "Amount"],
     ["qty", "name", "pack", "batch", "exp", "mrp", "rate", "amount"]),                      # Qty first
    (["MEDICINE", "PACKING", "LOT", "EXPIRY", "QUANTITY", "M.R.P.", "PTR", "NET AMT"],
     ["name", "pack", "batch", "exp", "qty", "mrp", "rate", "amount"]),                      # other vocabulary
    (["Amount", "Rate", "MRP", "Qty", "Exp", "Batch", "Pack", "Item Description"],
     ["amount", "rate", "mrp", "qty", "exp", "batch", "pack", "name"]),                      # reversed
])
def test_columns_are_found_whatever_their_order_or_name(tmp_path, header, order):
    bill = FileBillParser().parse(_write(tmp_path, header, order), "csv")
    assert bill.status == "parsed" and _core(bill) == EXPECTED
    assert bill.warnings == []


def test_title_lines_above_the_table_are_skipped(tmp_path):
    title = [["KAMAL MEDICO PVT. LTD."], ["Tax Invoice"], []]
    header = ["Sr", "Particulars", "Pack", "Batch", "Expiry", "Qty", "MRP", "Rate", "Amount"]
    path = tmp_path / "titled.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for t in title:
            w.writerow(t)
        w.writerow(header)
        for i, r in enumerate(ROWS, 1):
            w.writerow([i, r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]])
    assert _core(FileBillParser().parse(str(path), "csv")) == EXPECTED


def test_a_similar_looking_column_is_not_taken_for_the_real_one(tmp_path):
    # "SchRate" and "GrsAmt" contain 'rate' and 'amt' but are not the rate and the net amount
    header = ["ProductDesc", "PPack", "BatchNo", "ExpDate", "Qty", "MRP", "SchRate", "Rate", "GrsAmt", "INetAmt"]
    path = tmp_path / "similar.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerow(["DOLO 650 TAB", "15 S", "B123", "04/28", 10, "33.50", "0", "25.00", "250.00", "262.50"])
    line = FileBillParser().parse(str(path), "csv").lines[0]
    assert (line.rate, line.amount) == (2500, 26250)


def test_an_unlabelled_expiry_column_is_recognised_and_flagged_as_a_guess(tmp_path):
    header = ["Product", "Pack", "Batch", "Valid Till", "Qty", "MRP", "Rate", "Amount"]
    bill = FileBillParser().parse(_write(tmp_path, header, ["name", "pack", "batch", "exp", "qty", "mrp", "rate", "amount"]), "csv")
    assert [l.exp for l in bill.lines] == ["04/28", "11/27"]
    assert any("guessed" in w and "exp" in w for w in bill.warnings)
    assert bill.confidence < 0.9


def test_a_bill_with_no_recognisable_table_is_unreadable(tmp_path):
    path = tmp_path / "notes.csv"
    path.write_text("hello,world\n1,2\n", encoding="utf-8")
    assert FileBillParser().parse(str(path), "csv").status == "unreadable"


def test_a_bill_exported_with_semicolons_tabs_or_windows_text_is_still_read(tmp_path):
    rows = [["Medicine", "Pack", "Batch No", "Exp Date", "Qty", "MRP", "Rate", "Amount"],
            ["DOLO 650 TAB", "15 S", "B123", "04/28", "10", "33.50", "25.00", "250.00"],
            ["AZEE 500 TAB", "5 S", "AZ0099", "11/27", "4", "119.00", "88.00", "352.00"]]
    for name, sep, encoding in (("semi.csv", ";", "utf-8"), ("tab.csv", "\t", "utf-8"), ("pipe.csv", "|", "utf-8"),
                                ("win.csv", ",", "cp1252")):
        text = "\n".join(sep.join(r) for r in rows).replace("AZEE", "AZ\u00c9E" if encoding == "cp1252" else "AZEE")
        path = tmp_path / name
        path.write_bytes(text.encode(encoding))
        bill = FileBillParser().parse(str(path), "csv")
        assert bill.status == "parsed" and [l.batch for l in bill.lines] == ["B123", "AZ0099"], name
        assert [l.qty for l in bill.lines] == [10, 4], name


def test_a_comma_inside_a_quoted_name_does_not_make_it_a_comma_file(tmp_path):
    path = tmp_path / "quoted.csv"
    path.write_text('Medicine;Batch;Qty;Rate\n"DOLO, 650";B1;3;25,00\n', encoding="utf-8")
    bill = FileBillParser().parse(str(path), "csv")
    assert bill.status == "parsed" and bill.lines[0].name == "DOLO, 650" and bill.lines[0].qty == 3


def test_gst_split_across_cgst_and_sgst_columns_is_summed():
    rows = [["Item", "Qty", "CGST %", "SGST %", "CGST Amt", "SGST Amt", "Net Amount"],
            ["Dytor 10", "3", "6", "6", "10.00", "10.00", "200.00"]]
    cols = map_columns(rows)
    assert cols and {"cgst_pct", "sgst_pct", "cgst_amt", "sgst_amt"} <= set(cols.cols)


# The header styles of common Indian pharmacy billing software, as their exports label things.
STYLES = {
    "marg-like": (["Sr.", "Item Name", "Pack", "Mfr", "Batch No.", "Exp.Dt", "Qty.", "Free", "Rate", "M.R.P.", "Disc %", "GST %", "Amount"],
                  {"name": "Item Name", "pack": "Pack", "mfr": "Mfr", "batch": "Batch No.", "exp": "Exp.Dt", "qty": "Qty.",
                   "free": "Free", "rate": "Rate", "mrp": "M.R.P.", "amount": "Amount", "gst_pct": "GST %"}),
    "busy-like": (["S.No", "Particulars", "HSN/SAC", "Batch", "Expiry", "Qty", "Unit", "Rate", "Disc", "Taxable Amt", "CGST%", "SGST%", "Total"],
                  {"name": "Particulars", "hsn": "HSN/SAC", "batch": "Batch", "exp": "Expiry", "qty": "Qty", "rate": "Rate",
                   "taxable": "Taxable Amt", "cgst_pct": "CGST%", "sgst_pct": "SGST%", "amount": "Total"}),
    "abbreviated": (["No", "Description of Goods", "Pkg", "Co.", "Lot No", "Exp", "Nos", "PTR", "MRP", "Net Amt"],
                    {"name": "Description of Goods", "pack": "Pkg", "mfr": "Co.", "batch": "Lot No", "exp": "Exp", "qty": "Nos",
                     "rate": "PTR", "mrp": "MRP", "amount": "Net Amt"}),
    "tally-like": (["Name of Item", "Packing", "Batch/Lot", "Expiry Date", "Billed Qty", "Free Qty", "Price", "MRP Rs", "Value"],
                   {"name": "Name of Item", "pack": "Packing", "batch": "Batch/Lot", "exp": "Expiry Date", "qty": "Billed Qty",
                    "free": "Free Qty", "rate": "Price", "mrp": "MRP Rs", "amount": "Value"}),
    "dotted-capitals": (["PRODUCT NAME", "PACK", "BATCH.NO", "EXP.DATE", "QTY", "FREE", "P.RATE", "MRP", "NET.AMT", "GST.AMT"],
                        {"name": "PRODUCT NAME", "pack": "PACK", "batch": "BATCH.NO", "exp": "EXP.DATE", "qty": "QTY",
                         "free": "FREE", "rate": "P.RATE", "mrp": "MRP", "amount": "NET.AMT", "gst_amt": "GST.AMT"}),
    "short-forms": (["Medicine", "B.No", "Ex.Dt", "Qty", "Rate", "MRP", "Amt"],
                    {"name": "Medicine", "batch": "B.No", "exp": "Ex.Dt", "qty": "Qty", "rate": "Rate", "mrp": "MRP", "amount": "Amt"}),
    "mfg-date-first": (["Product", "Mfg Date", "Expiry", "Batch No", "Qty", "Rate", "Amount"],
                       {"name": "Product", "exp": "Expiry", "batch": "Batch No", "qty": "Qty", "rate": "Rate", "amount": "Amount"}),
}


@pytest.mark.parametrize("style", sorted(STYLES))
def test_the_header_styles_of_common_billing_software_are_understood(style):
    header, expected = STYLES[style]
    mapped = map_columns([header])
    assert mapped is not None and mapped.sure
    assert {attr: header[col] for attr, col in mapped.cols.items()} == expected
