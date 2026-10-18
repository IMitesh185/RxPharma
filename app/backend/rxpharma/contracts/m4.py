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


class RecallView(BaseModel):
    recallId: str
    batchId: str
    reason: str = ""
    status: str                 # issued | exposure_computed | withdrawn
    buyerCount: int = 0


class RecallExposureView(BaseModel):
    recallId: str
    batchId: str
    status: str
    buyers: list[RecallBuyer] = Field(default_factory=list)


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
