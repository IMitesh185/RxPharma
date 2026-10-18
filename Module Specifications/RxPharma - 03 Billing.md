# Module 03 · Billing & Dispense

**Context:** Dispensing & Commerce (**Core**) · **Workspaces:** W2 (the Counter), W8 (delivery hand‑off) · **Milestone:** M1 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Run **the Counter spine** — *identify → clear for safety → select batch → counsel → record → settle* — serving the person in front safely, correctly, lawfully, and with dignity. Settlement ties the **four knots**: stock, cash, tax, traceability (Ch16, PB‑1). This is the heart of the day and the surface where the Correction‑Board trust‑breakers lived.

### 2. Responsibilities
- Identify the request (name, scanned strip, spoken fragment via U1) and the person (**Customer vs Patient** — never conflated).
- Safety clearance: duplication/interaction/schedule/prescription checks (propose, human confirms).
- **Batch selection** by FEFO with the sanctioned "reach‑behind" exception (POL‑2).
- Counsel; open/close the **scheduled register** when required (INV‑1/2).
- **Park/Resume** (U3) any sale; **settle** cash/UPI/udhar atomically; print the Bill; accept customer returns.
- Fulfil **home deliveries** (E22, W8): schedule, dispatch, record proxy handover (receiver ≠ patient), and settle (WF‑34).

### 3. Owned entities
Dispense (E17) · Sale/Bill (E18, immutable) · Sale Line · Scheduled Register Entry (E20, append‑only) · Customer Return (E21) · **Delivery (E22)**.

### 4. Screens
**W2 Counter** (`SCREENS.billing`): person/queue strip, identify bar (U1), line list with price‑≤‑MRP cap, safety/register affordances, settle (cash/UPI/udhar), park; **Sale detail** (`SCREENS.sale`, read‑only receipt); **Returns** path. U1 command palette overlays here (Module 08).

### 5. State machines
- **Sale (E18):** `Drafting → (Parked ⇄ Active) → Settled(cash|upi|udhar) → Retained`; `→ Voided` via compensation (never edit). Settle = **atomic four‑knots** transaction.
- **Scheduled Register Entry (E20):** `Opened → Closed` (must close before a scheduled sale settles).
- **Customer Return (E21):** `Requested → Accepted → (Restocked | Segregated)`.
- **Delivery (E22):** `Scheduled → Dispatched → (ProxyHandover | Handover) → Settled` (off‑counter fulfilment, W8, WF‑34).

### 6. Events
**Publishes:** `SaleStarted`, `LineAdded`, `SafetyCheckRaised`, `SubstitutionProposed`, `SubstitutionConfirmed`, `BatchSelected`(→`BatchPickRequested` for Module 14), `CounselGiven`, `ScheduledRegisterEntryOpened`, `ScheduledRegisterEntryClosed`, `SaleParked`, `SaleResumed`, `SaleSettled`, `BillPrinted`, `SaleVoided`, `CustomerReturnAccepted`, `DeliveryScheduled`, `DeliveryDispatched`, `ProxyHandoverRecorded`, `DeliverySettled`. **Consumes:** `BatchRecalled`/`BatchSegregated` (block affected lines), `PriceCeilingChanged`.

### 7. Commands
`sale.start` · `sale.addLine` · `sale.proposeSubstitute` · `sale.confirmSubstitute` · `sale.selectBatch` · `sale.counsel` · `sale.park` · `sale.resume` · `sale.settle{cash|upi|udhar}` · `sale.void` · `return.accept` · `delivery.schedule` · `delivery.dispatch` · `delivery.recordProxyHandover` · `delivery.settle`. `settle` is the transactional boundary (C‑1).

### 8. Queries
`sale.getActive` · `sale.getParked` · `register.getOpenEntries` · `sale.getSale(id)` · `delivery.getToday` · `delivery.get(id)`.

### 9. Database tables
`sales` (**immutable**; `customer_id`,`patient_id`,`method`,`total`,`scheduled`,`time`) · `sale_lines` (`batch_id`,`qty`,`price`,`mrp`; **CHECK price ≤ mrp**) · `scheduled_register` (**append‑only**; `patient`,`drug`,`qty`,`prescriber`,`date`,`sale_id`) · `customer_returns` · `deliveries` (E22: `customer_id`,`patient_id`,`items`,`by_time`,`proxy_handover`,`status`). Active/parked carts are **events**, not a mutable table (survive crash, U3).

### 10. Dependencies
Kernel; **Inventory** (FEFO batch, decrement); **Customers/Udhar** (settle to book, regimen, duplication); **Search** (U1 identify, brand↔salt); **Compliance** (register duty); ports: **Printer/bill** (13), **Barcode** (12); **Payments** (records UPI method only — no gateway, ADR‑020).

### 11. External interfaces
Barcode scan input; bill printer (ESC/POS). **UPI is customer‑side rails** — Billing records the *claimed* method and reconciles at close (ADR‑020); it never gates a sale on a network.

### 12. Business rules
Customer ≠ Patient (Domain §1). Price never exceeds batch MRP (INV‑14; the one sanctioned coercion is an explicit cap). Scheduled sale **requires** a closed register entry (INV‑1/2). FEFO by default; reach‑behind is the sanctioned exception (POL‑2). Substitution is a **proposal the pharmacist confirms**, grounded in molecule/strength/form equivalence (INV‑17) — never an auto‑swap (O‑6). A line referencing recalled/segregated stock is blocked.

### 13. Validation rules
Sale has ≥ 1 line to settle; each line has a saleable batch and price ≤ MRP; scheduled ⇒ register entry present; udhar settle requires an existing Customer credit account. Value objects `Money`, `Mrp`, `Quantity`. Rejections name the rule (`PRICE_ABOVE_MRP·INV‑14`, `REGISTER_REQUIRED·INV‑1`).

### 14. Edge cases
Interrupted four‑at‑once → park/resume, nothing lost. Bohni (first cash sale) custom. Loose/cut unit → identity‑confirm path (Module 12). Proxy purchase → Customer records payer, Patient records clinical. Recalled batch mid‑cart → line blocked with reason. Printer down → sale completes, Bill queued. Over‑MRP entry → capped visibly. Brand not stocked → same‑salt proposal or honest "no equivalent" (O‑6).

### 15. Performance requirements
Per C‑5. `sale.settle` p95 < 200 ms (the four‑knots transaction); `sale.addLine` and FEFO lookup feel instant (< 60 ms); U1 identify p95 < 100 ms.

### 16. Offline behaviour
Per C‑6 — **fully offline**, including cash and udhar settlement. UPI is recorded as claimed and reconciled at close; the sale never awaits a network.

### 17. Recovery behaviour
Per C‑7. The **active and parked carts are events**, so a crash mid‑sale loses nothing; `settle` is idempotent by `correlation` — a retried settle **cannot double‑charge or double‑decrement** (O‑1).

### 18. Testing requirements
Unit (FEFO, MRP cap, register requirement, substitution equivalence, four‑knots composition). Integration (atomic settle: stock↓ + sale + register + udhar; projection rebuild). Workflow (WF‑25…33). Scenario (**O‑1** settle persists, **O‑6** brand→salt proposal). Crash (kill at each spine step → no partial settle, cart resumes). Offline (cash/udhar, network off). Performance (settle p95, identify p95). Compliance (register completeness for scheduled sales).

### 19. Acceptance criteria
The four‑knots settle commits stock, sale, register (if scheduled), and udhar in **one transaction or none**; a scheduled sale cannot settle without a register entry; price cannot exceed batch MRP; an un‑stocked brand **proposes** a same‑salt equivalent and never auto‑swaps; a cart survives a mid‑settle crash and resumes exactly; a settled bill drops stock, joins Today's sales, and moves udhar on the customer's book (O‑1); DoD per C‑8.
