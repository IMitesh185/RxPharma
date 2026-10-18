from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PrintModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class PharmacyDetails(PrintModel):
    name: str = Field(default="", max_length=160)
    address: str = Field(default="", max_length=400)
    phone: str = Field(default="", max_length=80)
    email: str = Field(default="", max_length=160)
    drugLicence: str = Field(default="", max_length=160)
    gstin: str = Field(default="", max_length=30)
    taxScheme: Literal["unconfigured", "regular", "composition", "unregistered"] = "unconfigured"
    footer: str = Field(default="", max_length=250)
    logo: str = Field(default="", max_length=800000)

    @model_validator(mode="after")
    def safe_logo(self):
        validate_image(self.logo)
        return self


FieldKey = Literal["pharmacyName", "pharmacyAddress", "pharmacyContact", "pharmacyLicence", "pharmacyGst",
                   "logo", "billTitle", "billNo", "date", "customerName", "customerAddress", "doctor",
                   "payment", "pageNo", "gross", "discount", "adjustment", "roundOff", "total", "footer"]
ColumnKey = Literal["qty", "name", "manufacturer", "pack", "batch", "expiry", "mrp", "discount", "amount"]


class PrintField(PrintModel):
    key: FieldKey
    label: str = Field(default="", max_length=60)
    x: float = Field(ge=0, le=500)
    y: float = Field(ge=0, le=1000)
    width: float = Field(ge=8, le=500)
    height: float = Field(default=6, ge=3, le=100)
    fontSize: float = Field(default=9, ge=6, le=28)
    align: Literal["left", "center", "right"] = "left"
    bold: bool = False
    visible: bool = True
    showLabel: bool = False


class PrintColumn(PrintModel):
    key: ColumnKey
    label: str = Field(max_length=40)
    width: float = Field(ge=8, le=400)
    align: Literal["left", "center", "right"] = "left"


class PrintTable(PrintModel):
    x: float = Field(default=8, ge=0, le=500)
    y: float = Field(default=50, ge=0, le=1000)
    bottom: float = Field(default=108, ge=10, le=1000)
    rowHeight: float = Field(default=5.5, ge=3, le=20)
    headerHeight: float = Field(default=6, ge=3, le=20)
    fontSize: float = Field(default=9, ge=6, le=16)
    showHeadings: bool = False
    columns: list[PrintColumn] = Field(min_length=3, max_length=9)


class PrintLayout(PrintModel):
    name: str = Field(default="My bill paper", max_length=80)
    width: float = Field(default=210, ge=58, le=420)
    height: float = Field(default=148, ge=80, le=600)
    margin: float = Field(default=3, ge=0, le=25)
    offsetX: float = Field(default=0, ge=-20, le=20)
    offsetY: float = Field(default=0, ge=-20, le=20)
    printer: str = Field(default="", max_length=200)
    background: str = Field(default="", max_length=3000000)
    fields: list[PrintField] = Field(min_length=3, max_length=20)
    table: PrintTable

    @model_validator(mode="after")
    def valid_geometry(self):
        validate_image(self.background)
        keys = [field.key for field in self.fields]
        if len(keys) != len(set(keys)):
            raise ValueError("Each bill field can appear only once.")
        if not {"billNo", "date", "total"}.issubset({field.key for field in self.fields if field.visible}):
            raise ValueError("Bill number, date and total must be visible.")
        column_keys = [column.key for column in self.table.columns]
        if len(column_keys) != len(set(column_keys)) or not {"qty", "name", "amount"}.issubset(column_keys):
            raise ValueError("Use unique columns including quantity, medicine and amount.")
        width = sum(column.width for column in self.table.columns)
        boxes = [("Medicine table", self.table.x, self.table.y, width, self.table.bottom - self.table.y)]
        if self.table.bottom - self.table.y < self.table.rowHeight + (self.table.headerHeight if self.table.showHeadings else 0):
            raise ValueError("Leave room for at least one medicine row.")
        if self.table.rowHeight < self.table.fontSize * 25.4 / 72 * 1.2:
            raise ValueError("Medicine row height is too small for this font size.")
        for field in self.fields:
            if field.visible:
                if field.key != "logo" and field.height < field.fontSize * 25.4 / 72 * 1.15:
                    raise ValueError(f"Increase the height of {field.label or field.key}.")
                boxes.append((field.label or field.key, field.x, field.y, field.width, field.height))
        for label, left, top, box_width, box_height in boxes:
            left += self.offsetX
            top += self.offsetY
            if min(left, top) < self.margin - 0.05 or left + box_width > self.width - self.margin + 0.05 or top + box_height > self.height - self.margin + 0.05:
                raise ValueError(f"{label} is outside the paper margins. Check size and alignment offsets.")
        for index, first in enumerate(boxes):
            for second in boxes[index + 1:]:
                overlap_x = min(first[1] + first[3], second[1] + second[3]) - max(first[1], second[1])
                overlap_y = min(first[2] + first[4], second[2] + second[4]) - max(first[2], second[2])
                if overlap_x > 0.1 and overlap_y > 0.1:
                    raise ValueError(f"{first[0]} overlaps {second[0]}.")
        return self


def validate_image(value: str):
    if value and not re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=\r\n]+", value):
        raise ValueError("Use a PNG, JPEG or WebP image.")


def default_layout(plain=False):
    def field(key, label, x, y, width, height=6, **options):
        return dict(key=key, label=label, x=x, y=y, width=width, height=height, **options)
    if plain:
        return PrintLayout(name="Plain A4", width=210, height=297, fields=[
            field("pharmacyName", "Pharmacy", 12, 10, 186, 9, fontSize=16, align="center", bold=True),
            field("pharmacyAddress", "Address", 12, 21, 186, 12, align="center"),
            field("pharmacyContact", "Contact", 12, 34, 186, align="center"),
            field("pharmacyLicence", "Drug licence", 12, 42, 186, showLabel=True),
            field("pharmacyGst", "GSTIN", 12, 49, 186, showLabel=True),
            field("billTitle", "Bill", 12, 56, 186, 8, fontSize=12, bold=True, align="center"),
            field("billNo", "Bill no", 12, 67, 94, showLabel=True),
            field("date", "Date", 110, 67, 88, showLabel=True),
            field("customerName", "Customer", 12, 76, 94, 8, showLabel=True),
            field("doctor", "Doctor", 110, 76, 88, 8, showLabel=True),
            field("customerAddress", "Address", 12, 85, 186, 12, showLabel=True),
            field("pageNo", "Page", 12, 245, 65, showLabel=True),
            field("payment", "Payment", 12, 253, 65, showLabel=True),
            field("gross", "MRP total", 120, 245, 78, showLabel=True, align="right"),
            field("discount", "Discount", 120, 252, 78, showLabel=True, align="right"),
            field("adjustment", "Adjust amount", 120, 259, 78, showLabel=True, align="right"),
            field("roundOff", "Round off", 120, 266, 78, showLabel=True, align="right"),
            field("total", "To pay", 120, 274, 78, 9, fontSize=13, showLabel=True, bold=True, align="right"),
            field("footer", "Footer", 12, 287, 186, 6, align="center"),
        ], table=PrintTable(x=12, y=103, bottom=241, rowHeight=6, showHeadings=True, columns=[
            PrintColumn(key=key, label=label, width=width, align=align) for key, label, width, align in [
                ("qty", "Qty", 16, "left"), ("name", "Medicine", 60, "left"), ("pack", "Pack", 20, "left"),
                ("batch", "Batch", 24, "left"), ("expiry", "Expiry", 20, "left"), ("mrp", "MRP", 22, "right"), ("amount", "Amount", 24, "right"),
            ]]))
    return PrintLayout(fields=[
        field("billNo", "Bill no", 151, 26, 51), field("date", "Date", 151, 34, 51),
        field("customerName", "Customer", 27, 26, 119), field("customerAddress", "Address", 27, 34, 119),
        field("doctor", "Doctor", 27, 42, 119), field("payment", "Payment", 151, 42, 51, visible=False),
        field("pageNo", "Page", 8, 112, 38, showLabel=True),
        field("gross", "MRP total", 119, 112, 40, align="right"),
        field("discount", "Discount", 162, 112, 40, align="right"),
        field("adjustment", "Adjust", 145, 120, 57, showLabel=True, align="right"),
        field("roundOff", "Round off", 77, 120, 65, showLabel=True, align="right"),
        field("total", "To pay", 156, 131, 46, 8, fontSize=12, bold=True, align="right"),
    ], table=PrintTable(columns=[PrintColumn(key=key, label=label, width=width, align=align) for key, label, width, align in [
        ("qty", "Qty", 18, "left"), ("name", "Description", 70, "left"), ("manufacturer", "Mfg.", 18, "left"),
        ("batch", "Batch no.", 31, "left"), ("expiry", "Expiry", 23, "left"), ("amount", "Amount", 34, "right"),
    ]]))


class PrintingPreferences(PrintModel):
    configured: bool = False
    plainPaperEnabled: bool = False
    defaultMode: Literal["preprinted", "plain"] = "preprinted"
    preprinted: PrintLayout = Field(default_factory=default_layout)
    plain: PrintLayout = Field(default_factory=lambda: default_layout(True))

    @model_validator(mode="after")
    def default_is_enabled(self):
        if self.defaultMode == "plain" and not self.plainPaperEnabled:
            raise ValueError("Enable Plain Paper before making it the default.")
        return self


class ShopSettings(PrintModel):
    version: int = Field(default=0, ge=0)
    pharmacy: PharmacyDetails = Field(default_factory=PharmacyDetails)
    printing: PrintingPreferences = Field(default_factory=PrintingPreferences)


class RequestBillPrint(PrintModel):
    saleId: str
    mode: Literal["preprinted", "plain"] | None = None


class PrintOutcome(PrintModel):
    jobId: str
    status: Literal["submitted", "dialog_opened", "cancelled", "failed"]
    message: str = Field(default="", max_length=200)


class PreviewPrint(PrintModel):
    settings: ShopSettings
    mode: Literal["preprinted", "plain"] = "preprinted"
    saleId: str | None = None
    guides: bool = True