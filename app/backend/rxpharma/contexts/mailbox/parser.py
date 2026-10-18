"""Bill parser (Receiving import, Stage 2) — read a downloaded distributor bill
file into structured values: invoice number, line quantities and the bill total.

CSV is read structurally (the reliable path). A *text* PDF is read best-effort
(invoice no + grand total via patterns). A *scanned/image* PDF has no text layer
to read, so it returns ``needs_ocr`` — OCR is a later adapter that plugs into this
same seam. No value is ever fabricated; a file we cannot read says so.
"""
from __future__ import annotations

import csv
import io
import os
import re

from ...kernel.ports import ParsedBill, ParsedBillLine
from .tabular import apply_profile, fingerprint, map_columns

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_INV_RE = re.compile(r"inv(?:oice)?\.?[ \t]*(?:no\.?|number|#)[ \t:#,.]*([A-Za-z0-9][A-Za-z0-9/\-]{2,})", re.I)
_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{2,4})")
# Bill payable — prefer the strongest label; require a 2-decimal money value so an
# OCR-mangled integer (a GST '17.14' read as '1714') can't win.
_PAY_RES = [
    re.compile(r"to\s*pay[^\d\-]{0,20}([\d,]+\.\d{2})", re.I),
    re.compile(r"grand\s*total[^\d\-]{0,20}([\d,]+\.\d{2})", re.I),
    re.compile(r"net\s*(?:amount|payable|total)[^\d\-]{0,20}([\d,]+\.\d{2})", re.I),
    re.compile(r"bill\s*total[^\d\-]{0,20}([\d,]+\.\d{2})", re.I),
    re.compile(r"total\s*(?:amount|amt|value)[^\d\-]{0,20}([\d,]+\.\d{2})", re.I),
]
_MONEY_RE = re.compile(r"[\d,]+\.\d{2}")
_DIST_RE = re.compile(r"(?:distributor|supplier|sold\s*by|seller|m/s)\s*[:,\-]\s*([^\n,]{2,60})", re.I)
_FOR_RE = re.compile(
    r"\bfor\s*[:\-]?\s*([A-Za-z][A-Za-z0-9 &.\-]{2,48}?"
    r"(?:enterprises|agenc(?:y|ies)|pharma\w*|distributors?|traders?|medicos?|pharmaceuticals?|marketing|& ?co|company))\b",
    re.I,
)
_QTY_TOTAL_RE = re.compile(r"total\s*(?:qty|quantity)\D{0,4}(\d+)", re.I)
_LEGAL_NAME_RE = re.compile(r"legal\s*name\s*[:#\-]\s*([^\n]{2,60})", re.I)

# One medicine row of a printed tax invoice as plain text, read from the right so a
# scheme amount (printed only on some rows) or a missing location does not shift it:
#   HSN  NAME  PACK  MFR  EXP  BATCH  QTY  [DISC]  [LOC]  MRP  RATE  AMOUNT  CD%  TAXABLE  GST%  GST  GST%  GST
_MONEY = r"[\d,]+\.\d{2}"
_ROW_RE = re.compile(
    rf"^\s*(?P<hsn>\d{{4,8}})\s+(?P<name>.+?)\s+(?P<pack>\d+\s?[A-Za-z]{{1,6}})\s+(?P<mfr>\S+)\s+"
    rf"(?P<exp>\d{{1,2}}/\d{{2,4}})\s+(?P<batch>\S+)\s+(?P<qty>\d+)\s+(?:(?P<disc>{_MONEY})\s+)?"
    rf"(?:(?P<loc>[A-Za-z0-9]{{1,6}})\s+)?(?P<mrp>{_MONEY})\s+(?P<rate>{_MONEY})\s+(?P<amt>{_MONEY})\s+"
    rf"(?P<cd>[\d.]+)\s+(?P<tax>{_MONEY})\s+(?P<g1>[\d.]+)\s+(?P<ga1>{_MONEY})\s+(?P<g2>[\d.]+)\s+(?P<ga2>{_MONEY})\s*$",
    re.M)
# A file name such as "SI_S-_233396_12102026.pdf": invoice "S-/233396" dated 12/10/2026.
_NAME_HINT = re.compile(r"(?P<no>[A-Za-z]{1,4}-?_\d{3,})_(?P<d>\d{2})(?P<m>\d{2})(?P<y>\d{4})\.pdf$", re.I)


def _lines_from_text(text: str) -> list[ParsedBillLine]:
    """Medicine rows from the text layer of a printed tax invoice. The line amount is the
    net payable (taxable value plus GST), the same figure a distributor's CSV calls the
    net amount, so a PDF and a CSV of one bill agree. The scheme amount printed under
    DISC is already inside the taxable value, so it is not a free quantity."""
    out: list[ParsedBillLine] = []
    for m in _ROW_RE.finditer(text or ""):
        taxable = _to_paise(m["tax"])
        out.append(ParsedBillLine(
            name=_clean_name(m["name"]), qty=int(m["qty"]), rate=_to_paise(m["rate"]), mrp=_to_paise(m["mrp"]),
            amount=taxable + _to_paise(m["ga1"]) + _to_paise(m["ga2"]), batch=m["batch"], exp=_norm_exp(m["exp"]),
            pack=_clean_name(m["pack"]), taxable=taxable, gst_bps=_pct_bps(m["g1"]) + _pct_bps(m["g2"]),
            hsn=m["hsn"], mfr=m["mfr"],
        ))
    return out


def _total_near(text: str, counted: int) -> int:
    """The invoice total when the text does not label it: the largest printed amount that is
    within a rupee of what the lines add up to (the net payable, or that rounded off). The
    gross and other column totals are far from it, so they never win."""
    near = [p for p in (_to_paise(x) for x in _MONEY_RE.findall(text or "")) if counted and abs(p - counted) <= 100]
    return max(near) if near else 0


def _to_paise(text: str) -> int:
    m = _NUM.search(text or "")
    if not m:
        return 0
    try:
        return int(round(float(m.group(0).replace(",", "")) * 100))
    except ValueError:
        return 0


def _to_int(text: str) -> int:
    m = _NUM.search(text or "")
    if not m:
        return 0
    try:
        return int(float(m.group(0).replace(",", "")))
    except ValueError:
        return 0


def _xl_cell(c: object) -> str:
    """An Excel cell as text. A number is rendered like money (2 decimals) so a
    printed 'Grand Total 473.00' is still recognised by the money patterns — Excel
    stores 473.00 as the integer 473, which would otherwise look like plain digits.
    A quantity like 6 becomes '6.00' but still reads back as 6."""
    if c is None:
        return ""
    if isinstance(c, bool):
        return str(c)
    if isinstance(c, (int, float)):
        return f"{c:.2f}"
    return str(c)


def _xls_cell(book, cell) -> str:  # noqa: ANN001
    """A legacy .xls cell as text. Whole numbers print without a decimal point (a
    batch 505099 or a code 4369 must not become '505099.0'); dates become DD/MM/YYYY."""
    import xlrd
    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
        return ""
    if cell.ctype == xlrd.XL_CELL_DATE:
        try:
            return xlrd.xldate.xldate_as_datetime(cell.value, book.datemode).strftime("%d/%m/%Y")
        except Exception:
            return str(cell.value)
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        v = float(cell.value)
        return str(int(v)) if v == int(v) else repr(v)
    return str(cell.value).strip()


def _clean_batch(text: str) -> str:
    """A batch (or code) as printed. A spreadsheet that stored 505099 as a number
    renders it '505099.00' - the decimals go; letters, an 'E' (12E3) and leading
    zeros (0012) are real and stay."""
    t = (text or "").strip()
    m = re.fullmatch(r"(\d+)\.0+", t)
    return m.group(1) if m else t


_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def _norm_exp(text: str) -> str:
    """An expiry as MM/YY (what is printed on a strip). A file may give a full date
    (31/05/2028, 2028-05-31), month/year (05/2028) or a month name (May-28)."""
    t = (text or "").strip()
    t = re.sub(r"^(\d{4}-\d{2}-\d{2})[ T]\d{2}:\d{2}.*$", r"\1", t)      # a spreadsheet date cell carries a time
    if not t:
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", t)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
    else:
        m = re.fullmatch(r"(?:\d{1,2}\s*[/-]\s*)?(\d{1,2})\s*[/-]\s*(\d{2}|\d{4})", t)
        if m:
            month, year = int(m.group(1)), int(m.group(2))
        else:
            m = re.fullmatch(r"([A-Za-z]{3})[A-Za-z]*[\s/.-]*(\d{2}|\d{4})", t)
            if not m or m.group(1).lower() not in _MONTHS:
                return t
            month, year = _MONTHS[m.group(1).lower()], int(m.group(2))
    if not 1 <= month <= 12:
        return t
    return f"{month:02d}/{year % 100:02d}"


def _scan_meta(text: str) -> tuple[str, str]:
    inv = ""
    m = _INV_RE.search(text)
    if m:
        inv = m.group(1).strip().strip(",")
    date = ""
    md = _DATE_RE.search(text)
    if md:
        date = md.group(1)
    return inv, date


def _clean_name(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).strip(" -:,.")


def _scan_distributor(text: str) -> str:
    """The distributor is whatever the BILL names as its issuer — the hard copy is
    the source of truth. Labelled 'Distributor:' / 'Supplier:' / 'M/s' first; else
    the 'For <SELLER>' signature line (reliable on Indian tax invoices)."""
    m = _DIST_RE.search(text or "")
    if m:
        return _clean_name(m.group(1))
    m = _FOR_RE.search(text or "")
    if m:
        return _clean_name(m.group(1))
    m = _LEGAL_NAME_RE.search(text or "")
    if m:
        return _clean_name(m.group(1))
    return ""


def _scan_total_items(text: str) -> int:
    """Total unit count when the bill prints it ('Total Quantity: 6')."""
    m = _QTY_TOTAL_RE.search(text or "")
    return int(m.group(1)) if m else 0


def _grand_total_labeled(text: str) -> int:
    """The bill's payable total from an explicit label ('To Pay' / 'Grand Total' /
    'Net' / 'Bill Total' / 'Total Amount'); 0 when the bill prints no such label.
    Only 2-decimal money counts, so OCR noise / stray integers can't win."""
    t = text or ""
    for rx in _PAY_RES:
        m = rx.search(t)
        if m:
            return _to_paise(m.group(1))
    return 0


def _grand_total(text: str) -> int:
    """The bill's payable total. Prefer the strongest label; else the largest money
    figure (a last resort for un-columned OCR text)."""
    labeled = _grand_total_labeled(text)
    if labeled:
        return labeled
    vals = [_to_paise(x) for x in _MONEY_RE.findall(text or "")]
    return max(vals) if vals else 0


_EXP_RE = re.compile(r"(\d{1,2})\s*[/-]\s*(\d{2,4})")

# The pack is its own column, but OCR regularly merges it into the medicine cell
# ("10 TABS" + "ITU TAB" -> "10TABSITUTABV"), so a leading pack token is taken back
# out. Only counting words qualify - a dose unit like "500MG" belongs to the name.
_PACK_LEAD = re.compile(r"^\s*(\d+\s*(?:TABS|TAB|CAPS|CAP|NOS|NO|S))(?=[A-Za-z])", re.I)
_FORM_WORDS = ("TABLETS", "TABLET", "TABS", "TAB", "CAPSULES", "CAPSULE", "CAPS", "CAP",
               "CREAM", "OINT", "GEL", "SYRUP", "SYP", "INJ", "DROPS", "SUSP", "LOTION")
_FORM_ALT = "|".join(_FORM_WORDS)
# A tick the pharmacist pen-marked while checking the goods reads as a stray letter
# glued after the form word ("ITU TAB" + tick -> "ITUTABV"). It is never part of a
# brand: a real suffix ("Zincovit C") comes BEFORE the form word, not after it.
_TICK_TAIL = re.compile(rf"((?:{_FORM_ALT}))[A-Z]$", re.I)
_FORM_IN = re.compile(rf"(?<=[A-Za-z])({_FORM_ALT})", re.I)
_UNITS = "MG|ML|GM|MCG|IU|G"
_SPLIT_BEFORE_NUM = re.compile(r"(?<=[A-Za-z])(?=\d)")
_SPLIT_AFTER_NUM = re.compile(rf"(?<=\d)(?!{_UNITS})(?=[A-Za-z])", re.I)
_SPLIT_AFTER_UNIT = re.compile(rf"(\d(?:{_UNITS}))(?=[A-Za-z])", re.I)


def _space_forms(name: str) -> str:
    """Put a space around a dosage form OCR ran into the brand ("ONABETCREAMSMALL").
    Both sides must be substantial, so a brand that merely contains those letters
    ("STABLON") is never chopped into pieces."""
    def repl(m: re.Match) -> str:
        before, after = name[:m.start()].strip(), name[m.end():].strip()
        if len(before) < 3 or (after and len(after) < 3):
            return m.group(0)
        return f" {m.group(1)} " if after else f" {m.group(1)}"
    return _FORM_IN.sub(repl, name)


def _clean_med_name(raw: str) -> tuple[str, str]:
    """A medicine name as printed, plus any pack size that was merged into it.

    OCR on this bill drops the spaces the paper actually has, so they are put back
    at number and dosage-form boundaries: "THYRONORM75TAB" -> "THYRONORM 75 TAB".
    """
    name = _clean_name(raw)
    pack = ""
    m = _PACK_LEAD.match(name)
    if m:
        pack = re.sub(r"(\d)(?=[A-Za-z])", r"\1 ", m.group(1).strip())
        name = name[m.end():].strip(" -:,.")
    name = _TICK_TAIL.sub(r"\1", name)
    name = _SPLIT_BEFORE_NUM.sub(" ", name)
    name = _SPLIT_AFTER_UNIT.sub(r"\1 ", name)
    name = _SPLIT_AFTER_NUM.sub(" ", name)
    name = _space_forms(name)
    return re.sub(r"\s+", " ", name).strip(), pack


def _clean_exp(text: str) -> str:
    """An expiry as MM/YY. OCR often leaves a neighbouring digit stuck to the cell
    ("04/284"), so month and year are taken positionally: a three-digit year keeps
    its first two, a four-digit year its last two."""
    m = _EXP_RE.search(text or "")
    if not m:
        return ""
    month, year = m.group(1).zfill(2), m.group(2)
    if len(year) == 3:
        year = year[:2]              # a stray digit picked up from the next column
    elif len(year) == 4:
        year = year[-2:]
    return f"{month}/{year}" if len(year) == 2 else ""


def _lines_from_boxes(boxes: list) -> list[ParsedBillLine]:
    """Line items rebuilt from the OCR table.

    Quantity is DERIVED as amount / rate, not read: on a photographed bill the qty
    column is a single faint digit that OCR routinely misses, while the two money
    columns are large and reliable. Where the division isn't whole the read is not
    trustworthy, so the printed qty is used and otherwise the line carries 0 rather
    than a guess.
    """
    from .layout import table_rows
    out: list[ParsedBillLine] = []
    for row in table_rows(boxes):
        name, pack_in_name = _clean_med_name(row.get("name", ""))
        if not name:
            continue
        rate = _to_paise(row.get("rate", ""))
        amount = _to_paise(row.get("amount", ""))
        qty = _to_int(row.get("qty", ""))
        if rate > 0 and amount > 0:
            whole, rest = divmod(amount, rate)
            if rest == 0 and whole > 0:
                qty = whole
        out.append(ParsedBillLine(
            name=name, qty=qty, rate=rate, mrp=_to_paise(row.get("mrp", "")),
            amount=amount, batch=_clean_name(row.get("batch", "")),
            exp=_clean_exp(row.get("exp", "")),
            pack=_clean_name(row.get("pack", "")) or pack_in_name,
        ))
    return out


def _candidate_header(rows: list[list[str]]) -> int:
    """When no column can be named, the header is the first row near the top with several filled cells."""
    return next((i for i, r in enumerate(rows[:30]) if sum(1 for c in r if c.strip()) >= 3), 0)


def _delimiter(text: str) -> str:
    """The field separator of a delimited bill: comma, semicolon, tab or pipe, whichever splits the
    first lines most consistently into the most columns (a comma inside a quoted name is not one)."""
    lines = [ln for ln in text.splitlines()[:40] if ln.strip()]
    best, best_score = ",", 0
    for sep in (",", ";", "\t", "|"):
        widths = [len(r) for r in csv.reader(lines, delimiter=sep)]
        if not widths:
            continue
        common = max(set(widths), key=widths.count)
        score = common * widths.count(common)          # wide and consistent
        if common > 1 and score > best_score:
            best, best_score = sep, score
    return best


def _pct_bps(text: str) -> int:
    """A printed percentage ('2.5') in basis points (250)."""
    return _to_paise(text)


def _line_gst_bps(cell) -> int:  # noqa: ANN001
    igst = _pct_bps(cell("igst_pct"))
    if igst:
        return igst
    split = _pct_bps(cell("cgst_pct")) + _pct_bps(cell("sgst_pct"))
    return split or _pct_bps(cell("gst_pct"))


def _line_taxable(cell, amount: int) -> int:  # noqa: ANN001
    """Value before GST: the file's own taxable column; else the net line amount less
    the GST it states; else 0 (not stated - never guessed)."""
    stated = _to_paise(cell("taxable"))
    if stated > 0:
        return stated
    gst = sum(_to_paise(cell(k)) for k in ("cgst_amt", "sgst_amt", "igst_amt")) or _to_paise(cell("gst_amt"))
    return amount - gst if amount > 0 and gst > 0 else 0


def _rupees(paise: int) -> str:
    return f"Rs.{paise / 100:,.2f}"


def _check_bill(lines: list[ParsedBillLine], printed_total: int) -> list[str]:
    """Things worth a second look. They never stop the import - the pharmacist decides."""
    out: list[str] = []
    counted = sum(l.amount for l in lines)
    if printed_total and counted and abs(counted - printed_total) > 100:     # beyond a rupee of round-off
        out.append(f"The lines add up to {_rupees(counted)} but the bill total is {_rupees(printed_total)}. "
                   "A line may be missing or changed.")
    for label, missing in (("a batch number", sum(1 for l in lines if not l.batch)),
                           ("an expiry date", sum(1 for l in lines if not l.exp)),
                           ("an MRP", sum(1 for l in lines if not l.mrp))):
        if missing:
            out.append(f"{missing} line{'s' if missing != 1 else ''} without {label}.")
    return out


class FileBillParser:
    """Real ``BillParser`` — dispatches by format, off the request path.

    ``reader`` is the photo/scan reader (``read_pdf``); without one a scanned PDF is
    read in-process. Tabular bills (CSV / Excel) never need it."""

    def __init__(self, reader=None, column_maps=None) -> None:  # noqa: ANN001
        self._reader = reader
        self._maps = column_maps          # confirmed mappings, by header fingerprint (``lookup(fp) -> {label: attr}``)

    def parse(self, path: str, fmt: str) -> ParsedBill:
        if not path or not os.path.exists(path):
            return ParsedBill(status="unreadable")
        f = (fmt or "").lower()
        try:
            if f == "pdf":
                return self._pdf(path)
            if f in ("csv", "xls", "xlsx"):
                rows, text, confidence = self._grid(path, f)
                return self._from_grid(rows, text, confidence)
            return ParsedBill(status="unreadable")
        except Exception:
            return ParsedBill(status="unreadable")

    def parse_mapped(self, path: str, fmt: str, header_map: dict[str, str]) -> ParsedBill:
        """Read a tabular bill with a mapping a person has just confirmed (label -> attribute)."""
        try:
            rows, text, confidence = self._grid(path, (fmt or "").lower())
            return self._from_grid(rows, text, confidence, header_map=header_map)
        except Exception:
            return ParsedBill(status="unreadable")

    def inspect(self, path: str, fmt: str) -> dict | None:
        """What a person needs to confirm the columns of a tabular bill: the header row, which attribute
        each column was taken for (and whether that was a guess), and the first few rows beneath."""
        if not path or not os.path.exists(path) or (fmt or "").lower() not in ("csv", "xls", "xlsx"):
            return None
        try:
            rows, _, _ = self._grid(path, (fmt or "").lower())
        except Exception:
            return None
        mapped = map_columns(rows)
        if mapped is None:
            header_row, cols, guessed = _candidate_header(rows), {}, []
        else:
            header_row, cols, guessed = mapped.header_row, mapped.cols, mapped.guessed
        header = rows[header_row] if rows else []
        saved = bool(self._maps and self._maps.lookup(fingerprint(header)))
        if saved:
            profile = apply_profile(rows, self._maps.lookup(fingerprint(header)))
            if profile is not None:
                cols, guessed = profile.cols, []
        by_col = {j: attr for attr, j in cols.items()}
        return {
            "headerRow": header_row, "fingerprint": fingerprint(header), "saved": saved,
            "columns": [{"index": j, "label": h, "attr": by_col.get(j, ""), "guessed": by_col.get(j, "") in guessed}
                        for j, h in enumerate(header) if h.strip()],
            "sample": [r for r in rows[header_row + 1:] if any(c.strip() for c in r)][:3],
        }

    def _grid(self, path: str, fmt: str) -> tuple[list[list[str]], str, float]:
        """A tabular bill as rows of text, its whole text, and how far a plain read is trusted."""
        if fmt == "csv":
            with open(path, "rb") as fh:
                raw = fh.read()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")       # older Windows exports
            return list(csv.reader(io.StringIO(text), delimiter=_delimiter(text))), text, 0.9
        return self._excel_grid(path)

    def _excel_grid(self, path: str) -> tuple[list[list[str]], str, float]:
        """Read the first sheet of a spreadsheet bill into the same grid the CSV path
        uses — a structured read, exact + fast, no OCR. A zip file is a modern .xlsx
        (openpyxl); anything else is the legacy binary .xls (xlrd). Both are offline."""
        with open(path, "rb") as fh:
            is_xlsx = fh.read(2) == b"PK"
        if is_xlsx:
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            try:
                ws = wb.active
                rows = [[_xl_cell(c) for c in row] for row in ws.iter_rows(values_only=True)]
            finally:
                wb.close()
        else:
            import xlrd
            book = xlrd.open_workbook(path, on_demand=True)
            try:
                sheet = book.sheet_by_index(0)
                rows = [[_xls_cell(book, sheet.cell(r, c)) for c in range(sheet.ncols)]
                        for r in range(sheet.nrows)]
            finally:
                book.release_resources()
        return rows, "\n".join(", ".join(r) for r in rows), 0.85

    def _from_grid(self, rows: list[list[str]], text: str, confidence: float,
                   header_map: dict[str, str] | None = None) -> ParsedBill:
        """Shared structural read for a tabular bill (CSV or spreadsheet). Columns are
        found by name or, failing that, by what their cells look like (``tabular``),
        so any distributor's column order works. A mapping a person confirmed for this
        export format (by header fingerprint), or has just confirmed, takes precedence.
        Sums line quantities and takes the bill total from the file (the invoice-amount
        column or a printed grand-total line), else the sum of line amounts. Rows
        without a positive qty are totals/tax/spacers."""
        scanned_no, scanned_date = _scan_meta(text)
        mapped = apply_profile(rows, header_map) if header_map else None
        if mapped is None:
            mapped = map_columns(rows)
            if self._maps is not None and rows:
                header_row = mapped.header_row if mapped is not None else _candidate_header(rows)
                saved = self._maps.lookup(fingerprint(rows[header_row]))
                mapped = (apply_profile(rows, saved) if saved else None) or mapped
        if mapped is None:
            return ParsedBill(status="unreadable", invoice_no=scanned_no, date=scanned_date)
        cols = mapped.cols
        body = rows[mapped.header_row + 1:]

        def cell_of(r: list[str], key: str) -> str:
            j = cols.get(key)
            return r[j].strip() if j is not None and j < len(r) else ""

        def first(key: str) -> str:
            """Bill-header columns repeat on every row; the first filled one is the value."""
            return next((v for v in (cell_of(r, key) for r in body) if v), "")

        lines: list[ParsedBillLine] = []
        for r in body:
            if not any(c.strip() for c in r):
                continue
            cell = lambda key, r=r: cell_of(r, key)  # noqa: E731
            qty = _to_int(cell("qty"))
            if qty <= 0:
                continue                              # totals / tax / spacer rows carry no units
            amount = _to_paise(cell("amount"))
            rate = _to_paise(cell("rate"))
            if amount == 0 and rate and qty:
                amount = rate * qty
            lines.append(ParsedBillLine(
                name=cell("name"), qty=qty, rate=rate, mrp=_to_paise(cell("mrp")), amount=amount,
                batch=_clean_batch(cell("batch")), exp=_norm_exp(cell("exp")), pack=cell("pack"),
                free=_to_int(cell("free")), taxable=_line_taxable(cell, amount), gst_bps=_line_gst_bps(cell),
                hsn=_clean_batch(cell("hsn")), product_code=_clean_batch(cell("code")), mfr=cell("mfr"),
            ))
        if not lines:
            return ParsedBill(status="unreadable", invoice_no=scanned_no, date=scanned_date)
        printed_total = _to_paise(first("inv_amt")) or _grand_total_labeled(text)
        warnings = _check_bill(lines, printed_total)
        if mapped.guessed:
            warnings.insert(0, "Some columns were guessed from their contents (" + ", ".join(mapped.guessed)
                            + "). Check the lines before bringing the bill in.")
        return ParsedBill(
            status="parsed", invoice_no=first("inv_no") or scanned_no, date=first("inv_date") or scanned_date,
            distributor=first("vendor") or _scan_distributor(text),
            total_items=sum(l.qty for l in lines), bill_value=printed_total or sum(l.amount for l in lines),
            lines=lines, confidence=confidence if mapped.sure else min(confidence, 0.6),
            vendor_gstin=first("vendor_gstin"), buyer_gstin=first("buyer_gstin"), warnings=warnings,
        )

    def _pdf(self, path: str) -> ParsedBill:
        text = ""
        try:
            import pypdf
            text = "\n".join((pg.extract_text() or "") for pg in pypdf.PdfReader(path).pages)
        except Exception:
            text = ""
        if len(text.strip()) >= 20:
            return self._with_name_hints(self._from_text(text, confidence=0.6), path)
        # No text layer (scanned / photographed) -> OCR the picture of the bill.
        read = self._scan_reader().read_pdf(path, accept=self._reads_a_whole_bill)
        if len(read.text.strip()) < 20:
            return ParsedBill(status="needs_ocr")     # OCR unavailable or read nothing
        return self._from_text(read.text, confidence=0.4, boxes=read.boxes)

    def _scan_reader(self):  # noqa: ANN202
        if self._reader is None:
            from .reading import LocalReader
            self._reader = LocalReader()
        return self._reader

    def _reads_a_whole_bill(self, text: str) -> bool:
        """Stop-rotating test for OCR: the bill's own number, its payable total and
        its issuer all read. An upside-down page still yields a total and a name but
        never a valid invoice number, so a wrong orientation cannot pass here."""
        bill = self._from_text(text, confidence=0.4)
        return bool(bill.invoice_no and bill.bill_value and bill.distributor)

    def _with_name_hints(self, bill: ParsedBill, path: str) -> ParsedBill:
        """Some printed invoices keep the number and date in a graphic box that has no text.
        Their file name often carries both, so it fills the gap - and says so, because a
        file name is a weaker source than the bill itself."""
        if bill.status != "parsed" or (bill.invoice_no and bill.date):
            return bill
        m = _NAME_HINT.search(os.path.basename(path))
        if not m:
            return bill
        taken = []
        if not bill.invoice_no:
            bill.invoice_no, _ = m["no"].replace("_", "/"), taken.append("invoice number")
        if not bill.date:
            bill.date, _ = f"{m['d']}/{m['m']}/{m['y']}", taken.append("date")
        bill.warnings.insert(0, f"The {' and '.join(taken)} came from the file name, not the bill. Check them.")
        return bill

    def _from_text(self, text: str, confidence: float, boxes: list | None = None) -> ParsedBill:
        invoice_no, date = _scan_meta(text)
        distributor = _scan_distributor(text)
        bill_value = _grand_total(text)
        total_items = _scan_total_items(text)
        lines = _lines_from_boxes(boxes) if boxes else _lines_from_text(text)
        warnings: list[str] = []
        if lines and not boxes:
            counted = sum(l.amount for l in lines)
            bill_value = _grand_total_labeled(text) or _total_near(text, counted) or counted
            warnings = _check_bill(lines, bill_value)
            if total_items and total_items != sum(l.qty for l in lines):
                warnings.append(f"The bill says {total_items} units but the lines add up to "
                                f"{sum(l.qty for l in lines)}. A line may be missing.")
            total_items = sum(l.qty for l in lines)
        elif lines:
            counted = sum(l.qty for l in lines)
            # The bill prints its own unit total; when our per-line arithmetic agrees,
            # the whole table was read correctly. Trust the printed figure otherwise.
            if counted and (not total_items or counted == total_items):
                total_items = counted
        if not (bill_value or invoice_no or distributor):
            return ParsedBill(status="needs_ocr")     # text present but not a bill we can read
        return ParsedBill(status="parsed", invoice_no=invoice_no, date=date,
                          distributor=distributor, total_items=total_items,
                          bill_value=bill_value, lines=lines, confidence=confidence, warnings=warnings)
