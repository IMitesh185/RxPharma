from __future__ import annotations

import html
import math
import textwrap
from datetime import datetime

from ...contracts.printing import PrintLayout


_STATIC = {"pharmacyName", "pharmacyAddress", "pharmacyContact", "pharmacyLicence", "pharmacyGst", "logo", "billTitle", "footer"}
_TOTALS = {"gross", "discount", "adjustment", "roundOff", "total"}


def money(value):
    return f"Rs {int(value or 0) / 100:.2f}"


def sample_bill(pharmacy):
    names = ["Dolo 650", "Crocin 650", "Calpol 650", "Zincovit", "Digene"]
    return {
        "billNo": "TEST-000001", "issuedAt": "2026-09-10T14:30:00", "customerName": "Sample Customer",
        "customerAddress": "Sample address", "doctor": "Dr. Sample", "payment": "paid", "pharmacy": pharmacy,
        "gross": 50000, "discount": 5000, "adjustment": 1000, "roundOff": 0, "total": 44000,
        "lines": [{"name": name, "qty": 1, "unit": "strip", "pack": "10 tabs", "manufacturer": "MFG",
                   "batch": f"SAMPLE{index + 1}", "expiry": "2028-04-30", "mrp": 10000, "discount": 1000, "amount": 9000}
                  for index, name in enumerate(names)],
    }


def _wrap(value, width, font_size):
    characters = max(1, math.floor(width / (font_size * 25.4 / 72 * 0.61)))
    output = []
    for paragraph in str(value or "").splitlines() or [""]:
        output.extend(textwrap.wrap(paragraph, width=characters, break_long_words=True, break_on_hyphens=False) or [""])
    return output


def _column_value(line, key):
    if key == "qty":
        unit = {"strip": "strip", "tab": "tab", "unit": "unit"}.get(line.get("unit"), "unit")
        return f'{line.get("qty", 0)} {unit}'
    if key == "expiry":
        value = line.get("expiry", "")
        return f"{value[5:7]}/{value[2:4]}" if len(value) >= 7 else value
    if key in {"mrp", "discount", "amount"}:
        return f'{int(line.get(key) or 0) / 100:.2f}'
    return line.get(key, "")


def _values(document, page_number, page_count):
    pharmacy = document.get("pharmacy") or {}
    issued = str(document.get("issuedAt", ""))
    try:
        issued = datetime.fromisoformat(issued.replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        pass
    return {
        "pharmacyName": pharmacy.get("name", ""), "pharmacyAddress": pharmacy.get("address", ""),
        "pharmacyContact": " | ".join(value for value in [pharmacy.get("phone"), pharmacy.get("email")] if value),
        "pharmacyLicence": pharmacy.get("drugLicence", ""),
        "pharmacyGst": " | ".join(value for value in [pharmacy.get("gstin"),
            "Composition taxpayer - tax not collected" if pharmacy.get("taxScheme") == "composition" else ""] if value),
        "logo": pharmacy.get("logo", ""), "billTitle": "BILL OF SUPPLY" if pharmacy.get("taxScheme") == "composition" else "BILL",
        "billNo": document.get("billNo", ""), "date": issued, "customerName": document.get("customerName", ""),
        "customerAddress": document.get("customerAddress", ""), "doctor": document.get("doctor", ""),
        "payment": "Udhaar" if document.get("payment") == "udhar" else "Paid",
        "pageNo": f"{page_number}/{page_count}", "footer": pharmacy.get("footer", ""),
        **{key: money(document.get(key)) for key in _TOTALS},
    }


def render_bill(document, layout_value, mode="preprinted", preview=False, test=False):
    layout = PrintLayout.model_validate(layout_value)
    table = layout.table
    line_height = table.fontSize * 25.4 / 72 * 1.25
    table_top = table.y + (table.headerHeight if table.showHeadings else 0)
    pages = [[]]
    cursor = table_top
    for line in document.get("lines", []):
        cells = [_wrap(_column_value(line, column.key), column.width - 2, table.fontSize) for column in table.columns]
        row_height = max(table.rowHeight, max(map(len, cells), default=1) * line_height + 0.75)
        if row_height > table.bottom - table_top:
            raise ValueError("A medicine row cannot fit this layout. Widen its columns or increase the table area.")
        if cursor + row_height > table.bottom + 0.01:
            pages.append([])
            cursor = table_top
        pages[-1].append((cursor, row_height, cells))
        cursor += row_height
    if len(pages) > 1 and not any(field.key == "pageNo" and field.visible for field in layout.fields):
        raise ValueError("Enable the Page field for bills that need more than one sheet.")

    def box(left, top, width, height, font_size, align="left", bold=False):
        return (f"left:{left + layout.offsetX:g}mm;top:{top + layout.offsetY:g}mm;width:{width:g}mm;height:{height:g}mm;"
                f"font-size:{font_size:g}pt;line-height:1.25;text-align:{align};font-weight:{700 if bold else 400}")

    page_html = []
    for page_index, rows in enumerate(pages, 1):
        pieces = []
        if preview and layout.background:
            pieces.append(f'<img class="stationery" alt="Stationery guide" src="{html.escape(layout.background, quote=True)}">')
        values = _values(document, page_index, len(pages))
        for field in layout.fields:
            if not field.visible or (mode == "preprinted" and field.key in _STATIC):
                continue
            if field.key in _TOTALS and page_index != len(pages):
                continue
            if field.key in {"roundOff", "adjustment"} and not document.get(field.key):
                continue
            value = values.get(field.key, "")
            if not value:
                continue
            style = box(field.x, field.y, field.width, field.height, field.fontSize, field.align, field.bold)
            if field.key == "logo":
                pieces.append(f'<img class="field logo" style="{style}" alt="Pharmacy logo" src="{html.escape(value, quote=True)}">')
                continue
            if field.showLabel:
                value = f"{field.label}: {value}"
            wrapped = _wrap(value, field.width, field.fontSize)
            if len(wrapped) * field.fontSize * 25.4 / 72 * 1.25 > field.height + 0.1:
                raise ValueError(f"{field.label or field.key} does not fit. Increase its width/height in Bill Printing settings.")
            text = html.escape("\n".join(wrapped))
            pieces.append(f'<div class="field" data-field="{field.key}" style="{style}">{text}</div>')
        if table.showHeadings:
            left = table.x
            for column in table.columns:
                style = box(left + 1, table.y, column.width - 2, table.headerHeight, table.fontSize, column.align, True)
                pieces.append(f'<div class="field column-heading" style="{style}">{html.escape(column.label)}</div>')
                left += column.width
        for top, height, cells in rows:
            left = table.x
            for column, wrapped in zip(table.columns, cells):
                style = box(left + 1, top + 0.25, column.width - 2, height - 0.5, table.fontSize, column.align)
                text = html.escape("\n".join(wrapped))
                pieces.append(f'<div class="field medicine-cell" data-column="{column.key}" style="{style}">{text}</div>')
                left += column.width
        if test:
            pieces.append('<div class="test-mark">TEST PRINT - NOT A SALE</div>')
        page_html.append(f'<section class="sheet" aria-label="Page {page_index}">{"".join(pieces)}</section>')
    title = html.escape(str(document.get("billNo", "Bill")))
    markup = f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>@page{{size:{layout.width:g}mm {layout.height:g}mm;margin:0}}*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:white;color:black}}
body{{font-family:'Courier New',monospace}}.sheet{{position:relative;width:{layout.width:g}mm;height:{layout.height:g}mm;break-after:page;page-break-after:always;overflow:hidden}}
.sheet:last-child{{break-after:auto;page-break-after:auto}}.field{{position:absolute;white-space:pre;overflow:visible}}.logo{{object-fit:contain}}
.stationery{{position:absolute;inset:0;width:100%;height:100%;object-fit:fill;pointer-events:none;opacity:.65}}
.test-mark{{position:absolute;left:0;top:0;font:6pt 'Courier New',monospace;color:black}}
@media screen{{body{{background:#e9ebea}}.sheet{{margin:0 auto 12px;background:white;box-shadow:0 1px 5px #999}}}}
@media print{{.stationery{{display:none!important}}.sheet{{box-shadow:none;margin:0}}}}
</style></head><body>{''.join(page_html)}</body></html>'''
    return {"html": markup, "pages": len(pages), "width": layout.width, "height": layout.height, "printer": layout.printer}