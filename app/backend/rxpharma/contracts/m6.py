"""M6 (Expiry & Returns · W6) command inputs & read DTOs. A short-dated lot has
three fates: sell it in its last days, return it to the distributor for credit
within the return window (INV-13), or let it expire and dispose it lawfully
(never back to saleable, INV-4/CON-9)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from .values import Money


class PrepareReturnInput(BaseModel):
    batchId: str


class ReturnRefInput(BaseModel):
    returnId: str


class AcceptReturnInput(BaseModel):
    returnId: str
    credit: Money = Field(ge=0)


class DisposeInput(BaseModel):
    batchId: str
    reason: str = ""


class ReturnView(BaseModel):
    returnId: str
    batchId: str
    distributor: str = ""
    qty: int = 0
    status: str            # prepared | dispatched | accepted
    credit: Money = 0
