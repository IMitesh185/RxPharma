"""M3 (Opening / Closing / Cash / Cold-chain · W1/W10) command inputs & read
DTOs. Cold-chain lives in Inventory (Module 02); the day + cash + readiness live
in Compliance (Module 07)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .values import Money

# --------------------------------------------------------------------------- #
# Cold-chain (Inventory) — command inputs                                       #
# --------------------------------------------------------------------------- #

class RecordReadingInput(BaseModel):
    tempC: float


class DispositionInput(BaseModel):
    disposition: str            # held | disposed
    note: str = ""


class MarkBatchInput(BaseModel):
    batchId: str


# --------------------------------------------------------------------------- #
# Day / Cash (Compliance) — command inputs                                      #
# --------------------------------------------------------------------------- #

class ShopOpenInput(BaseModel):
    date: Optional[str] = None  # defaults to the app-clock date


class ShopCloseInput(BaseModel):
    date: str


class SetFloatInput(BaseModel):
    date: str
    amount: Money = Field(ge=0)


class CashCountInput(BaseModel):
    date: str
    amount: Money = Field(ge=0)


class ReconcileInput(BaseModel):
    date: str


# --------------------------------------------------------------------------- #
# Read DTOs                                                                      #
# --------------------------------------------------------------------------- #

class ColdReadingRef(BaseModel):
    tempC: Optional[float] = None   # None = a manual "intact" attestation (no sensor)
    takenAt: str
    inRange: bool


class ColdStateView(BaseModel):
    state: str                  # intact | excursion
    hasRecord: bool = False
    lastReading: Optional[ColdReadingRef] = None
    openExcursionId: Optional[str] = None
    lastDisposition: Optional[str] = None


class CashReconView(BaseModel):
    date: str
    status: str                 # opened | trading | counted | reconciled | closed
    floatAmount: Money = 0
    takings: Money = 0
    closingCount: Money = 0
    variance: Money = 0


class ReadinessReceiptView(BaseModel):
    date: str
    kind: str                   # open | close
    coldOk: bool
    coldHasRecord: bool
    coldNote: str = ""
    floatOk: bool
    hlc: str


class ReadinessStatusView(BaseModel):
    date: str
    dayState: str               # none | opened | trading | counted | reconciled | closed
    coldOk: bool
    coldHasRecord: bool
    coldNote: str = ""
    floatOk: bool
    reconciliation: Optional[CashReconView] = None
    receipts: list[ReadinessReceiptView] = Field(default_factory=list)


class ExpiringBatchView(BaseModel):
    batchId: str
    productId: str
    brand: str = ""
    strength: str = ""
    form: str = ""
    packSize: int = 1
    batchNo: str
    exp: str
    qty: int
    status: str
    sourceInvoiceId: str = ""
    invoiceNo: str = ""
    invoiceDate: str = ""
    distributor: str = ""
    purchaseRate: Money = 0
    acquisitionValue: Money = 0
    returnDeadline: str = ""
    returnPolicy: str = ""
    recoveryBps: Optional[int] = None
    estimatedRecovery: Optional[Money] = None
    returnId: str = ""
    returnStatus: str = ""

