"""Mailbox (Receiving import, Stage 1) — connecting a distributor mailbox and
auto-collecting bill files. Fetching is proven with a fake IMAP adapter (no
network, no real credentials). The app password is sealed at rest and never
surfaces in a view, the queue, or the stored row; re-sweeping is idempotent."""
from __future__ import annotations

import pytest

from rxpharma.contexts.mailbox import MailConfigRow, MailInboundRow
from rxpharma.contexts.mailbox.crypto import DpapiCrypto
from rxpharma.contexts.mailbox.fetcher import _fmt_of
from rxpharma.contexts.mailbox.parser import FileBillParser
from rxpharma.contexts.mailbox.service import MailFetchService
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.ports import FetchedBill

_PW = "abcd efgh ijkl mnop"

_CSV_BILL = (
    b"Invoice No,INV-2045\n"
    b"Distributor,AMI Enterprises\n"
    b"Date,2026-08-05\n"
    b"Product,Batch,Expiry,Qty,MRP,Rate,Amount\n"
    b"Dolo 650,DL650-A,2027-03,10,32.00,24.50,245.00\n"
    b"Crocin 650,CR650-B,2027-06,6,49.54,38.00,228.00\n"
    b"Digene Bottle,DG-01,2026-12,2,138.00,110.00,220.00\n"
    b"Grand Total,,,,,,693.00\n"
)


class FakeFetcher:
    """Stands in for IMAP — returns canned attachments and records the creds it
    was called with, so a test can assert the mailbox was opened with the right
    login and the *decrypted* password."""

    def __init__(self, bills: list[FetchedBill]) -> None:
        self._bills = bills
        self.creds = None
        self.allow = None
        self.calls = 0

    def fetch_bills(self, creds, allow, limit=50):  # noqa: ANN001
        self.creds = creds
        self.allow = allow
        self.calls += 1
        return list(self._bills)


def _configure(cb, address="shop@gmail.com", pw=_PW, corr="cfg-1"):  # noqa: ANN001
    return cb.dispatch(Command(name="mailbox.configure",
                               payload={"address": address, "appPassword": pw}, correlation=corr))


def _bill(uid, filename, fmt, sender="AMI Enterprises <billing@ami.example>", subject="Invoice 2A/68334"):  # noqa: ANN001
    return FetchedBill(uid=uid, sender=sender, subject=subject, received_at="2026-07-25T10:00:00",
                       filename=filename, fmt=fmt, content=b"%PDF-1.4 fake bill bytes")


def _service(container, bills, tmp_path):  # noqa: ANN001
    fake = FakeFetcher(bills)
    svc = MailFetchService(container["db"], container["command_bus"], container["query_bus"], DpapiCrypto(),
                           fake, FileBillParser(), str(tmp_path / "bills_in"))
    return svc, fake


def _csv_bill(uid="c1::bill.csv"):  # noqa: ANN001
    return FetchedBill(uid=uid, sender="Mitesh Shah <theos.mitesh@gmail.com>", subject="Invoice INV-2045",
                       received_at="2026-08-05T10:00:00", filename="bill.csv", fmt="csv", content=_CSV_BILL)


def _allow(cb, name="AMI Enterprises", email="billing@ami.example", corr="dist-allow"):  # noqa: ANN001
    """Put a distributor with a bill email on file — the fetch allowlist."""
    cb.dispatch(Command(name="distributor.upsert", payload={"name": name, "email": email}, correlation=corr))


def test_configure_seals_the_password_and_status_reflects_it(container):
    cb, qb = container["command_bus"], container["query_bus"]
    r = _configure(cb)
    assert r.result["ok"] is True

    status = qb.dispatch(Query(name="mailbox.getStatus", params={})).data
    assert status["configured"] is True
    assert status["address"] == "shop@gmail.com" and status["host"] == "imap.gmail.com"

    with container["db"].session() as s:                 # the stored secret is sealed
        cfg = s.get(MailConfigRow, "main")
        assert cfg.secret_enc is not None
        assert cfg.secret_enc != _PW.encode()
        assert _PW.encode() not in cfg.secret_enc


def test_configure_rejects_a_bad_address(container):
    cb = container["command_bus"]
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="mailbox.configure",
                            payload={"address": "not-an-email", "appPassword": _PW}, correlation="cfg-bad"))
    assert e.value.code == ErrorCode.VALIDATION_FAILED


def test_fetch_downloads_attachments_into_the_queue(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, fake = _service(container, [_bill("m1::inv.pdf", "inv.pdf", "pdf"),
                                     _bill("m1::sheet.csv", "sheet.csv", "csv")], tmp_path)
    res = svc.fetch_once()
    assert res["fetched"] == 2 and res["seen"] == 2

    # only the distributor's address is ever searched (the fail-closed allowlist)
    assert fake.allow == ["billing@ami.example"]
    # the mailbox was opened with the configured login + the DECRYPTED password,
    # with the app password's cosmetic spaces stripped (Google shows "xxxx xxxx …")
    assert fake.creds.address == "shop@gmail.com" and fake.creds.secret == "abcdefghijklmnop"

    inbound = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    assert {i["filename"] for i in inbound} == {"inv.pdf", "sheet.csv"}
    assert {i["fmt"] for i in inbound} == {"pdf", "csv"}
    assert len(list((tmp_path / "bills_in").iterdir())) == 2      # raw files written

    status = qb.dispatch(Query(name="mailbox.getStatus", params={})).data
    assert status["waiting"] == 2 and status["lastFetchAt"]


def test_fetch_is_idempotent(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, fake = _service(container, [_bill("m1::inv.pdf", "inv.pdf", "pdf")], tmp_path)
    assert svc.fetch_once()["fetched"] == 1
    assert svc.fetch_once()["fetched"] == 0                       # same uid -> nothing new
    assert fake.calls == 2                                        # it did sweep again
    assert len(qb.dispatch(Query(name="mailbox.getInbound", params={})).data) == 1


def test_unconfigured_fetch_is_a_noop(container):
    res = container["mail_fetch_service"].fetch_once()
    assert res == {"fetched": 0, "skipped": "not_configured", "parsed": 0}
    assert container["query_bus"].dispatch(Query(name="mailbox.getInbound", params={})).data == []


def test_dismiss_removes_a_bill_from_the_queue(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_bill("m1::junk.pdf", "junk.pdf", "pdf")], tmp_path)
    svc.fetch_once()
    assert len(qb.dispatch(Query(name="mailbox.getInbound", params={})).data) == 1
    cb.dispatch(Command(name="mailbox.markBroughtIn",
                        payload={"fetchId": "m1::junk.pdf", "outcome": "dismissed"}, correlation="dis-1"))
    assert qb.dispatch(Query(name="mailbox.getInbound", params={})).data == []


def test_unknown_sender_leaves_distributor_blank(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_bill("m3::inv.pdf", "inv.pdf", "pdf",
                                        sender="Someone <x@y.z>", subject="hi")], tmp_path)
    svc.fetch_once()
    inbound = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    assert inbound[0]["distributor"] == ""                        # no wrong guess dressed as certainty


def test_distributor_comes_from_the_bill_not_the_mailbox(container, tmp_path):
    """The hard copy names its own issuer. Even when the mail is from a personal
    inbox registered under a DIFFERENT distributor, the parsed bill's name wins —
    what matters is what the bill says, not who sent it."""
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    cb.dispatch(Command(name="distributor.upsert",
                        payload={"name": "Trident Agencies", "email": "theos.mitesh@gmail.com"},
                        correlation="d-trident"))
    svc, _ = _service(container, [_csv_bill("t1::bill.csv")], tmp_path)   # from "Mitesh Shah", bill says AMI
    svc.fetch_once()
    row = qb.dispatch(Query(name="mailbox.getInbound", params={})).data[0]
    assert row["distributor"] == "AMI Enterprises"   # not "Mitesh Shah", not "Trident Agencies"


def test_format_detection_by_extension():
    assert _fmt_of("bill.pdf") == "pdf" and _fmt_of("bill.PDF") == "pdf"
    assert _fmt_of("data.xlsx") == "xls" and _fmt_of("data.xls") == "xls"
    assert _fmt_of("data.csv") == "csv"
    assert _fmt_of("photo.jpg") is None and _fmt_of("noext") is None


def test_fetch_reads_a_csv_bill_into_totals(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_csv_bill()], tmp_path)
    res = svc.fetch_once()
    assert res["fetched"] == 1 and res["parsed"] == 1
    row = qb.dispatch(Query(name="mailbox.getInbound", params={})).data[0]
    assert row["parseStatus"] == "parsed"
    assert row["totalItems"] == 18                    # 10 + 6 + 2 units, not the 3 line count
    assert row["billValue"] == 69300                  # the grand total, in paise
    assert row["distributor"] == "AMI Enterprises"    # from the BILL, though the mail was from "Mitesh Shah"
    assert row["invoiceNo"] == "INV-2045"
    assert row["lineCount"] == 3


def test_bill_parser_reads_csv_and_is_honest_when_it_cannot(tmp_path):
    p = FileBillParser()
    good = tmp_path / "b.csv"
    good.write_bytes(_CSV_BILL)
    r = p.parse(str(good), "csv")
    assert r.status == "parsed" and r.total_items == 18 and r.bill_value == 69300 and len(r.lines) == 3
    junk = tmp_path / "b.pdf"
    junk.write_bytes(b"not a real pdf, no text layer here")
    assert p.parse(str(junk), "pdf").status in ("needs_ocr", "unreadable")   # never a fabricated number
    assert p.parse(str(tmp_path / "missing.csv"), "csv").status == "unreadable"


def test_ocr_style_text_is_read_into_fields():
    """The field extractors pull distributor / invoice / totals out of the messy,
    un-columned text OCR produces from a photographed bill (this is the parse step;
    OCR itself is exercised live, not in CI)."""
    from rxpharma.contexts.mailbox.parser import FileBillParser
    ocr = (
        "AMIENTERPRISES\nCHANDANWADI\nTAX INVOICE\nSNEHMEDICAL&GEN.STO.\n"
        "InvNo:2A/68334\nInvDt:25/07/2026\nTHYRONORM 75 TAB\nTMF26091\n"
        "TAXABLE 685.67\nCGST 17.14\nSGST 17.14\nTotal Amt 719.95\nTO PAY 720.00\n"
        "For AMI ENTERPRISES\nTotal Quantity : 6\n"
    )
    r = FileBillParser()._from_text(ocr, 0.4)
    assert r.status == "parsed"
    assert r.distributor == "AMI ENTERPRISES"       # the bill's issuer, not the buyer
    assert r.invoice_no == "2A/68334"               # not "AMI"/"OICE" from the title
    assert r.total_items == 6
    assert r.bill_value == 72000                     # TO PAY 720.00, not the GST 17.14 nor 719.95


# Boxes captured from the REAL scanned AMI bill (2A/68334), as OCR reported them:
# (x, y, w, h, text). Deliberately kept verbatim - the stagger, the tax columns and
# the merged "265.15202.02" cell are exactly the conditions the layout must survive.
_REAL_BILL_BOXES = [
    (682, 354, 83, 22, "BATCHNO"), (843, 350, 108, 23, "CGST%SGST%"), (1134, 354, 67, 20, "AMOUNT"),
    (135, 365, 34, 18, "QTY"), (189, 361, 45, 23, "FREE"), (251, 361, 36, 19, "LOC"),
    (308, 361, 39, 19, "MFG"), (359, 360, 46, 18, "PACK"), (413, 357, 184, 21, "PRODUCTDESCRIPTION"),
    (800, 355, 36, 19, "EXP."), (970, 355, 45, 18, "M.R.P."), (1053, 356, 42, 18, "RATE"),
    (63, 366, 37, 18, "HSN"),
    # line 1
    (684, 371, 91, 25, "TMF26091"), (798, 374, 49, 18, "04/284"), (857, 367, 44, 26, "2.5"),
    (912, 371, 37, 22, "2.5"), (970, 371, 67, 20, "185.10"), (1053, 373, 63, 20, "141.07"),
    (1157, 369, 65, 24, "282.14"), (62, 382, 47, 20, "300490"), (346, 375, 52, 25, "120S"),
    (418, 378, 162, 17, "THYRONORM75TAB"),
    # line 2 - MRP and RATE merged into one box by OCR
    (684, 389, 78, 24, "OB6003"), (796, 389, 56, 23, "03/284"), (971, 390, 147, 20, "265.15202.02"),
    (1158, 387, 65, 23, "202.02"), (63, 402, 46, 17, "300490"), (349, 397, 55, 18, "15GM."),
    (417, 396, 188, 17, "ONABETCREAMSMALL"),
    # line 3
    (685, 410, 86, 20, "GC25399A"), (798, 406, 53, 23, "04/284"), (973, 406, 74, 22, "128.00"),
    (1066, 409, 52, 18, "97.52"), (1170, 408, 53, 18, "97.52"), (62, 417, 46, 20, "300490"),
    (348, 414, 39, 19, "10S"), (417, 414, 162, 17, "AD100MGCAPULES"),
    # line 4 - the pack size is merged into the medicine name, pulling the box left
    (685, 428, 88, 20, "T-19526V"), (801, 427, 58, 18, "12/27"), (984, 426, 55, 17, "87.00"),
    (1064, 424, 55, 23, "66.28"), (1161, 426, 64, 17, "132.56"), (61, 437, 47, 17, "300490"),
    (348, 429, 168, 23, "10TABSITUTABV"),
    # totals block, far below - must not be mistaken for a fifth medicine
    (458, 649, 73, 22, "AMOUNT"), (553, 650, 73, 17, "SCHAMT"), (629, 648, 77, 17, "DISCAMT"),
    (729, 647, 74, 19, "TAXABLE"), (490, 669, 58, 17, "714.24"), (1182, 658, 56, 19, "719.95"),
]


def _real_boxes():
    from rxpharma.contexts.mailbox.ocr import OcrBox
    return [OcrBox(*b) for b in _REAL_BILL_BOXES]


def test_line_items_are_rebuilt_from_the_bills_geometry():
    """OCR returns text in detection order, which piles every batch number together
    and loses which medicine each belongs to. Position is what restores the table -
    and getting a batch onto the right medicine is the whole point of receiving."""
    from rxpharma.contexts.mailbox.parser import _lines_from_boxes

    lines = _lines_from_boxes(_real_boxes())
    assert [(l.name, l.batch, l.exp) for l in lines] == [
        ("THYRONORM 75 TAB", "TMF26091", "04/28"),     # trailing digit from the next column dropped
        ("ONABET CREAM SMALL", "OB6003", "03/28"),
        ("AD 100MG CAPULES", "GC25399A", "04/28"),
        ("ITU TAB", "T-19526V", "12/27"),              # pack prefix and pen tick both removed
    ]
    assert [l.mrp for l in lines] == [18510, 26515, 12800, 8700]     # merged cell split back out
    assert [l.rate for l in lines] == [14107, 20202, 9752, 6628]
    assert sum(l.amount for l in lines) == 71424                     # the bill's goods total


def test_pack_size_is_kept_out_of_the_medicine_name():
    """"10 TABS" is the bill's own PACK column; OCR merges it into the medicine cell
    when the box straddles the rule. The pack is a fact worth keeping - just not as
    part of the name, or the medicine can never be matched to the catalogue."""
    from rxpharma.contexts.mailbox.parser import _lines_from_boxes

    lines = _lines_from_boxes(_real_boxes())
    assert lines[3].name == "ITU TAB"
    assert lines[3].pack == "10 TABS"
    assert [l.pack for l in lines[:3]] == ["120S", "15GM", "10S"]


def test_a_pen_tick_does_not_become_part_of_the_name():
    """The pharmacist ticks each line by hand while checking the goods against the
    bill, and OCR reads that tick as a letter. A real brand suffix ("Zincovit C")
    sits BEFORE the dosage form, so only a letter trailing the form is dropped."""
    from rxpharma.contexts.mailbox.parser import _clean_med_name

    assert _clean_med_name("10TABSITUTABV")[0] == "ITU TAB"
    assert _clean_med_name("ZINCOVIT C TAB")[0] == "ZINCOVIT C TAB"    # suffix kept
    assert _clean_med_name("THYRONORM75TAB")[0] == "THYRONORM 75 TAB"  # OCR drops the bill's spaces
    assert _clean_med_name("AD100MGCAPULES")[0] == "AD 100MG CAPULES"  # dose stays with its unit


def test_quantity_is_derived_from_the_money_not_read():
    """On a photographed bill the qty column is one faint digit OCR routinely misses -
    there is not a single qty box in this real capture. Amount / rate recovers it, and
    the total agreeing with the bill's printed 'Total Quantity: 6' proves the read."""
    from rxpharma.contexts.mailbox.parser import _lines_from_boxes

    lines = _lines_from_boxes(_real_boxes())
    assert [l.qty for l in lines] == [2, 1, 1, 2]
    assert sum(l.qty for l in lines) == 6


def test_totals_block_is_not_mistaken_for_a_medicine():
    """The footer repeats headings like "AMOUNT" in the product column. Only the
    table's own rows may become line items, or a bill grows phantom stock."""
    from rxpharma.contexts.mailbox.parser import _lines_from_boxes

    assert len(_lines_from_boxes(_real_boxes())) == 4


def test_bill_lines_are_kept_not_just_counted(container, tmp_path):
    """The parsed medicines are what receiving verifies the physical strips against,
    so they must survive the parse - counting them is not enough."""
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_csv_bill()], tmp_path)
    svc.fetch_once()
    inbound = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    bill = qb.dispatch(Query(name="mailbox.getBillLines",
                             params={"fetchId": inbound[0]["fetchId"]})).data
    assert bill["invoiceNo"] == "INV-2045" and bill["parseStatus"] == "parsed"
    assert [(l["medName"], l["batchNo"], l["qty"]) for l in bill["lines"]] == [
        ("Dolo 650", "DL650-A", 10), ("Crocin 650", "CR650-B", 6), ("Digene Bottle", "DG-01", 2),
    ]


def test_unparsed_bill_reports_no_lines(container, tmp_path):
    """An unknown bill returns nothing rather than an invented candidate set."""
    qb = container["query_bus"]
    bill = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": "nope"})).data
    assert bill["lines"] == [] and bill["parseStatus"] == "pending"


def test_excel_bill_is_read_structurally(tmp_path):
    """An .xlsx bill reads the same way a CSV does — exact numbers, no OCR."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for row in (
        ["Invoice No", "INV-9001"],
        ["Distributor", "AMI Enterprises"],
        ["Date", "2026-08-05"],
        ["Product", "Batch", "Expiry", "Qty", "MRP", "Rate", "Amount"],
        ["Dolo 650", "DL650-A", "2027-03", 10, 32.00, 24.50, 245.00],
        ["Crocin 650", "CR650-B", "2027-06", 6, 49.54, 38.00, 228.00],
        ["Grand Total", "", "", "", "", "", 473.00],
    ):
        ws.append(row)
    p = tmp_path / "bill.xlsx"
    wb.save(str(p))

    r = FileBillParser().parse(str(p), "xls")            # _fmt_of maps .xlsx -> "xls"
    assert r.status == "parsed"
    assert r.invoice_no == "INV-9001"
    assert r.distributor == "AMI Enterprises"
    assert r.total_items == 16                            # 10 + 6, not the grand-total row (no qty)
    assert r.bill_value == 47300                          # 245.00 + 228.00 line amounts, in paise
    assert len(r.lines) == 2


def test_a_csv_beside_a_pdf_reads_the_csv_and_never_ocrs_the_pdf(container, tmp_path):
    """The distributor sends the same bill as a CSV and a PDF in one email. The CSV
    is read instantly; the PDF is collapsed (superseded), never OCR'd — one row."""
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    bills = [
        FetchedBill(uid="mm::inv.pdf", sender="AMI Enterprises <billing@ami.example>", subject="Invoice",
                    received_at="2026-08-05T10:00:00", filename="inv.pdf", fmt="pdf",
                    content=b"%PDF-1.4 a scanned photo with no text layer"),
        _csv_bill("mm::inv.csv"),                        # SAME message-id prefix -> same bill
    ]
    svc, _ = _service(container, bills, tmp_path)
    res = svc.fetch_once()
    assert res["fetched"] == 2 and res["parsed"] == 1    # both downloaded, one bill read

    inbound = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    assert len(inbound) == 1                              # ONE row per bill
    assert inbound[0]["fmt"] == "csv" and inbound[0]["parseStatus"] == "parsed"
    assert inbound[0]["totalItems"] == 18 and inbound[0]["distributor"] == "AMI Enterprises"

    with container["db"].session() as s:                 # the PDF is collapsed, untouched by OCR
        pdf = s.get(MailInboundRow, "mm::inv.pdf")
        assert pdf.parse_status == "superseded" and pdf.total_items == 0


def test_a_pdf_arriving_alone_is_still_read(container, tmp_path):
    """No structured sibling -> the PDF is the only source, so OCR is the fallback
    (here the fake bytes have no text layer, so it is honestly 'needs_ocr')."""
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc, _ = _service(container, [_bill("solo::inv.pdf", "inv.pdf", "pdf")], tmp_path)
    svc.fetch_once()
    inbound = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    assert len(inbound) == 1 and inbound[0]["parseStatus"] in ("needs_ocr", "unreadable")


def _fake_ocr(monkeypatch, clean_on: int):
    """An OCR engine that only reads cleanly at the ``clean_on``-th orientation."""
    from PIL import Image

    from rxpharma.contexts.mailbox import ocr as ocrmod

    class FakeEngine:
        def __init__(self) -> None:
            self.reads = 0

        def __call__(self, img, **kw):  # noqa: ANN001
            self.reads += 1
            if self.reads == clean_on:
                return ([[None, "For AMI ENTERPRISES", 0.95], [None, "Invoice No: 2A/68334", 0.95],
                         [None, "TO PAY 720.00", 0.95]], 0.0)
            return ([[None, "garble", 0.30]], 0.0)

    eng = FakeEngine()
    monkeypatch.setattr(ocrmod, "_last_angle", 0)          # deterministic rotation order
    monkeypatch.setattr(ocrmod, "_iter_images", lambda p: iter([Image.new("RGB", (20, 20))]))
    monkeypatch.setattr(ocrmod, "_get_engine", lambda: eng)
    return ocrmod, eng


def test_ocr_keeps_the_highest_scoring_orientation(monkeypatch):
    """With no accept test to satisfy, every orientation is read and the strongest
    one wins — the fallback that keeps a hard bill no worse off than before."""
    ocrmod, eng = _fake_ocr(monkeypatch, clean_on=3)
    read = ocrmod.ocr_pdf("x.pdf")
    assert eng.reads == 4                                 # all four orientations tried
    assert "TO PAY 720.00" in read.text                   # the strongest read won, not an early garble


def test_ocr_stops_at_the_first_orientation_that_reads_a_whole_bill(monkeypatch):
    """A 4GB counter PC must not pay for rotations it doesn't need: the moment a
    rotation yields a whole bill the rest are skipped, and the winning angle is
    remembered so the next bill from the same camera is read first time."""
    ocrmod, eng = _fake_ocr(monkeypatch, clean_on=2)
    accept = FileBillParser()._reads_a_whole_bill
    read = ocrmod.ocr_pdf("x.pdf", accept=accept)
    assert eng.reads == 2                                 # stopped early, did not read 3rd/4th
    assert "TO PAY 720.00" in read.text
    assert ocrmod._last_angle == 90                       # remembered for the next bill


def test_ocr_will_not_stop_on_a_partial_read(monkeypatch):
    """The stop test demands the invoice number too, so an upside-down page that
    yields a plausible total (the real 180-degree misread) can never end the search."""
    p = FileBillParser()
    assert p._reads_a_whole_bill("For AMI ENTERPRISES\nInvoice No: 2A/68334\nTO PAY 720.00")
    assert not p._reads_a_whole_bill("For AMI ENTERPRISES\nTO PAY 202.02")   # no invoice number


def test_dpapi_crypto_round_trips_and_hides_plaintext():
    c = DpapiCrypto()
    sealed = c.protect(_PW)
    assert sealed != _PW.encode() and _PW.encode() not in sealed
    assert c.unprotect(sealed) == _PW


def test_fetch_is_fail_closed_without_distributor_emails(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    cb.dispatch(Command(name="distributor.upsert",              # a distributor with NO email
                        payload={"name": "NoMail Co", "terms": "net 30"}, correlation="d-nomail"))
    svc, fake = _service(container, [_bill("m9::inv.pdf", "inv.pdf", "pdf")], tmp_path)
    res = svc.fetch_once()
    assert res == {"fetched": 0, "skipped": "no_allowed_senders", "parsed": 0}
    assert fake.calls == 0                                       # the mailbox is never even opened
    assert qb.dispatch(Query(name="mailbox.getInbound", params={})).data == []


def test_distributor_email_drives_the_allowlist(container):
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="distributor.upsert",
                        payload={"name": "AMI Enterprises", "email": "billing@ami.example"}, correlation="d-ami"))
    master = {d["name"]: d for d in qb.dispatch(Query(name="distributor.getMaster", params={})).data}
    assert master["AMI Enterprises"]["email"] == "billing@ami.example"
    # clearing is authoritative on email (empty wins), terms are preserved
    cb.dispatch(Command(name="distributor.upsert",
                        payload={"name": "AMI Enterprises", "email": ""}, correlation="d-ami-clear"))
    master = {d["name"]: d for d in qb.dispatch(Query(name="distributor.getMaster", params={})).data}
    assert master["AMI Enterprises"]["email"] == ""
