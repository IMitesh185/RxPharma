"""M5 (Procurement & Payments · W4/W5) command inputs & read DTOs. Distributor
Credit is a **payable** (the mirror of Udhar). A shortage claim from Receiving
seeds a credit note that lowers the payable **true-net** (gross - applied CNs)
and appears on the distributor (O-5). A Scheme is worth taking only if the stock
sells before expiry (CON-5)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .values import Money


# --------------------------------------------------------------------------- #
# Procurement (W4) — command inputs                                             #
# --------------------------------------------------------------------------- #

class DistributorUpsertInput(BaseModel):
    name: str
    terms: str = ""
    minOrder: int = Field(default=0, ge=0)   # minimum order value in paise (0 = none)
    email: str = ""              # bill sender address/domain — drives the mailbox allowlist
    phones: list[str] = Field(default_factory=list)
    pan: str = ""
    gst: str = ""
    dl: str = ""                 # drug licence number(s)


class OrderLineInput(BaseModel):
    medId: str
    qty: int = Field(ge=1)


class OrderComposeInput(BaseModel):
    distributor: str
    lines: list[OrderLineInput] = Field(default_factory=list)


class OrderPlaceInput(BaseModel):
    poId: str


class SchemeEvaluateInput(BaseModel):
    distributor: str
    medId: str
    buyQty: int = Field(ge=1)
    freeQty: int = Field(default=0, ge=0)
    discountBps: int = Field(default=0, ge=0, le=10000)   # percentage discount in basis points (e.g. 3000 = 30%)
    exp: str                      # the offered lot's expiry (expiry-risk input)
    rate: Money = Field(ge=1)


class SchemeAcceptInput(BaseModel):
    schemeId: str
    qty: int = Field(ge=1)


class SchemeDeclineInput(BaseModel):
    schemeId: str
    reason: str = ""


# --------------------------------------------------------------------------- #
# Payments (W5) — command inputs                                                #
# --------------------------------------------------------------------------- #

class ScheduleInput(BaseModel):
    distributor: str
    amount: Money = Field(ge=1)
    method: str = "bank"
    due: str = ""


class RecordInput(BaseModel):
    distributor: str
    amount: Money = Field(ge=1)
    method: str = "bank"


class SettleBillsInput(BaseModel):
    distributor: str
    invoiceIds: list[str] = Field(min_length=1)   # one, several (club), or every unpaid bill
    method: str = "cheque"                         # cheque | cash | upi
    paidAt: str = ""                               # date the payment was made (no discrepancy)
    reference: str = ""                            # cheque number / UPI ref (optional)


class ReopenBillInput(BaseModel):
    invoiceId: str
    penalty: Money = Field(default=0, ge=0)        # bounce/penalty charge added back to what's owed
    reason: str = ""
    at: str = ""


class CreditNoteRefInput(BaseModel):
    cnId: str


class ReconcileStatementInput(BaseModel):
    distributor: str
    statementRef: str
    statementAmount: Money = Field(ge=0)


# --------------------------------------------------------------------------- #
# Read DTOs                                                                      #
# --------------------------------------------------------------------------- #

class OrderLineView(BaseModel):
    medId: str
    qty: int


class PurchaseOrderView(BaseModel):
    poId: str
    distributor: str
    status: str                   # draft | placed | partially_received | received | closed
    lines: list[OrderLineView] = Field(default_factory=list)


class SchemeView(BaseModel):
    schemeId: str
    distributor: str
    medId: str
    buyQty: int
    freeQty: int
    discountBps: int = 0
    exp: str
    rate: Money
    effectiveCost: Money = 0       # landed cost per unit after free goods / discount
    expiryRisk: str = ""           # low | high
    recommendation: str = ""       # accept | decline
    status: str = "offered"        # offered | evaluated | accepted | declined


class CreditNoteView(BaseModel):
    cnId: str
    distributor: str
    amount: Money
    status: str                   # expected | received | applied


class PaymentView(BaseModel):
    paymentId: str
    distributor: str
    amount: Money
    method: str
    status: str                   # scheduled | recorded | reconciled
    due: str = ""


class DistributorView(BaseModel):
    name: str
    terms: str = ""
    gross: Money = 0
    appliedCn: Money = 0
    paid: Money = 0
    trueNet: Money = 0            # gross - appliedCn
    due: Money = 0                # trueNet - paid
    pendingCns: Money = 0         # expected/received, not yet applied


# --------------------------------------------------------------------------- #
# Distributor account (the ledger a shopkeeper reads): every purchase bill with #
# its own outstanding, derived from the same payables so the rows sum to `due`.  #
# --------------------------------------------------------------------------- #

class DistributorBillView(BaseModel):
    invoiceId: str
    invoiceNo: str
    date: str
    dueDate: str = ""
    daysUntilDue: Optional[int] = None
    dueSoon: bool = False
    overdue: bool = False
    status: str = "imported"       # imported | verified | accepted
    amount: Money = 0              # landed value = Σ rate*orderedQty (feeds gross)
    penalty: Money = 0             # accrued bounce/penalty charges added to what's owed
    outstanding: Money = 0         # amount + penalty when unpaid, else 0
    paid: bool = False             # the pharmacist marked this bill settled
    paidAt: str = ""               # when it was settled
    method: str = ""               # cheque | cash | upi
    reference: str = ""            # cheque number / UPI ref


class DistributorAccountView(BaseModel):
    distributor: str
    terms: str = ""
    creditDays: int = 0
    minOrder: Money = 0
    gross: Money = 0               # Σ accepted bill amounts
    paidAmount: Money = 0          # Σ settled bill amounts
    owed: Money = 0                # Σ unpaid (amount + penalty)
    appliedCn: Money = 0           # confirmed & applied credit notes
    pendingCns: Money = 0          # expected or received credit notes not yet applied
    netOwed: Money = 0             # max(0, owed - appliedCn)
    creditNotes: list[CreditNoteView] = Field(default_factory=list)
    bills: list[DistributorBillView] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)   # identity kept for bill retention / inspector
    email: str = ""
    pan: str = ""
    gst: str = ""
    dl: str = ""


class DistributorDirectoryRow(BaseModel):
    name: str
    terms: str = ""
    creditDays: int = 0
    minOrder: Money = 0
    owed: Money = 0                # Σ unpaid bills
    appliedCn: Money = 0
    pendingCns: Money = 0
    netOwed: Money = 0             # max(0, owed - appliedCn)
    dueSoonCount: int = 0
    overdueCount: int = 0
    lastBillId: str = ""
    lastBillNo: str = ""
    lastBillDate: str = ""
    billCount: int = 0


class DistributorDirectoryView(BaseModel):
    totalOwed: Money = 0           # Σ owed across every distributor
    totalNetOwed: Money = 0        # Σ netOwed across every distributor
    totalPendingCns: Money = 0     # Σ pendingCns across every distributor
    dueSoonBillCount: int = 0
    overdueBillCount: int = 0
    rows: list[DistributorDirectoryRow] = Field(default_factory=list)

