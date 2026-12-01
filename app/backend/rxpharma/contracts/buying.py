"""Buying (W4) — deciding which medicines to order. A **customer order** is a
demand signal ("a customer asked for this, please procure it"). The **to-order**
list ranks what needs buying: customer orders first, then fast / short-shelf-life
movers, then recently-sold stock that has run low. Suggested quantities are a
starting point the pharmacist edits before ordering."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class CustomerOrderInput(BaseModel):
    customerId: Optional[str] = None
    customerName: str = ""
    medId: Optional[str] = None
    medName: str
    qty: int = Field(ge=1)
    neededBy: str = ""            # ISO date the customer needs it by
    note: str = ""
    kind: str = "customer"       # customer (from counter/screen) | catch (typed into the buy search)
    sourceSaleId: Optional[str] = None  # counter sale that spawned this shortfall request (never auto-closed by it)
    unit: str = "strip"          # strip | tab | unit
    packSize: int = Field(default=1, ge=1)
    displayQty: int = Field(default=0, ge=0)
    estimatedMrp: int = Field(default=0, ge=0)  # paise per pack from existing/past purchase
    upfrontPaid: bool = False
    paidAmount: int = Field(default=0, ge=0)    # paise paid upfront by the customer


class CustomerOrderCloseInput(BaseModel):
    orderId: str
    outcome: str = Field(default="ordered", pattern="^(ordered|cancelled|collected)$")   # ordered | cancelled | collected


class PlacedOrderLine(BaseModel):
    medId: str
    name: str = ""
    qty: int = Field(ge=1)         # base units intended
    packSize: int = 1
    purchaseRate: int = 0          # paise per pack (snapshot at order time)
    mrp: int = 0                   # paise per pack (snapshot)


class PlaceOrderInput(BaseModel):
    """Place a purchase order to one distributor. This is a stored intent only —
    it becomes a purchase bill at Receiving, not here (a scheme may change or the
    medicine may be unavailable)."""
    distributor: str
    lines: list[PlacedOrderLine] = Field(min_length=1)
    channel: str = ""            # how it was sent: mail | delivery | whatsapp


class SupplierOption(BaseModel):
    """One distributor's offer for a medicine, in the buying comparison."""
    distributor: str
    perStripCost: int = 0        # paise per strip (list rate last paid)
    mrp: int = 0                 # paise per strip
    effectiveCost: int = 0       # paise per strip after any scheme's free goods / discount
    schemeBuyQty: int = 0
    schemeFreeQty: int = 0
    schemeDiscountBps: int = 0
    schemeExp: str = ""
    schemeExpiryRisk: str = ""
    schemeRecommendation: str = ""
    schemeText: str = ""         # e.g. "10 + 1 free" or "buy 3, 30% off"; blank when no scheme
    lastDate: str = ""
    terms: str = ""
    creditDays: int = 0
    minOrder: int = 0
    # from the distributor's own bills (ledger offer history): what a strip really cost after free packs and cash discount
    billNetPerStrip: int = 0     # paise; 0 when no bill of theirs has a taxable value to work it out from
    billFreePacks: int = 0
    billDiscountBps: Optional[int] = None
    billedOn: str = ""           # date of the bill the figures above come from
    billCount: int = 0


class SuppliersView(BaseModel):
    medId: str = ""
    name: str = ""
    packSize: int = 1
    onHand: int = 0
    usableOnHand: int = 0
    onOrder: int = 0
    soldMonth: int = 0
    rows: list[SupplierOption] = Field(default_factory=list)


class PlacedLine(BaseModel):
    medId: str = ""
    name: str = ""
    strips: int = 0
    packSize: int = 1
    perStripCost: int = 0        # paise per strip
    mrp: int = 0                 # paise per strip
    amount: int = 0              # paise = strips * perStripCost


class PlacedOrder(BaseModel):
    """An order already sent to a distributor, awaiting delivery. It persists until
    Receiving reconciles it; a shortfall re-surfaces on the to-order list."""
    poId: str
    distributor: str
    channel: str = ""            # mail | delivery | whatsapp
    status: str = "placed"
    itemCount: int = 0
    total: int = 0               # paise
    lines: list[PlacedLine] = Field(default_factory=list)


class CustomerOrderView(BaseModel):
    orderId: str
    customerId: Optional[str] = None
    customerName: str = ""
    medId: Optional[str] = None
    medName: str
    qty: int
    neededBy: str = ""
    note: str = ""
    createdAt: str = ""
    kind: str = "customer"
    # set when the goods have arrived: what was set aside, in which batch, and how the customer was told
    status: str = "open"                  # open | ordered | arrived | collected | cancelled
    reservedUnits: int = 0                # base units (tablets, or whole items) set aside
    reservedPacks: int = 0
    wantedPacks: int = 0                  # what was asked for, in strips (rounded up)
    reservedBatchId: str = ""
    reservedBatchNo: str = ""
    arrivedAt: str = ""
    told: str = ""                        # queued | in_person | not_opted_in
    unit: str = "strip"
    packSize: int = 1
    displayQty: int = 1
    estimatedMrp: int = 0
    estimatedTotal: int = 0
    upfrontPaid: bool = False
    paidAmount: int = 0
    revisedMrp: int = 0
    revisedTotal: int = 0
    mrpDelta: int = 0                     # +ve: customer owes more; -ve: shop owes refund/credit
    revisedSource: str = ""               # "" | "floating_bill" | "accepted_bill"
    checkFloatingBill: bool = False       # True when revised MRP is on an unverified/floating bill
    floatingInvoiceNo: str = ""
    floatingDistributor: str = ""
class ToOrderRow(BaseModel):
    productId: str = ""          # blank when a customer asked for an uncatalogued med
    name: str
    molecule: str = ""
    strength: str = ""
    form: str = ""
    packSize: int = 1
    onHand: int = 0
    reservedUnits: int = 0       # base units set aside for arrived customer orders
    usableOnHand: int = 0        # max(0, onHand - reservedUnits)
    onOrder: int = 0             # base units already on an open placed order
    soldRecent: int = 0          # units sold in the recent window (restock signal)
    soldWeek: int = 0            # units sold in the trailing week (velocity)
    soldMonth: int = 0           # units sold in the trailing 30 days
    reasons: list[str] = Field(default_factory=list)   # customer | fast | recent | low | out
    reasonExplanation: str = ""
    tier: int = 3                # 1 customer · 2 fast/short-life · 3 recently-sold-and-low
    distributor: str = ""        # last supplier (routes the reorder); blank if never bought
    distributorTerms: str = ""
    distributorMinOrder: int = 0
    purchaseRate: int = 0        # paise per pack, last paid
    mrp: int = 0                 # paise per pack, last seen
    schemeText: str = ""         # the default distributor's active scheme, e.g. "10 + 1 free"
    customerNames: list[str] = Field(default_factory=list)
    customerOrderIds: list[str] = Field(default_factory=list)
    customerQty: int = 0
    neededBy: str = ""
    lowShelfLife: bool = False   # INTERNAL ranking flag — not shown to the pharmacist
    suggestedQty: int = 0
    confidence: str = "low"      # high | medium | low (cold-start indicator)


class RecommendationFeedbackInput(BaseModel):
    medId: str = ""
    medName: str
    recommendedQty: int = Field(ge=0)
    decidedQty: int = Field(ge=0)
    action: str = Field(pattern="^(accepted|modified|skipped)$")
    reason: str = Field(default="", max_length=200)


class ToOrderView(BaseModel):
    rows: list[ToOrderRow] = Field(default_factory=list)
    customerCount: int = 0
    fastCount: int = 0
    restockCount: int = 0
    sentCount: int = 0           # orders already sent, awaiting delivery
    catchCount: int = 0          # medicines the pharmacist caught (typed into the search)
    distributorMeta: dict[str, dict] = Field(default_factory=dict)
    topUpByDistributor: dict[str, list[dict]] = Field(default_factory=dict)

