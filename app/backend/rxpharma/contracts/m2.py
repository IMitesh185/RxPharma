"""M2 (Receiving & Inventory · U2 provenance) command inputs & read DTOs.
Parse-don't-validate at the boundary (Module 01 §13, Module 02 §13)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from .values import Money

# --------------------------------------------------------------------------- #
# Receiving — command inputs                                                    #
# --------------------------------------------------------------------------- #

class InvoiceLineInput(BaseModel):
    medId: str = ""              # optional: a real bill names the medicine, not our id
    medName: str = ""
    orderedQty: int = Field(ge=0)
    batchNo: str = ""
    exp: str = ""            # ISO date; may be blank/low-confidence at import
    mrp: Money = 0
    rate: Money = 0
    gstRateBps: int | None = Field(default=None, ge=0, le=10000)
    confidence: float = 1.0  # OCR per-line confidence; low -> human entry (ADR-017)
    # From the distributor's file when it carries them (0 / blank = not stated).
    freeQty: int = Field(default=0, ge=0)   # free (scheme) units on top of orderedQty
    taxable: Money = 0                       # line value after every discount, before GST
    hsn: str = ""
    productCode: str = ""                    # the distributor's own item code
    mfr: str = ""


class ImportInvoiceInput(BaseModel):
    invoiceId: Optional[str] = None
    distributor: str
    invoiceNo: str
    date: str
    source: str = "manual"   # manual | ocr
    vendorGstin: str = ""
    buyerGstin: str = ""
    # A bill brought in from the mailbox: its lines can be sold straight away as provisional stock,
    # until the goods are checked (the sale is recorded against the printed batch and corrected if
    # the goods turn out to differ).
    provisional: bool = False
    lines: list[InvoiceLineInput] = Field(default_factory=list)


class OpenReceiptInput(BaseModel):
    invoiceId: str
    receiptId: Optional[str] = None


class BindLineInput(BaseModel):
    """Which medicine a bill line names. Import leaves this blank when it cannot
    recognise the name rather than guessing; the pharmacist settles it."""

    invoiceId: str
    lineId: str
    medId: str


class LineBatchInput(BaseModel):
    """One batch actually found inside a single bill line.

    A distributor may ship four strips of one batch and a fifth of another against
    a line that names only one. The pharmacist strikes the quantity on the hard
    copy and writes the odd batch underneath; this is that correction, recorded.
    """

    batchNo: str
    exp: str
    mrp: Money = Field(ge=1)      # MRP > 0 (INV-14 / Module 01 §13)
    receivedQty: int = Field(ge=0)


class VerifyLineInput(BaseModel):
    receiptId: str
    lineId: str
    # A line that arrived as ONE batch may pass it flat; several batches go in
    # ``batches``. Exactly one of the two forms is used.
    batchNo: str = ""
    exp: str = ""
    mrp: Money = 0
    receivedQty: int = 0
    batches: list[LineBatchInput] = Field(default_factory=list)
    # The line version this edit was based on. When given and another device has
    # confirmed the line since, the edit is refused rather than silently replacing
    # what that device recorded.
    baseVersion: Optional[int] = Field(default=None, ge=0)


class RaiseDiscrepancyInput(BaseModel):
    receiptId: str
    lineId: Optional[str] = None
    kind: str                     # short | wrong_batch | expired | unordered | breakage | missing_scheme
    qty: int = Field(ge=0)
    note: str = ""


class ExpectCreditNoteInput(BaseModel):
    discrepancyId: str
    amount: Money = Field(ge=0)


class VerifyAllInput(BaseModel):
    """Check every line that has not been checked yet exactly as the bill states it
    (batch, expiry, MRP, and the billed plus free quantity). A line that cannot be taken
    as billed is left for a person and reported back, never guessed."""

    receiptId: str
    lineIds: list[str] = Field(default_factory=list)       # empty = every unchecked line


class AmendLineInput(BaseModel):
    """Correct a bill line to what is true, keeping what the bill said. Only the fields
    given change. The original values, who changed them and why are recorded."""

    invoiceId: str
    lineId: str
    reason: str = Field(min_length=1, max_length=200)
    orderedQty: Optional[int] = Field(default=None, ge=0)
    freeQty: Optional[int] = Field(default=None, ge=0)
    batchNo: Optional[str] = Field(default=None, max_length=40)
    exp: Optional[str] = Field(default=None, max_length=20)  # ISO date
    mrp: Optional[Money] = Field(default=None, ge=0)
    rate: Optional[Money] = Field(default=None, ge=0)
    taxable: Optional[Money] = Field(default=None, ge=0)
    gstRateBps: Optional[int] = Field(default=None, ge=0, le=10000)


class MarkAmendmentNoteInput(BaseModel):
    invoiceId: str
    amendmentId: str                  # the id `receiving.getAmendments` gives
    raised: bool = True


class DecideDiscrepancyInput(BaseModel):
    """What the pharmacist decided about a discrepancy. The app offers the four outcomes and
    records the choice; it does not decide. Deciding again replaces the earlier decision."""

    discrepancyId: str
    outcome: Literal["accept", "amend", "return", "hold"]
    note: str = Field(default="", max_length=200)


class AcceptGoodsInput(BaseModel):
    receiptId: str
    # The receipt version the person was looking at when they pressed Add to stock.
    # When given and anything changed since (another device checked a line), the
    # accept is refused so they accept exactly what they saw.
    expectedVersion: Optional[int] = Field(default=None, ge=0)


class RecordScanInput(BaseModel):
    """One strip read by a device, for the bill the photo was taken for.

    ``receiptId`` is stamped when the photo is taken, never "whatever is on screen".
    ``scanId`` is minted by the device, so a retry after a dropped connection is the
    same scan, not a second one. A ``manual`` scan is the person picking the batch
    from the bill or typing it, when the strip could not be read."""

    scanId: str = Field(min_length=8, max_length=64)
    receiptId: str
    text: str = Field(default="", max_length=20000)
    readerVersion: str = Field(default="", max_length=80)
    takenAt: str = Field(default="", max_length=40)       # the device's clock, for information only
    lineHint: str = ""                                    # the line the person had open, if any
    manual: bool = False
    batchNo: str = Field(default="", max_length=40)       # manual entry
    exp: str = Field(default="", max_length=20)
    mrp: Money = 0


class ConfirmScanInput(BaseModel):
    """A person confirms what a scan is: which line, which batch. Corrections made
    on the way (a mis-read character, another line) are what is recorded."""

    receiptId: str
    scanId: str
    lineId: str
    batchNo: str = Field(min_length=1, max_length=40)
    exp: str = Field(min_length=4, max_length=20)         # ISO date or as printed (04/28)
    mrp: Money = 0                                        # 0 = as billed


class DiscardScanInput(BaseModel):
    receiptId: str
    scanId: str
    reason: str = Field(default="", max_length=120)       # wrong strip, scanned twice, ...


class SetCountInput(BaseModel):
    """How many of one batch THIS device counted for a line (crate 1 here, crate 2
    on another phone). Setting it again replaces this device's count only."""

    receiptId: str
    lineId: str
    batchNo: str = Field(min_length=1, max_length=40)
    qty: int = Field(ge=0, le=100000)


class ConfirmLineInput(BaseModel):
    """Check a line from what the devices recorded: its scanned batches and the
    counts every device made, added up."""

    receiptId: str
    lineId: str
    baseVersion: Optional[int] = Field(default=None, ge=0)


# --------------------------------------------------------------------------- #
# Inventory — command inputs                                                    #
# --------------------------------------------------------------------------- #

class PlaceInput(BaseModel):
    batchId: str
    locationId: str


class LabelInput(BaseModel):
    batchId: str
    barcode: Optional[str] = None


class AdjustInput(BaseModel):
    batchId: str
    delta: int                    # signed adjustment (fold, ADR-014)
    reason: str = ""


# --------------------------------------------------------------------------- #
# Read DTOs                                                                      #
# --------------------------------------------------------------------------- #

class LineBatchView(BaseModel):
    batchNo: str
    exp: str
    mrp: Money
    receivedQty: int


class InvoiceLineView(BaseModel):
    lineId: str
    medId: str
    medName: str
    orderedQty: int
    freeQty: int = 0               # free (scheme) packs on top of orderedQty
    batchNo: str
    exp: str
    mrp: Money
    rate: Money
    verified: bool = False
    receivedQty: int = 0           # total across every batch on the line
    confidence: float = 1.0
    matchedBrand: str = ""        # if the line's name was bound to a product, its brand
    batches: list[LineBatchView] = Field(default_factory=list)   # what actually arrived
    version: int = 0              # times this line was confirmed on its receipt (0 = never)


class InvoiceView(BaseModel):
    invoiceId: str
    distributor: str
    invoiceNo: str
    date: str
    amount: Money = 0
    status: str                   # imported | verified | accepted
    source: str = "manual"
    lines: list[InvoiceLineView] = Field(default_factory=list)


class DiscrepancyView(BaseModel):
    discrepancyId: str
    receiptId: str
    lineId: Optional[str] = None
    kind: str
    qty: int
    status: str                   # raised | cn_expected | resolved
    expectedCn: Money = 0
    note: str = ""
    outcome: str = ""             # accept | amend | return | hold - what the pharmacist decided ("" = not yet)
    outcomeNote: str = ""


class ScanView(BaseModel):
    scanId: str
    lineId: str = ""
    deviceId: str = ""
    status: str                   # proposed | confirmed | discarded
    verdict: str                  # match | check | ambiguous | not_on_bill | unread | manual
    reason: str = ""
    flags: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    elsewhere: Optional[dict] = None
    medName: str = ""
    batchNo: str = ""             # as read
    exp: str = ""                 # as read
    mrp: Money = 0                # as read
    confirmed: Optional[LineBatchView] = None
    at: str = ""


class CountView(BaseModel):
    lineId: str
    batchNo: str                  # as normalised for matching (letters and digits)
    deviceId: str
    qty: int


class ReceiptView(BaseModel):
    receiptId: str
    invoiceId: str
    status: str                   # opened | verifying | accepted | accepted_with_discrepancy
    invoice: Optional[InvoiceView] = None
    discrepancies: list[DiscrepancyView] = Field(default_factory=list)
    version: int = 0              # changes whenever anything is recorded on this receipt
    scans: list[ScanView] = Field(default_factory=list)
    counts: list[CountView] = Field(default_factory=list)
    recount: list[str] = Field(default_factory=list)      # lines recounted after they were checked


class InboundView(BaseModel):
    invoiceId: str
    distributor: str
    invoiceNo: str
    date: str
    status: str
    lineCount: int = 0


# --------------------------------------------------------------------------- #
# Provenance (U2)                                                               #
# --------------------------------------------------------------------------- #

class OriginView(BaseModel):
    invoiceId: str
    distributor: str
    invoiceNo: str
    date: str


class ProvenanceBuyer(BaseModel):
    saleId: str
    customerId: Optional[str] = None
    qty: int
    hlc: str


class ProvenanceView(BaseModel):
    batchId: str
    productId: Optional[str] = None
    batchNo: Optional[str] = None
    exp: Optional[str] = None
    origin: Optional[OriginView] = None
    buyers: list[ProvenanceBuyer] = Field(default_factory=list)
