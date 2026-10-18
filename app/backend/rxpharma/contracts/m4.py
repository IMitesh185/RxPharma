"""M4 (Compliance & Readiness · W9) command inputs & read DTOs. Recall is owned by
Inventory (E05); Compliance governs the trace/produce and holds licence/inspection.
Recall is **batch-scoped** (O-4) and its exposure is the **full buyer list** folded
from sale events (O-12). Inspector produce is **read-only** (O-3)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .values import Money


# --------------------------------------------------------------------------- #
# Recall (Inventory) — command inputs                                           #
# --------------------------------------------------------------------------- #

class RecallIssueInput(BaseModel):
    batchId: str                # batch-scoped, never molecule-wide (O-4)
    reason: str = ""


class RecallRefInput(BaseModel):
    recallId: str


class RecallNotifyInput(BaseModel):
    recallId: str
    message: str = Field(default="", max_length=400)    # replaces the standard wording when given
    again: bool = False                                  # also message customers who were already messaged


class RecallContactedInput(BaseModel):
    recallId: str
    saleId: str = ""                                     # one bill, or
    customerId: str = ""                                 # every bill of one customer
    how: str = Field(pattern="^(phone|in_person|message|returned)$")


# --------------------------------------------------------------------------- #
# Compliance — command inputs                                                   #
# --------------------------------------------------------------------------- #

class ProduceInput(BaseModel):
    kind: str                   # register | coldChain | licence | recalls | retainedRx


class LicenceCheckInput(BaseModel):
    number: str
    holder: str = ""
    validTill: str              # ISO date


# --------------------------------------------------------------------------- #
# Read DTOs                                                                      #
# --------------------------------------------------------------------------- #

class RecallBuyer(BaseModel):
    saleId: str
    customerId: Optional[str] = None
    qty: int
    # who and how to reach them, worked out when the exposure is computed
    billNo: str = ""
    soldAt: str = ""
    customerName: str = ""
    phone: Optional[str] = None
    optIn: bool = False
    lotId: str = ""
    told: str = ""                # queued | not_opted_in | no_customer | no_phone ("" until messages are sent)
    contacted: str = ""           # how the pharmacist reached them, when they did: phone | in_person | message | returned


class RecallView(BaseModel):
    recallId: str
    batchId: str
    reason: str = ""
    status: str                 # issued | exposure_computed | withdrawn
    buyerCount: int = 0
    batchNo: str = ""
    brand: str = ""
    lotCount: int = 1           # every lot of this batch number is recalled together


class RecallSummary(BaseModel):
    """How far the recall has got, so the pharmacist can see who is still unreached."""
    buyers: int = 0
    messaged: int = 0             # a message is queued for them
    toCall: int = 0               # has a phone but has not agreed to messages: ring them
    noRecord: int = 0             # no customer, or no phone, on the bill: tell people in person, or put up a notice
    reached: int = 0              # messaged or contacted by the pharmacist
    unreached: int = 0


class RecallExposureView(BaseModel):
    recallId: str
    batchId: str
    status: str
    buyers: list[RecallBuyer] = Field(default_factory=list)
    summary: RecallSummary = Field(default_factory=RecallSummary)


class LicenceView(BaseModel):
    number: str
    holder: str = ""
    validTill: str
    status: str                 # valid | near_expiry | lapsed


class InspectionView(BaseModel):
    id: int
    date: str
    kind: str


class ProduceResult(BaseModel):
    kind: str
    producedAt: str
    artifact: object = None
