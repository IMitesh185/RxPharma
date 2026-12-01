"""M1 (the Counter) command inputs & read DTOs — API Contract §14.3 / §11.4.
Command inputs validate at the boundary (parse-don't-validate); read DTOs are
what the query bus returns to the UI."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from .values import Money

# --------------------------------------------------------------------------- #
# Command inputs (write side)                                                   #
# --------------------------------------------------------------------------- #

class CatalogueProductInput(BaseModel):
    productId: Optional[str] = None
    brand: str
    molecule: str
    strength: str
    form: str
    pack: str = ""
    schedule: str = "otc"
    hsn: str = ""
    gstRateBps: int = Field(default=0, ge=0, le=10000)
    mfr: str = ""
    informalClues: str = ""


class StartSaleInput(BaseModel):
    customerId: Optional[str] = None
    patientId: Optional[str] = None
    label: Optional[str] = None       # counter tag: a name or quick descriptor
    counter: Optional[int] = None     # counter slot 1..10


class SaleSetCustomerInput(BaseModel):
    saleId: str
    customerId: Optional[str] = None
    buyerName: str = ""
    patientName: str = ""
    collectorName: str = ""
    payerName: str = ""


class RelabelInput(BaseModel):
    saleId: str
    label: str = ""


class AddLineInput(BaseModel):
    saleId: str
    medId: str
    batchId: Optional[str] = None
    qty: int = Field(ge=1)
    unit: Literal["strip", "tab", "unit", "box"] = "tab"
    # Scheduled register capture (INV-2), required when the product is H1:
    patient: Optional[str] = None
    prescriber: Optional[str] = None
    # The prescription this is being dispensed against (task 8.2). Optional, never required.
    prescriptionId: Optional[str] = Field(default=None, max_length=64)


class AddLineBody(BaseModel):
    medId: str
    batchId: Optional[str] = None
    qty: int = Field(ge=1)
    unit: Literal["strip", "tab", "unit", "box"] = "tab"
    patient: Optional[str] = None
    prescriber: Optional[str] = None
    prescriptionId: Optional[str] = Field(default=None, max_length=64)


class AddLinesInput(BaseModel):
    saleId: str
    lines: list[AddLineBody] = Field(min_length=1, max_length=8)


class ProposeSubstituteInput(BaseModel):
    saleId: str
    brandQuery: str


class ConfirmSubstituteInput(BaseModel):
    saleId: str
    equivMedId: str
    qty: int = Field(default=1, ge=1)
    patient: Optional[str] = None
    prescriber: Optional[str] = None


class SelectBatchInput(BaseModel):
    saleId: str
    lineId: str
    batchId: str


class CounselInput(BaseModel):
    saleId: str
    note: str


class SaleRefInput(BaseModel):
    saleId: str


class LineRefInput(BaseModel):
    saleId: str
    lineId: str


class SetLineQuantityInput(LineRefInput):
    qty: int = Field(ge=1)
    unit: Literal["strip", "tab", "unit"] = "tab"


class SetLineDiscountInput(LineRefInput):
    amount: Money = Field(default=0, ge=0)
    mode: Literal["legacy", "amount", "percent", "inherit"] = "legacy"
    value: int = Field(default=0, ge=0)


class SetBillDiscountInput(BaseModel):
    saleId: str
    mode: Literal["amount", "percent"] = "amount"
    value: int = Field(ge=0)  # paise for amount; basis points for percent


class SetRoundOffInput(BaseModel):
    saleId: str
    increment: Literal[0, 50, 100] = 0


class SetAdjustmentInput(BaseModel):
    saleId: str
    amount: Money = Field(default=0, ge=0)


class VoidInput(BaseModel):
    saleId: str
    reason: str = ""


class SettleInput(BaseModel):
    saleId: str
    method: str  # paid | udhar (cash/upi retained for historical compatibility)
    saveOnly: bool = False
    customerName: str = Field(default="", max_length=160)
    customerAddress: str = Field(default="", max_length=400)
    prescriber: str = Field(default="", max_length=160)
    buyerName: str = Field(default="", max_length=160)
    buyerRelation: str = Field(default="", max_length=64)
    learnHouseholdMember: bool = True
    patientName: str = Field(default="", max_length=160)
    collectorName: str = Field(default="", max_length=160)
    payerName: str = Field(default="", max_length=160)
    discretionNote: str = Field(default="", max_length=240)
    approvalId: str = Field(default="", max_length=64)


class CustomerReturnLineInput(BaseModel):
    saleId: str
    lineId: str
    qty: int = Field(ge=1)
    unit: Literal["strip", "tab", "unit"] = "tab"
    reason: str = Field(default="", max_length=200)
    restock: bool = True
    overrideCaution: bool = False


# --------------------------------------------------------------------------- #
# Read DTOs (read side)                                                         #
# --------------------------------------------------------------------------- #

class BatchRef(BaseModel):
    batchId: str
    productId: str
    batchNo: str
    exp: str          # ISO date "YYYY-MM-DD"
    mrp: Money
    purchaseRate: Money = 0
    purchaseRateKnown: bool = False
    purchaseGstBps: int | None = None
    effectivePurchaseCost: Money | None = None
    qty: int
    status: str
    mfg: Optional[str] = None
    sourceInvoiceId: Optional[str] = None
    locationId: Optional[str] = None
    # More was sold than the record held (two counters sold the last strip): the
    # shelf must be counted. The sales stand; the record waits for the count.
    needsCount: bool = False
    # On sale from an unchecked bill line; confirmed when the goods are checked.
    provisional: bool = False


class ProductView(BaseModel):
    productId: str
    brand: str
    molecule: str
    strength: str
    form: str
    schedule: str
    pack: str = ""
    packSize: int = 1        # units per pack (tablets per strip); 1 = sold whole
    stripsPerBox: int = 0    # strips in one outer box; 0 = not stated
    packKnown: bool = True   # False: tablets-per-strip was not in the pack text and is assumed
    hsn: str = ""
    gstRateBps: int = 0
    mfr: str = ""
    informalClues: str = ""


class MedView(BaseModel):
    productId: str
    brand: str
    molecule: str
    strength: str
    form: str
    schedule: str
    packSize: int = 1
    inStock: bool = False
    bestBatch: Optional[BatchRef] = None
    lastMrp: Money = 0       # most recent known pack MRP (active or previously purchased)


class SubstituteProposal(BaseModel):
    forBrand: str
    molecule: str
    candidates: list[MedView] = Field(default_factory=list)


class ResolveResult(BaseModel):
    exact: list[MedView] = Field(default_factory=list)
    substitute: Optional[SubstituteProposal] = None


class SaleLineView(BaseModel):
    lineId: str
    medId: str
    medName: str
    batchId: Optional[str] = None
    qty: int                         # base units (tablets) sold
    price: Money                     # per-pack price (MRP); per-unit = price / packSize
    mrp: Money
    packSize: int = 1
    saleUnit: str = "unit"          # strip | tab | unit (operator-facing quantity)
    displayQty: int = 1
    lineDiscount: Money = 0
    discountMode: str = "inherit"
    discountValue: int = 0
    effectiveDiscountBps: int = 0
    lineTotal: Money = 0
    scheduled: bool = False


class SaleView(BaseModel):
    saleId: str
    billNo: str | None = None
    status: str                      # open | parked | settled | void
    customerId: Optional[str] = None
    patientId: Optional[str] = None
    label: Optional[str] = None      # counter tag (name/descriptor for recognition)
    buyerName: str = ""
    patientName: str = ""
    collectorName: str = ""
    payerName: str = ""
    counter: Optional[int] = None    # counter slot 1..10
    method: Optional[str] = None
    scheduled: bool = False
    lines: list[SaleLineView] = Field(default_factory=list)
    gross: Money = 0
    itemDiscount: Money = 0
    billDiscountMode: str = "amount"
    billDiscountValue: int = 0
    billDiscount: Money = 0
    discountTotal: Money = 0
    adjustment: Money = 0
    roundTo: int = 0
    roundOff: int = 0
    total: Money = 0


class CustomerView(BaseModel):
    customerId: str
    name: Optional[str] = None
    phone: Optional[str] = None      # null = verified no-phone (O-16)
    optIn: bool = False              # WhatsApp reminder consent (M7)
    udharBalance: Money = 0


class RegisterEntryView(BaseModel):
    entryId: str
    saleId: str
    patient: Optional[str] = None
    drug: str
    qty: int
    prescriber: Optional[str] = None
    date: str
    closed: bool = False
