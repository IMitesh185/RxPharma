"""M7 (Customer Credit · Udhar W7 · Home Delivery W8) command inputs & read DTOs.

Udhar is the shop's shadow ledger made lawful: a running receivable with honest
ageing, private/dignified reminders (never public dunning), and forgiveness
(bad debt) as a conscious choice. Delivery is the blind hand-off — a proxy who
receives is recorded distinct from the patient. The WhatsApp courier is opt-in,
offline-queued, and skipped honestly for a no-phone customer (O-16).
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .values import Money


# --------------------------------------------------------------------------- #
# Customer & Udhar (W7)                                                          #
# --------------------------------------------------------------------------- #

class CustomerUpsertInput(BaseModel):
    customerId: Optional[str] = None
    name: str
    phone: Optional[str] = None       # null = verified no-phone (O-16); suppresses courier
    address: Optional[str] = None
    isPatient: bool = False
    remindOptIn: bool = False         # consent to WhatsApp reminders (opt-in enforced at send)
    doctorId: Optional[str] = None    # the doctor this customer usually visits (Doctor master)
    doctorName: Optional[str] = None  # free-text doctor name when typed directly
    accountType: str = "individual"   # individual | shared_household
    creditMode: str = "open"          # open | soft_warn | owner_only
    softWarningAmount: Money = 0      # paise; soft guidance only, never blocks
    allowWhenOwnerAway: bool = True
    ownerGuidance: str = ""


class HouseholdMemberInput(BaseModel):
    memberId: Optional[str] = None
    primaryCustomerId: str
    name: str = Field(min_length=1, max_length=120)
    relation: str = Field(default="family", max_length=40)
    phone: Optional[str] = None
    canBuyOnCredit: bool = True
    canCollect: bool = True
    isBeneficiary: bool = True


class HouseholdMemberRemoveInput(BaseModel):
    primaryCustomerId: str
    memberId: str


class CreditApprovalRequestInput(BaseModel):
    customerId: str
    saleId: str = ""
    amount: Money = Field(gt=0)
    buyerName: str = ""
    note: str = ""


class CreditApprovalDecideInput(BaseModel):
    approvalId: str
    decision: str = Field(pattern="^(approved|declined)$")
    note: str = ""


class CreditReviewMarkInput(BaseModel):
    reviewId: str
    ownerNote: str = ""


class UdharChargeInput(BaseModel):
    """`udhar.extend` / `udhar.record` — put credit on the book (a charge)."""
    customerId: str
    amount: Money = Field(gt=0)
    reason: str = ""
    at: Optional[str] = None          # business date (ISO) for ageing; defaults to wall time
    memberId: str = ""
    buyerName: str = ""


class UdharSettleInput(BaseModel):
    """`udhar.settle` — the customer pays some back (a repayment / Karka Bhugtan).
    Omit memberId/memberName to settle at the Household level (FIFO across members)."""
    customerId: str
    amount: Money = Field(gt=0)
    paidBy: str = ""
    method: str = "cash"
    note: str = ""
    memberId: str = ""
    memberName: str = ""


class UdharBadDebtInput(BaseModel):
    """`udhar.markBadDebt` — forgive/write-off what won't be recovered (Ch17)."""
    customerId: str
    amount: Money = Field(gt=0)


class UdharRemindInput(BaseModel):
    customerId: str


# --------------------------------------------------------------------------- #
# Home Delivery (W8)                                                             #
# --------------------------------------------------------------------------- #

class DeliveryItem(BaseModel):
    medId: str
    qty: int = Field(ge=1)
    price: Money = Field(ge=0)


class DeliveryScheduleInput(BaseModel):
    customerId: str
    patientId: Optional[str] = None
    items: list[DeliveryItem] = Field(default_factory=list)
    byTime: str = ""                  # promised window, free text (e.g. "by 6pm")


class DeliveryRefInput(BaseModel):
    deliveryId: str


class ProxyHandoverInput(BaseModel):
    deliveryId: str
    receiver: str                     # who actually received it — distinct from the patient


class DeliverySettleInput(BaseModel):
    deliveryId: str
    method: str                       # cash | upi | udhar


# --------------------------------------------------------------------------- #
# Read DTOs                                                                      #
# --------------------------------------------------------------------------- #

class ReceivableView(BaseModel):
    customerId: str
    name: Optional[str] = None
    phone: Optional[str] = None       # null = no-phone
    optIn: bool = False
    balance: Money = 0
    bucket0_30: Money = 0
    bucket31_60: Money = 0
    bucket60plus: Money = 0
    oldestDays: int = 0
    creditMode: str = "open"
    softWarningAmount: Money = 0
    ownerGuidance: str = ""


class CustomerListView(BaseModel):
    """The Customers directory row (W7+): identity, contact, outstanding udhar,
    the doctor they visit, and repeat-order / request status."""
    customerId: str
    name: Optional[str] = None
    phone: Optional[str] = None       # null = verified no-phone (O-16)
    address: Optional[str] = None
    isPatient: bool = False
    optIn: bool = False
    balance: Money = 0                # outstanding udhar (0 = clear)
    accountType: str = "individual"
    creditMode: str = "open"
    softWarningAmount: Money = 0
    allowWhenOwnerAway: bool = True
    ownerGuidance: str = ""
    householdCount: int = 0
    doctorId: Optional[str] = None
    doctorName: Optional[str] = None
    doctorAddress: Optional[str] = None
    purchaseCount: int = 0
    lastPurchaseDate: str = ""
    expectedReviewDate: str = ""
    daysUntilReview: Optional[int] = None
    repeatDueSoon: bool = False
    openRequestCount: int = 0



class MessageView(BaseModel):
    jobId: str
    to: Optional[str] = None
    kind: str                         # udhar | delivery
    body: str
    status: str                       # queued | sent | skipped


class DeliveryView(BaseModel):
    deliveryId: str
    customerId: str
    patientId: Optional[str] = None
    byTime: str = ""
    status: str                       # scheduled | dispatched | delivered | settled
    receiver: Optional[str] = None    # proxy who received (distinct from patient)
    total: Money = 0
    method: Optional[str] = None
