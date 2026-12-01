// Read DTOs returned by the backend query bus (presentation types only).

export type BatchRef = {
  batchId: string;
  productId: string;
  batchNo: string;
  exp: string;
  mrp: number;
  purchaseRate: number;
  purchaseRateKnown?: boolean;
  purchaseGstBps?: number | null;
  effectivePurchaseCost?: number | null;   // paise per pack after every discount, before GST
  qty: number;
  status: string;
  provisional?: boolean;                   // on sale from a bill line not yet checked against the goods
  mfg?: string | null;
  sourceInvoiceId?: string | null;
  locationId?: string | null;
  needsCount?: boolean;                    // more was sold than the record held; the shelf must be counted
};

export type MedView = {
  productId: string;
  brand: string;
  molecule: string;
  strength: string;
  form: string;
  schedule: string;
  packSize: number;
  inStock: boolean;
  bestBatch: BatchRef | null;
  lastMrp?: number;
};
export type ProductView = {
  productId: string;
  brand: string;
  molecule: string;
  strength: string;
  form: string;
  schedule: string;
  packSize: number;
  stripsPerBox?: number;                   // 0 = not stated
  packKnown?: boolean;                     // false: tablets per strip was assumed
};

export type SubstituteProposal = {
  forBrand: string;
  molecule: string;
  candidates: MedView[];
};

export type ResolveResult = {
  exact: MedView[];
  substitute: SubstituteProposal | null;
};

export type SaleLineView = {
  lineId: string;
  medId: string;
  medName: string;
  batchId: string | null;
  qty: number;
  price: number;
  mrp: number;
  packSize: number;
  saleUnit: "strip" | "tab" | "unit";
  displayQty: number;
  lineDiscount: number;
  discountMode: "inherit" | "amount" | "percent" | string;
  discountValue: number;
  effectiveDiscountBps: number;
  lineTotal: number;
  scheduled: boolean;
};

export type SaleView = {
  saleId: string;
  billNo?: string | null;
  status: string;
  customerId: string | null;
  patientId: string | null;
  label?: string | null;
  buyerName?: string;
  patientName?: string;
  collectorName?: string;
  payerName?: string;
  counter?: number | null;
  method: string | null;
  scheduled: boolean;
  lines: SaleLineView[];
  gross: number;
  itemDiscount: number;
  billDiscountMode: "amount" | "percent";
  billDiscountValue: number;
  billDiscount: number;
  discountTotal: number;
  adjustment: number;
  roundTo: 0 | 50 | 100;
  roundOff: number;
  total: number;
};

// Light row for the counter board (sale.getCounters): one per in-flight order.
export type CounterRow = {
  saleId: string;
  counter: number | null;
  label: string | null;
  status: string;            // open | parked
  customerId: string | null;
  itemCount: number;
  total: number;
};

// ---- M2 Receiving & Inventory / U2 provenance --------------------------------

export type LineBatchView = {
  batchNo: string;
  exp: string;
  mrp: number;                   // paise
  receivedQty: number;
};

export type InvoiceLineView = {
  lineId: string;
  medId: string;
  medName: string;
  orderedQty: number;
  freeQty?: number;              // free (scheme) packs on top of orderedQty
  batchNo: string;
  exp: string;
  mrp: number;
  rate: number;
  hsn?: string;
  gstRateBps?: number;
  mfr?: string;
  verified: boolean;
  receivedQty: number;
  confidence: number;
  matchedBrand: string;
  batches: LineBatchView[];      // one bill line can arrive as several batches
  version: number;               // times this line was confirmed on its receipt (0 = never)
};

export type InvoiceView = {
  invoiceId: string;
  distributor: string;
  invoiceNo: string;
  date: string;
  amount: number;
  status: string;
  source: string;
  lines: InvoiceLineView[];
};

// receiving.getAmendments: one correction to a bill line, with what the bill said.
export type AmendmentView = {
  amendmentId: string;
  lineId: string;
  original: Record<string, string | number>;
  actual: Record<string, string | number>;
  reason: string;
  amountChange: number;          // paise
  taxableChange: number;
  by: string;
  at: string;
  noteRaised: boolean;           // the pharmacist has raised a debit/credit note for it
};

// ledger.getProvisional: goods put on sale from a bill that has not been checked yet.
export type ProvisionalLot = {
  batchId: string;
  lineId: string;
  productId: string;
  brand: string;
  batchNo: string;
  exp: string;
  mrp: number;
  invoiceId: string;
  invoiceNo: string;
  distributor: string;
  date: string;
  billedUnits: number;
  soldUnits: number;
  onHand: number;
  lineChecked: boolean;
  concern: "" | "not_received" | "returned" | "hold" | string;
};

export type ProvisionalView = { lots: ProvisionalLot[]; count: number; soldUnits: number; reviewDue: boolean };

// ledger.getSalesAtRisk: sales already made from goods whose bill line was decided Return or Hold.
export type SaleAtRiskLot = {
  batchId: string; productId: string; batchNo: string; invoiceNo: string; distributor: string;
  discrepancyId: string; kind: string; outcome: "return" | "hold"; soldUnits: number;
  sales: { saleId: string; lineId: string; billNo: string; qty: number }[];
};
// prescription.getLedger: a prescription, with what was dispensed against it so far (task 8.2/8.3).
export type RxFill = { billNo: string; saleId: string; at: string; qty: number; status: "open" | "settled" | string };
export type RxLedgerItem = {
  medId: string; medName: string; packSize: number; prescribed: number; sold: number; inOpenBills: number;
  remaining: number; overFilled: boolean; fills: RxFill[];
};
export type RxLedgerEntry = {
  prescriptionId: string; patient: string; prescriber: string; issuedOn: string; note: string; hasPhoto: boolean; items: RxLedgerItem[];
};

export type SalesAtRiskView = { count: number; lots: SaleAtRiskLot[] };

// voice.getMetrics: what the pharmacist did with spoken counter requests.
export type VoiceSummary = {
  total: number; added: number; cancelled: number; choseOther: number; notFound: number; corrections: number;
  correctionRate: number | null; notFoundRate: number | null; neededConfirmation: number; medianMsToAdd: number | null;
};
export type VoiceMetrics = VoiceSummary & { byLanguage: Record<string, VoiceSummary>; mostCorrected: { heard: string; times: number }[] };

export type LedgerBill = { invoiceId: string; distributor: string; invoiceNo: string; qty: number; packs: number; at: string; opening?: boolean };

// ledger.getBatchLedger: one row per product and batch, pooled across distributors.
export type LedgerRow = {
  productId: string; brand: string; batchKey: string; batchNo: string; packSize: number; exp: string; mrp: number;
  received: number; sold: number; adjusted: number; withdrawn: number; onHand: number; strips: number; looseUnits: number;
  needsCount: boolean; holdingOnHand: number; agreesWithShelf: boolean; bills: LedgerBill[]; lots?: string[];
  openingUnits?: number;           // stock with no bill behind it: it was on the shelf before bills were kept here
  hasBill?: boolean;               // some of the batch is supported by a bill
  costPerPack: number | null; costBasis: string; costPerUnit: number | null;
};

export type LedgerMove = { at: string; qty: number; refId: string; doc: string; party: string; price: number; note: string; batchId: string };

export type LedgerEvidence = LedgerRow & {
  purchases: { invoiceId: string; distributor: string; invoiceNo: string; date: string; packs: number; freePacks: number;
    rate: number; mrp: number; taxable: number; gstBps: number; hsn: string; productCode: string }[];
  sales: LedgerMove[];
  adjustments: LedgerMove[];
};

export type OfferEntry = {
  date: string; invoiceNo: string; packs: number; freePacks: number; rate: number; mrp: number;
  netPerPack: number | null; discountBps: number | null;
};

export type OfferHistoryRow = {
  distributor: string; productId: string; brand: string; productCode: string; latest: OfferEntry; entries: OfferEntry[];
};

export type NameSuggestion = { productId: string; brand: string; strength: string; form: string; score: number };
export type UnmatchedName = {
  name: string; distributor: string; productCode: string; hsn: string; mfr: string;
  lastRate: number; lastMrp: number; lastSeen: string; bills: number;
  orders?: number; distributors?: string[]; sources?: string[];
  draft?: { brand: string; molecule: string; strength: string; form: string; pack: string; schedule: string };
  suggestions?: NameSuggestion[];
};

export type SaleReturnEvidence = {
  bill: { billNo: string; saleId: string; at: string; customerId: string | null;
    lines: { productId: string; brand: string; batchNo: string; qty: number; price: number }[] } | null;
  item: { productId: string; brand: string; batchNo: string } | null;
  customerId: string | null;
  evidence: { onThisBill: boolean | null; batchEverReceived: boolean | null; receivedFrom: string[]; receivedQty: number;
    soldQty: number; customerBoughtBefore: { billNo: string; at: string; batchNo: string; qty: number }[] };
};

export type PrescriptionView = {
  prescriptionId: string; saleId: string; billNo: string; takenAt: string; size: number; note: string; device: string; attachedAt: string;
};

export type DiscrepancyView = {
  discrepancyId: string;
  receiptId: string;
  lineId: string | null;
  kind: string;
  qty: number;
  status: string;
  expectedCn: number;
  note: string;
  outcome?: "accept" | "amend" | "return" | "hold" | "";   // what the pharmacist decided; "" = not yet
  outcomeNote?: string;
};

export type ReceiptView = {
  receiptId: string;
  invoiceId: string;
  status: string;
  invoice: InvoiceView | null;
  discrepancies: DiscrepancyView[];
  version: number;               // changes whenever anything is recorded on this receipt
};

// ---- Spoken counter requests (inventory.interpretSpoken / matchSpokenBatch) ----

// A batch held for a medicine (inventory.getProductBatches), and the richer form the spoken query returns.
export type HeldBatch = {
  batchId: string;
  batchNo: string;
  exp: string;                   // ISO date
  mrp: number;                   // paise
  qty: number;                   // base units held
  status: string;
  lots?: { batchId: string; qty: number; exp: string; provisional: boolean }[];   // when the same batch sits in several lots
  tail?: string;                 // last four characters of the batch number
  expLabel?: string;             // MM/YY
  label?: string;
  empty?: boolean;               // the record shows none left (only listed when asked for)
  provisional?: boolean;         // on sale from a bill line not yet checked against the goods
  reservedUnits?: number;        // set aside in this batch for customers waiting for an order (a note, not a lock)
  reservedFor?: string[];
};

export type SpokenBatchMatch = {
  heard: string;
  reason: "unique" | "ambiguous" | "none";
  batchId: string | null;
  candidates: HeldBatch[];
};

export type SpokenPlanLine = {
  qty: number;
  unit: "strip" | "tab" | "unit";
  base: number;                  // tablets (or whole units)
  saidUnit: string | null;
  assumedUnit: boolean;
  boxes?: number | null;
  error: string | null;
  batchHeard: string;
  batchState: "unsaid" | "unique" | "ambiguous" | "unknown" | "implied";
  batchId: string | null;
  fits: string[];
};

export type SpokenPlan = {
  state: "ready" | "choose" | "unknown" | "short" | "unit_error";
  error: string | null;
  lines: SpokenPlanLine[];
  shortBase: number;
  shortBatchId: string | null;
};

export type SpokenCandidate = {
  productId: string;
  brand: string;
  molecule: string;
  strength: string;
  form: string;
  schedule: string;
  packSize: number;
  score: number;
  stripsPerBox: number;
  packKnown: boolean;
  inStock: boolean;
  batches: HeldBatch[];
  batchChoice: "none" | "single" | "choose";
  plan: SpokenPlan;
  /** The pharmacist already confirmed this medicine for these very words. */
  learned?: boolean;
};

export type SpokenResult = {
  heard: string;
  qty: number;
  unit: "strip" | "tab" | "box" | "unit" | null;
  decision: "add" | "choose_product" | "out_of_stock" | "no_match";
  candidates: SpokenCandidate[];
};

export type InboundView = {
  invoiceId: string;
  distributor: string;
  invoiceNo: string;
  date: string;
  status: string;
  lineCount: number;
};

export type OcrProposalLine = {
  medId: string;
  medName: string;
  orderedQty: number;
  batchNo: string;
  exp: string;
  mrp: number;
  rate: number;
  confidence: number;
};

export type OcrProposal = {
  distributor: string;
  invoiceNo: string;
  date: string;
  source: string;
  lines: OcrProposalLine[];
};

export type ProvenanceBuyer = { saleId: string; customerId: string | null; qty: number; hlc: string };

export type OriginView = { invoiceId: string; distributor: string; invoiceNo: string; date: string };

export type ProvenanceView = {
  batchId: string;
  productId: string | null;
  batchNo: string | null;
  exp: string | null;
  origin: OriginView | null;
  buyers: ProvenanceBuyer[];
};

// ---- M3 Open/Close/Cash/Cold-chain -------------------------------------------

export type ColdReadingRef = { tempC: number | null; takenAt: string; inRange: boolean };

export type ColdStateView = {
  state: string;                 // intact | excursion
  hasRecord: boolean;
  lastReading: ColdReadingRef | null;
  openExcursionId: string | null;
  lastDisposition: string | null;
};

export type CashReconView = {
  date: string;
  status: string;
  floatAmount: number;
  takings: number;
  closingCount: number;
  variance: number;
};

export type ReadinessReceiptView = {
  date: string;
  kind: string;                  // open | close
  coldOk: boolean;
  coldHasRecord: boolean;
  coldNote: string;
  floatOk: boolean;
  hlc: string;
};

export type ReadinessStatusView = {
  date: string;
  dayState: string;              // none | opened | trading | counted | reconciled | closed
  coldOk: boolean;
  coldHasRecord: boolean;
  coldNote: string;
  floatOk: boolean;
  reconciliation: CashReconView | null;
  receipts: ReadinessReceiptView[];
};

export type ExpiringBatchView = {
  batchId: string;
  productId: string;
  brand?: string;
  strength?: string;
  form?: string;
  packSize?: number;
  batchNo: string;
  exp: string;
  qty: number;
  status: string;
  sourceInvoiceId?: string;
  invoiceNo?: string;
  invoiceDate?: string;
  distributor?: string;
  purchaseRate?: number;
  acquisitionValue?: number;
  returnDeadline?: string;
  returnPolicy?: string;
  recoveryBps?: number | null;
  estimatedRecovery?: number | null;
  returnId?: string;
  returnStatus?: string;
};

// ---- M4 Compliance & Readiness / recall -------------------------------------

export type RecallBuyer = {
  saleId: string; customerId: string | null; qty: number;
  billNo: string; soldAt: string; customerName: string; phone: string | null; optIn: boolean; lotId: string;
  told: "" | "queued" | "not_opted_in" | "no_phone" | "no_customer" | string;   // what the message round did for them
  contacted: "" | "phone" | "in_person" | "message" | "returned" | string;      // how the pharmacist reached them otherwise
};

export type RecallView = {
  recallId: string;
  batchId: string;
  reason: string;
  status: string;
  buyerCount: number;
  batchNo: string;
  brand: string;
  lotCount: number;              // every lot of the batch number is recalled together
};

export type RecallSummary = { buyers: number; messaged: number; toCall: number; noRecord: number; reached: number; unreached: number };

export type RecallExposureView = {
  recallId: string;
  batchId: string;
  status: string;
  buyers: RecallBuyer[];
  summary: RecallSummary;
};

export type LicenceView = { number: string; holder: string; validTill: string; status: string };

export type InspectionView = { id: number; date: string; kind: string };

export type ProduceResult = { kind: string; producedAt: string; artifact: unknown };

// ---- M5 Procurement & Payments (W4/W5) --------------------------------------

export type DistributorMaster = { name: string; terms: string; minOrder?: number; email?: string; phones?: string[]; pan?: string; gst?: string; dl?: string };

export type DistributorPayable = {
  name: string;
  terms: string;
  gross: number;
  appliedCn: number;
  paid: number;
  trueNet: number;
  due: number;
  pendingCns: number;
};

export type CreditNoteView = { cnId: string; distributor: string; amount: number; status: string };

export type SchemeView = {
  schemeId: string;
  distributor: string;
  medId: string;
  buyQty: number;
  freeQty: number;
  exp: string;
  rate: number;
  effectiveCost: number;
  expiryRisk: string;
  recommendation: string;
  status: string;
};

export type OrderLineView = { medId: string; qty: number };

export type PurchaseOrderView = {
  poId: string;
  distributor: string;
  status: string;
  lines: OrderLineView[];
};

// Distributor account (the ledger a shopkeeper reads). Each bill is simply Paid
// or Unpaid (the pharmacist decides which, in any order); owed is Σ the unpaid
// bills plus any accrued bounce penalty.
export type DistributorBillView = {
  invoiceId: string;
  invoiceNo: string;
  date: string;
  dueDate?: string;
  daysUntilDue?: number | null;
  dueSoon?: boolean;
  overdue?: boolean;
  status: string;                // imported | verified | accepted
  amount: number;                // landed value (paise) = Σ rate*orderedQty
  penalty: number;               // accrued bounce/penalty charges (paise)
  outstanding: number;           // amount + penalty when unpaid, else 0
  paid: boolean;
  paidAt: string;                // when it was settled
  method: string;                // cheque | cash | upi
  reference: string;             // cheque number / UPI ref
};

export type DistributorAccountView = {
  distributor: string;
  terms?: string;
  creditDays?: number;
  minOrder?: number;
  gross: number;                 // Σ accepted bill amounts
  paidAmount: number;            // Σ settled bill amounts
  owed: number;                  // Σ unpaid (amount + penalty)
  appliedCn?: number;            // confirmed & applied credit notes
  pendingCns?: number;           // expected or received credit notes not yet applied
  netOwed?: number;              // max(0, owed - appliedCn)
  creditNotes?: CreditNoteView[];
  bills: DistributorBillView[];
  phones: string[];              // identity kept for bill retention / inspector
  email: string;
  pan: string;
  gst: string;
  dl: string;
};

export type DistributorDirectoryRow = {
  name: string;
  terms?: string;
  creditDays?: number;
  minOrder?: number;
  owed: number;                  // Σ unpaid bills
  appliedCn?: number;
  pendingCns?: number;
  netOwed?: number;
  dueSoonCount?: number;
  overdueCount?: number;
  lastBillId: string;
  lastBillNo: string;
  lastBillDate: string;
  billCount: number;
};

export type DistributorDirectoryView = {
  totalOwed: number;             // Σ owed across every distributor
  totalNetOwed?: number;
  totalPendingCns?: number;
  dueSoonBillCount?: number;
  overdueBillCount?: number;
  rows: DistributorDirectoryRow[];
};

// Buying — the "what to order" ranked list. A customer order tops the stack; fast
// movers and recently-sold-low stock follow. lowShelfLife is an internal ranking
// flag (not rendered). suggestedQty is a starting point the pharmacist edits.
export type ToOrderRow = {
  productId: string;             // blank when a customer asked for an uncatalogued med
  name: string;
  molecule: string;
  strength: string;
  form: string;
  packSize: number;
  onHand: number;
  reservedUnits?: number;
  usableOnHand?: number;
  onOrder: number;
  soldRecent: number;
  soldWeek: number;
  soldMonth?: number;
  reasons: string[];             // customer | fast | recent | low | out
  reasonExplanation?: string;
  tier: number;                  // 1 customer · 2 fast/short-life · 3 recently-sold-low
  distributor: string;           // last supplier (routes the reorder); blank if never bought
  distributorTerms?: string;
  distributorMinOrder?: number;
  purchaseRate: number;          // paise per pack, last paid
  mrp: number;                   // paise per pack, last seen
  schemeText: string;            // default distributor's scheme, e.g. "10 + 1 free"; blank if none
  customerNames: string[];
  customerOrderIds: string[];
  customerQty: number;
  neededBy: string;
  lowShelfLife: boolean;
  suggestedQty: number;
};

export type TopUpSuggestion = {
  productId: string;
  name: string;
  packSize: number;
  usableOnHand: number;
  onOrder: number;
  soldMonth: number;
  suggestedStrips: number;
  suggestedUnits: number;
  perStripCost: number;
  mrp: number;
  lineCost: number;
  alreadyInList: boolean;
  reason: string;
};

export type ToOrderView = {
  rows: ToOrderRow[];
  customerCount: number;
  fastCount: number;
  restockCount: number;
  sentCount: number;
  catchCount: number;
  distributorMeta?: Record<string, { terms: string; creditDays: number; minOrder: number }>;
  topUpByDistributor?: Record<string, TopUpSuggestion[]>;
};

// custorder.getArrived: a customer's order whose goods are in and set aside, waiting to be collected.
export type ArrivedOrder = {
  orderId: string; customerId: string | null; customerName: string; medId: string | null; medName: string;
  qty: number; status: string; reservedUnits: number; reservedPacks: number; wantedPacks: number; reservedBatchId: string;
  reservedBatchNo: string; arrivedAt: string; told: "queued" | "in_person" | "not_opted_in" | string;
  neededBy?: string; note?: string; createdAt?: string; kind?: string;
  unit?: string; packSize?: number; displayQty?: number;
  estimatedMrp?: number; estimatedTotal?: number; upfrontPaid?: boolean; paidAmount?: number;
  revisedMrp?: number; revisedTotal?: number; mrpDelta?: number;
  revisedSource?: string; checkFloatingBill?: boolean; floatingInvoiceNo?: string; floatingDistributor?: string;
};

export type AvailabilityBatchView = {
  batchId: string;
  batchNo: string;
  exp: string;
  mrp: number;
  qty: number;
  status: string;
  locationId: string | null;
  provisional: boolean;
  reservedUnits: number;
  reservedFor: string[];
};

export type AvailabilityView = {
  query: string;
  found: boolean;
  ambiguous: boolean;
  productId: string;
  brand: string;
  molecule: string;
  strength: string;
  form: string;
  schedule: string;
  packSize: number;
  onHand: number;
  reservedUnits: number;
  reservedFor: string[];
  usableOnHand: number;
  incomingUnits: number;
  incomingOrders: { poId: string; distributor: string; qty: number; strips: number }[];
  openRequestUnits: number;
  openRequests: { orderId: string; customerName: string; qty: number; status: string; neededBy: string }[];
  available: boolean;
  batches: AvailabilityBatchView[];
  candidates: { productId: string; brand: string; molecule: string; strength: string; form: string; score: number }[];
  substitutes: MedView[];
};

export type DayActionItem = {
  id: string;
  priority: "high" | "medium" | "low";
  category: string;
  title: string;
  detail: string;
  route: string;
  actionLabel: string;
};

export type DayActionSummaryView = {
  date: string;
  dayState: string;
  coldOk: boolean;
  coldState: string;
  salesTotal: number;
  salesCount: number;
  salesByMethod: Record<string, number>;
  cashVariance: number;
  openCounterDraftCount: number;
  openCustomerRequestCount: number;
  arrivedCustomerOrderCount: number;
  replenishmentCount: number;
  outOfStockCount: number;
  draftPoCount: number;
  placedPoCount: number;
  openReceiptCount: number;
  discrepancyCount: number;
  provisionalLotCount: number;
  dueSoonBillCount: number;
  overdueBillCount: number;
  totalSupplierNetOwed: number;
  pendingCreditNoteTotal: number;
  repeatDueCustomerCount: number;
  returnEligibleBatchCount: number;
  expiredBatchCount: number;
  pendingReturnClaimCount: number;
  actionItems: DayActionItem[];
  nextDayActions: DayActionItem[];
};

// Distributor/scheme comparison for one medicine (order.getSuppliers).
export type SupplierOption = {
  distributor: string;
  perStripCost: number;        // paise per strip (list rate last paid)
  mrp: number;                 // paise per strip
  effectiveCost: number;       // paise per strip after a scheme's free goods
  schemeBuyQty: number;
  schemeFreeQty: number;
  schemeDiscountBps?: number;
  schemeExp?: string;
  schemeExpiryRisk?: string;
  schemeRecommendation?: string;
  schemeText: string;          // "10 + 1 free"; blank when no scheme
  lastDate: string;
  terms?: string;
  creditDays?: number;
  minOrder?: number;
  billNetPerStrip: number;     // paise per strip after free packs and cash discount, from their latest bill; 0 when unknown
  billFreePacks: number;
  billDiscountBps: number | null;
  billedOn: string;
  billCount: number;
};
export type SuppliersView = {
  medId: string;
  name: string;
  packSize: number;
  onHand?: number;
  usableOnHand?: number;
  onOrder?: number;
  soldMonth?: number;
  rows: SupplierOption[];
};

// An order already sent to a distributor, awaiting delivery (order.getPlaced).
export type PlacedLine = {
  medId: string;
  name: string;
  strips: number;
  packSize: number;
  perStripCost: number;
  mrp: number;
  amount: number;
};
export type PlacedOrder = {
  poId: string;
  distributor: string;
  channel: string;             // mail | delivery | whatsapp
  status: string;
  itemCount: number;
  total: number;
  lines: PlacedLine[];
};

// ---- M6 Expiry & Returns (W6) ------------------------------------------------

export type ReturnView = {
  returnId: string;
  batchId: string;
  productId?: string;
  brand?: string;
  batchNo?: string;
  exp?: string;
  packSize?: number;
  sourceInvoiceId?: string;
  invoiceNo?: string;
  invoiceDate?: string;
  purchaseRate?: number;
  acquisitionValue?: number;
  returnPolicy?: string;
  recoveryBps?: number | null;
  estimatedRecovery?: number | null;
  distributor: string;
  qty: number;
  status: string;                // prepared | dispatched | accepted
  credit: number;
  creditNoteStatus?: string;     // expected | received | applied | ""
};

// ---- M7 Customer Credit (Udhar W7) & Home Delivery (W8) ----------------------

export type ReceivableView = {
  customerId: string;
  name: string | null;
  phone: string | null;          // null = verified no-phone (O-16)
  optIn: boolean;
  balance: number;
  bucket0_30: number;
  bucket31_60: number;
  bucket60plus: number;
  oldestDays: number;
  creditMode?: "open" | "soft_warn" | "owner_only" | string;
  softWarningAmount?: number;
  ownerGuidance?: string;
};

export type MessageView = {
  jobId: string;
  to: string | null;
  kind: string;                  // udhar | delivery
  body: string;
  status: string;                // queued | sent
};

export type DeliveryView = {
  deliveryId: string;
  customerId: string;
  patientId: string | null;
  byTime: string;
  status: string;                // scheduled | dispatched | delivered | settled
  receiver: string | null;       // proxy who received (distinct from patient)
  total: number;
  method: string | null;
};

// ---- M8 Reporting (W11) — reconstructions of the event log ------------------

export type DayBookRow = { saleId: string; method: string; total: number; scheduled: boolean; customerId: string | null };
export type DayBookReport = { date: string; total: number; count: number; byMethod: Record<string, number>; rows: DayBookRow[] };

export type GstRow = { date: string; turnover: number };
export type GstSalesInvoiceRow = {
  saleId: string;
  billNo: string;
  date: string;
  customerName: string;
  method: string;
  gross: number;
  discountTotal: number;
  adjustment: number;
  roundOff: number;
  total: number;
  lineCount: number;
};
export type GstPurchaseInvoiceRow = {
  invoiceId: string;
  invoiceNo: string;
  date: string;
  distributor: string;
  supplierGstin: string;
  status: string;
  amount: number;
  taxableTotal: number;
  recordedGstTotal: number | null;
  missingGstLines: number;
  lineCount: number;
};
export type GstAmendmentRow = {
  amendmentId: string;
  invoiceId: string;
  invoiceNo: string;
  distributor: string;
  date: string;
  medName: string;
  reason: string;
  amountChange: number;
  taxableChange: number;
  noteRaised: boolean;
};
export type GstReturnCreditRow = {
  returnId: string;
  distributor: string;
  brand: string;
  batchNo: string;
  invoiceNo: string;
  qty: number;
  acquisitionValue: number;
  credit: number;
  status: string;
  creditNoteStatus: string;
};
export type GstExceptionRow = {
  id: string;
  severity: "warning" | "error";
  kind: string;
  message: string;
  route: string;
  refId?: string;
};
export type GstReport = {
  from?: string | null;
  to?: string | null;
  turnover: number;
  saleCount: number;
  purchaseTotal?: number;
  purchaseCount?: number;
  returnCreditTotal?: number;
  rows: GstRow[];
  salesInvoices?: GstSalesInvoiceRow[];
  purchaseInvoices?: GstPurchaseInvoiceRow[];
  amendments?: GstAmendmentRow[];
  returnsAndCredits?: GstReturnCreditRow[];
  exceptions?: GstExceptionRow[];
};

export type ReceivablesReport = { total: number; bucket0_30: number; bucket31_60: number; bucket60plus: number; count: number; rows: ReceivableView[] };

export type PayablesReport = { totalDue: number; totalTrueNet: number; totalGross: number; count: number; rows: DistributorPayable[] };

export type ExpiryReport = { unitsAtRisk: number; byStatus: Record<string, number>; count: number; rows: ExpiringBatchView[] };

export type SchemeMarginReport = { count: number; acceptedCount: number; rows: SchemeView[] };

export type RegisterRow = { entryId: string; saleId: string; patient: string | null; drug: string; qty: number; prescriber: string | null; date: string; closed: boolean };
export type RegisterReport = { count: number; open: number; rows: RegisterRow[] };

export type AdherenceRow = { customerId: string; purchases: number; lastPurchase: string };
export type AdherenceReport = { patients: number; rows: AdherenceRow[] };

// ---- Doctors master & Customers directory -----------------------------------

export type DoctorView = {
  doctorId: string;
  name: string;
  phone: string | null;
  address: string | null;
  speciality: string;
  regNo: string;
};

export type CustomerRepeatRefItem = {
  medId: string;
  brand: string;
  strength: string;
  form: string;
  packSize: number;
  lastQty: number;
  lastStrips: number;
  onHand: number;
  usableOnHand: number;
  onOrder: number;
  openRequestQty: number;
};

export type CustomerPreviousOrder = {
  saleId: string;
  billNo: string;
  date: string;
  total: number;
  estimatedSupplyDays: number;
  lines: { medId: string; brand: string; strength: string; form: string; packSize: number; qty: number; strips: number; price: number }[];
};

export type CustomerRepeatPreview = {
  customerId: string;
  customerName: string;
  phone: string | null;
  purchaseCount: number;
  lastPurchaseDate: string;
  lastBillNo: string;
  expectedReviewDate: string;
  daysUntilReview: number | null;
  repeatDueSoon: boolean;
  referenceItems: CustomerRepeatRefItem[];
  previousOrders: CustomerPreviousOrder[];
  openRequests: ArrivedOrder[];
  isRecommendationOnly: boolean;
};

export type CustomerListView = {
  customerId: string;
  name: string | null;
  phone: string | null;          // null = verified no-phone (O-16)
  address: string | null;
  isPatient: boolean;
  optIn: boolean;
  balance: number;               // outstanding udhar (0 = clear)
  accountType?: "individual" | "shared_household" | string;
  creditMode?: "open" | "soft_warn" | "owner_only" | string;
  softWarningAmount?: number;
  allowWhenOwnerAway?: boolean;
  ownerGuidance?: string;
  householdCount?: number;
  doctorId: string | null;
  doctorName: string | null;
  doctorAddress: string | null;
  purchaseCount?: number;
  lastPurchaseDate?: string;
  expectedReviewDate?: string;
  daysUntilReview?: number | null;
  repeatDueSoon?: boolean;
  openRequestCount?: number;
};

export type HouseholdMemberView = {
  memberId: string;
  primaryCustomerId: string;
  name: string;
  relation: string;
  phone: string | null;
  canBuyOnCredit: boolean;
  canCollect: boolean;
  isBeneficiary: boolean;
};

export type CustomerSearchHit = {
  customerId: string;
  name: string;
  phone: string | null;
  address: string | null;
  buildingName?: string;
  doctorId?: string | null;
  doctorName?: string | null;
  balance: number;
  oldestDays: number;
  accountType: "individual" | "shared_household" | string;
  creditMode: "open" | "soft_warn" | "owner_only" | string;
  softWarningAmount: number;
  allowWhenOwnerAway: boolean;
  ownerGuidance: string;
  householdMembers: HouseholdMemberView[];
  matchedMember: { memberId: string; name: string; relation: string; canBuyOnCredit: boolean } | null;
};

export type FamilyMemberBalance = {
  memberId: string;
  name: string;
  relation: string;
  isSelf: boolean;
  udhaar: number;
  phone: string | null;
  canBuyOnCredit: boolean;
  canCollect: boolean;
};

export type FamilyDetailsView = {
  customerId: string;
  customerName: string;
  phone: string | null;
  address: string | null;
  buildingName: string;
  doctorId: string | null;
  doctorName: string;
  totalUdhaar: number;
  members: FamilyMemberBalance[];
};

export type PurchaseRecallHit = {
  saleId: string;
  billNo: string;
  lineId?: string;
  date: string;
  customerId?: string | null;
  customerName?: string;
  medId: string;
  brand: string;
  molecule: string;
  strength: string;
  form: string;
  category?: string;
  mrp?: number;
  mfr: string;
  informalClues: string;
  packSize: number;
  qty: number;
  soldUnit?: string;
  alreadyReturnedBaseQty?: number;
  remainingBaseQty?: number;
  netLineTotal?: number;
  strips: number;
  prescriber: string;
  buyerName: string;
  patientName: string;
  patientRelation?: string;
  inStock: boolean;
};

export type ReturnableBillLine = {
  lineId: string;
  medId: string;
  medName: string;
  batchId: string;
  batchNo: string;
  soldQty: number;
  soldUnit: string;
  mrp: number;
  netAmount: number;
  packSize: number;
  form: string;
  schedule: string;
  soldBaseQty: number;
  alreadyReturnedBaseQty: number;
  remainingBaseQty: number;
  isLooseReturn: boolean;
  canSellLoose: boolean;
  looseDemandCount: number;
  looseUnitsSold: number;
  lastLooseSaleDate: string;
  returnabilityStatus: "returnable" | "caution" | "non_returnable" | string;
  returnabilityReason: string;
};

export type ReturnableBillSummary = {
  saleId: string;
  billNo: string;
  issuedAt: string;
  customerId: string | null;
  customerName: string;
  buyerName: string;
  method: string;
  total: number;
  lines: ReturnableBillLine[];
};

export type CreditReviewItem = {
  reviewId: string;
  kind: "review" | "approval" | string;
  customerId: string;
  customerName: string;
  saleId: string;
  billNo: string;
  amount: number;
  balanceBefore: number;
  balanceAfter: number;
  oldestDays: number;
  buyerName: string;
  staffName: string;
  reason: string;
  status: "pending" | "approved" | "declined" | "reviewed" | string;
  ownerNote: string;
  createdAt: string;
  decidedAt: string;
};

export type ShopStateView = {
  ownerPresent: boolean;
  operatorRole: "owner" | "staff";
  operatorName: string;
  ownerPhone: string;
  cctvDvrName: string;
  cctvCameras: string[];
  backupDir: string;
  lastBackupAt: string;
  lastBackupPath: string;
  lastRestoreCheckAt: string;
  lastRestoreOk: boolean;
};

export type CctvRefView = {
  refId: string;
  eventType: string;
  entityId: string;
  summary: string;
  cameraLabel: string;
  dvrName: string;
  occurredAt: string;
  clipStartIso: string;
  clipEndIso: string;
  reviewStatus: string;
};

// ---- Dashboard (the shop at a glance) ---------------------------------------

export type RunningLowRow = { productId: string; brand: string; onHand: number };
export type RunningLow = { level: number; finished: number; low: number; count: number; rows: RunningLowRow[] };

// ---- Receiving import · Stage 1: bills from the mailbox ----------------------

export type MailStatusView = {
  configured: boolean;
  address: string;
  host: string;
  lastFetchAt: string;
  lastError: string;
  encrypted: boolean;            // false only in a non-Windows dev fallback
  waiting: number;               // fetched bills not yet brought in
};

export type MailInboundView = {
  fetchId: string;
  distributor: string;           // best-effort guess; "" when unknown (shows sender)
  sender: string;
  subject: string;
  filename: string;
  fmt: string;                   // pdf | xls | csv
  size: number;
  receivedAt: string;
  status: string;                // fetched | brought_in | dismissed
  parseStatus: string;           // pending | parsed | needs_ocr | unreadable
  invoiceNo: string;
  totalItems: number;            // sum of line quantities (0 until parsed)
  billValue: number;             // paise (0 until parsed)
  lineCount: number;
};

export type ParsedLineView = {
  medName: string;
  batchNo: string;
  exp: string;                   // MM/YY as printed on the bill
  pack: string;                  // as printed ("10 TABS")
  qty: number;                   // 0 when it could not be established
  mrp: number;                   // paise
  rate: number;                  // paise
  amount: number;                // paise
  free?: number;                 // free (scheme) units, when the file states them
  taxable?: number;              // paise, after every discount, before GST
  gstBps?: number;
  hsn?: string;
  productCode?: string;
  mfr?: string;
};

export type BillLinesView = {
  fetchId: string;
  invoiceNo: string;
  distributor: string;
  date: string;                  // as printed on the bill
  parseStatus: string;
  totalItems: number;
  billValue: number;
  broughtIn: boolean;            // already taken into receiving
  lines: ParsedLineView[];
  vendorGstin?: string;
  buyerGstin?: string;
  warnings?: string[];           // for the pharmacist to look at; never blocks
};
