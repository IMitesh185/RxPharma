"""Rebuild a bill's line-item table from OCR boxes.

OCR hands back text in detection order, which scrambles a table: every product name
arrives together, every batch number together, every expiry together. The flat text
therefore cannot say WHICH batch belongs to WHICH medicine - and that association is
the whole point of receiving. Geometry is what recovers it, so this module works from
box positions and ignores the reading order entirely.

Two decisions earn their keep here:

* Rows are anchored on the product-description column (exactly one box per line item)
  and every other cell is attached to its nearest anchor. Naive top-to-bottom banding
  fails on real bills because cells are not baseline-aligned - the HSN code of one row
  can sit lower than the batch number of the next.
* Columns are claimed by nearest header centre, since values are often right-aligned
  under a left-aligned heading. A box straddling two columns (OCR happily merges
  "265.15" and "202.02" into one) is split back out by its money tokens.
"""
from __future__ import annotations

import re
from statistics import median

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "name": ("productdescription", "productname", "product", "description", "particulars", "itemname", "item"),
    "batch": ("batchno", "batchnumber", "batch", "bno", "lot"),
    "exp": ("exp", "expiry", "expdate", "expdt", "expirydate"),
    "mrp": ("mrp", "mrprs"),
    "rate": ("rate", "ptr", "purchaserate", "unitrate"),
    "amount": ("amount", "totalamt", "netamount", "lineamount"),
    "qty": ("qty", "quantity", "qnty"),
    "pack": ("pack", "packing"),
    "free": ("free", "freeqty"),
    "hsn": ("hsn", "hsncode"),
}
# Columns a line item is actually built from; the rest only help anchor the header.
_WANTED = ("name", "batch", "exp", "mrp", "rate", "amount", "qty", "pack")

_MONEY = re.compile(r"\d[\d,]*\.\d{2}")
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _field_of(text: str) -> str:
    """The column a heading names, or "" when it isn't a heading."""
    n = _norm(text)
    if not n:
        return ""
    for field, names in _SYNONYMS.items():
        if n in names:
            return field
    return ""


def find_header(boxes: list) -> tuple[list[tuple[str, float]], float]:
    """The heading row as (column, centre) pairs, and the y below which items start.

    Anchored on the product heading rather than grown band-by-band: headings are
    staggered by a few pixels and chained banding simply swallows the rows beneath.
    The named headings fix the table's bottom edge; any other box that stays above
    that edge is kept as an UNNAMED column, because tax headings we don't want are
    still needed as separators - without them a neighbouring "2.5" drifts into MRP.
    """
    if not boxes:
        return [], 0.0
    med_h = median([b.h for b in boxes])
    best: list[tuple[str, float]] = []
    best_named = 0
    best_y = 0.0
    for cand in boxes:
        if _field_of(cand.text) != "name":
            continue
        tol = max(cand.h, med_h) * 1.2
        band = [b for b in boxes if abs(b.cy - cand.cy) <= tol]
        named: list[tuple[str, float]] = []
        seen: set[str] = set()
        for b in sorted(band, key=lambda b: b.cx):
            field = _field_of(b.text)
            if field and field not in seen:
                seen.add(field)
                named.append((field, b.cx))
        if len(seen) <= best_named:
            continue
        bottom = max(b.y + b.h for b in band if _field_of(b.text) in seen and _field_of(b.text))
        # Keep other header boxes as unnamed separators (a tax heading still stops "2.5"
        # drifting into MRP), but only when they stand clear of a real column - a stray
        # fragment beside a heading would otherwise slice that column down to nothing.
        cols = list(named)
        for b in sorted(band, key=lambda b: b.cx):
            if b.y + b.h > bottom or any(abs(b.cx - c) < med_h * 2 for _, c in cols):
                continue
            cols.append(("", b.cx))
        best, best_named, best_y = cols, len(seen), bottom
    if best_named < 3:
        return [], 0.0
    return best, best_y


def _boundaries(cols: list[tuple[str, float]]) -> list[tuple[str, float, float]]:
    """Each column as (field, left, right), split midway between heading centres."""
    ordered = sorted(cols, key=lambda kv: kv[1])
    spans: list[tuple[str, float, float]] = []
    for i, (field, centre) in enumerate(ordered):
        left = float("-inf") if i == 0 else (ordered[i - 1][1] + centre) / 2
        right = float("inf") if i == len(ordered) - 1 else (centre + ordered[i + 1][1]) / 2
        spans.append((field, left, right))
    return spans


def _anchors(boxes: list, spans: list[tuple[str, float, float]], header_y: float) -> list:
    """One box per line item, taken from the product column below the heading.

    Chosen by how much of the product column a box covers, not by its centre: OCR
    often merges the pack size into the medicine name, pulling the box's middle left
    into the pack column while it plainly still IS the product cell.

    The table ends where the spacing breaks - totals and terms sit far below the last
    item, so a gap of several row-heights means we have run off the end of the table.
    """
    lo, hi = next(((l, r) for f, l, r in spans if f == "name"), (0.0, 0.0))
    width = hi - lo
    if width <= 0:
        return []
    found = sorted(
        (b for b in boxes
         if b.cy > header_y and min(b.x + b.w, hi) - max(b.x, lo) >= width * 0.25),
        key=lambda b: b.cy,
    )
    if len(found) < 2:
        return found
    gaps = [b.cy - a.cy for a, b in zip(found, found[1:])]
    limit = median(gaps) * 3
    kept = [found[0]]
    for prev_gap, box in zip(gaps, found[1:]):
        if prev_gap > limit:
            break
        kept.append(box)
    return kept


def _claim(box, spans: list[tuple[str, float, float]]) -> list[tuple[str, str]]:
    """The (column, text) pairs a box contributes.

    Usually one. When OCR merges neighbouring cells into a single box, the box spans
    both columns and carries a money value for each, so it is split back apart rather
    than losing one of the two numbers. Otherwise the column with the largest overlap
    wins - not the one under the box's centre, because figures are right-aligned under
    left-aligned headings and a centre routinely falls one column over.
    """
    covered = [(f, lo, hi) for f, lo, hi in spans if box.x < hi and box.x + box.w > lo]
    if len(covered) > 1:
        parts = _MONEY.findall(box.text)
        if len(parts) >= len(covered):
            return [(f, p) for (f, _, _), p in zip(covered, parts)]
    if not covered:
        return []
    field, _, _ = max(covered, key=lambda c: min(box.x + box.w, c[2]) - max(box.x, c[1]))
    return [(field, box.text)]


def table_rows(boxes: list) -> list[dict[str, str]]:
    """The bill's line items as raw per-column text, in the order printed."""
    cols, header_y = find_header(boxes)
    if not cols:
        return []
    spans = _boundaries(cols)
    anchors = _anchors(boxes, spans, header_y)
    if not anchors:
        return []
    floor = anchors[-1].cy + (anchors[-1].h * 1.5)
    cells: list[dict[str, list]] = [{} for _ in anchors]
    anchor_ids = {id(a) for a in anchors}
    for box in boxes:
        # Header boxes sit entirely above the baseline; an item cell always drops below
        # it, even when its centre rides high next to the headings.
        if box.y + box.h <= header_y or box.cy > floor or id(box) in anchor_ids:
            continue
        idx = min(range(len(anchors)), key=lambda i: abs(anchors[i].cy - box.cy))
        for field, text in _claim(box, spans):
            if field in _WANTED:
                cells[idx].setdefault(field, []).append((box.cx, text))
    rows = []
    for anchor, cell in zip(anchors, cells):
        row = {f: " ".join(t for _, t in sorted(v)) for f, v in cell.items()}
        row["name"] = anchor.text          # the anchor IS the product cell
        rows.append(row)
    return rows
