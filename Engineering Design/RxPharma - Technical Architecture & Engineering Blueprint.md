# RxPharma — Technical Architecture & Engineering Blueprint

**Phase 10 · The Engineering Bible for RxPharma v1.0**

**Status:** Canonical engineering specification. Implementation-ready. This document tells independent engineers *how* to build RxPharma without ambiguity. It **engineers** the frozen product; it does **not** redesign it.

**Discipline:** Architecture, data, state, APIs, offline, events, modules, roadmap, testing, risk, done-ness. Every engineering choice is justified against a frozen artifact. Where a choice is contested, an **ADR** is raised (Appendix A) — never a change to the product.

**Sources of truth (frozen, only):** Living as Pharmacist (Ch1–23) · Ethnographic Extraction (Ch1–23) · Product Philosophy (PB‑1…22, Laws I–X) · Design Principles (DP‑1…20, NN‑1…15) · Problem Catalogue (PRB‑001…110) · Domain Design (entities, INV/CON/POL, Contexts A–I) · Workflow Library (WF‑01…37) · Entity State Machine Library (E01…E27) · Information Architecture (W1…W11, U1…U3, Standing Awareness) · UX Flows · ADRs.

**Traceability convention:** every component cites the artifact it serves — `WF‑*` workflow, `E*` entity/state, `INV/CON/POL‑*` rule, `PB‑*`/`Law *` belief, `W*`/`U*` workspace/capability, `PRB‑*` problem dissolved.

---

## 0. Engineering North Star

Three sentences govern every decision below.

1. **The product is the integrity layer, not the cash register** (PB‑1, Law I). The architecture's spine is **traceability + reconciliation + safety**; commerce hangs off that spine. When integrity and speed conflict, integrity wins and the cost is repaid in disasters avoided.
2. **The pharmacist is the last checkpoint; the software is the second reader** (PB‑2, Law II). No irreversible safety, clinical, money, or trust action is ever taken without the human. The system **proposes, verifies, remembers**; the human **disposes**.
3. **Truth is reconciliation, not storage** (PB‑4, Law IV). There is no single stored "true number." The system records the five truths (physical, recorded, regulatory, monetary, clinical), treats **drift as normal**, surfaces divergence as a defect to resolve, and treats the **shelf as arbiter**.

These force four hard architectural commitments, defended throughout:

- **Offline‑first, local‑first.** The shop runs through power cuts and dead links; the network is an optional courier, never a dependency (DP‑offline, PRB power/connectivity). → ADR‑002.
- **Append‑only, event‑sourced audit core.** Carefulness must leave a receipt (PB‑3, Law III); records are retained and immutable (E‑library retention note; INV‑21/22). → ADR‑003.
- **Human‑in‑the‑loop at every safety boundary.** OCR, substitution, recall, cold‑chain, batch selection all *propose*; the pharmacist confirms (PB‑2/PB‑19, NN‑2). 
- **Hardware is abstracted behind ports.** Scanners, printers, OCR, WhatsApp, and a *future robot arm* are replaceable adapters; the domain never speaks to a device directly.

---

## SECTION 1 — System Architecture

### 1.1 Shape: an offline‑first desktop application built as a modular monolith

RxPharma v1.0 is a **single desktop application** that owns a **local database** and talks to **local hardware**, with an **optional cloud** used only for backup, multi‑terminal sync, and the WhatsApp courier. It is a **modular monolith**: the bounded contexts of the Domain become in‑process modules communicating over a **local event bus**, not network microservices. This is deliberate — a pharmacy is one accountable premises under one pharmacist (DC‑11); distributing it across services would add failure modes with no domain benefit (ADR‑001).

**Chosen stack (ADR‑001, ADR‑002, ADR‑003):**

| Layer | Technology | Why (frozen justification) |
|---|---|---|
| Shell | **Tauri 2** (Rust core + web UI) | Small footprint & low RAM for modest Indian shop PCs; native OS access for hardware from Rust; strict security model. Electron is the documented fallback (ADR‑001). |
| UI | **TypeScript + the frozen design system** (the V2 prototype's HTML/CSS/vanilla component kit, hardened into typed components) | Reuse the already‑validated UX; no redesign (Law: preserve UX). |
| Domain core | **Rust** (pure, deterministic crates per bounded context) | Determinism matches the E‑library's deterministic state machines; testable without a UI or DB. |
| Local store | **SQLite (WAL mode)** + an **append‑only event log** | Embedded, transactional, offline, battle‑tested; WAL gives crash safety. → ADR‑003. |
| Sync | **Outbox + Hybrid Logical Clocks (HLC)** to an optional cloud relay | Ordering without trusting wall clocks (shop clocks drift, PB‑4). → ADR‑005. |
| Background work | **Rust async workers** on a local scheduler | Expiry sweeps, cold‑chain polling, reminders, sync — all must run offline. |

### 1.2 Component diagram

```mermaid
flowchart TB
    subgraph UI["UI Layer — TypeScript (frozen design system)"]
        WS["11 Workspaces W1–W11"]
        UC["Universal capabilities U1 Find · U2 Provenance · U3 Park"]
        SA["Standing Awareness (peripheral vision)"]
    end

    subgraph CORE["Application Core — Rust (modular monolith)"]
        BUS["Local Event Bus (in‑process)"]
        subgraph MODS["Bounded Modules (Section 2)"]
            RCV[Receiving]:::m
            INV["Inventory & Batch"]:::m
            BILL["Billing & Dispense"]:::m
            PAY[Payments]:::m
            CUST["Customer & Udhar"]:::m
            DIST["Distributor & Procurement"]:::m
            COMP["Compliance & Readiness"]:::m
            RPT[Reporting]:::m
            SRCH[Search]:::m
            NOTIF[Notifications]:::m
        end
        APPSVC["Command/Query Bus (CQRS, Section 5)"]
    end

    subgraph DATA["Local Persistence — SQLite (WAL)"]
        EVT["event_store (append‑only, immutable)"]
        PROJ["Read Models / Projections"]
        OUTBOX["outbox + sync_state"]
    end

    subgraph HAL["Hardware Abstraction Layer — Rust ports"]
        BAR["Barcode subsystem"]
        OCR["OCR subsystem"]
        PRN["Printer subsystem"]
        COLD["Cold‑chain sensor port"]
        ROBOT["Future robot‑arm port (no‑op default)"]
    end

    subgraph EDGE["Optional Cloud (never required)"]
        RELAY["Sync relay / backup"]
        WA["WhatsApp Cloud API courier"]
    end

    UI <--> APPSVC
    APPSVC --> MODS
    MODS <--> BUS
    MODS --> EVT
    EVT --> PROJ
    PROJ --> APPSVC
    MODS --> OUTBOX
    NOTIF --> SA
    HAL <--> MODS
    OUTBOX -. when online .-> RELAY
    NOTIF -. when online .-> WA
    COLD --> INV

    classDef m fill:#e8f2ee,stroke:#2f6b58;
```

### 1.3 Component responsibilities

- **Desktop application (Tauri shell).** Hosts the web UI in a secure webview, exposes the **Command/Query bus** to the UI as typed IPC commands (Section 5), owns the process lifecycle, and supervises background workers and the HAL. It is the only process; there is no server to be "down."
- **Local database (SQLite, WAL).** The **only** system of record on the premises. Holds the append‑only `event_store` (truth of what happened) and the **projections** (fast read models the workspaces query). WAL + synchronous=NORMAL gives crash durability without punishing throughput. → Section 3, ADR‑003.
- **Sync engine.** Reads the `outbox`, ships events to the optional cloud relay when a link exists, pulls peer events, and merges them by **HLC order** into the local event log; projections are rebuilt idempotently. Most aggregates are single‑terminal and serialized, so true conflicts are rare and bounded (Section 6). Sync is **never** on the critical path of serving a customer.
- **Background workers.** Deterministic async jobs: **expiry sweep** (Saleable→ShortDated→Expired per INV‑13/E03), **cold‑chain poll** (excursion detection, WF‑36), **reminder scheduler** (udhar/refill/delivery, dignity‑gated), **sync loop**, **readiness receipt** builder (W1/W9), **backup snapshotter**. All survive offline; all resume after crash by replay.
- **Barcode subsystem (HAL port).** Two adapters behind one `BarcodeReader` port: (a) **HID keyboard‑wedge** (the common cheap scanner appears as a keyboard) and (b) **camera decode** (`rxing`/ZXing) for worn strips. Resolves a scan to a **Product identity + MRP‑at‑batch**; a **loose/cut strip that has lost batch identity is flagged, not guessed** (Domain "Loose/Cutting"; INV batch‑identity). WF‑15 applies labels; U1 consumes scans.
- **OCR subsystem (HAL port).** Ingests distributor **Purchase Invoices** (PDF/image/Excel) offline via Tesseract (+ optional cloud OCR when online), maps to a **draft** Purchase Invoice + Invoice Lines + BatchLots. **Every OCR result is a proposal the pharmacist verifies** at receiving (WF‑10/11/13, PB‑2). Low confidence → human field, never silent acceptance.
- **Printer subsystem (HAL port).** Three profiles behind one `DocumentPrinter` port: **thermal ESC/POS** (customer Bill), **label printer TSPL/ZPL** (barcode + MRP labels, WF‑15), and **A4/PDF** (GST invoice, register extracts, reports, readiness receipts). Printing is a *by‑product*, queued and re‑printable; a printer being down never blocks a Sale (NN‑3).
- **WhatsApp integration (cloud courier).** Sends **delivery updates, refill nudges, and dignified private udhar reminders** via WhatsApp Cloud API — **opt‑in, queued offline, one‑to‑one, never a public dunning** (W7 dignity, PB‑16, Ch17). A customer **without a phone** is handled honestly ("remind in person") — the courier is skipped, not faked (Ch15, the V2 `ranga` case).
- **Notification engine.** Subscribes to domain events and continuously derives the **Standing Awareness** layer (cold chain, promises, dues in/out, burning fuses, open statutory duties, parked tasks). It **ranks by consequence** and is **quiet until a fact becomes actionable** (IA Part 6, PB‑10/PB‑18, DP‑4). It is the software analogue of the pharmacist's peripheral vision.
- **Reporting.** Read‑only projections and queries: **day‑book**, GST outputs, scheduled register extract, expiry/return ledger, receivables (udhar) and payables (distributor), scheme margin. Reports are reconstructions of retained events, so they are always defensible (PB‑3, PB‑14).
- **Hardware abstraction (HAL).** A thin Rust layer of **ports (traits)** with swappable **adapters**. The domain emits intents (e.g., `PrintBill`, `PickBatch`) and consumes device events; it never imports a driver. This is what makes hardware variety survivable (Section 11) and the robot arm a drop‑in.
- **Future robot‑arm interface.** A `DispenseActuator` port with a **no‑op default adapter** in v1.0. Batch selection already emits a `BatchPickRequested` intent (from FEFO + the pharmacist's confirmed choice); a future arm subscribes to it and reports `BatchPicked`/`PickFailed`. Because dispensing is event‑driven and human‑confirmed, adding the arm changes **no** domain code (PB‑2 preserved: the arm actuates a decision the pharmacist already made).

### 1.4 The reconciliation spine (why this shape)

Every module writes **facts** to the append‑only log; projections are **opinions** derived from facts and re‑derivable at will. Reconciliation services (Inventory drift, cash tally, udhar shadow‑ledger, distributor statement) compare a projection against a **second source** (the shelf, the drawer, the counterparty) and raise a **Discrepancy/Drift** the human resolves. This is PB‑4 rendered in silicon: the system never claims one settled truth; it makes drift **visible and resolvable**.

---

## SECTION 2 — Bounded Services (in‑process modules)

Each module owns a slice of the Domain (Contexts A–I), owns its entities' write‑side, publishes/consumes events on the local bus, and degrades gracefully offline. "Service" here = a compile‑time module boundary, not a network service (ADR‑001).

> **Legend** — *Owned entities* cite E‑numbers; *Events* cite Section 7; *Failure/Offline* state the contract when a dependency or the network is absent.

### 2.1 Receiving (Context: Procurement & Returns — receipt half)
- **Responsibilities:** Turn an arriving consignment into verified truth — import the Invoice (OCR), open a Goods Receipt, verify batch/expiry/MRP/quantity, raise Discrepancies, capture expected Credit Notes, accept goods, and hand BatchLots to Inventory (WF‑10…14).
- **Owned entities:** Purchase Invoice (E08), Goods Receipt (E09), Discrepancy (E10), Invoice Line.
- **Public interface (commands):** `receiving.importInvoice`, `receiving.openReceipt`, `receiving.verifyLine`, `receiving.raiseDiscrepancy`, `receiving.expectCreditNote`, `receiving.acceptGoods`. Queries: `receiving.getOpenReceipts`, `receiving.getDiscrepancies`.
- **Depends on:** OCR port; Inventory (to create BatchLots); Distributor (statement/credit‑note linkage).
- **Publishes:** `InvoiceImported`, `GoodsReceiptOpened`, `BatchLotReceived`, `DiscrepancyRaised`, `CreditNoteExpected`, `GoodsAccepted`.
- **Consumes:** `CreditNoteReceived` (closes the discrepancy loop), `PurchaseOrderPlaced` (to verify against order).
- **Failure behaviour:** OCR failure → manual entry path; partial receipt is a first‑class state (accept what came, keep the shortfall open as a Discrepancy — the V2 "raise claim stays in the chain", O‑8/BL‑8).
- **Offline behaviour:** Fully offline. OCR runs locally (Tesseract). Nothing about receiving needs a network.

### 2.2 Inventory & Batch Integrity (Context: Inventory & Batch — **Core**)
- **Responsibilities:** Hold per‑BatchLot truth — quantity, condition, location, expiry, cold‑chain, saleability; enforce FEFO placement; run expiry lifecycle; execute recall/excursion segregation; reconcile recorded vs physical (INV‑4/5/8/9/13/14/20; E03/E04/E05).
- **Owned entities:** BatchLot (E03), Inventory Holding (E04), Recall (E05), Shelf Location, Cold Store readings.
- **Public interface:** `inventory.place`, `inventory.label`, `inventory.adjust`, `inventory.reconcile`, `inventory.segregate`, `recall.issue`, `recall.computeExposure`, `recall.withdraw`. Queries: `inventory.findSaleableBatch(FEFO)`, `inventory.getHolding`, `inventory.getExpiring`, `recall.getBuyers`.
- **Depends on:** Cold‑chain sensor port; Search (indexing); Compliance (recall directives).
- **Publishes:** `BatchMarkedSaleable`, `BatchShortDated`, `BatchExpired`, `BatchSegregated`, `InventoryAdjusted`, `StockReconciled`, `ExcursionDetected`, `ColdChainDispositioned`, `RecallIssued`, `BatchRecalled`, `RecallWithdrawn`.
- **Consumes:** `BatchLotReceived` (create holdings), `SaleSettled` (decrement — the first "knot"), `ReturnDispatched`, `CustomerReturnAccepted`.
- **Failure behaviour:** If a sensor is silent, cold‑chain shows **honest "no overnight record"** (never a fabricated OK — W1). Recall withdrawal is **batch‑scoped** and idempotent (O‑4/BL‑4).
- **Offline behaviour:** Fully offline; the shelf is the arbiter regardless of link.

### 2.3 Billing & Dispense (Context: Dispensing & Commerce — **Core**)
- **Responsibilities:** Run **the Counter spine** — identify → clear for safety → select batch → counsel → record → settle (W2). Owns the four knots on settle: **stock, cash, tax, traceability** (Ch16, PB‑1). Proposes substitutions (never swaps), opens/closes the scheduled register, parks/resumes, prices at/under MRP.
- **Owned entities:** Dispense (E17), Sale/Bill (E18), Sale Line, Scheduled Register Entry (E20), Customer Return (E21).
- **Public interface:** `sale.start`, `sale.addLine`, `sale.proposeSubstitute`, `sale.confirmSubstitute`, `sale.selectBatch`, `sale.counsel`, `sale.park`, `sale.resume`, `sale.settle{cash|upi|udhar}`, `sale.void`, `return.accept`. Queries: `sale.getActive`, `sale.getParked`, `register.getOpenEntries`.
- **Depends on:** Inventory (FEFO batch, decrement), Customer/Udhar (settle to book), Search (U1 identify), Compliance (register), Printer (Bill), Payments (UPI intent).
- **Publishes:** `SaleStarted`, `LineAdded`, `SafetyCheckRaised`, `SubstitutionProposed/Confirmed`, `BatchSelected`, `CounselGiven`, `ScheduledRegisterEntryOpened/Closed`, `SaleParked/Resumed`, `SaleSettled`, `BillPrinted`, `SaleVoided`.
- **Consumes:** `BatchRecalled`/`BatchSegregated` (block a line referencing withdrawn stock), `PriceCeilingChanged`.
- **Failure behaviour:** A crash mid‑sale loses nothing — the active cart and parked carts are events (Section 4 recovery). Settlement is a **single transaction**: all four knots commit or none (O‑1/BL‑1).
- **Offline behaviour:** Fully offline including cash/udhar. **UPI** requires the customer's own app + bank rails; RxPharma records the *claimed* method and reconciles at close — it does not gate the sale on a network (PB‑1: care before till).

### 2.4 Payments (distributor side) (Context: Procurement — money half)
- **Responsibilities:** Track what the pharmacy **owes** distributors — schedule payments, record them, apply Credit Notes to the payable (the "true net"), reconcile distributor statements (WF‑06/17; Udhar‑vs‑Distributor‑Credit distinction).
- **Owned entities:** Payment (E19), Credit Note (E11, application side), Distributor statement view.
- **Public interface:** `payments.schedule`, `payments.record`, `payments.applyCreditNote`, `payments.reconcileStatement`. Queries: `payments.getDue`, `payments.getTrueNet(distributor)`.
- **Publishes:** `PaymentScheduled`, `PaymentRecorded`, `CreditNoteReceived`, `CreditNoteApplied`, `DistributorStatementReconciled`.
- **Consumes:** `CreditNoteExpected` (from Receiving — seeds the chase, O‑5/BL‑5), `GoodsAccepted`.
- **Failure/Offline:** Fully offline; a recorded payment is a local fact synced later.

### 2.5 Customer & Udhar (Context: Customer Credit + Patient Relationship)
- **Responsibilities:** Hold Customer/Patient identity **without conflating them** (Domain hard rule), the Regimen and refill rhythm, and the **Udhar** receivable with dignity; drive private reminders (W7, Ch14/15/17).
- **Owned entities:** Customer (E16), Patient (E15), Regimen (E14), Credit Account/Udhar (E23), Credit Entry (E24).
- **Public interface:** `customer.upsert`, `patient.link`, `udhar.extend`, `udhar.record`, `udhar.remind`, `udhar.settle`, `udhar.markBadDebt`. Queries: `udhar.getReceivables(ageing)`, `patient.getRegimen`, `patient.getAdherence`.
- **Publishes:** `UdharExtended`, `UdharReminded`, `UdharSettled`, `BadDebtMarked`, `CustomerUpserted`.
- **Consumes:** `SaleSettled{udhar}` (adds to the book — the balance moves on the customer's ledger, O‑1/BL‑1).
- **Failure/Offline:** Fully offline. A **no‑phone** customer is first‑class: reminders route to "in person," the WhatsApp courier is skipped honestly (Ch15).

### 2.6 Distributor & Procurement (Context: Procurement — ordering half)
- **Responsibilities:** Order composition, scheme evaluation (landed cost vs expiry risk, CON‑5), distributor master, expected‑vs‑received (W4; WF‑07/08/09).
- **Owned entities:** Distributor (E06), Purchase Order (E07), Scheme (E02).
- **Public interface:** `order.compose`, `order.place`, `scheme.evaluate`, `scheme.accept/decline`. Queries: `order.getIncoming`, `distributor.getMaster`.
- **Publishes:** `PurchaseOrderPlaced`, `SchemeEvaluated`, `SchemeAccepted/Declined`.
- **Consumes:** `BatchShortDated`/`BatchExpired`/`SaleSettled` (demand signal for reorder — the "running out" list).
- **Failure/Offline:** Order **composition** is offline; **transmission** to the distributor (portal/email) queues until online.

### 2.7 Compliance & Readiness (Context: Regulatory — **Core duty**)
- **Responsibilities:** Make the defensible record a **by‑product**: scheduled register, retained prescriptions, batch traceability, cold‑chain defensibility, licence status, recall handling, and **inspector "produce on demand"** (W9; WF‑22/23/24/35/36; INV‑21/22, DC‑11).
- **Owned entities:** Retained Prescription (E13 side), Licence (E26), Inspection (E27), Readiness Receipt (derived), Recall handling (with Inventory).
- **Public interface:** `compliance.produce(kind)`, `readiness.buildReceipt`, `licence.checkStatus`, `recall.trace`. Queries: `compliance.getRegister`, `compliance.getRetainedRx`, `readiness.status`.
- **Publishes:** `ReadinessReceiptFiled`, `InspectionRecordProduced`, `LicenceStatusChecked`, `RecallExposureComputed`.
- **Consumes:** everything relevant (register from Billing, cold‑chain from Inventory, invoices from Receiving) — it is a **read‑mostly** producer over retained events.
- **Failure/Offline:** Fully offline — the whole point is that proof is **already on hand** without a search or a network (NN‑3). Produce operations are **read‑only** (O‑3/BL‑3).

### 2.8 Reporting
- **Responsibilities:** Day‑book, GST, receivables/payables, expiry, scheme margin, adherence — all as **re‑derivable projections** over the event log.
- **Interface:** query‑only (`report.*`). **Publishes:** none. **Consumes:** all (via projections).
- **Failure/Offline:** Fully offline; reports are reconstructions, never a separate ledger.

### 2.9 Search (Universal capability U1/U2)
- **Responsibilities:** Resolve a **name, scanned strip, or spoken fragment** into an object and answer in one breath (do I have it, where, which batch/how fresh, lawful price, for whom last, from which distributor); and the **provenance pivot** (U2). Includes **brand↔salt** knowledge so an un‑stocked brand proposes a same‑salt equivalent (O‑6/BL‑6, Ch13/19).
- **Interface:** `search.resolve(q)`, `search.provenance(batch)`. **Publishes:** none. **Consumes:** projection updates to maintain the index.
- **Failure/Offline:** Fully offline; the index is local. Substitution is a **proposal**, never an auto‑swap (PB‑19).

### 2.10 Notifications (Standing Awareness)
- **Responsibilities:** Maintain the ever‑present peripheral layer; escalate **only** when a fact turns actionable; rank by consequence; drive the WhatsApp courier when (and only when) appropriate (IA Part 6).
- **Interface:** `notifications.getAwareness()`, subscribes to the bus. **Publishes:** `AwarenessChanged`. **Consumes:** all domain events.
- **Failure/Offline:** In‑app awareness is fully offline; WhatsApp delivery queues until online.

---

## SECTION 3 — Database Design

### 3.1 Strategy: event‑sourced core + projections (ADR‑003)

Two tiers in one SQLite file:

1. **`event_store`** — the **append‑only, immutable** truth of everything that happened. No `UPDATE`, no `DELETE`. This is the audit spine (PB‑3, INV‑21/22 retention).
2. **Projections** — mutable read models rebuilt from events, tuned for the workspaces' queries. A corrupt or lost projection is **recoverable by replay**; only the event log is precious.

**Audit fields on every projection row:** `created_at`, `created_by`, `updated_at`, `updated_by`, `source_event_id`, `hlc` (hybrid logical clock), `version`. **Soft delete:** projections use `voided_at`/`voided_reason` (never hard delete audit‑relevant rows). **The event log is never soft‑deleted — it is immutable.**

### 3.2 The event store (immutable, append‑only)

```sql
CREATE TABLE event_store (
  event_id      TEXT PRIMARY KEY,        -- UUIDv7 (time‑ordered)
  aggregate     TEXT NOT NULL,           -- 'Sale','BatchLot','Recall',...
  aggregate_id  TEXT NOT NULL,
  seq           INTEGER NOT NULL,        -- per‑aggregate sequence (optimistic concurrency)
  type          TEXT NOT NULL,           -- 'SaleSettled', etc. (Section 7)
  payload       TEXT NOT NULL,           -- JSON, schema‑versioned
  schema_ver    INTEGER NOT NULL DEFAULT 1,
  hlc           TEXT NOT NULL,           -- hybrid logical clock (Section 6)
  wall_time     TEXT NOT NULL,           -- device local time, for display honesty
  actor         TEXT NOT NULL,           -- pharmacist/user id (DC‑11 accountability)
  device_id     TEXT NOT NULL,
  correlation   TEXT,                    -- command/idempotency key
  causation     TEXT,                    -- event that caused this
  checksum      TEXT NOT NULL,           -- SHA‑256 of payload (corruption detection)
  UNIQUE(aggregate, aggregate_id, seq)
);
CREATE INDEX ix_evt_aggregate ON event_store(aggregate, aggregate_id, seq);
CREATE INDEX ix_evt_type      ON event_store(type);
CREATE INDEX ix_evt_hlc       ON event_store(hlc);
```

*Immutability is enforced by a trigger that raises on `UPDATE`/`DELETE`, and by the sync layer treating the table as append‑merge only.*

### 3.3 Projection tables (the read models)

Grouped by Domain context; every table carries the standard audit fields (§3.1). Representative core tables:

**Catalogue & Inventory**
- `products` (PK `product_id`; `brand`,`molecule_id`,`strength`,`form`,`pack`,`schedule_class`; UNIQUE identity = brand+strength+form+pack; `status` E01).
- `molecules` (PK `molecule_id`; anchors substitution & duplication safety, INV‑17).
- `brand_salt_map` (PK `brand`; `molecule_id`, `stocked BOOLEAN`) — the U1 brand↔salt knowledge (O‑6).
- `batchlots` (PK `batch_id`; FK `product_id`; `batch_no`,`mfg`,`exp`,`mrp`; `status` E03: received/saleable/short_dated/expired/segregated/recalled/return_prepared/returned/disposed/depleted; FK `source_invoice_id` for traceability). Indexes on `(product_id, exp)` for FEFO, `(status)`, `(exp)`.
- `inventory_holdings` (PK `holding_id`; FK `batch_id`, `location_id`; `qty`,`condition`, `saleable BOOLEAN`; E04). Index `(batch_id)`, `(location_id)`.
- `shelf_locations`, `cold_store_readings` (append‑only sensor log; `taken_at`,`temp_c`,`in_range`).
- `recalls` (PK `recall_id`; `batch_id`,`issuer`,`issued_at`,`status`,`withdrawn_at`); `recall_exposure` (recall_id × sale_id × patient — the **full buyer list**, O‑12/BL‑12).

**Procurement & Returns**
- `distributors`, `purchase_orders`, `purchase_invoices` (**immutable once accepted**), `invoice_lines`, `goods_receipts`, `discrepancies` (`kind`,`qty`,`status`,`expected_cn`), `credit_notes` (`amount`,`status` E11), `return_consignments` (E12), `schemes` (E02).

**Clinical & People**
- `patients` (E15 — clinical identity), `customers` (E16 — payment/presence; **never merged with patients**), `regimens` (E14), `prescriptions` (E13; `retained BOOLEAN`, INV‑21).

**Commerce, Credit & Cash**
- `sales` (**immutable**; PK `sale_id`; `customer_id`,`patient_id`,`method`,`total`,`scheduled BOOLEAN`,`time`; E18), `sale_lines` (`batch_id`,`qty`,`price`,`mrp`; price ≤ mrp CHECK, INV‑14).
- `payments` (E19), `scheduled_register` (**append‑only**, INV‑1/2; `patient`,`drug`,`qty`,`prescriber`,`date`,`sale_id`), `customer_returns` (E21), `deliveries` (E22; `proxy_handover`).
- `credit_accounts` (udhar; `customer_id`,`balance`,`oldest_days`), `credit_entries` (append‑only ledger; `delta`,`reason`,`sale_id`).
- `cash_reconciliations` (E25; `date`,`float_expected`,`float_counted`,`takings`,`variance`).

**Compliance & Establishment**
- `licences` (E26), `inspections` (E27), `readiness_receipts` (`date`,`cold_ok`,`float_ok`,`duties`), `users` (pharmacist/staff; roles & the accountable name).

**Infrastructure**
- `outbox` (`event_id`,`status`,`attempts`,`next_at`), `sync_state` (`peer`,`last_hlc`,`cursor`), `projection_checkpoints` (`projection`,`last_event_id`), `command_log` (idempotency: `correlation` UNIQUE → dedupe replays).

### 3.4 Constraints, immutability, history, traceability

- **Immutable records:** `sales`, `sale_lines`, `scheduled_register`, `purchase_invoices`, `credit_entries`, `cold_store_readings`, and the whole `event_store` are **insert‑only**. A correction is a **new compensating event** (e.g., `SaleVoided` + a fresh sale), never an in‑place edit — this is how a pharmacy's paper world already works (Ch16) and how audit stays honest.
- **Soft delete:** only for genuinely mutable master data (a mistyped customer) via `voided_at`; the originating events remain.
- **Constraints:** `CHECK(price <= mrp)` (INV‑14); FK integrity across batch→invoice (the O‑17 dangling‑reference class is prevented at the DB level, not just the UI); `UNIQUE` product identity; register entry required when `sales.scheduled = 1` (INV‑1/2, enforced in the settle transaction).
- **History & traceability:** any object answers "where did this come from / who touched it" by folding its aggregate's events (U2). Retention follows the E‑library: commercial life may end while the **record persists**.
- **Indexes** are chosen for the actual hot queries: FEFO batch pick, `search.resolve`, ageing receivables, expiring lots, open register entries, due payments.

---

## SECTION 4 — State Management

State lives at four levels; each maps to a frozen source and a recovery story.

### 4.1 Application state
- **Session/UI state** (current workspace, open overlays, focus) lives in the UI, is disposable, and is re‑derived from the route on reload (the V2 hash router already proves this).
- **Standing Awareness** is a *projection*, not UI state — it survives reload and crash because it is rebuilt from events.

### 4.2 Workflow state (the Counter spine & interruption model)
- The Counter (W2) is a **state machine over the spine**: `Identify → Clear → SelectBatch → Counsel → Record → Settle`. Each step's completion reveals the next (IA W2). 
- **Park/Resume (U3):** the **active cart** and every **parked cart** are persisted as events (`SaleStarted`,`LineAdded`,`SaleParked`,`SaleResumed`). A half‑done thought survives four interruptions and a power cut, and can be resumed **by another hand** (PB‑5, NN‑8). This is exactly the V2 `counter.active`/`counter.parked` model, promoted from memory to the event log.

### 4.3 Entity state (the E‑library, enforced in the domain core)
Each aggregate implements its E‑machine as a **deterministic** Rust type; illegal transitions are unrepresentable. Load‑bearing machines:

- **BatchLot (E03):** `Received → Saleable → {ShortDated → ReturnPrepared → Returned | Depleted | Expired → Disposed} | Recalled → {Returned|Disposed}`; `→ Segregated` on excursion. Rules INV‑4/5/9/13/14/20, CON‑9. **No return from Expired/Recalled to Saleable** (guarded).
- **Sale (E18):** `Drafting → (Parked ⇄ Active) → Settled(cash|upi|udhar) → Retained`; `→ Voided` via compensation. Settle is the **atomic four‑knots** transaction.
- **Payment (E19):** `Scheduled → Recorded → Reconciled`; Credit Notes apply against the payable.
- **Recall (E05):** `Issued → ExposureComputed → Withdrawn(batch‑scoped) → {Returned|Disposed}` (O‑4).
- **Cold chain (E04 holding + readings):** `Intact ⇄ Excursion → Dispositioned(Held|Disposed) → Resolved`; **open is gated** until resolved (O‑2/W1).
- **Credit Account/Udhar (E23):** `Active` with an append‑only entry ledger; `→ BadDebt` on write‑off.
- **Daily Cash Reconciliation (E25):** `Opened(float) → Trading → Counted → Reconciled(variance) → Closed`.

### 4.4 Background jobs
Deterministic, idempotent, replay‑safe: expiry sweep, cold‑chain poll, reminder scheduler, sync loop, backup snapshot, readiness builder. Each records its **checkpoint** (`projection_checkpoints`/`sync_state`) so a restart resumes, never repeats.

### 4.5 Recovery after crash (the pharmacist is the only backup — so the software must not be)
1. **WAL + synchronous=NORMAL:** the last committed transaction is durable; a crash rolls back only the in‑flight one.
2. **Command idempotency:** the UI re‑issues the interrupted command with its original `correlation` key; `command_log` dedupes, so a retried settle **cannot double‑charge** or double‑decrement (Section 5).
3. **Projection rebuild:** on startup, projections fast‑forward from their checkpoint; a suspected‑corrupt projection is dropped and **fully replayed** from `event_store`.
4. **Cart recovery:** active/parked carts reappear exactly as left (they are events), fulfilling "no undo, no lost draft" (IA 1.4).
5. **Integrity check:** startup verifies `checksum` on a sampled tail of the event log and the latest backup snapshot's hash; a mismatch raises a **loud** readiness failure rather than trading on corrupt data (PB‑4 honesty).

---

## SECTION 5 — API Contracts (local IPC, CQRS)

Even though everything is local, the UI↔core boundary is a **strict, versioned contract** (Tauri IPC commands). **Commands** mutate via the domain and return the resulting facts; **Queries** read projections. Every command is a **transaction** and is **idempotent** by `correlation` key.

### 5.1 Envelope (all commands)
```jsonc
// Request
{ "command": "sale.settle",
  "correlation": "c_01J...",          // client‑generated; idempotency key
  "actor": "pharmacist:priya",         // accountable name (DC‑11)
  "device": "counter‑1",
  "payload": { "saleId": "S‑2047", "method": "udhar" } }

// Response (success)
{ "ok": true,
  "events": ["SaleSettled","ScheduledRegisterEntryClosed","UdharExtended"],
  "result": { "billId": "S‑2047", "total": 61, "udharBalance": 1301 },
  "hlc": "…" }

// Response (rejected — a rule, not a crash)
{ "ok": false, "error": {
    "code": "PRICE_ABOVE_MRP",           // machine code
    "rule": "INV‑14",                    // frozen rule cited
    "message": "Price exceeds batch MRP; cap applied.",
    "recoverable": true } }
```

### 5.2 Representative contracts

| Command | Validation | Errors (code · rule) | Permissions | Transaction / Idempotency |
|---|---|---|---|---|
| `sale.settle` | sale has ≥1 line; each price ≤ batch MRP; scheduled ⇒ register entry present | `NOTHING_TO_SETTLE`, `PRICE_ABOVE_MRP·INV‑14`, `REGISTER_REQUIRED·INV‑1` | Pharmacist | **Atomic four knots** (stock↓, sale, register, udhar) commit together; dedupe by `correlation` |
| `sale.confirmSubstitute` | proposed equiv shares molecule/strength/form (INV‑17); human confirmed | `NOT_EQUIVALENT·INV‑17` | Pharmacist | single event `SubstitutionConfirmed` |
| `inventory.findSaleableBatch` (query) | product exists | — | any staff | FEFO order; excludes segregated/recalled/expired |
| `recall.withdraw` | recall exists; batch‑scoped | `RECALL_NOT_FOUND` | Pharmacist | idempotent; only the named batch → `withdrawn` |
| `coldchain.disposition` | excursion open | `NO_EXCURSION` | Pharmacist | sets Held/Disposed; unblocks W1 open |
| `receiving.raiseDiscrepancy` | open receipt | `RECEIPT_CLOSED` | staff | stays in chain; seeds expected CN |
| `payments.record` | distributor, amount > 0 | `INVALID_AMOUNT` | Pharmacist | applies CN to true‑net |
| `udhar.settle` | account exists | `NO_ACCOUNT` | Pharmacist | append credit entry; dignity‑safe |
| `compliance.produce` (query) | kind ∈ allowed | `UNKNOWN_ARTIFACT` | Pharmacist | **read‑only** |

### 5.3 Cross‑cutting rules
- **Validation** happens in the domain core (Rust), not the UI — the UI's checks are courtesy, the core's are law. A rejected command names the **frozen rule** it enforces, so violations are explainable, not mysterious.
- **Permissions** center on the **accountable pharmacist** (DC‑11); staff may do mechanical steps but safety‑bearing settles/dispositions/withdrawals require the pharmacist role.
- **Idempotency** is universal: replays (crash, double‑click, sync) collapse via `correlation`. This is what makes crash‑recovery safe (Section 4.5).
- **Transactions** map one command → one SQLite transaction wrapping event append + projection update + outbox enqueue (a local **transactional outbox**), so a fact is never published without being persisted.

---

## SECTION 6 — Offline‑first Architecture

**Premise (non‑negotiable):** the shop is fully operable with **no network, indefinitely**. Sync is a background convenience for **backup and multi‑terminal** shops (Law: offline‑first; Ch2 power cuts).

### 6.1 Storage
- All writes go to **local SQLite** inside one transaction (event + projection + outbox). Nothing waits on a server. The database file lives on local disk with **WAL** for crash safety and a rolling **encrypted backup snapshot** (hourly + on close).

### 6.2 How sync works (when a link exists)
- A **transactional outbox** holds every event. The sync loop ships outbox events to the cloud **relay**, pulls peer events, and **append‑merges** them into `event_store` in **HLC order**; affected projections are rebuilt idempotently from their checkpoint. The relay is dumb storage‑and‑forward; **all domain logic stays on the device** (so a shop with one PC needs no cloud at all).

### 6.3 Conflict resolution
- **Most aggregates are single‑writer** (one counter serializes its own sales; a batch is touched by one terminal at a time), so conflicts are **rare by construction**.
- **Immutable aggregates never conflict** — two devices each *append* sales/register/invoice events; merging is a union, not a fight.
- **For genuinely shared mutable projections** (e.g., a batch's on‑hand quantity edited on two terminals), resolution is **deterministic**: events apply in **HLC order**; quantity is derived by **folding deltas** (not overwriting a scalar), so concurrent decrements **both** count — the shelf remains the arbiter and a reconciliation Drift is raised if the fold disagrees with a physical count (PB‑4).
- **Last‑Writer‑Wins** is used **only** for non‑critical master fields (a customer's spelling), never for money, stock, or the register.

### 6.4 Clock handling
- **Hybrid Logical Clocks** order events causally **without trusting wall clocks** (shop PCs drift, Ch2). Each event carries both `hlc` (for ordering) and `wall_time` (for honest display — "recorded at 10:42 on counter‑1"). The system **never** presents a device clock as authoritative truth.

### 6.5 Versioning
- **Event schemas** are versioned (`schema_ver`); upcasters migrate old events on read, so the append‑only log is never rewritten. **Projections** are versioned and rebuildable. **App** and **DB** migrations are forward‑only with a verified backup gate before each.

### 6.6 Crash recovery & queue processing
- Covered in 4.5. The outbox is **at‑least‑once** with idempotent consumers; the relay dedupes by `event_id`. A poisoned event is quarantined with a loud alert rather than blocking the queue.

---

## SECTION 7 — Event Architecture

The event log is the product's memory. Events are **past‑tense facts**; commands are requests that may be rejected. Below, the domain events grouped by publisher, with principal subscribers.

### 7.1 Catalogue of domain events

| Event | Publisher | Principal subscribers |
|---|---|---|
| `PurchaseOrderPlaced`, `SchemeEvaluated`, `SchemeAccepted/Declined` | Distributor | Receiving, Notifications, Reporting |
| `InvoiceImported`, `GoodsReceiptOpened`, `BatchLotReceived`, `DiscrepancyRaised`, `CreditNoteExpected`, `GoodsAccepted` | Receiving | Inventory, Payments, Compliance, Notifications |
| `BatchMarkedSaleable`, `BatchShortDated`, `BatchExpired`, `BatchSegregated`, `InventoryAdjusted`, `StockReconciled` | Inventory | Search, Notifications, Reporting, Compliance |
| `ExcursionDetected`, `ColdChainDispositioned`, `ColdChainConfirmedIntact` | Inventory (cold‑chain) | Compliance, Notifications, Billing (block affected lots), W1 Opening |
| `RecallIssued`, `RecallExposureComputed`, `BatchRecalled`, `RecallWithdrawn` | Inventory/Compliance | Billing (block), Notifications, Reporting |
| `SaleStarted`, `LineAdded`, `SafetyCheckRaised`, `SubstitutionProposed/Confirmed`, `BatchSelected`, `CounselGiven`, `SaleParked/Resumed` | Billing | Notifications, Reporting, Robot‑arm port (on `BatchSelected`→`BatchPickRequested`) |
| `ScheduledRegisterEntryOpened/Closed` | Billing/Compliance | Compliance (register), Notifications (open‑duty) |
| `SaleSettled`, `BillPrinted`, `SaleVoided` | Billing | Inventory (stock↓), Customer/Udhar, Payments/Cash, Reporting, Printer |
| `CustomerReturnAccepted`, `ExpiryReturnPrepared`, `ReturnDispatched`, `ReturnAccepted` | Billing/Inventory | Inventory, Payments, Reporting |
| `PaymentScheduled`, `PaymentRecorded`, `CreditNoteReceived`, `CreditNoteApplied`, `DistributorStatementReconciled` | Payments | Distributor, Notifications, Reporting |
| `UdharExtended`, `UdharReminded`, `UdharSettled`, `BadDebtMarked` | Customer/Udhar | Notifications (WhatsApp courier), Reporting |
| `FloatSet`, `CashCounted`, `DayReconciled`, `ShopOpened`, `DayClosed` | Cash/Compliance | Compliance (readiness), Reporting, Notifications |
| `DeliveryScheduled`, `DeliveryDispatched`, `ProxyHandoverRecorded`, `DeliverySettled` | Billing/Delivery | Notifications (WhatsApp), Customer, Reporting |
| `ReadinessReceiptFiled`, `InspectionRecordProduced`, `LicenceStatusChecked` | Compliance | Reporting, Notifications |
| `AwarenessChanged` | Notifications | UI Standing Awareness |

### 7.2 Guarantees
- **Ordering:** per‑aggregate `seq` (strict) + global `hlc` (causal). 
- **Delivery:** in‑process bus is synchronous within a transaction's commit; cross‑device is at‑least‑once with idempotent handlers.
- **Causation/correlation:** every event carries `causation` (the event/command that produced it) and `correlation` (the originating command), so any consequence is traceable to its cause (U2, PB‑7).

---

## SECTION 8 — Module Breakdown (engineering view)

Mapping Domain contexts → IA workspaces → engineering modules → hardware ports.

| Module | Serves workspaces | Owns (entities) | Hardware ports |
|---|---|---|---|
| **Receiving** | W3 | E08, E09, E10 | OCR, Barcode, Printer(label) |
| **Inventory & Batch** | W1, W3, W6, W9 | E03, E04, E05 | Cold‑chain sensor, Barcode |
| **Billing & Dispense** | W2, W8 | E17, E18, E20, E21 | Printer(bill), Barcode, Robot‑arm(future) |
| **Payments** | W5 | E19, E11 | — |
| **Customer & Udhar** | W2, W7 | E15, E16, E14, E23, E24 | WhatsApp |
| **Distributor & Procurement** | W4 | E06, E07, E02 | — |
| **Compliance & Readiness** | W1, W9, W10 | E13(retention), E26, E27 | Printer(A4) |
| **Reporting** | W11 | — (read models) | Printer(A4) |
| **Search** | U1, U2 (all) | brand↔salt index | Barcode |
| **Notifications** | Standing Awareness (all) | — | WhatsApp |
| **OCR / Barcode / Printing / Hardware / Administration** | cross‑cutting | — | all ports |

**Administration** (cross‑cutting): users & the accountable pharmacist, licence master, device registry, backup/restore, sync settings, printer/scanner setup. It is deliberately thin — a pharmacy is not an enterprise.

**Module dependency rule:** modules depend **inward** on the domain core and communicate **outward** only via events; no module imports another module's tables. This keeps the monolith modular and a future extraction (if ever needed) mechanical (ADR‑001).

---

## SECTION 9 — Engineering Roadmap

Milestones are sliced so each **delivers whole user value**, is **independently testable**, and contains **no half‑built workflow** (a partial WF is a bug, not a milestone). Each milestone ships the complete workspace(s) it names.

- **M0 · Foundations.** Tauri shell; SQLite + `event_store` + projection framework; command/query bus with idempotency; HLC; HAL **port traits with stub adapters**; the frozen design system ported to typed components; backup/restore; crash‑recovery harness. *Value:* a running, empty, recoverable app. *Testable:* replay, crash, migration.
- **M1 · The Counter (W2) + Find‑Anything (U1) + Park/Resume (U3).** Identify→clear→batch(FEFO)→counsel→record→settle{cash|upi|udhar}; scheduled register; substitution **proposal**; bill printing; brand↔salt search. *Value:* a safe, usable till from day one — the heart of the day. *Testable:* the four‑knots settle, register completeness, park across a crash.
- **M2 · Receiving & Inventory (W3) + Provenance (U2).** OCR invoice import (human‑verified), goods receipt, discrepancy→expected CN, BatchLot creation, labelling (barcode+MRP), FEFO placement, expiry lifecycle. *Value:* stock truth enters correctly and is traceable.
- **M3 · Opening & Closing (W1, W10) + Cash + Cold‑chain.** Cold‑chain integrity gate, opening float, readiness receipt; daily reconciliation & close. *Value:* the day has an honest start and end; opening is gated on cold‑chain (O‑2).
- **M4 · Compliance & Readiness (W9).** Recall (batch‑scoped withdraw + full buyer list), cold‑chain disposition, inspector **produce‑on‑demand** (read‑only), licence status. *Value:* "could I prove it today?" answered yes.
- **M5 · Procurement & Payments (W4, W5).** Orders, scheme evaluation, distributor payments, credit‑note application to true‑net. *Value:* buying and paying with real margins.
- **M6 · Expiry & Returns (W6).** Short‑dated detection, return‑window preparation, dispatch, disposal. *Value:* value recovery and lawful destruction.
- **M7 · Udhar & Delivery (W7, W8) + WhatsApp.** Dignified receivables & private reminders; blind delivery + proxy handover; no‑phone honesty. *Value:* community trust operations.
- **M8 · Standing Back & Reporting (W11).** Day‑book, GST, adherence, scheme margin, trends. *Value:* the pharmacist sees weeks, not just today.
- **M9 · Sync & multi‑terminal (optional).** Cloud relay, peer merge, conflict/drift surfacing. *Value:* backup + a second counter, without changing single‑PC behaviour.

**Sequencing rationale:** M1 first because the Counter is where the shop lives and where the trust‑breakers were (O‑1). Each later milestone feeds the Standing Awareness that M1 already renders, so value compounds without rework.

---

## SECTION 10 — Testing Strategy

Testing mirrors the risk hierarchy: **safety and integrity are tested hardest**.

- **Unit tests** — the domain core rules as pure Rust: INV‑4/5/9/13/14/17/20, CON‑5/9, price≤MRP, FEFO ordering, batch‑scoped recall, deterministic state transitions (illegal transitions must not compile or must return typed rejections).
- **Integration tests** — module + SQLite: the transactional four‑knots settle commits atomically; projection rebuild equals live projection; outbox enqueues exactly once.
- **Workflow tests** — each WF‑01…37 end‑to‑end against the command/query bus, asserting the E‑library transitions fire in order.
- **Pharmacist scenario tests** — the **think‑aloud scripts** from validation become executable scenarios: *Crocin→Dolo proposal, settle Anjali's udhar, disposition→open, recall the Dolo batch only, raise the Pan‑D short.* These are the acceptance gate (they encode the Correction Board's O‑1…O‑18).
- **Crash tests** — kill the process at every step of settle/receive/disposition; assert no double‑charge, no lost cart, no partial four‑knots (idempotency + WAL).
- **Offline tests** — full day of trading with the network **forced off**; assert zero degradation; then reconnect and assert clean sync.
- **Recovery tests** — drop each projection and replay from `event_store`; assert byte‑identical read models; corrupt a payload checksum and assert a **loud** readiness failure, not silent bad data.
- **Performance tests** — on a **modest 4 GB Windows PC** (the target): `search.resolve` p95 < 100 ms; `sale.settle` p95 < 200 ms; cold start < 3 s; projection replay of 1M events < 60 s.
- **Compliance tests** — register completeness for every scheduled sale; retained‑Rx producibility; recall trace reaches every buyer; cold‑chain excursion is provable; MRP ceiling never breached.
- **Regression tests** — the O‑17 dangling‑reference class (FK integrity), the O‑18 KPI‑vs‑ledger reconciliation, and every fixed backlog item become permanent regression fixtures.

**Coverage gates:** domain core ≥ 95% line + branch; every INV/CON rule has a named test; every WF has a green end‑to‑end.

---

## SECTION 11 — Engineering Risks & Mitigations

| Risk | Where it bites | Mitigation |
|---|---|---|
| **Complexity of event sourcing** | Whole core | Confine event sourcing to **audit‑critical** aggregates; simple master data stays plain CRUD. Strong scaffolding in M0; upcasters for schema drift. (ADR‑003 records the trade.) |
| **Performance on modest hardware** | Search, settle, replay | SQLite WAL + targeted indexes; projections keep reads O(1)‑ish; snapshot projections so replay is bounded; perf budgets in CI (Section 10). |
| **Concurrency / double‑settle** | Billing, multi‑terminal | Single‑writer per aggregate + per‑aggregate `seq` optimistic concurrency + command idempotency; fold‑based quantities not scalar overwrites. |
| **Offline correctness** | Everything | Offline is the **default** path, not a mode; every module has an offline contract (Section 2); CI runs the suite network‑off. |
| **Data corruption / power loss** | Local DB | WAL + `synchronous=NORMAL`; per‑event checksums; hourly encrypted backups + on‑close; startup integrity check with loud failure. |
| **Hardware variety** (scanners/printers) | HAL | Ports + adapters; ship with ESC/POS + HID‑wedge defaults that cover the cheap common devices; capability probe on setup; graceful "print later" queue. |
| **OCR accuracy** on distributor invoices | Receiving | OCR is a **proposal**; low‑confidence fields force human entry; a **verify gate** before goods are accepted (PB‑2). Never silently trust a parse. |
| **Barcode / loose‑strip identity loss** | Inventory, Counter | A cut/loose unit that has lost batch identity is **flagged, not guessed** (Domain rule); the system asks rather than fabricates a batch. |
| **Sync clock drift / conflicts** | Multi‑terminal | HLC ordering; immutable aggregates merge by union; deltas fold; LWW only for trivial fields; drift surfaced for human reconciliation. |
| **Printing failures** | Bill/label/report | Non‑blocking, queued, re‑printable; a Sale never depends on a printer (NN‑3). |
| **Scope creep / redesign pressure** | The product itself | The hardest rule: any pressure to change Domain/Workflow/Entity/IA/UX/terminology → **raise an ADR**, do not edit the frozen artifact (Engineering Rules). |

---

## SECTION 12 — Definition of Done (per module)

A module is **Done** only when **all** of the following are true (no partial credit):

1. **Implemented** — all its commands/queries (Section 5) and its E‑library state machine behave exactly as the frozen artifacts specify; illegal transitions are impossible.
2. **Tested** — unit + integration + its WF end‑to‑end tests green; domain‑core coverage ≥ 95%; every INV/CON rule it touches has a named test.
3. **Workflow‑validated** — the relevant pharmacist scenario tests (the think‑aloud scripts / Correction‑Board observations) pass against the real command bus.
4. **Offline‑validated** — the full module suite passes with the network forced off; its offline contract (Section 2) holds.
5. **Performance‑validated** — meets the Section 10 budgets on the target 4 GB Windows PC.
6. **Compliance‑validated** — produces its defensible records as a by‑product, retained and producible without a search; no MRP/register/recall rule can be violated through it.
7. **Regression‑free** — adds its fixtures to the permanent suite; the full regression run (including O‑17 FK integrity and O‑18 reconciliation) is green.
8. **Recoverable** — crash mid‑command leaves no partial state; its projections replay byte‑identically from `event_store`.

**System‑level Done (v1.0 release gate):** Trust Breakers = 0 · every WF green end‑to‑end · offline day passes · crash/replay clean · compliance suite green · perf budgets met · no frozen artifact modified without an ADR.

---

## Appendix A — Architecture Decision Records (engineering only; the product is untouched)

> ADRs record **engineering** choices. None modifies Domain, Workflow, Entities, IA, UX, business rules, or terminology. Where the product made something hard, the ADR absorbed the difficulty **instead of** changing the product.

- **ADR‑001 · Modular monolith over microservices.** *Context:* one accountable premises, offline‑first. *Decision:* single desktop process; bounded contexts as in‑process modules over a local bus. *Consequences:* fewer failure modes, simple deploy; a future extraction is mechanical thanks to the inward‑dependency + events rule.
- **ADR‑002 · Tauri (Rust core + web UI) over Electron.** *Context:* modest Indian shop hardware; native hardware access; reuse the validated web UX. *Decision:* Tauri 2. *Consequences:* small footprint, strong security; Electron remains the documented fallback if a required native integration is unavailable on Tauri.
- **ADR‑003 · Event‑sourced audit core + SQLite projections.** *Context:* PB‑3 (carefulness leaves a receipt), INV‑21/22 retention, PB‑4 reconciliation. *Decision:* append‑only `event_store` as truth; projections as re‑derivable read models. *Consequences:* perfect traceability & recovery; extra complexity, confined to audit‑critical aggregates.
- **ADR‑004 · Human‑in‑the‑loop for OCR, substitution, recall, cold‑chain, batch.** *Context:* PB‑2/PB‑19, NN‑2. *Decision:* these subsystems **propose**; the pharmacist confirms; nothing irreversible is automatic. *Consequences:* slightly more taps, vastly more trust; the robot arm actuates only human‑confirmed decisions.
- **ADR‑005 · Hybrid Logical Clocks + transactional outbox for sync.** *Context:* drifting shop clocks (PB‑4), offline‑first, optional multi‑terminal. *Decision:* HLC ordering, append‑merge, fold‑based quantities, LWW only for trivial fields. *Consequences:* deterministic merges without a central clock; conflicts are rare and surfaced as human‑resolvable drift.
- **ADR‑006 · Robot‑arm as a no‑op HAL port in v1.0.** *Context:* future automation must not perturb the frozen dispensing model. *Decision:* `DispenseActuator` port consuming `BatchPickRequested`; default adapter does nothing. *Consequences:* the arm is a drop‑in adapter later; zero domain change.

## Appendix B — Engineering Rules (standing)

You **may** improve performance, scalability, maintainability, code quality, architecture, testing, and reliability freely. You may **never** modify Domain, Workflow, Entities, Information Architecture, UX, business rules, or terminology **without raising an ADR**. If implementation becomes difficult, **produce an ADR — never a redesign**. The pharmacist's behaviour always outranks engineering convenience.

## Appendix C — Traceability Matrix (spine)

| Frozen anchor | Engineered by |
|---|---|
| Law I / PB‑1 integrity layer | Event‑sourced audit core (ADR‑003); reconciliation services |
| Law II / PB‑2 last checkpoint | Human‑in‑the‑loop (ADR‑004); commands propose, human confirms |
| Law III / PB‑3 receipt | `event_store` immutability; compliance produce‑on‑demand |
| Law IV / PB‑4 reconciliation | Fold‑based quantities; drift surfacing; HLC honesty (ADR‑005) |
| Offline‑first | SQLite‑local, outbox sync, network‑off CI (ADR‑002/005) |
| W1…W11 / U1…U3 | Modules §2 / §8; Counter spine §4.2; Standing Awareness §2.10 |
| E01…E27 machines | Domain‑core state types §4.3; projections §3.3 |
| INV/CON/POL rules | Domain validation §5.3; unit tests §10 |
| WF‑01…37 | Workflow tests §10; roadmap slices §9 |
| Correction Board O‑1…O‑18 | Pharmacist scenario + regression fixtures §10 |

---

*End of Blueprint. This document is the Engineering Bible for RxPharma v1.0. Build from it; when reality resists, write an ADR — never redesign the product.*
