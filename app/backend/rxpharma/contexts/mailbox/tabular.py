"""Generic column mapping for tabular bills (CSV / Excel).

Distributors run different billing software, so their files name and order the
columns differently, but the attributes are always the same (product, pack, batch,
expiry, qty, free, rate, MRP, amount, GST, ...). Nothing here is tied to one
distributor: a header is normalised (case, spaces and punctuation ignored) and
matched against a synonym table, and when a needed column cannot be named by its
header it is inferred from what its cells look like.

``map_columns`` returns where each attribute lives plus which ones were only
guessed, so the caller can say so instead of presenting a guess as fact.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# attribute -> {normalised header: score}. The highest score wins; on a tie the
# leftmost column does. Header text is lower-cased with everything but letters and
# digits removed ("Batch No." -> "batchno").
_SYNONYMS: dict[str, dict[str, int]] = {
    # --- one value per line item
    "name": {"productdesc": 10, "productdescription": 10, "productname": 10, "product": 9, "itemname": 10,
             "item": 8, "medicine": 10, "medicinename": 10, "particulars": 9, "description": 8, "name": 6,
             "itemdescription": 10, "pitemname": 5, "descriptionofgoods": 10, "nameofitem": 10, "nameofproduct": 10,
             "descriptionofitem": 10, "goodsdescription": 10, "drugname": 10, "drug": 8, "productdetails": 9,
             "itemdetails": 9},
    "pack": {"pack": 10, "packing": 10, "packsize": 10, "ppack": 10, "packg": 8, "packsz": 9, "pkg": 9, "pkng": 9},
    "mfr": {"manufacturer": 10, "manufacturername": 10, "mfr": 9, "mfg": 9, "mfgr": 9, "mfgrname": 10,
            "company": 8, "companyname": 8, "mfgrnick": 3, "co": 6, "mfgby": 8, "make": 5},
    "batch": {"batchno": 10, "batch": 10, "batchnumber": 10, "bno": 8, "lotno": 9, "lot": 8, "batchnum": 10,
              "batchlot": 10, "batchnolotno": 10, "batchid": 8},
    "exp": {"expdate": 10, "expiry": 10, "expirydate": 10, "exp": 10, "expdt": 9, "expirydt": 9, "expiration": 9,
            "exdt": 8, "expmonth": 6},
    "qty": {"qty": 10, "quantity": 10, "billedqty": 10, "supqty": 9, "supplyqty": 9, "nos": 6, "units": 6,
            "qtyunits": 9, "billqty": 10, "qtybilled": 10, "saleqty": 9, "qtysupplied": 10, "suppliedqty": 10,
            "invqty": 9},
    "free": {"free": 10, "freeqty": 10, "fqty": 9, "bonus": 9, "bonusqty": 9, "fr": 6, "freeunits": 10},
    "rate": {"rate": 10, "purchaserate": 9, "prate": 9, "unitrate": 9, "ptr": 8, "billrate": 9, "price": 6,
             "unitprice": 7, "netrate": 5, "rateperpack": 8, "purrate": 8},
    "mrp": {"mrp": 10, "maxretailprice": 10, "mrprs": 10, "mrpvalue": 10},
    "amount": {"inetamt": 10, "netamt": 10, "netamount": 10, "linetotal": 8, "lineamount": 8, "itemamount": 8,
               "amount": 7, "amt": 6, "netvalue": 8, "value": 5, "total": 4, "totalamount": 7},
    "taxable": {"taxable": 10, "taxableamt": 10, "taxableamount": 10, "taxablevalue": 10, "txbl": 9,
                "taxval": 9, "taxableval": 10},
    "gst_pct": {"gst": 7, "gstper": 10, "gstpct": 10, "gstpercent": 10, "gstrate": 10, "taxper": 8,
                "taxrate": 8, "gstp": 8},
    "cgst_pct": {"cgstper": 10, "cgstpct": 10, "cgstrate": 10, "cgstpercent": 10, "cgst": 6},
    "sgst_pct": {"sgstper": 10, "sgstpct": 10, "sgstrate": 10, "sgstpercent": 10, "sgst": 6, "utgstper": 8},
    "igst_pct": {"igstper": 10, "igstpct": 10, "igstrate": 10, "igstpercent": 10, "igst": 6},
    "cgst_amt": {"cgstamt": 10, "cgstamount": 10, "cgstvalue": 10},
    "sgst_amt": {"sgstamt": 10, "sgstamount": 10, "sgstvalue": 10, "utgstamt": 8},
    "igst_amt": {"igstamt": 10, "igstamount": 10, "igstvalue": 10},
    "gst_amt": {"gstamt": 10, "gstamount": 10, "taxamt": 8, "taxamount": 8},
    "hsn": {"hsncode": 10, "hsn": 10, "hsnsac": 10, "sac": 7, "hsnno": 9},
    "code": {"prcode": 10, "productcode": 10, "itemcode": 10, "pcode": 9, "procode": 9, "prodcode": 9},
    # --- the same on every row (bill header columns)
    "inv_no": {"invno": 10, "invoiceno": 10, "invoicenumber": 10, "billno": 9, "billnumber": 9,
               "invnumber": 10, "invno.": 10},
    "inv_date": {"invdate": 10, "invoicedate": 10, "billdate": 9, "invdt": 9},
    "vendor": {"vendor": 10, "vendorname": 10, "supplier": 10, "suppliername": 10, "distributor": 10,
               "distributorname": 10, "seller": 9, "sellername": 9, "soldby": 9},
    "inv_amt": {"invamt": 10, "invoiceamount": 10, "invoiceamt": 10, "billamount": 9, "billamt": 9,
                "grandtotal": 9, "netpayable": 9, "invoicevalue": 10, "billvalue": 9},
    "vendor_gstin": {"vgstin": 10, "vendorgstin": 10, "suppliergstin": 10, "sellergstin": 10, "sgstin": 6},
    "buyer_gstin": {"cgstin": 10, "customergstin": 10, "buyergstin": 10, "partygstin": 9, "bgstin": 9},
}

# A bill is only usable with these; everything else is optional.
REQUIRED = ("name", "qty")

# What each attribute is called on screen, in the order a person expects to see them.
LABELS: dict[str, str] = {
    "name": "Medicine", "pack": "Pack", "mfr": "Manufacturer", "batch": "Batch no.", "exp": "Expiry", "qty": "Quantity",
    "free": "Free quantity", "rate": "Rate", "mrp": "MRP", "amount": "Net amount", "taxable": "Taxable amount",
    "gst_pct": "GST %", "cgst_pct": "CGST %", "sgst_pct": "SGST %", "igst_pct": "IGST %", "cgst_amt": "CGST amount",
    "sgst_amt": "SGST amount", "igst_amt": "IGST amount", "gst_amt": "GST amount", "hsn": "HSN", "code": "Distributor's code",
    "inv_no": "Invoice no.", "inv_date": "Invoice date", "vendor": "Distributor", "inv_amt": "Invoice amount",
    "vendor_gstin": "Distributor GSTIN", "buyer_gstin": "Buyer GSTIN",
}


def fingerprint(header: list[str]) -> str:
    """Identifies an export format: the header labels, normalised, in order. Two bills from the same
    billing software share it whoever sent them, so a mapping confirmed once serves them all."""
    import hashlib
    labels = [norm(c) for c in header if norm(c)]
    return hashlib.sha1("|".join(labels).encode("utf-8")).hexdigest()[:16]


def apply_profile(rows: list[list[str]], header_map: dict[str, str], scan: int = 30) -> "ColumnMap | None":
    """A confirmed mapping (normalised header label -> attribute) applied to this file. The header row is
    the one whose labels the mapping knows best; the product and quantity columns must be among them."""
    known = {norm(k): v for k, v in header_map.items() if v and v in LABELS}
    best_row, best_hits = -1, 1
    for i, row in enumerate(rows[:scan]):
        hits = sum(1 for c in row if norm(c) in known)
        if hits > best_hits:
            best_row, best_hits = i, hits
    if best_row < 0:
        return None
    cols: dict[str, int] = {}
    for j, cell in enumerate(rows[best_row]):
        attr = known.get(norm(cell))
        if attr and attr not in cols:
            cols[attr] = j
    return ColumnMap(best_row, cols) if all(a in cols for a in REQUIRED) else None

_GSTIN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$")
_EXP_LIKE = re.compile(r"^\s*(\d{1,2}\s*[/-]\s*\d{2,4}|\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{2,4}|\d{4}-\d{2}(-\d{2})?)\s*$")
_INT_LIKE = re.compile(r"^\s*\d{1,5}(\.0+)?\s*$")


def norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (header or "").lower())


@dataclass
class ColumnMap:
    header_row: int
    cols: dict[str, int]
    guessed: list[str] = field(default_factory=list)     # attributes inferred from cell contents

    @property
    def sure(self) -> bool:
        """True when every attribute the bill depends on was named by its header."""
        return not self.guessed


def _score_row(row: list[str]) -> dict[str, tuple[int, int]]:
    """attribute -> (score, column) for one header row; each column serves one attribute."""
    cands: list[tuple[int, int, str]] = []
    for j, cell in enumerate(row):
        n = norm(cell)
        if not n:
            continue
        for attr, syns in _SYNONYMS.items():
            if n in syns:
                cands.append((syns[n], j, attr))
    best: dict[str, tuple[int, int]] = {}
    used: set[int] = set()
    # strongest evidence first; leftmost column wins a tie
    for score, j, attr in sorted(cands, key=lambda c: (-c[0], c[1])):
        if attr in best or j in used:
            continue
        best[attr] = (score, j)
        used.add(j)
    return best


def _column(rows: list[list[str]], j: int) -> list[str]:
    return [r[j].strip() for r in rows if j < len(r) and r[j].strip()]


def _infer(rows: list[list[str]], cols: dict[str, int], width: int) -> list[str]:
    """Fill a missing required column (or the expiry) from what its cells look like."""
    guessed: list[str] = []
    free = [j for j in range(width) if j not in cols.values()]
    body = [r for r in rows if any(c.strip() for c in r)]
    if "exp" not in cols:
        for j in free:
            vals = _column(body, j)
            if len(vals) >= 2 and all(_EXP_LIKE.match(v) for v in vals):
                cols["exp"] = j
                guessed.append("exp")
                free.remove(j)
                break
    if "name" not in cols:
        def textiness(j: int) -> int:
            return sum(1 for v in _column(body, j) if re.search(r"[A-Za-z]{3}", v) and " " in v.strip())
        pool = [j for j in free if textiness(j)]
        if pool:
            j = max(pool, key=textiness)
            cols["name"] = j
            guessed.append("name")
            free.remove(j)
    if "qty" not in cols:
        def smallints(j: int) -> int:
            vals = _column(body, j)
            return len(vals) if vals and all(_INT_LIKE.match(v) for v in vals) else 0
        pool = [j for j in free if smallints(j)]
        if pool:
            j = min(pool, key=lambda j: (max(float(v) for v in _column(body, j)), j))   # quantities are the smallest numbers
            cols["qty"] = j
            guessed.append("qty")
    return guessed


def map_columns(rows: list[list[str]], scan: int = 30) -> ColumnMap | None:
    """Find the header row and where each attribute lives. ``None`` when no row
    looks like a bill table (no product and no quantity column, named or inferred)."""
    width = max((len(r) for r in rows[:scan]), default=0)
    partial: tuple[int, int, int, dict[str, int]] | None = None   # (named required, score, row, cols)
    for i, row in enumerate(rows[:scan]):
        found = _score_row(row)
        named = sum(1 for a in REQUIRED if a in found)
        if not named:
            continue
        cols = {a: j for a, (_, j) in found.items()}
        if named == len(REQUIRED):
            return ColumnMap(i, cols, _infer(rows[i + 1:], cols, width))
        total = sum(s for s, _ in found.values())
        if partial is None or (named, total) > partial[:2]:
            partial = (named, total, i, cols)
    if partial is None:
        return None
    # a header row that names one of the two required columns: infer the other from the cells below
    _, _, header_row, cols = partial
    guessed = _infer(rows[header_row + 1:], cols, width)
    if not all(a in cols for a in REQUIRED):
        return None
    return ColumnMap(header_row, cols, guessed)
