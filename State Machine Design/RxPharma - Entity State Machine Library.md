# RxPharma — Entity State Machine Library

**Status:** Canonical. The permanent lifecycle specification for RxPharma's business entities. It describes *how business objects evolve throughout their lifetime* and will later drive Information Architecture, Permissions, Validation, Technical Architecture, Automation, and Event Design — but it contains none of those.
**Discipline:** Entity lifecycles **only**. No UI, no APIs, no databases, no implementation, and no workflow *procedure*. Every state and transition is a **business** fact. State machines here are **deterministic**: each transition has a single distinct business trigger, and no state offers two transitions on the same trigger.
**Relationship to frozen artifacts:** The **Domain Design** and the **Workflow Library** are frozen and are the sources of truth. This library **derives** entity lifecycles from each Domain entity's narrative `Lifetime` and the Workflow Library's completion criteria; it **references** their identifiers (entities, INV-*/CON-*/POL-*, WF-*) and never redefines or modifies them.
**Sources of truth (only):** Domain Design (frozen), Workflow Library (frozen), *Living as Pharmacist* (Ch1–23), *Ethnographic Extraction* (Ch1–23).

> **Note on cited inputs that are not available.** *Product Philosophy*, *Design Principles*, and *Problem Catalogue* are named as inputs but **are not present in the workspace**; this library is therefore derived solely from the available frozen artifacts and research, and records that fact rather than inventing their content.

---

## How to read this library

- Each entity is specified with the same 13 sections (Purpose → Lifecycle End).
- **State Diagram** uses a `stateDiagram-v2` sketch as a **conceptual business-lifecycle map** — *not* a technical/implementation state machine, storage model, or event schema. `[*]` marks the creation boundary (entry) and the termination boundary (exit to a retained/archived record).
- **Determinism:** every labelled transition names one business trigger; a state never has two outgoing transitions firing on the same trigger.
- **Terminal state:** a state with no outgoing business transition. In this domain most "terminal" states are **Retained** records — see the retention note.
- **Retention note.** Many records never truly disappear. A commercial life may end (a Sale settled, a BatchLot depleted) while the **record persists** as a retained/audit artifact under statutory duties (INV-21 retained prescriptions, INV-22 invoices, scheduled register retention). *Lifecycle End* distinguishes the **commercial end** from **record retention**.
- **Business Rules** cite frozen Domain identifiers; **Related Workflows** cite frozen `WF-*`. Neither is redefined.
- **External / inferred transitions.** A few transitions are driven not by an operational workflow but by an **external regulatory event** (a Licence granted, renewed, suspended, or cancelled by the authority) or by the **passage of time / observation** (a Customer, Patient, Distributor, or Regimen going Dormant/Lapsed as a relationship pauses or ceases). These are marked as such and are, by nature, outside the frozen Workflow Library's operational scope — they are not workflow-backed, and no workflow is invented for them.

### Entities that are requested but are NOT Domain entities (recorded, not invented)
The brief lists three items that the frozen Domain does **not** model as entities. To avoid inventing domain concepts, they are mapped to the real entity or activity that carries their lifecycle:
- **"Expiry Case"** — not a Domain entity. Expiry is modelled as **states of BatchLot (E03)** and **Inventory Holding (E04)** (Saleable → Short-Dated → Expired → Segregated → Disposed) and the **Return Consignment (E12)** lifecycle.
- **"Barcode"** — not a Domain entity. It is a physical **identity/price label** applied in workflow WF-15, carrying a Product's identity and its **MRP** (a Domain *value object*), not an object with its own lifecycle.
- **"Inventory Adjustment"** — not a Domain entity. It is a **correction transition within Inventory Holding (E04)** (a quantity/condition re-alignment), triggered by WF-22, not a standalone object.

### Entity index
**A. Catalogue & Offers** — E01 Product (Medicine) · E02 Scheme
**B. Inventory & Batch** — E03 BatchLot · E04 Inventory Holding · E05 Recall
**C. Procurement & Returns** — E06 Distributor · E07 Purchase Order · E08 Purchase Invoice · E09 Goods Receipt · E10 Discrepancy · E11 Credit Note · E12 Return Consignment
**D. Clinical & People** — E13 Prescription · E14 Regimen · E15 Patient · E16 Customer
**E. Dispensing & Commerce** — E17 Dispense · E18 Sale (Bill) · E19 Payment · E20 Scheduled Sale Register Entry · E21 Customer Return · E22 Delivery
**F. Credit & Cash** — E23 Credit Account (Udhar) · E24 Credit Entry · E25 Daily Cash Reconciliation
**G. Compliance & Establishment** — E26 Licence · E27 Inspection
**Appendix R — Reference & Near-Entities** — Pharmacy · Pharmacist · Molecule · Manufacturer · Prescriber · Medical Representative · Shelf Location · Cold Store · Invoice Line · Sale Line · Return Line

---

## A. Catalogue & Offers

### E01 · Product (Medicine)

**Purpose**
The catalogue identity of a saleable medicine (Brand + Strength + Dosage Form + Pack Size); anchors substitution equivalence and Schedule-Class duties. *(Domain §3.2 Product.)*

**Creation**
Comes into existence when the Pharmacy first decides to stock a medicine — an identity established at a new-brand order and confirmed when its first invoice line is mapped to that identity.

**Initial State**
`Active` (catalogued and stockable).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Active : first catalogued (WF-07 / WF-11)
    Active --> Dormant : ceases to be stocked
    Dormant --> Active : restocked
    Active --> Superseded : packaging / brand change replaces identity
    Dormant --> Superseded : packaging / brand change replaces identity
    Superseded --> [*] : retained as reference
```

**Transition Triggers**
- **→ Active:** the Pharmacy first catalogues the medicine (a new-brand order / first invoice-line mapping).
- **Active → Dormant:** the identity stops being stocked but may return.
- **Dormant → Active:** the identity is stocked again.
- **Active/Dormant → Superseded:** the Manufacturer changes pack/brand such that a *new* identity replaces this one.

**Preconditions**
`Active` requires a complete identity (Brand + Strength + Form + Pack) and a Schedule Class. *(Domain Product; INV-1/INV-2 duties derive from Schedule Class.)*

**Postconditions**
On `Superseded`, no new BatchLots are created under this identity; any existing lots run out under their own lifecycles (E03).

**Invalid Transitions**
- `Superseded → Active`: a superseded identity is never revived — a changed pack/brand is, by definition, a *different* Product identity, so a new Product is catalogued instead.
- `[*] → Superseded`: a Product cannot be born superseded.

**Business Rules**
Product identity = Brand + Strength + Form + Pack (Domain Product); Schedule Class governs prescription/register duties; **INV-17** substitution equivalence rests on Molecule/Strength/Form. Product aggregate (Domain §5).

**Recovery States**
`Dormant ⇄ Active` — a Product no longer stocked can be restocked. There is no cancellation: a Product identity is retained as reference even when unstocked.

**Audit Requirements**
Identity, Molecule, Strength, Form, Pack, and Schedule Class must remain traceable for as long as any BatchLot, Sale Line, or register entry references the Product (recall/inspection).

**Related Workflows**
Catalogued/confirmed in **WF-07** (new-brand order), **WF-11** (identity mapping), **WF-15** (labelling); referenced by **WF-25 / WF-27** (dispensing) and **WF-24** (recall).

**Lifecycle End**
A Product never truly disappears while any record references it. Its **commercial** life ends when `Superseded` and its last BatchLot is depleted/disposed; its **identity record is retained** for recall traceability and inspection.

---

### E02 · Scheme

**Purpose**
A supplier offer (buy-quantity-for-free-goods or a better rate) that grants margin in exchange for volume, and carries the expiry risk of scheme stock. *(Domain §3.4 Scheme.)*

**Creation**
Comes into existence when a Manufacturer/Distributor conveys an offer — typically through a Medical Representative or at ordering time.

**Initial State**
`Offered`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Offered : conveyed by MR / distributor (WF-09)
    Offered --> Evaluated : landed-cost & expiry-risk assessed (WF-08)
    Evaluated --> Declined : rejected as unprofitable / short-dated bait
    Evaluated --> Accepted : taken at the pharmacist's quantity (WF-07)
    Accepted --> Active : order placed carrying the scheme
    Active --> Fulfilled : free goods received, batched, recorded (WF-13)
    Active --> Expired : validity period ends
    Fulfilled --> Expired : validity period ends
    Declined --> [*] : closed
    Expired --> [*] : retained for margin/tax trace
```

**Transition Triggers**
- **→ Offered:** the offer is conveyed.
- **Offered → Evaluated:** the pharmacist assesses true landed value and expiry risk.
- **Evaluated → Accepted / Declined:** the offer is taken at a disciplined quantity, or refused.
- **Accepted → Active:** an order is placed carrying the scheme.
- **Active → Fulfilled:** the free goods arrive and are batch-verified and recorded.
- **Active/Fulfilled → Expired:** the validity period (or the scheme stock's saleable window) closes.

**Preconditions**
`Accepted` requires a demand estimate that discounts expiry risk (**CON-5**). `Active` requires a placed order.

**Postconditions**
On `Fulfilled`, free goods exist as BatchLots bearing the same expiry and traceability duties (**CON-11**). On `Expired`, unsold scheme stock is loss, not margin (**CON-5**).

**Invalid Transitions**
- `Declined → Active` / `Expired → Active`: a declined or lapsed scheme is never activated; a fresh offer is a new Scheme.
- `Offered → Fulfilled`: goods cannot be received under a scheme that was never accepted/ordered.

**Business Rules**
**CON-5** (scheme value only if sold before expiry), **CON-11** (free goods received/batched/recorded/taxed); Scheme Valuation domain service; Scheme entity (§3.4).

**Recovery States**
None once `Declined` or `Expired` (terminal). A renewed offer is modelled as a new Scheme.

**Audit Requirements**
Scheme terms and the free goods received under it must be recorded with batch/expiry/tax (**CON-11**) so margin and tax remain reconstructable.

**Related Workflows**
**WF-09** (conveyed), **WF-08** (evaluated), **WF-07** (accepted/ordered), **WF-13** (fulfilled/verified).

**Lifecycle End**
Ends at `Declined` or `Expired`. Its consequences (scheme stock) persist as BatchLots under their own lifecycle; the scheme record is retained for margin/tax traceability.

---

## B. Inventory & Batch

### E03 · BatchLot

**Purpose**
A single production lot of a Product — the unit of expiry, recall, return, and lawful price (MRP-at-batch); the atom of safety, price, and value recovery. *(Domain §3.3 BatchLot.)*

**Creation**
Comes into existence when a specific lot is physically received and its Batch Number, manufacture/expiry dates, and MRP are captured against its Product.

**Initial State**
`Received` (verified at the doorstep).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Received : lot received & batch/dates/MRP captured (WF-13)
    Received --> Saleable : placed & labelled ≤ MRP (WF-15 / WF-16)
    Saleable --> ShortDated : crosses near-expiry threshold (WF-19)
    Saleable --> Depleted : last unit dispensed (WF-25 / WF-27)
    ShortDated --> Depleted : last unit dispensed
    ShortDated --> ReturnPrepared : pulled for expiry return, in window (WF-20)
    ReturnPrepared --> ShortDated : kept to sell in last days (recovery)
    ReturnPrepared --> Returned : dispatched & accepted by distributor (WF-21)
    Saleable --> Expired : expiry date passes (WF-19)
    ShortDated --> Expired : expiry date passes (WF-19)
    Expired --> Disposed : lawfully destroyed (WF-37)
    Received --> Recalled : recall names this batch (WF-24)
    Saleable --> Recalled : recall names this batch (WF-24)
    ShortDated --> Recalled : recall names this batch (WF-24)
    Recalled --> Returned : per issuer direction (WF-21)
    Recalled --> Disposed : per issuer direction (WF-37)
    Depleted --> [*] : record retained (audit)
    Returned --> [*] : record retained (audit)
    Disposed --> [*] : record retained (audit)
```

**Transition Triggers**
- **→ Received:** the lot is verified and its batch/dates/MRP recorded.
- **Received → Saleable:** placed on the saleable shelf, rotated (FEFO) and labelled at/under MRP.
- **Saleable → Short-Dated:** the lot crosses its "burning-fuse" near-expiry threshold.
- **Saleable/Short-Dated → Depleted:** the last unit is dispensed.
- **Short-Dated → Return-Prepared:** pulled into a return set within its Return Window.
- **Return-Prepared → Returned:** the consignment is dispatched and the distributor accepts it.
- **Saleable/Short-Dated → Expired:** the expiry date passes.
- **Expired → Disposed:** the lot is lawfully destroyed.
- **Any held state → Recalled:** a recall notice names the batch.
- **Recalled → Returned/Disposed:** per the issuer's direction.

**Preconditions**
`Saleable` requires the lot be not expired, within cold-chain range if applicable (**INV-8**), placed per FEFO (**INV-9**), and priced ≤ MRP-at-batch (**INV-3 / INV-14**). `Return-Prepared` requires the lot be within its Return Window (**INV-13**).

**Postconditions**
On `Expired`, the lot MUST NOT be dispensed nor held among saleable stock (**INV-4**) and is segregated (**INV-5**). On `Recalled`, all on-hand units are withdrawn and traced (**INV-20**).

**Invalid Transitions**
- `Expired → Saleable`, `Recalled → Saleable`: an expired or recalled lot never returns to saleable stock (**INV-4 / INV-20 / CON-9**).
- `Depleted / Returned / Disposed → any`: terminal commercial states.
- `Received → Depleted`: a lot cannot be exhausted before it is saleable.

**Business Rules**
**INV-4** (no expired dispensed/held), **INV-5** (segregate expired/recalled), **INV-8** (cold chain), **INV-9** (FEFO placement), **INV-13** (return window), **INV-14** (MRP per BatchLot), **INV-20** (recall withdraw & trace), **CON-9** (expired disposal); BatchLot aggregate (§5).

**Recovery States**
`Return-Prepared → Short-Dated` — a lot pulled for return may be kept and sold in its last days instead (Ch22 "three fates"). No recovery from `Expired`, `Recalled`, `Returned`, `Disposed`, or `Depleted`.

**Audit Requirements**
Batch Number, manufacture/expiry, MRP-at-batch, and the source Invoice-Line link must remain traceable from receipt through disposal/return — enabling recall (**INV-6 / INV-20**) and inspection (**INV-22**).

**Related Workflows**
Created **WF-13**; placed **WF-15 / WF-16**; monitored **WF-19**; return-prepared/returned **WF-20 / WF-21**; recalled **WF-24**; disposed **WF-37**; dispensed **WF-25 / WF-27**.

**Lifecycle End**
Commercial life ends at `Depleted`, `Returned`, or `Disposed`. The BatchLot **record is retained** for audit and recall relevance after the last unit is gone (Domain: "record retains audit relevance").

---

### E04 · Inventory Holding

**Purpose**
The physical on-hand quantity of a BatchLot at a location — the physical truth that recorded stock must match. *(Domain §3.3 Inventory Holding.)*

**Creation**
Comes into existence when received goods of a BatchLot are placed at a location.

**Initial State**
`Saleable` (placed on the shelf).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Saleable : goods placed (WF-16)
    Saleable --> Saleable : quantity/condition corrected to physical truth (WF-22)
    Saleable --> ShortDated : near-expiry threshold (WF-19)
    Saleable --> Segregated : expired / recalled / cold-chain excursion (WF-19 / WF-24 / WF-36)
    ShortDated --> Segregated : expired / recalled (WF-19 / WF-24)
    Saleable --> Depleted : quantity reaches zero (WF-25 / WF-27)
    ShortDated --> Depleted : quantity reaches zero
    ShortDated --> Returned : expiry return dispatched (WF-20 / WF-21)
    Segregated --> Disposed : lawful disposal (WF-37)
    Segregated --> Returned : recall/expiry return to distributor (WF-21)
    Depleted --> [*] : reconciliation record retained
    Disposed --> [*] : reconciliation record retained
    Returned --> [*] : reconciliation record retained
```

**Transition Triggers**
- **→ Saleable:** goods are placed at a location.
- **Saleable ↺ Saleable (Adjusted):** a stock adjustment realigns recorded quantity/condition to physical truth *(the "Inventory Adjustment" activity — a correction, not an entity)*.
- **Saleable → Short-Dated:** the holding crosses its near-expiry threshold.
- **Saleable/Short-Dated → Segregated:** the holding becomes non-dispensable (expired, recalled, or cold-chain-excursed).
- **Saleable/Short-Dated → Depleted:** quantity reaches zero through dispensing.
- **Segregated → Disposed/Returned:** lawful disposal, or return to distributor.

**Preconditions**
`Saleable` requires the holding be not expired, within cold-chain range where applicable (**INV-8**), and placed with look-alike separation (**CON-4**) and FEFO discipline (**INV-9**).

**Postconditions**
`Segregated ⇒ not saleable ⇒ kept apart` until disposal or return (**INV-5 / CON-9 / CON-10**).

**Invalid Transitions**
- `Segregated → Saleable` when segregation is due to expiry/recall/excursion (**INV-4 / INV-20 / INV-8**). *(A customer-returned unit re-enters saleable stock only through verified re-acceptance — modelled in E21, governed by CON-10 — not as a holding self-transition.)*
- `Depleted / Disposed / Returned → any`: terminal.

**Business Rules**
**INV-4**, **INV-5**, **INV-8**, **INV-9**, **INV-10** (recorded↔physical reconciliation duty), **CON-4**, **CON-9**, **CON-10**; Inventory Holding aggregate (§5); Stock Reconciliation domain service.

**Recovery States**
`Adjusted` (the `Saleable ↺ Saleable` correction, WF-22) is the recovery for drift — realigning recorded to physical truth (**INV-10**). Verified customer-return re-acceptance (**CON-10**) restores a unit to `Saleable`.

**Audit Requirements**
Quantity, condition, location, and BatchLot link must be reconcilable to physical truth at any time (**INV-10**); segregation and disposal must be producible for inspection.

**Related Workflows**
Created **WF-16**; adjusted **WF-22**; monitored **WF-19**; segregated **WF-19 / WF-24 / WF-36**; disposed **WF-37**; returned **WF-21**; audited **WF-23**.

**Lifecycle End**
Ends at `Depleted` (sold out), `Returned` (to distributor), or `Disposed`. The reconciliation record persists for audit.

---

### E05 · Recall

**Purpose**
A directive to withdraw and trace a specific Batch declared unsafe. *(Domain §3.3 Recall.)*

**Creation**
Comes into existence when a recall notice naming a batch arrives (from the company or the regulatory authority, via association/message/distributor).

**Initial State**
`Notified`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Notified : recall notice received (WF-24)
    Notified --> InProgress : begin identify / withdraw / trace
    InProgress --> Accounted : on-hand withdrawn & dispensed units traced
    Accounted --> [*] : retained as compliance evidence
```

**Transition Triggers**
- **→ Notified:** a recall notice naming the batch is received.
- **Notified → In-Progress:** the pharmacist begins identifying receipts, withdrawing on-hand units, and tracing dispensed units.
- **In-Progress → Accounted:** all on-hand units are withdrawn/segregated and dispensed units traced as far as records allow.

**Preconditions**
`In-Progress` requires batch records (**INV-6** traceability) to answer "do I have it, did I sell it, and to whom."

**Postconditions**
During `In-Progress`, targeted units MUST be withdrawn from saleable stock and segregated (**INV-20 / INV-5**); the affected BatchLot enters `Recalled` (E03).

**Invalid Transitions**
- `Accounted → Notified`: a closed recall is not reopened; a fresh notice is a new Recall.
- `Notified → Accounted`: cannot close without withdrawing/tracing.

**Business Rules**
**INV-20** (withdraw & trace all on-hand units), **INV-5** (segregate recalled), **INV-6** (traceability enables it); Recall entity; Recall Impact Tracing domain service.

**Recovery States**
None — a recall runs forward to `Accounted`. If records are poor it still closes, but with an incomplete trace (a compliance exposure, not a state reversal).

**Audit Requirements**
The notice, the withdrawn units, and the trace across Invoice Lines and Sale Lines must be producible for inspection.

**Related Workflows**
**WF-24** (handling); depends on **WF-13 / WF-25** traceability and **WF-19 / WF-23** batch accuracy; withdrawn stock routes to **WF-21** (return) or **WF-37** (disposal).

**Lifecycle End**
Ends at `Accounted`; the recall record is retained as compliance evidence.

---

## C. Procurement & Returns

### E06 · Distributor

**Purpose**
A supplier of stock (usually on credit) that issues invoices and credit notes, conveys schemes, and carries payment terms and delivery rhythm. *(Domain §3.4 Distributor.)*

**Creation**
Comes into existence when a trading relationship with a licensed supplier is established.

**Initial State**
`Active`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Active : trading relationship established
    Active --> Dormant : no current trading (relationship kept)
    Dormant --> Active : trading resumes
    Active --> Inactive : relationship ended
    Dormant --> Inactive : relationship ended
    Inactive --> [*] : account record retained
```

**Transition Triggers**
- **→ Active:** a supplier relationship is established.
- **Active → Dormant:** trading pauses (unused/unreliable) but the relationship is retained.
- **Dormant → Active:** trading resumes.
- **Active/Dormant → Inactive:** the relationship is ended.

**Preconditions**
`Active` requires a **licensed** supplier (orders may be placed only with licensed distributors — WF-07).

**Postconditions**
On `Inactive`, no new Purchase Orders are placed; outstanding payables and credit notes settle under their own lifecycles.

**Invalid Transitions**
- `Inactive → Active`: re-engagement is a fresh onboarding, not a revival.
- Placing an order against an `Inactive` distributor.

**Business Rules**
**CON-6** (distributor credit due date bounds the payable), **POL-5** (supplier selection); Distributor entity; Supplier Selection domain service.

**Recovery States**
`Dormant ⇄ Active`.

**Audit Requirements**
Trading history, payables, and credit notes must remain traceable while any balance or claim is open.

**Related Workflows**
**WF-07** (ordered from), **WF-10** (delivers), **WF-11 / WF-12** (invoices), **WF-14 / WF-21** (credit notes), **WF-17** (paid).

**Lifecycle End**
Ends at `Inactive` once no balance or claim remains; the account record is retained for tax/audit.

---

### E07 · Purchase Order

**Purpose**
The pharmacy's request to a Distributor to supply specified Products within cutoffs and thresholds. *(Domain §3.4 Purchase Order.)*

**Creation**
Comes into existence when a per-supplier order is placed.

**Initial State**
`Placed`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Placed : order placed within cutoffs/thresholds (WF-07)
    Placed --> PartiallyFulfilled : short / partial delivery (WF-13)
    Placed --> Fulfilled : goods received & invoiced in full (WF-10 / WF-11)
    PartiallyFulfilled --> Fulfilled : remainder supplied
    Placed --> Cancelled : withdrawn before fulfilment
    Fulfilled --> Closed : reconciled against invoice (WF-12)
    Closed --> [*] : retained for purchase reconciliation
    Cancelled --> [*] : retained (audit)
```

**Transition Triggers**
- **→ Placed:** the order is placed.
- **Placed → Partially-Fulfilled:** a short/partial delivery arrives.
- **Placed / Partially-Fulfilled → Fulfilled:** the ordered goods are received and invoiced.
- **Placed → Cancelled:** the order is withdrawn before fulfilment.
- **Fulfilled → Closed:** reconciled against its invoice.

**Preconditions**
`Placed` requires a reconciled reorder need and a licensed distributor (**INV-10 / POL-5**).

**Postconditions**
On `Fulfilled`, a Purchase Invoice (E08) and Goods Receipt (E09) reference the order.

**Invalid Transitions**
- `Cancelled → Fulfilled`; `Closed → any` (terminal).
- `Fulfilled → Cancelled`: a received order is not cancelled — corrections flow through Discrepancy (E10) or Return (E12).

**Business Rules**
**POL-5** (supplier selection), **POL-6** (reorder depth), **INV-10** (order against reconciled stock), **CON-6**; Purchase Order entity; Domain §6 (PO→Invoice one-to-one typical).

**Recovery States**
Cancellation before fulfilment. A short order is reconciled via Discrepancy (E10), not by reopening the order.

**Audit Requirements**
The order's contents and the invoice/receipt it maps to must remain reconcilable for tax/traceability.

**Related Workflows**
**WF-07** (placed); **WF-10** (received against); **WF-11 / WF-12** (invoiced/reconciled); **WF-14** (discrepancies).

**Lifecycle End**
Ends at `Closed` or `Cancelled`; retained for purchase reconciliation.

---

### E08 · Purchase Invoice

**Purpose**
The Distributor's billed record of a consignment — the statutory purchase paper carrying batches, rates, tax, scheme values, and a payment due date. *(Domain §3.4 Purchase Invoice.)*

**Creation**
Comes into existence when the distributor transmits or hands over the invoice for a consignment.

**Initial State**
`Received` (raw, un-mapped).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Received : invoice obtained (WF-11)
    Received --> Mapped : lines mapped to Product identities (WF-11)
    Mapped --> Verified : rates/tax/batches reconcile with goods (WF-12)
    Verified --> Discrepant : mismatch found (WF-12 / WF-14)
    Discrepant --> Verified : discrepancy resolved (credit note / correction)
    Verified --> Filed : filed in date order, producible (WF-11)
    Filed --> Due : payment due date reached (WF-17)
    Due --> Paid : settled net of credit notes (WF-17)
    Paid --> Retained : held for statutory life
    Retained --> [*] : producible on demand
```

**Transition Triggers**
- **→ Received:** the invoice is obtained.
- **Received → Mapped:** each line is mapped to the exact Product identity.
- **Mapped → Verified:** rates/scheme/tax and batches reconcile with the goods received.
- **Verified ↔ Discrepant:** a mismatch is raised and then resolved.
- **Verified → Filed:** filed in date order and producible.
- **Filed → Due → Paid:** the due date arrives; the payable is settled net of credits.

**Preconditions**
`Verified` requires the goods verified (WF-13). `Paid` requires the due date and available cash (**CON-6**).

**Postconditions**
On `Verified`, its BatchLots are traceable to it (**INV-6**). On `Paid`, the payable is cleared.

**Invalid Transitions**
- `Received → Paid`: an unverified invoice is never paid.
- `Retained → any`: a retained statutory record is immutable.

**Business Rules**
**INV-6** (traceability to a Purchase Invoice), **INV-22** (filed/producible/reconciles with goods & supplier declaration), **CON-6** (due date bounds payable); Purchase Invoice + Invoice Line entities.

**Recovery States**
`Verified ↔ Discrepant` — a mismatch is raised and resolved via Discrepancy (E10)/Credit Note (E11). There is no "un-pay."

**Audit Requirements**
The invoice, its batches/rates/tax, and its reconciliation with goods and the supplier's declaration must be filed and producible (**INV-22**) for its statutory life.

**Related Workflows**
**WF-11** (imported/mapped), **WF-12** (verified), **WF-14** (discrepancy), **WF-17** (paid).

**Lifecycle End**
Never truly disappears within statutory retention. Its **commercial** life ends at `Paid`; the invoice remains `Retained` and producible for its statutory life (**INV-22**).

---

### E09 · Goods Receipt

**Purpose**
The verified physical arrival of ordered goods — the gate where value and traceability are first protected; acceptance is liability. *(Domain §3.4 Goods Receipt.)*

**Creation**
Comes into existence when a distributor's consignment arrives and custody/unpacking begins.

**Initial State**
`Opened`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Opened : consignment arrives, custody taken (WF-10)
    Opened --> Verified : counts/batches/expiries checked vs invoice & order (WF-13)
    Verified --> Accepted : signed, accepting liability, exceptions marked first (WF-10)
    Verified --> Rejected : whole consignment refused, signature withheld (WF-10)
    Accepted --> Closed : recorded exceptions resolved (or none)
    Closed --> [*] : retained as receiving record
    Rejected --> [*] : goods sent back, not accepted
```

**Transition Triggers**
- **→ Opened:** the consignment arrives and custody is taken.
- **Opened → Verified:** counts, batches, and expiries are checked against invoice and order.
- **Verified → Accepted:** the receipt is signed (accepting liability) after exceptions are marked.
- **Verified → Rejected:** a wholly-wrong consignment is refused and the signature withheld — the goods are sent back, never accepted.
- **Accepted → Closed:** recorded exceptions are resolved (or there were none).

**Preconditions**
`Accepted` requires verification complete and any exceptions marked **before** signing (**INV-12**).

**Postconditions**
On `Accepted`, liability for every line is accepted (**INV-12**); received-but-unentered goods create a physical/recorded gap until entry (**INV-10**).

**Invalid Transitions**
- `Opened → Accepted`: signing before verifying (**INV-12**).
- `Accepted → Opened`: a signed acceptance is not undone — corrections flow through Discrepancy (E10) or Return (E12).
- `Closed / Rejected → any`: terminal.

**Business Rules**
**INV-12** (no acceptance before verification; signature = liability), **INV-8** (cold-chain on arrival), **INV-10**; Goods Receipt aggregate (§5).

**Recovery States**
Discrepancies (E10) recorded during `Verified` persist until resolved; a wholly-wrong consignment is `Rejected` (signature withheld, goods returned) rather than accepted. There is no un-accept after signing.

**Audit Requirements**
What arrived, what was wrong, and the acceptance act must form one consistent record; exceptions persist until resolved.

**Related Workflows**
**WF-10** (custody/acceptance), **WF-13** (physical verification), **WF-14** (discrepancies).

**Lifecycle End**
Ends at `Closed` (accepted) or `Rejected` (refused at the door); either way the receiving record is retained for reconciliation and inspection.

---

### E10 · Discrepancy

**Purpose**
A recorded mismatch at receipt — short supply, wrong batch, unordered substitute, missing scheme quantity, or breakage. *(Domain §3.4 Discrepancy.)*

**Creation**
Comes into existence when a mismatch is detected at physical verification.

**Initial State**
`Raised`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Raised : mismatch detected & evidenced (WF-13)
    Raised --> Claimed : pursued with the distributor (WF-14)
    Claimed --> Credited : a Credit Note resolves it (WF-14)
    Claimed --> WrittenOff : unrecoverable, absorbed as loss
    Credited --> [*] : retained in reconciliation
    WrittenOff --> [*] : retained in reconciliation
```

**Transition Triggers**
- **→ Raised:** a mismatch is detected and recorded with evidence.
- **Raised → Claimed:** the claim is pursued with the distributor.
- **Claimed → Credited:** a Credit Note resolves it.
- **Claimed → Written-off:** it is unrecoverable and absorbed as loss.

**Preconditions**
`Claimed` requires a defensible, re-counted claim with evidence (WF-14).

**Postconditions**
On `Credited`, a Credit Note adjusts the payable (**CON-6**). On `Written-off`, the loss is recorded and stock records corrected to reality.

**Invalid Transitions**
- `Credited / Written-off → Raised`: a resolved discrepancy is not reopened (a fresh issue is a new Discrepancy).

**Business Rules**
**INV-22** (reconcile with supplier declaration), **CON-6** (adjust payable), **INV-6** (batch traceability), **INV-5** (segregate wrong/damaged); Discrepancy entity.

**Recovery States**
`Raised ↔ Claimed` (pursuit); resolution is terminal.

**Audit Requirements**
The exception, its evidence, and its resolution must remain traceable and reconcile with corrected stock/records.

**Related Workflows**
**WF-13** (raised), **WF-14** (claimed/resolved), **WF-17** (credit netted against payable).

**Lifecycle End**
Ends at `Credited` or `Written-off`; retained within the invoice/receipt reconciliation record.

---

### E11 · Credit Note

**Purpose**
A Distributor value adjustment acknowledging value owed back to the pharmacy, resolving a discrepancy or an accepted return. *(Domain §3.4 Credit Note.)*

**Creation**
Comes into existence when a distributor promises or issues a credit for a discrepancy or accepted return.

**Initial State**
`Pending` (promised).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Pending : credit promised (WF-14 / WF-21)
    Pending --> Issued : distributor issues the formal note
    Issued --> Applied : netted against the payable (WF-17)
    Applied --> [*] : retained in account reconciliation
```

**Transition Triggers**
- **→ Pending:** a credit is promised for a discrepancy/return.
- **Pending → Issued:** the distributor issues the formal credit note.
- **Issued → Applied:** it is netted against the payable.

**Preconditions**
`Issued` requires an accepted claim/return; `Applied` requires an open payable to net against (**CON-6**).

**Postconditions**
On `Applied`, the payable is reduced by the credited value.

**Invalid Transitions**
- `Pending → Applied`: an unissued credit cannot be applied.
- `Applied → any`: terminal. A promised-but-never-issued credit is resolved through its Discrepancy/Return as a write-off, not force-applied.

**Business Rules**
**CON-6** (adjusts payable), **INV-22** (returns/credit reconcile with stock/purchases); Credit Note entity.

**Recovery States**
A `Pending` credit that never issues resolves through its Discrepancy (E10)/Return (E12) as a write-off. No reversal after `Applied`.

**Audit Requirements**
The credit's origin (discrepancy/return), issuance, and application must remain traceable against the distributor account.

**Related Workflows**
**WF-14** (discrepancy credit), **WF-21** (return credit), **WF-17** (applied).

**Lifecycle End**
Ends at `Applied`; retained in the distributor-account reconciliation.

---

### E12 · Return Consignment

**Purpose**
Near-expiry stock sent back to a Distributor for partial credit within a window. *(Domain §3.4 Return Consignment.)*

**Creation**
Comes into existence when near-expiry eligible lots are prepared into a per-distributor return set.

**Initial State**
`Prepared`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Prepared : eligible lots sorted & listed with references (WF-20)
    Prepared --> Dispatched : sent to the distributor (WF-21)
    Dispatched --> Disputed : distributor contests count/condition (WF-21)
    Disputed --> Dispatched : re-negotiated
    Dispatched --> Credited : accepted, Credit Note issued (WF-21)
    Disputed --> Credited : resolved in pharmacy's favour
    Dispatched --> Rejected : refused / non-returnable
    Disputed --> Rejected : refused
    Credited --> [*] : retained in value-recovery reconciliation
    Rejected --> [*] : stock routed to disposal (WF-37)
```

**Transition Triggers**
- **→ Prepared:** eligible lots are sorted and listed with purchase references and expected credit.
- **Prepared → Dispatched:** the consignment is sent to the distributor.
- **Dispatched ↔ Disputed:** the distributor contests count/condition and it is renegotiated.
- **Dispatched/Disputed → Credited:** the return is accepted and a Credit Note issued.
- **Dispatched/Disputed → Rejected:** the return is refused (non-returnable).

**Preconditions**
`Prepared` requires lots within their Return Windows (**INV-13**) with purchase references.

**Postconditions**
On `Credited`, a Credit Note (E11) adjusts the payable. On `Rejected`, the stock is dead loss and routes to disposal (**CON-9**, WF-37).

**Invalid Transitions**
- `Credited / Rejected → any`: terminal.
- `Prepared → Credited`: nothing is credited before dispatch and acceptance.

**Business Rules**
**INV-13** (returnable only within window), **INV-22** (returns reconcile with stock/purchases), **CON-6** (adjust payable), **CON-9** (rejected/expired → disposal); Return Consignment + Return Line entities.

**Recovery States**
`Disputed ↔ Dispatched` (renegotiation). A `Rejected` consignment recovers no value; its stock routes to disposal.

**Audit Requirements**
Returned batches, their windows, purchase references, and the resulting credit/rejection must remain traceable and reconcile with stock/purchases (**INV-22**).

**Related Workflows**
**WF-20** (prepared), **WF-21** (dispatched / credit recovery), **WF-37** (rejected → disposal), **WF-06** (settlement).

**Lifecycle End**
Ends at `Credited` or `Rejected`; retained as part of value-recovery reconciliation.

---

## D. Clinical & People

### E13 · Prescription

**Purpose**
A Prescriber's authorisation to dispense specified Products to a Patient. *(Domain §3.5 Prescription.)*

**Creation**
Authored externally by a Prescriber; enters the pharmacy's lifecycle when **presented** for dispensing.

**Initial State**
`Presented`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Presented : prescription presented (WF-26)
    Presented --> Verified : read, confirmed genuine & current (WF-26)
    Verified --> Refused : forged / reused / exhausted / unresolvable (INV-15)
    Verified --> Current : valid, authorises dispensing
    Current --> PartiallyDispensed : some items dispensed this visit
    PartiallyDispensed --> Current : remains valid for further visits
    Current --> Exhausted : all authorised quantity dispensed
    PartiallyDispensed --> Exhausted : all authorised quantity dispensed
    Current --> Superseded : a new prescription replaces it
    Current --> Expired : validity lapses
    Exhausted --> Retained : filed where retention required (INV-21)
    Superseded --> Retained : filed where retention required
    Expired --> Retained : filed where retention required
    Refused --> [*]
    Retained --> [*] : producible compliance record
```

**Transition Triggers**
- **→ Presented:** a prescription is presented.
- **Presented → Verified:** it is read and confirmed genuine and current.
- **Verified → Refused / Current:** it is gently refused (forged/reused/exhausted/unresolvable), or found valid.
- **Current ↔ Partially-Dispensed:** items are dispensed over one or more visits while authority remains.
- **Current/Partially-Dispensed → Exhausted:** the authorised quantity is fully dispensed.
- **Current → Superseded / Expired:** a newer prescription replaces it, or its validity lapses.
- **Exhausted/Superseded/Expired → Retained:** filed where retention is required.

**Preconditions**
`Current` requires genuineness and currency (**INV-15**); dispensing a scheduled/prescription-only item requires a `Current` prescription (**INV-1**).

**Postconditions**
Each dispense against it reduces the authorised scope; a scheduled dispense creates a Scheduled Sale Register Entry (**INV-2**, E20).

**Invalid Transitions**
- `Refused → Current`; `Expired/Exhausted → Current`: a refused, lapsed, or exhausted prescription authorises nothing (**INV-15**).
- Authorising a dispense without passing `Verified → Current`.

**Business Rules**
**INV-1** (no prescription-only dispense without a valid current prescription), **INV-15** (validity), **INV-21** (retention), **CON-7** (never guess); Dispense Authorisation domain service; Prescription aggregate (§5).

**Recovery States**
An ambiguous reading is resolved with the prescriber **before** `Refused`/`Current` (**CON-7**). A `Refused` prescription does not recover — a corrected/genuine one is a new `Presented` instance.

**Audit Requirements**
Retained prescriptions must be filed and producible for any dispense requiring retention (**INV-21**); prescriber, patient, items, and validity remain traceable.

**Related Workflows**
**WF-26** (intake/verification), **WF-27** (scheduled dispense against), **WF-25** (prescription-only dispense), **WF-28** (chronic refills).

**Lifecycle End**
Authority ends at `Exhausted`, `Superseded`, `Expired`, or `Refused`. Where retention is required, the prescription persists as a `Retained` compliance record (**INV-21**).

---

### E14 · Regimen

**Purpose**
The ongoing set of medicines, strengths, and instructions a Chronic Patient depends on over time. *(Domain §3.5 Regimen.)*

**Creation**
Comes into existence when a Patient's ongoing care is first recognised (a chronic condition with recurring medicines).

**Initial State**
`Established`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Established : ongoing care recognised
    Established --> Active : recurring refills begin
    Active --> Active : revised as prescriptions change (drift)
    Active --> Lapsed : refill rhythm stops
    Lapsed --> Active : refills resume
    Active --> Closed : care ends (moved away / deceased)
    Lapsed --> Closed : care ends
    Closed --> [*] : retained as closed history
```

**Transition Triggers**
- **→ Established:** ongoing care is first recognised.
- **Established → Active:** recurring refills begin.
- **Active ↺ Active (Revised):** prescriptions change the regimen over years.
- **Active → Lapsed:** the refill rhythm stops (silent non-adherence or the patient stops coming).
- **Lapsed → Active:** refills resume.
- **Active/Lapsed → Closed:** the patient's care ends.

**Preconditions**
`Active` requires a current prescription for repeat items (**INV-15**).

**Postconditions**
Refill timing against the regimen yields the adherence reading (**POL-3**).

**Invalid Transitions**
- `Closed → Active`: a closed regimen (e.g., deceased patient) is not revived.
- Treating "same as always" as authorisation — history is not current authority (**INV-15**).

**Business Rules**
**INV-15** (current prescription for repeats), **POL-3** (adherence inference); Adherence Inference domain service; Regimen entity; Refill Rhythm value object.

**Recovery States**
`Lapsed ⇄ Active` (refills resume). `Closed` is terminal.

**Audit Requirements**
The evolving regimen and refill history underpin the adherence reading; any scheduled item in the regimen still needs its record (**INV-2**).

**Related Workflows**
**WF-28** (refill & adherence), **WF-26** (prescription currency), **WF-04** (adherence follow-up).

**Lifecycle End**
Ends at `Closed` when care ends. A `Lapsed` regimen may persist quietly (the pharmacist "carries people long after they stop coming"); the record is retained as a closed history.

---

### E15 · Patient

**Purpose**
The person a medicine is for — the locus of clinical relevance, regimen, and adherence. *(Domain §3.5 Patient.)*

**Creation**
Comes into existence when a person is first identified as the beneficiary of a dispense (identity frequently partial).

**Initial State**
`Active`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Active : first identified as a beneficiary
    Active --> Lapsed : a refill rhythm that stops
    Lapsed --> Active : returns
    Active --> Closed : deceased / permanently moved
    Lapsed --> Closed : deceased / permanently moved
    Closed --> [*] : retained as closed history
```

**Transition Triggers**
- **→ Active:** first identified as a beneficiary.
- **Active → Lapsed:** the refill rhythm stops (silent).
- **Lapsed → Active:** the patient returns.
- **Active/Lapsed → Closed:** the patient is deceased or permanently moved.

**Preconditions**
Clinical relevance and consent attach to the Patient, never assumed from the Customer (**CON-1**).

**Postconditions**
Adherence is read from the Patient's refill rhythm (**POL-3**).

**Invalid Transitions**
- `Closed → Active`: a deceased patient is not "reactivated" (the domain must not list a dead patient as an active customer to win back).
- Assuming Patient = Customer (**CON-1**).

**Business Rules**
**CON-1** (customer ≠ patient), **CON-2** (identity may be partial; never falsified), **POL-3** (adherence); Patient entity; Regimen relationship.

**Recovery States**
`Lapsed ⇄ Active`.

**Audit Requirements**
Patient identity (often partial), regimen, and adherence signals remain traceable for care/safety; scheduled dispenses reference the patient (**INV-2**).

**Related Workflows**
**WF-26 / WF-27** (subject of prescriptions/dispenses), **WF-28** (chronic care), **WF-34** (delivery to patient).

**Lifecycle End**
Ends at `Closed`; the record is retained as a closed history.

---

### E16 · Customer

**Purpose**
The transacting or ordering party; may be the Patient or a proxy. *(Domain §3.5 Customer.)*

**Creation**
Comes into existence at first transaction — anonymous and momentary, or the start of a decades-long relationship.

**Initial State**
`Active` (or a transient `Anonymous` sub-case with no retained identity).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Active : first transaction with a retained identity
    [*] --> Anonymous : one-off transaction, no retained identity
    Anonymous --> [*] : ends with the Sale
    Active --> Dormant : stops transacting for a period
    Dormant --> Active : returns
    Active --> Closed : ceases (moved away)
    Dormant --> Closed : ceases
    Closed --> [*] : retained where a balance/history exists
```

**Transition Triggers**
- **→ Active / Anonymous:** a first transaction, with or without a retained identity.
- **Active → Dormant:** transacting pauses.
- **Dormant → Active:** the customer returns.
- **Active/Dormant → Closed:** the relationship ceases.

**Preconditions**
Identity may be partial or absent; the domain remains valid with incomplete identity, never falsified (**CON-2**).

**Postconditions**
A credit customer may hold a Credit Account (E23); payment and presence attach to the Customer, not the Patient (**CON-1**).

**Invalid Transitions**
- Conflating Customer with Patient (**CON-1**).
- A falsified identity substituting for a true record (**CON-2**).

**Business Rules**
**CON-1** (customer may be a proxy, not the patient), **CON-2** (partial/never-falsified identity); Customer entity; Credit Account relationship.

**Recovery States**
`Dormant ⇄ Active`.

**Audit Requirements**
Who transacted must be recorded on the Sale (commerce/credit), tolerating partial identity (**CON-2**).

**Related Workflows**
**WF-25** (makes sales), **WF-32** (udhar), **WF-33** (returns), **WF-34** (delivery / proxy).

**Lifecycle End**
A momentary/`Anonymous` Customer has no continuing existence beyond the Sale; a regular ends at `Closed`, with the record retained where a balance or history exists.

---

## E. Dispensing & Commerce

### E17 · Dispense

**Purpose**
The clinical act of providing the correct medicine to a Patient — verify, select the correct BatchLot, counsel, hand over; distinct from the Sale, which is its economic shadow. *(Domain §3.5 Dispense.)*

**Creation**
Comes into existence when a demand is turned into a verified selection for hand-over.

**Initial State**
`Initiated` (verifying/selecting/counselling).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Initiated : demand verified, correct BatchLot selected, counsel prepared (WF-25/WF-27)
    Initiated --> HandedOver : medicine handed to patient/proxy
    HandedOver --> Recorded : recorded as a Sale, four knots tied (INV-11)
    HandedOver --> Unrecorded : no proper Sale made — a defect (CON-3)
    Unrecorded --> Recorded : missing Sale captured (recovery)
    Recorded --> [*] : record persists with the Sale
```

**Transition Triggers**
- **→ Initiated:** the demand is verified, the correct BatchLot selected, counsel prepared.
- **Initiated → HandedOver:** the medicine is handed to the patient/proxy.
- **HandedOver → Recorded:** it is recorded as a Sale tying the four knots.
- **HandedOver → Unrecorded:** no proper Sale is made — a defect.
- **Unrecorded → Recorded:** the missing Sale is captured.

**Preconditions**
A scheduled/prescription-only item requires a `Current` prescription (**INV-1**); counselling accompanies the dispense (**CON-8**); the correct saleable BatchLot is selected (FEFO default — **INV-9 / POL-2**).

**Postconditions**
On `Recorded`, stock is reduced, money/tax captured, and batch traceability preserved (**INV-11**); a scheduled dispense creates a Register Entry (**INV-2**).

**Invalid Transitions**
- `Initiated → Recorded` without `HandedOver`, or a Sale without a Dispense — a defect (**CON-3**).
- A scheduled Dispense without authorisation (**INV-1**).

**Business Rules**
**CON-3** (sale ↔ dispense both required), **CON-8** (counselling), **INV-1** (authorisation), **INV-11** (four knots), **INV-9 / POL-2** (batch selection); Dispense entity; Dispense Authorisation domain service.

**Recovery States**
`Unrecorded → Recorded` — the missing Sale is captured (the loose-cash "enter later" that must be entered).

**Audit Requirements**
The verified selection, counsel, dispensed BatchLot(s), and authorising prescription bind to the medicine received; the record persists with the Sale. *(Per the auditability boundary: verification, counsel, and refusals produce no artifact of their own.)*

**Related Workflows**
**WF-25** (counter), **WF-27** (scheduled), **WF-28** (chronic), **WF-34** (delivery).

**Lifecycle End**
The act completes at `Recorded`; its record persists with the corresponding Sale for traceability and compliance.

---

### E18 · Sale (Bill)

**Purpose**
The recorded economic act of dispensing — the "four knots" of stock, cash, tax, and traceability. *(Domain §3.5 Sale.)*

**Creation**
Comes into existence when a Dispense is recorded as a bill.

**Initial State**
`Recorded` (four knots tied).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Recorded : dispense billed, four knots tied (INV-11)
    Recorded --> Settled : paid in full, cash/UPI (WF-25)
    Recorded --> OnCredit : settlement deferred as udhar (WF-32)
    OnCredit --> Settled : udhar for it cleared
    Settled --> PartiallyReversed : customer returns part (WF-33)
    OnCredit --> PartiallyReversed : customer returns part (WF-33)
    Settled --> Reversed : customer returns all (WF-33)
    OnCredit --> Reversed : customer returns all (WF-33)
    Settled --> Retained : retained for reconciliation/compliance
    Reversed --> Retained : retained
    PartiallyReversed --> Retained : retained
    Retained --> PartiallyReversed : a later Customer Return reverses part (WF-33)
    Retained --> Reversed : a later Customer Return reverses all (WF-33)
    Retained --> [*] : producible record
```

**Transition Triggers**
- **→ Recorded:** the dispense is billed, tying the four knots.
- **Recorded → Settled:** it is paid in full (cash/UPI).
- **Recorded → On-Credit:** settlement is deferred as udhar, creating a Credit Entry.
- **On-Credit → Settled:** the udhar for it is cleared.
- **Settled/On-Credit → Partially-Reversed / Reversed:** a Customer Return reverses part or all.
- **Retained → Partially-Reversed / Reversed:** a Customer Return arriving after retention reverses the already-archived Sale (which then re-retains).

**Preconditions**
`Recorded` requires a proper Dispense (**CON-3**), unit price ≤ MRP-at-batch (**INV-3**); a scheduled sale requires a Register Entry (**INV-2**).

**Postconditions**
On `Recorded`, stock is reduced, money/tax captured, batch traceable (**INV-11**). `On-Credit` creates a Credit Entry against a Credit Account (**INV-19**).

**Invalid Transitions**
- A `Recorded` Sale without a proper Dispense — a defect (**CON-3**).
- `Retained → any`: an immutable record. A Sale is never deleted — a reversal is a Customer Return, not an erasure.

**Business Rules**
**INV-11** (four knots), **INV-3** (price ≤ MRP), **CON-3** (sale ↔ dispense), **INV-19** (credit entry ↔ proper Sale), **POL-1** (bohni cash); Sale + Sale Line entities; Sale aggregate (§5).

**Recovery States**
Reversal/partial-reversal via Customer Return (E21) is the sanctioned way to undo a Sale — never deletion. `On-Credit → Settled` recovers the receivable.

**Audit Requirements**
The Sale must preserve stock reduction, money, tax, and batch traceability together (**INV-11**) and be retained for reconciliation/compliance; batches tie to Sale Lines for recall (**INV-6 / INV-20**).

**Related Workflows**
**WF-25 / WF-27** (created), **WF-32** (on-credit), **WF-33** (reversed), **WF-03** (settlement/reconciliation), **WF-24** (recall trace).

**Lifecycle End**
Never truly disappears; commercial life ends at `Settled` (with any reversal handled), but the Sale is `Retained` and producible for reconciliation and compliance.

---

### E19 · Payment

**Purpose**
Settlement of a Sale — recording method (cash/UPI/credit) and amount. *(Domain §3.5 Payment.)*

**Creation**
Comes into existence when a Sale is settled or deferred.

**Initial State**
`Due`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Due : a Sale requires settlement
    Due --> Settled : paid cash/UPI (WF-25/WF-03)
    Due --> Deferred : taken as udhar (WF-32)
    Deferred --> Settled : deferred amount later paid
    Deferred --> WrittenOff : becomes Bad Debt (WF-06)
    Settled --> [*] : retained in Sale record
    WrittenOff --> [*] : retained in Sale record
```

**Transition Triggers**
- **→ Due:** a Sale requires settlement.
- **Due → Settled:** paid in cash or UPI.
- **Due → Deferred:** taken as udhar, creating a Credit Entry.
- **Deferred → Settled:** the deferred amount is later paid.
- **Deferred → Written-off:** it becomes Bad Debt.

**Preconditions**
Bohni (first sale of the day) is cash, not credit (**POL-1**); a deferred payment requires a proper Sale (**INV-19**).

**Postconditions**
A `Deferred` payment creates a Credit Entry against a Credit Account (**INV-19**).

**Invalid Transitions**
- `Settled → any`: terminal.
- A credit payment without a proper Sale (**INV-19**).

**Business Rules**
**INV-19** (credit ↔ proper Sale), **POL-1** (bohni cash), **INV-16** (cash reconciliation); Payment entity; Payment Method value object.

**Recovery States**
`Deferred → Settled` (recovered) or `Deferred → Written-off` (unrecoverable).

**Audit Requirements**
Method and amount recorded; deferred payments traceable to a Credit Entry and reconciled in the day's cash (**INV-16**).

**Related Workflows**
**WF-25** (settlement), **WF-32** (deferred/udhar), **WF-03** (cash reconciliation), **WF-06** (write-off).

**Lifecycle End**
Ends at `Settled` or `Written-off`; retained as part of the Sale's monetary record.

---

### E20 · Scheduled Sale Register Entry

**Purpose**
The statutory record of a scheduled dispense (patient/drug/quantity/prescriber/date). *(Domain §3.5 Scheduled Sale Register Entry.)*

**Creation**
Comes into existence contemporaneously with a scheduled dispense.

**Initial State**
`Recorded`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Recorded : entered contemporaneously at scheduled dispense (INV-2, WF-27)
    Recorded --> Retained : kept for statutory life
    Retained --> [*] : producible for inspection
```

**Transition Triggers**
- **→ Recorded:** entered then-and-there at the scheduled dispense.
- **Recorded → Retained:** kept for its statutory life.

**Preconditions**
A scheduled dispense under a valid current prescription (**INV-1**); entered contemporaneously, never "later" (**INV-2**).

**Postconditions**
The scheduled dispense is defensible; the entry references the prescription.

**Invalid Transitions**
- `Recorded → (edited / deleted / back-dated)`: a statutory entry is never erased or back-dated; a false name is a falsified record (**CON-2**).

**Business Rules**
**INV-2** (contemporaneous register entry), **INV-21** (retention), **CON-2** (never falsified); Scheduled Sale Register Entry entity.

**Recovery States**
None — a missed entry is a compliance breach (**INV-2**), preventable only by contemporaneous discipline; the entry itself is immutable once made.

**Audit Requirements**
Patient/drug/quantity/prescriber/date/prescription-reference recorded contemporaneously and retained/producible for statutory life (**INV-2 / INV-21**).

**Related Workflows**
**WF-27** (created), **WF-35** (produced at inspection).

**Lifecycle End**
Never disappears within statutory retention; `Recorded → Retained` permanently and producible for inspection.

---

### E21 · Customer Return

**Purpose**
A Customer bringing dispensed medicine back, reversing part or all of a prior Sale — the guarded re-entry point for returned stock. *(Domain §3.5 Customer Return.)*

**Creation**
Comes into existence when a customer returns dispensed medicine (often a boxless strip).

**Initial State**
`Presented`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Presented : customer returns a unit (WF-33)
    Presented --> Verified : batch identity + condition re-verified (CON-10)
    Verified --> Reshelved : identity/condition confirmed, restored to saleable (CON-10)
    Verified --> Segregated : un-confirmable/boxless or condition failed (CON-10)
    Reshelved --> Closed : refund/adjustment, stock/money reconciled
    Segregated --> Closed : refund/adjustment; unit routed to disposal (WF-37)
    Closed --> [*] : retained in Sale-reversal & stock record
```

**Transition Triggers**
- **→ Presented:** a customer returns a unit.
- **Presented → Verified:** batch identity and physical condition are re-verified.
- **Verified → Re-shelved:** identity/condition confirmed → restored to saleable Inventory Holding.
- **Verified → Segregated:** identity un-confirmable (boxless/loose) or condition failed → segregated.
- **Re-shelved/Segregated → Closed:** the refund/adjustment is made and stock/money reconciled.

**Preconditions**
Re-entry to saleable stock requires re-verified BatchLot identity **and** condition (**CON-10**); a recalled-unit return routes to Recall handling (WF-24).

**Postconditions**
On `Re-shelved`, an Inventory Holding is restored to Saleable (**CON-10**); on `Segregated`, the unit routes to disposal (WF-37); the prior Sale is partially/fully reversed (E18).

**Invalid Transitions**
- `Verified → Re-shelved` when identity is un-confirmable — **CON-10** forbids boxless/loose re-entry.
- `Closed → any`: terminal.

**Business Rules**
**CON-10** (re-verify before re-entering saleable; unconfirmable → segregate/dispose), **INV-4 / INV-5** (segregation), **INV-6** (traceability); Customer Return entity.

**Recovery States**
The return itself is the reversal/recovery mechanism for a Sale; an un-confirmable unit does not recover to saleable (it routes to disposal).

**Audit Requirements**
What was returned, its verification outcome, its disposition (re-shelf/segregate/dispose), and the refund/adjustment must be traceable; a recalled unit's return feeds the recall trace (**INV-20**).

**Related Workflows**
**WF-33** (handled), **WF-22** (stock adjustment), **WF-24** (recalled units), **WF-37** (disposal).

**Lifecycle End**
Ends at `Closed`; retained as part of the Sale-reversal and stock record.

---

### E22 · Delivery

**Purpose**
A Dispense fulfilled away from the counter — carried to a Patient who cannot come. *(Domain §3.5 Delivery.)*

**Creation**
Comes into existence when an order is accepted for off-counter fulfilment (a phone/photo order).

**Initial State**
`Accepted`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Accepted : phone/photo order accepted & double-verified (WF-34)
    Accepted --> Assembled : bag double-checked, cold chain packed (WF-34/WF-36)
    Assembled --> InTransit : carried by runner/pharmacist
    InTransit --> Delivered : placed into the correct patient's own hand
    InTransit --> Failed : not delivered (patient absent/refused)
    Failed --> ReturnedToShop : medicine returns; stock/cold-chain re-assessed (WF-36)
    Delivered --> Settled : doorstep settlement (cash/credit)
    Settled --> Closed : cash reconciled vs deliveries sent
    Closed --> [*] : retained in fulfilment record
    ReturnedToShop --> [*] : delivery ends
```

**Transition Triggers**
- **→ Accepted:** a phone/photo order is accepted and double-verified.
- **Accepted → Assembled:** the bag is assembled/double-checked and the cold chain packed.
- **Assembled → In-Transit:** it is carried by a runner/pharmacist.
- **In-Transit → Delivered:** placed into the correct patient's own hand.
- **In-Transit → Failed → Returned-to-shop:** not delivered; the medicine returns.
- **Delivered → Settled → Closed:** doorstep settlement, then cash reconciled against deliveries sent.

**Preconditions**
Prescription/register duties still apply at distance (**INV-1 / INV-2**); the cold chain is maintained in transit (**INV-8**, verified via WF-36); the medicine goes into the correct patient's hand (**CON-1**).

**Postconditions**
A Delivery fulfils a Dispense recorded by a Sale (E17/E18); doorstep udhar creates a Credit Entry (**INV-19**).

**Invalid Transitions**
- `Assembled → Delivered` skipping transit; dispensing prescription-only to an unseen voice without verification (**INV-1**).
- `Closed → any`: terminal.

**Business Rules**
**INV-8** (cold chain in transit), **INV-1 / INV-2** (prescription/register at distance), **INV-11** (bill), **CON-1** (customer ≠ patient); Delivery entity; Proxy Handover value object.

**Recovery States**
`Failed → Returned-to-shop` (the medicine comes back; stock and cold-chain integrity are re-assessed via WF-36); a re-attempt is possible as a new delivery cycle.

**Audit Requirements**
The delivered medicine, its cold-chain integrity, the receiving patient, and the doorstep settlement must be traceable; scheduled/cold items placed into the correct patient's possession.

**Related Workflows**
**WF-34** (delivery), **WF-36** (cold-chain integrity before dispatch), **WF-03 / WF-32** (settlement), **WF-28** (chronic off-counter).

**Lifecycle End**
Ends at `Closed` (received and settled); retained as part of the Sale/fulfilment record. A `Failed` delivery ends by returning stock to the shop.

---

## F. Credit & Cash

### E23 · Credit Account (Udhar)

**Purpose**
A Customer's running informal receivable — deferred payment recorded in a personal ledger. *(Domain §3.5 Credit Account.)*

**Creation**
Comes into existence when a Customer is first extended credit.

**Initial State**
`Opened`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Opened : first credit extended (WF-32)
    Opened --> Outstanding : a credit entry incurred (balance > 0)
    Outstanding --> Settled : balance cleared to zero
    Settled --> Outstanding : new credit incurred
    Outstanding --> BadDebt : uncollectible, written off (WF-06)
    Settled --> Closed : relationship ends with no balance
    BadDebt --> [*] : retained in ledger
    Closed --> [*] : retained in ledger
```

**Transition Triggers**
- **→ Opened:** the customer is first extended credit.
- **Opened/Settled → Outstanding:** a Credit Entry is incurred (balance > 0).
- **Outstanding → Settled:** the balance is cleared to zero.
- **Outstanding → Bad-Debt:** the balance is uncollectible (privately forgiven / written off).
- **Settled → Closed:** the relationship ends with no balance.

**Preconditions**
Each credit entry corresponds to a proper Sale (**INV-19**); extension is judged on relationship, history, and need (**POL-4**).

**Postconditions**
The outstanding balance equals the sum of its Credit Entries; a bad debt thins future goodwill (Ch17).

**Invalid Transitions**
- `Bad-Debt → Settled`: a written-off balance is not "unwritten" (a later payment is fresh goodwill, not a state reversal).
- `Closed → any`: terminal (a returning customer with new credit is modelled via `Settled → Outstanding`).

**Business Rules**
**INV-19** (credit entry ↔ proper Sale), **POL-4** (extension judged; dignified reminders); Credit Account aggregate (§5); Bad Debt value.

**Recovery States**
`Outstanding → Settled` (collected); reopen via `Settled → Outstanding` (new credit). `Bad-Debt` is terminal for that balance.

**Audit Requirements**
The balance must equal the sum of its Credit Entries; each entry corresponds to a real Sale (**INV-19**); the informal ledger must reconcile with real bills.

**Related Workflows**
**WF-32** (udhar), **WF-06** (settlement/write-off), **WF-25** (the proper Sale behind each entry).

**Lifecycle End**
Ends at `Closed` (customer lapses with zero balance) or when a balance becomes `Bad-Debt`; the receivable record is retained.

---

### E24 · Credit Entry

**Purpose**
A single debit (dispense on credit) or settlement within a Credit Account. *(Domain §3.5 Credit Entry.)*

**Creation**
Comes into existence when a credit sale is recorded (a debit) or a settlement is made.

**Initial State**
`Incurred`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Incurred : credit sale creates a debit entry (WF-32)
    Incurred --> Settled : the entry is paid
    Incurred --> WrittenOff : the entry becomes bad debt (WF-06)
    Settled --> [*] : retained in ledger
    WrittenOff --> [*] : retained in ledger
```

**Transition Triggers**
- **→ Incurred:** a credit sale creates a debit entry.
- **Incurred → Settled:** the entry is paid.
- **Incurred → Written-off:** the entry becomes bad debt.

**Preconditions**
Corresponds to a proper Sale (**INV-19**).

**Postconditions**
Moves the Credit Account balance.

**Invalid Transitions**
- `Settled / Written-off → Incurred`: terminal.
- A credit entry without a proper Sale (**INV-19**).

**Business Rules**
**INV-19** (credit ↔ proper Sale); Credit Entry (part of the Credit Account aggregate, §5).

**Recovery States**
None once `Settled` or `Written-off` (terminal per entry).

**Audit Requirements**
Each entry references a real Sale; the sum reconciles to the account balance.

**Related Workflows**
**WF-32** (incurred), **WF-06** (written-off).

**Lifecycle End**
Ends at `Settled` or `Written-off`; retained as part of the account ledger.

---

### E25 · Daily Cash Reconciliation

**Purpose**
The day's cash truth — opening float, recorded takings, closing cash, and variance. *(Domain §3.5 Daily Cash Reconciliation.)*

**Creation**
Comes into existence at the start of a business day when the opening float is set.

**Initial State**
`Opened` (float set).

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Opened : opening float counted & set (WF-01/WF-03)
    Opened --> Trading : day proceeds; cash takings accrue
    Trading --> Reconciled : closing cash agrees with float + recorded takings (WF-02/WF-03)
    Trading --> VarianceFlagged : variance found & flagged to investigate (INV-16)
    Reconciled --> [*] : day's record retained
    VarianceFlagged --> [*] : day's record retained (variance under investigation)
```

**Transition Triggers**
- **→ Opened:** the opening float is counted and set.
- **Opened → Trading:** the day proceeds and cash takings accrue.
- **Trading → Reconciled:** closing cash agrees with float plus recorded takings.
- **Trading → Variance-Flagged:** a variance is found and flagged for investigation.

**Preconditions**
The opening float MUST be known (**INV-16**).

**Postconditions**
Any variance is treated as a defect to investigate, not an accepted state (**INV-16**).

**Invalid Transitions**
- `Reconciled / Variance-Flagged → Trading`: a closed day is not reopened; the next day is a new reconciliation.

**Business Rules**
**INV-16** (cash reconciliation duty; float known; variance = defect), **POL-1** (bohni cash affects the first entry); Daily Cash Reconciliation aggregate (§5); Cash Float value.

**Recovery States**
A `Variance-Flagged` day is investigated (the variance traced to, e.g., an unentered loose-cash sale), but the day's reconciliation is not "reopened" — the correction is a stock/cash adjustment carried forward.

**Audit Requirements**
Opening float, recorded takings, closing cash, and any variance must be reconstructable for the day.

**Related Workflows**
**WF-01** (opening float), **WF-03** (reconciliation), **WF-02** (closing).

**Lifecycle End**
Ends at day close (`Reconciled` or `Variance-Flagged`) — one business day; the day's record is retained.

---

## G. Compliance & Establishment

### E26 · Licence

**Purpose**
The authorisation, in the Pharmacist's name, permitting the premises to dispense — the foundation of lawful operation. *(Domain §3.1 Licence.)*

**Creation**
Comes into existence when granted by the regulatory authority in the Pharmacist's name.

**Initial State**
`Valid`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Valid : licence granted
    Valid --> Valid : renewed on cycle
    Valid --> Suspended : a serious but remediable finding
    Suspended --> Valid : reinstated after remediation
    Valid --> Lapsed : not renewed in time
    Lapsed --> Valid : renewed within grace
    Valid --> Cancelled : a grave / unremediable finding
    Suspended --> Cancelled : a grave finding on re-inspection
    Lapsed --> Cancelled : not restored
    Cancelled --> [*] : record retained
```

**Transition Triggers**
- **→ Valid:** the licence is granted.
- **Valid ↺ Valid:** renewed on cycle.
- **Valid → Suspended:** a serious but **remediable** inspection finding suspends it.
- **Suspended → Valid:** reinstated after remediation.
- **Valid → Lapsed:** not renewed in time.
- **Lapsed → Valid:** renewed within grace.
- **Valid/Suspended/Lapsed → Cancelled:** a **grave / unremediable** finding cancels it (distinct from a suspendable one by severity).

**Preconditions**
Dispensing must occur under a `Valid` licence and the registered Pharmacist's supervision (**INV-18**).

**Postconditions**
On `Suspended`, `Lapsed`, or `Cancelled`, lawful operation ceases (the Pharmacy cannot dispense).

**Invalid Transitions**
- `Cancelled → Valid`: a cancelled licence is not revived (a new grant is a new Licence).
- Dispensing under a non-`Valid` licence (**INV-18**).

**Business Rules**
**INV-18** (dispensing under the registered pharmacist bound to the licence); Licence aggregate (§5); personal, non-transferable accountability (Domain: Pharmacist).

**Recovery States**
`Suspended → Valid` (reinstated); `Lapsed → Valid` (renewed within grace). `Cancelled` is terminal.

**Audit Requirements**
Licence validity, renewals, and the holder's name must be current and displayed/producible (WF-35); its loss ends lawful operation.

**Related Workflows**
**WF-35** (examined at inspection); governs all dispensing workflows via **INV-18**.

**Lifecycle End**
Ends at `Cancelled` (lawful operation ends); the licence record is retained. A lapsed or suspended licence may recover; a cancelled one is terminal.

---

### E27 · Inspection

**Purpose**
External verification of compliance by the Drug Inspector, producing findings. *(Domain §3.5 Inspection.)*

**Creation**
Comes into existence when a Drug Inspector steps in, unannounced.

**Initial State**
`Commenced`.

**State Diagram**
```mermaid
stateDiagram-v2
    [*] --> Commenced : inspector arrives & identifies himself (WF-35)
    Commenced --> InProgress : records / storage / cold-chain / expiry examined
    InProgress --> Concluded : findings produced
    Concluded --> [*] : findings persist
```

**Transition Triggers**
- **→ Commenced:** the inspector arrives and identifies himself.
- **Commenced → In-Progress:** registers, invoices, prescriptions, storage, cold chain, and expiry are examined.
- **In-Progress → Concluded:** findings are produced (none / warning / suspension / cancellation).

**Preconditions**
The shop must be continuously "ready to be seen" — records filed, register current, expiry segregated, cold chain checked, licences displayed (WF-35).

**Postconditions**
Findings persist; a serious finding may act on the Licence (E26 → Suspended/Cancelled).

**Invalid Transitions**
- `Concluded → Commenced`: a concluded inspection is not reopened; a new visit is a new Inspection.

**Business Rules**
**INV-2 / INV-21 / INV-22** (registers/prescriptions/invoices producible), **INV-4 / INV-5** (expiry), **INV-8** (cold chain), **INV-18** (supervision/licence), **INV-10** (stock-vs-record); Inspection entity.

**Recovery States**
None — an inspection runs forward to `Concluded`; remediation of a finding happens afterward (e.g., Licence reinstatement, E26).

**Audit Requirements**
The occasion and its findings persist; every compliance record (registers, retained prescriptions, invoices, disposal evidence) must be producible on demand.

**Related Workflows**
**WF-35** (the visit); draws on **WF-02 / WF-19 / WF-23 / WF-24 / WF-27 / WF-37** readiness.

**Lifecycle End**
Ends at `Concluded`; the findings persist and may drive Licence transitions.

---

## Appendix R — Reference & Near-Entities

These entities have minimal or *part-of* lifecycles. They are specified concisely — full 13-section treatment would be padding, so each states purpose, states, the governing rule, and links. This is honest scoping, not omission.

### R.1 Reference / Actor entities (long-lived; essentially `Active ⇄ Inactive`)

- **Pharmacy** — the licensed establishment. States: `Operating` → `Suspended` (if the Licence is Suspended/Lapsed, E26) → `Operating` (on reinstatement) → `Closed` *(terminal)*. Its operation depends on a `Valid` Licence (**INV-18**). Created at licensing; ends when the licence is `Cancelled` and the establishment closes. Related: **WF-01 / WF-02** (opens/closes daily), **WF-35** (inspected).
- **Pharmacist** — the accountable registered professional. States: `Registered/Supervising` → `Not-Supervising` *(terminal for this establishment)*. Accountability is personal and non-transferable (Domain Pharmacist; **INV-18**). No commercial lifecycle; bound to the establishment while holding/supervising the Licence.
- **Molecule** — the clinical substance. State: `Reference` (effectively permanent, no transitions). Underpins substitution equivalence (**INV-17**) and duplication safety. Never disappears.
- **Manufacturer** — the producer. States: `Active ⇄ Inactive`. Long-lived reference; origin of MRP/batches/schemes and — with the authority — recalls. Related: E02 Scheme, E05 Recall.
- **Prescriber** — external author of Prescriptions. States: `Active ⇄ Inactive`. External actor; consultable on ambiguity (**CON-7**). No pharmacy-internal lifecycle.
- **Medical Representative** — a Manufacturer's promoter / scheme conveyor. States: `Active ⇄ Inactive`. External contact; conveys Schemes (E02) via **WF-09**.
- **Shelf Location** — where a holding sits. States: `In-Use ⇄ Vacant`. A persistent physical place whose knowledge lives in the (tacit) Stock Map; supports FEFO / look-alike separation (**INV-9 / CON-4**). Related: E04, **WF-16 / WF-18**.
- **Cold Store** — custody of cold-chain Products. States: `In-Range` → `Excursion` (out of range) → `In-Range` (restored). A persistent facility whose integrity determines dispensability (**INV-8**); an `Excursion` renders its contents non-dispensable (E04 `Segregated`, **WF-36**). Persists while the facility exists.

### R.2 Near-entities (part-of an aggregate root; no independent lifecycle)

- **Invoice Line** — part of **Purchase Invoice (E08)**. Follows the invoice's lifecycle; binds a Product + BatchLot + quantity + rate + tax. No standalone states.
- **Sale Line** — part of **Sale (E18)**. Follows the Sale's lifecycle; binds a Product + BatchLot + quantity + unit price (≤ MRP-at-batch, **INV-3**). No standalone states.
- **Return Line** — part of **Return Consignment (E12)**. Follows the consignment's lifecycle; binds a BatchLot + quantity + purchase reference + expected credit. No standalone states.

---

## Cross-entity lifecycle patterns

Three patterns recur across the library and keep it deterministic and domain-faithful:

1. **Retained record (records outlive their commercial life).** Many "terminal" states are `Retained` — a Sale settled, a BatchLot depleted, an Invoice paid, a register entry made. The *commercial* life ends but the *record persists* under statutory retention (**INV-21**, **INV-22**, register retention). *Lifecycle End* always distinguishes the two.
2. **Non-dispensable → Segregate → Dispose/Return.** Expired, recalled, and cold-chain-excursed stock never returns to `Saleable` (**INV-4 / INV-5 / INV-8 / INV-20**); it is segregated, then either returned to a distributor (E12) or disposed (WF-37). This is the single lawful exit for dead stock.
3. **Reversal, not deletion.** A Sale is never deleted; it is reversed (partially or fully) by a **Customer Return (E21)** under **CON-10**. A statutory register entry (E20) is never edited or back-dated. Corrections to received goods flow through **Discrepancy (E10)** / **Return Consignment (E12)**, not by un-accepting a Goods Receipt.

---

*End of Entity State Machine Library. This document specifies only the **business lifecycles** of RxPharma's entities — their states, legal transitions, terminal states, and recovery paths — derived from the frozen Domain Design and frozen Workflow Library. It contains no UI, APIs, databases, implementation, or workflow procedure. Every state, transition, and rule reference traces to the frozen artifacts or the cited research; where a requested item is not a Domain entity (Expiry Case, Barcode, Inventory Adjustment) or a cited input is unavailable (Product Philosophy, Design Principles, Problem Catalogue), that is recorded rather than invented.*

