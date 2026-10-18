# RxPharma — Database & Persistence Specification

**Phase 17 · Physical Data Architecture**

**Status:** Canonical. The permanent persistence architecture for RxPharma v1.0. It faithfully implements the frozen Product Philosophy, Domain Design, Entity State Machines, Module Specifications, and API Contract. **Specification only — no SQL, no ORM, no code.**

**Grounded in (frozen):** [Repository Design](../Engineering%20Design/RxPharma%20-%20Repository%20Design%20Specification.md) (event store trait in kernel, SQLite in `adapters/persistence`, per‑context namespacing §21.10) · [API Contract](../API%20Contracts/RxPharma%20-%20API%20&%20Contract%20Specification.md) (§3 serialization, §6 event metadata, §9 transactions, §11.4 DTOs) · [Blueprint §3](../Engineering%20Design/RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) · [Standards §21/§13](../Engineering%20Design/RxPharma%20-%20Engineering%20Standards%20Manual.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md) 005/006/007/010/013/014/022/023 · [Entity State Machine Library](../State%20Machine%20Design/RxPharma%20-%20Entity%20State%20Machine%20Library.md) (E01–E27) · [Module Specifications](../Module%20Specifications/RxPharma%20-%2000%20Index%20&%20Conventions.md).

---

## 1. Purpose & Principles

The persistence layer serves the product's spine — **integrity, traceability, and reconciliation** — not merely storage (Law I, PB‑1/PB‑4). It upholds:

- **Offline‑first (ADR‑001):** a single local embedded store is the authoritative system of record; the network is never on the write path.
- **Event‑sourced truth (ADR‑006/007):** an **append‑only event store** is the source of truth; **projections** are derived, rebuildable read models. Corrections are **compensating events**, never in‑place edits of audit records.
- **ACID (ADR‑005):** one command = one SQLite transaction (event append + projection update + outbox enqueue), all‑or‑nothing.
- **Auditability & traceability (PB‑3, INV‑21/22):** every consequential act leaves an immutable, checksummed receipt; any object folds to its full history.
- **Reconciliation (PB‑4):** quantities/balances are **folds over events**, never overwritten scalars; drift is surfaced, never hidden.
- **Recoverability (ADR‑023):** encrypted snapshots + per‑event checksums + a loud integrity gate.
- **Scalability:** projections + snapshots keep reads flat as history grows; optional multi‑terminal sync (ADR‑012).

---

## 2. Persistence Topology

**Single embedded store — SQLite in WAL mode (ADR‑005),** owned exclusively by the `adapters/persistence` crate (Repository Design §9). The domain speaks only the `EventStore`/repository **ports** (kernel); no `core/*` crate issues SQL (Standards §21.1).

Three tiers in one database file:

| Tier | Content | Mutability | Owner |
|---|---|---|---|
| **Event Store** (§4) | append‑only `sys_event_store` — the truth of everything that happened | **insert‑only** | kernel port / persistence adapter |
| **Projections** (§5, §7) | per‑context read models derived from events | rebuildable; audit‑critical ones insert‑only | each context (logically) via the adapter |
| **Infrastructure** (§6) | outbox, sync_state, command_log, checkpoints, backups, sessions, config, devices | mutable operational | Administration / kernel |

**Namespacing (Standards §21.2, Repository Design §21.10):** every projection table carries a **context prefix** — `rcv_` Receiving · `inv_` Inventory · `bil_` Billing · `cust_` Customers · `dist_` Distributor · `pay_` Payments · `cmp_` Compliance · `adm_` Administration; kernel/infra use `sys_`. **A context writes only its own prefix and never reads another context's tables** (enforced by lint + review). Read‑side modules (Search, Reporting, Notifications) build **their own** prefixed projections (`srch_`, `rpt_`, `ntf_`) from consumed events.

```mermaid
flowchart TB
  CMD["Command (one tx)"] --> EVT["sys_event_store (append‑only truth)"]
  EVT --> PROJ["Context projections (rcv_/inv_/bil_/…)"]
  EVT --> OUT["sys_outbox"]
  PROJ --> READ["Queries (read‑only, snapshot)"]
  OUT -. optional .-> RELAY["Sync relay (egress)"]
  EVT --> SNAP["Encrypted backups + checksums"]
```

---

## 3. Global Conventions

### 3.1 Canonical data types (conceptual; API Contract §3)
| Concept | Storage type | Notes |
|---|---|---|
| System id (`event_id`, `correlation`, `session_id`) | TEXT | UUIDv7 (time‑ordered) |
| Domain id (`sale_id`, `batch_id`) | TEXT | human‑meaningful allowed (`S‑2047`) |
| Money / MRP / price | INTEGER | **paise** (minor units); never float |
| Quantity | INTEGER | ≥ 0 |
| Business date (expiry, due) | TEXT | ISO‑8601 `YYYY‑MM‑DD` |
| Timestamp (`wall_time`) | TEXT | ISO‑8601 + offset — **display only** |
| Order key (`hlc`) | TEXT | canonical `millis.counter.node` (ADR‑013) |
| Enum | TEXT | lower `snake_case` |
| Boolean | INTEGER | 0/1 |
| Event payload | TEXT | validated, schema‑versioned JSON |
| Checksum | TEXT | `sha256:…` |
| Phone | TEXT NULL | **null = verified no‑phone** (null‑vs‑absent, O‑16) |

### 3.2 Standard audit fields (every projection row)
`created_at`, `created_by` (actor), `updated_at`, `updated_by`, `source_event_id` (last applying event), `hlc`, `version` (row version for optimistic concurrency). Soft‑deletable master data adds `voided_at`, `voided_reason`.

### 3.3 Immutability & soft delete
- **Insert‑only (never UPDATE/DELETE):** `sys_event_store`, `bil_sales`, `bil_sale_lines`, `cmp_scheduled_register`, `rcv_purchase_invoices`, `cust_credit_entries`, `inv_cold_store_readings`, and every audit event. A DB trigger raises on UPDATE/DELETE; corrections are compensating events (ADR‑007).
- **Soft delete** (`voided_at`) — only trivial mutable master data (a mistyped customer/product). The originating events always remain.
- **No hard delete** of audit‑relevant rows, ever.

### 3.4 Retention (INV‑21/22, statutory)
Retained prescriptions, purchase invoices, the scheduled register, sales, cold‑chain logs, and the whole event store are retained for **≥ the statutory minimum** (configurable, default 5 years) and are never pruned below it; §15 governs archival.

---

## 4. The Event Store (write model · source of truth)

**`sys_event_store`** — the append‑only spine (ADR‑006/007; API Contract §6).

| Column | Type | Notes |
|---|---|---|
| `event_id` | TEXT PK | UUIDv7 |
| `aggregate` | TEXT | e.g., `Sale`,`BatchLot`,`Recall` |
| `aggregate_id` | TEXT | the aggregate instance |
| `seq` | INTEGER | per‑aggregate, strictly increasing |
| `type` | TEXT | event type (past‑tense) |
| `schema_ver` | INTEGER | per‑type; upcast on read (§11) |
| `payload` | TEXT (JSON) | event data |
| `hlc` | TEXT | causal order |
| `wall_time` | TEXT | display only |
| `actor` | TEXT | accountable identity (session‑bound) |
| `device` | TEXT | origin device |
| `correlation` | TEXT | originating command |
| `causation` | TEXT | causing event/command |
| `checksum` | TEXT | SHA‑256 of payload |

**Keys/constraints:** PK `event_id`; **UNIQUE `(aggregate, aggregate_id, seq)`** (optimistic concurrency & gap detection). **Indexes:** `(aggregate, aggregate_id, seq)` (aggregate fold), `(type)`, `(hlc)` (merge/order), `(correlation)` (idempotency lookup). **Access:** append‑only via the `EventStore` port; read by projectors and replay. **Transaction:** an event is appended in the same tx as its projection + outbox row (§10). **Partition:** logical by `aggregate` (physical single file; §15 archival by age). **Retention:** permanent (statutory).

---

## 5. Projection Framework (read models)

Projections are **opinions derived from facts** (PB‑4) — rebuildable at will. Each projector consumes events and writes **only its own context's** tables. A projection lost or suspected corrupt is **dropped and replayed** from `sys_event_store` (§13.5).

- **`sys_projection_checkpoints`** — `projection` (name), `last_event_id`, `hlc`, `version`. Lets a projector fast‑forward on startup rather than full‑replay.
- **Snapshots (§15):** long aggregates (BatchLot quantity, udhar balance, distributor true‑net) keep periodic fold snapshots so replay/read is bounded (Standards §25 memory).
- **Write rule:** a projection row is written **only inside its projector**, from a committed event (Standards §13.2). No command writes a projection directly.

---

## 6. Infrastructure Tables (`sys_` / `adm_`)

| Table | Purpose | Key columns | Mutability |
|---|---|---|---|
| `sys_command_log` | idempotency dedupe (ADR‑009) | `correlation` PK, `result_ref`, `hlc` | insert‑only |
| `sys_outbox` | transactional outbox for sync (ADR‑012) | `event_id`, `status`, `attempts`, `next_at` | mutable status |
| `sys_sync_state` | per‑peer sync cursor | `peer`, `last_hlc`, `cursor` | mutable |
| `sys_projection_checkpoints` | projector fast‑forward | `projection`, `last_event_id`, `hlc` | mutable |
| `sys_backups` | snapshot register (ADR‑023) | `taken_at`, `hash`, `status`, `path_ref` | mutable |
| `adm_users` | accountable users & roles (DC‑11) | `user_id` PK, `name`, `role`, `status` | soft‑delete |
| `adm_credentials` | credential reference (secret in keychain, ADR‑022) | `user_id` FK, `kdf_ref` | mutable |
| `adm_sessions` | authenticated sessions (API §8.3) | `session_id` PK, `user_id`, `actor`, `role`, `opened_at`, `expires_at`, `closed_at` | mutable; **device‑local, not synced** |
| `adm_devices` | device registry (HAL) | `device_id`, `port`, `adapter`, `status`, `caps` | mutable |
| `adm_config` | layered per‑device config | `key` PK, `value`, `scope` | mutable |

*Secrets are never stored in tables — only in the OS keychain (ADR‑022); `adm_credentials`/`adm_config` hold references, not secrets.*

---

## 7. Per‑Aggregate Persistence

> Each block gives the frozen 18 facets. Where a facet is the global default (§3), it reads "per §3". **History/Audit** is always: *every state transition is an event in `sys_event_store`; the table is a derived projection.* **Access** is always: *reads via the owning context's queries; writes only via its projector (§5).* **Relationships** are **intra‑context FK constraints only**; a reference that crosses a context prefix is a **soft reference (by‑value id) validated by the domain from events — never an enforced cross‑context FK** (Repository Design §21.10; merge‑safe under ADR‑014 replay/sync).

### 7.1 Receiving — `core/receiving` (E08, E09, E10)
- **E08 · Purchase Invoice** — *Owner:* Receiving. **Tables:** `rcv_purchase_invoices` (**insert‑only**), `rcv_invoice_lines` (**insert‑only**). **Columns:** invoice(`invoice_id` PK, `dist_id`, `date`, `amount:paise`, `status`, `source`); line(`line_id` PK, `invoice_id` FK, `med_id`, `qty`, `batch_no`, `rate:paise`, `mrp:paise`). **FK (intra‑context):** `invoice_id→rcv_purchase_invoices`. **Soft ref:** `dist_id` (→ Distributor, by value). **Unique:** `(dist_id, invoice_no)`. **Indexes:** `(dist_id)`, `(status)`, `(date)`; line `(invoice_id)`, `(med_id)`. **Constraints:** `rate,mrp,amount ≥ 0`. **Soft‑delete:** none (immutable statutory record). **Retention:** ≥ 5y (INV‑22). **Lifecycle:** Imported(draft)→Verified→Accepted. **Partition/Archival:** by year (§15).
- **E09 · Goods Receipt** — **Table:** `rcv_goods_receipts` (`receipt_id` PK, `invoice_id` FK, `status`). **Indexes:** `(status)`,`(invoice_id)`. **Lifecycle:** Opened→Verifying→Accepted[/WithDiscrepancy].
- **E10 · Discrepancy** — **Table:** `rcv_discrepancies` (`disc_id` PK, `receipt_id` FK, `kind`, `qty`, `status`, `expected_cn_id?`). **Indexes:** `(status)`,`(receipt_id)`. **Lifecycle:** Raised→CreditNoteExpected→Resolved (resolution shared with Payments via events).
- **Search:** invoices searchable by `dist_id`/`date` (own index). **Sync:** all synced by event.

### 7.2 Inventory — `core/inventory` (E01, E03, E04, E05, E12 + reference)
- **E01 · Product (catalogue)** — **Table:** `inv_products` (`product_id` PK, `brand`, `molecule_id`, `strength`, `form`, `pack`, `schedule`, `status`). **Unique:** `(brand,strength,form,pack)` (identity). **FK:** `molecule_id→inv_molecules`. **Indexes:** `(molecule_id)`,`(status)`. **Soft‑delete:** `voided_at` (mistyped identity). **Lifecycle:** Active⇄Dormant→Superseded. **Reference tables:** `inv_molecules`(`molecule_id` PK,`name`), `inv_manufacturers`, `inv_prescribers` — owned here as catalogue/reference data; consumed by Search via events.
- **E03 · BatchLot** — **Table:** `inv_batchlots` (`batch_id` PK, `product_id` FK, `batch_no`, `mfg:date`, `exp:date`, `mrp:paise`, `status`, `source_invoice_id`(soft ref)). **FK (intra‑context):** `product_id→inv_products`. **Soft ref:** `source_invoice_id` (→ Receiving invoice, by value) — the batch→invoice no‑dangling guarantee (O‑17) is a **domain invariant** (`BatchLotReceived` carries a verified id), not a cross‑context FK. **Unique:** `(product_id, batch_no)`. **Indexes (composite):** `(product_id, exp)` (**FEFO hot path, < 40 ms**), `(status)`, `(exp)`, `(source_invoice_id)`. **Constraints:** `mrp ≥ 0`; no `Expired/Recalled → Saleable` (guarded in domain). **Lifecycle:** Received→Saleable→{ShortDated→ReturnPrepared→Returned|Depleted|Expired→Disposed}|Recalled|Segregated. **Snapshot:** on‑hand qty folded (§5).
- **E04 · Inventory Holding** — **Table:** `inv_holdings` (`holding_id` PK, `batch_id` FK, `location_id` FK, `qty`, `condition`, `saleable:bool`). **Indexes:** `(batch_id)`,`(location_id)`,`(saleable)`. **Constraints:** `qty ≥ 0`; **qty is an event fold, not an overwritten scalar (ADR‑014)**. **Support tables:** `inv_shelf_locations`, `inv_cold_store_readings` (**insert‑only** append log: `taken_at`,`temp_c`,`in_range`; indexed `(taken_at)`).
- **E05 · Recall** — **Tables:** `inv_recalls` (`recall_id` PK, `batch_id` FK, `issuer`, `issued_at`, `status`, `withdrawn_at?`), `inv_recall_exposure` (`recall_id` FK, `sale_id`, `patient_id` — **full buyer list**, O‑12). **Indexes:** `(batch_id)`,`(status)`; exposure `(recall_id)`. **Lifecycle:** Issued→ExposureComputed→Withdrawn(batch‑scoped)→Returned/Disposed. **Consumed by** Compliance (governance) via events.
- **E12 · Return Consignment** — **Table:** `inv_return_consignments` (`consignment_id` PK, `batch_id` FK, `qty`, `status`, `credit:paise`, `dist_id`). **Indexes:** `(status)`,`(dist_id)`. **Lifecycle:** Prepared→Dispatched→Accepted (INV‑13 window).
- **Search index:** `srch_med_index` (FTS5 over product/molecule/alias — built by Search from events, §14). **Retention/Archival:** cold‑chain logs ≥ 5y; depleted batches archived by age (§15).

### 7.3 Billing & Dispense — `core/billing` (E17, E18, E20, E21, E22)
- **E18 · Sale (Bill)** — **Tables:** `bil_sales` (**insert‑only**), `bil_sale_lines` (**insert‑only**). **Columns:** sale(`sale_id` PK, `customer_id?`, `patient_id?`, `method`, `total:paise`, `scheduled:bool`, `time`); line(`line_id` PK, `sale_id` FK, `batch_id`, `qty`, `price:paise`, `mrp:paise`). **Constraints:** **`price ≤ mrp` (INV‑14, CHECK)**; `qty ≥ 0`. **FK:** `sale_id→bil_sales`; soft refs to customer/patient/batch (by id, not cross‑context join). **Indexes:** `(time)`,`(customer_id)`,`(scheduled)`; line `(sale_id)`,`(batch_id)`. **Lifecycle:** Drafting→(Parked⇄Active)→Settled→Retained; Voided via compensation. **Carts:** active/parked carts are **events**, not a mutable table (survive crash, U3).
- **E17 · Dispense** — the clinical act is persisted as events **within the Sale aggregate's stream** (`SafetyCheckRaised`, `SubstitutionConfirmed`, `BatchSelected`, `CounselGiven`) and reconstructed from it; no separate projection is required (near‑entity).
- **E20 · Scheduled Register Entry** — *aggregate owned by Billing (emits `ScheduledRegisterEntryOpened/Closed`); the statutory register table is **materialised by Compliance's projector** from those events.* **Table (Compliance‑owned):** `cmp_scheduled_register` (**insert‑only**) — Compliance writes its own `cmp_` prefix; no context writes another's table. **Columns:** `entry_id` PK, `patient`, `drug`, `qty`, `prescriber`, `date`, `sale_id`(soft ref).
- **E21 · Customer Return** — **Table:** `bil_customer_returns` (`return_id` PK, `sale_id?`, `batch_id`, `qty`, `restock:bool`, `status`). **Lifecycle:** Requested→Accepted→Restocked/Segregated.
- **E22 · Delivery** — **Table:** `bil_deliveries` (`delivery_id` PK, `customer_id`, `patient_id?`, `items`(JSON), `by_time`, `proxy_handover?`, `status`). **Indexes:** `(status)`,`(by_time)`. **Lifecycle:** Scheduled→Dispatched→(ProxyHandover|Handover)→Settled (WF‑34).
- **Settle atomicity:** the four knots are **four events** (`SaleSettled`, `StockDecremented`, `ScheduledRegisterEntryClosed`, `UdharExtended`) appended **atomically to `sys_event_store` in one transaction** (< 200 ms) — the event store is the atomic unit (all four or none). Billing writes only `bil_`/`sys_` in that tx; each other context's **own projector** then materialises its table from the committed events (§5, §10). **Retention:** sales/register ≥ 5y.

### 7.4 Customers & Udhar — `core/customer` (E14, E15, E16, E23, E24)
- **E16 · Customer** — **Table:** `cust_customers` (`customer_id` PK, `name`, `phone:TEXT NULL`(**null=no‑phone**), `is_patient:bool`, `note`). **Indexes:** `(name)`,`(phone)`. **Soft‑delete:** `voided_at`. **Never merged with Patient.**
- **E15 · Patient** — **Table:** `cust_patients` (`patient_id` PK, clinical identity). **E14 · Regimen** — `cust_regimens` (`regimen_id` PK, `patient_id` FK, items(JSON), `refill_rhythm`). **Link:** `cust_customer_patient` (`customer_id`,`patient_id`) — proxy purchases/deliveries.
- **E23 · Credit Account (Udhar)** — **Table:** `cust_credit_accounts` (`customer_id` PK, `balance:paise`, `oldest_days`). **Balance is a fold of entries (ADR‑014), snapshotted (§5).**
- **E24 · Credit Entry** — **Table:** `cust_credit_entries` (**insert‑only** ledger: `entry_id` PK, `customer_id` FK, `delta:paise`, `reason`, `sale_id?`). **Indexes:** `(customer_id)`. **Lifecycle:** account Active→BadDebt→(recover)→Active. **Retention:** ≥ 5y (financial).
- **Search/Sync:** customers searchable by name/phone (Search's own index from events).

### 7.5 Distributor & Procurement — `core/distributor` (E02, E06, E07)
- **E06 · Distributor** — `dist_distributors` (`dist_id` PK, `name`, `terms`(JSON)). **Unique:** `(name)`.
- **E07 · Purchase Order** — `dist_purchase_orders` (`order_id` PK, `dist_id` FK, `lines`(JSON), `status`). **Indexes:** `(dist_id)`,`(status)`. **Lifecycle:** Draft→Placed→(PartiallyReceived|Received)→Closed.
- **E02 · Scheme** — `dist_schemes` (`scheme_id` PK, `terms`(JSON), `status`, `expiry_risk`). **Lifecycle:** Offered→Evaluated→(Declined|Accepted)→Active→(Fulfilled|Expired).

### 7.6 Payments — `core/payments` (E11, E19)
- **E19 · Payment** — `pay_payments` (`payment_id` PK, `dist_id`(soft ref), `amount:paise`, `method`, `status`, `due:date`). **Indexes:** `(dist_id)`,`(due)`,`(status)`. **Lifecycle:** Scheduled→Recorded→Reconciled.
- **E11 · Credit Note** — `pay_credit_notes` (`cn_id` PK, `dist_id`(soft ref), `item`, `qty`, `amount:paise`, `status`, `today:bool`). **Lifecycle:** Expected→Received→Applied. **Derived:** distributor `true_net` = gross − applied CNs (**fold**, snapshotted). **Retention:** ≥ 5y.

### 7.7 Compliance & Readiness — `core/compliance` (E13, E25, E26, E27)
- **E13 · Retained Prescription** — `cmp_prescriptions` (`rx_id` PK, `patient_id`, `prescriber`, `retained:bool`, `image_ref`, `sale_id?`). **Insert‑only** retention (INV‑21). **Index:** `(sale_id)`,`(patient_id)`.
- **E20 register** (materialised here, written from Billing's settle event) — `cmp_scheduled_register` (**insert‑only**, §7.3).
- **E25 · Daily Cash Reconciliation** — `cmp_cash_reconciliations` (`date` PK, `float_expected:paise`, `float_counted:paise|null`, `takings:paise`, `variance:paise`, `status`). **Lifecycle:** Opened(float)→Trading→Counted→Reconciled→Closed.
- **E26 · Licence** — `cmp_licences` (`licence_id` PK, `number`, `valid:bool`, `renew_months`). **E27 · Inspection** — `cmp_inspections` (`inspection_id` PK, `date`, `produced`(JSON)). **Derived:** `cmp_readiness_receipts` (`date`, `cold_ok`, `float_ok`, `duties`). **Access:** produce is **read‑only** (O‑3) — folds over retained events/own projections; never reads another context's tables (C‑13). **Retention:** register/Rx/inspection ≥ 5y.

### 7.8 Administration — `core/admin` (see §6)
Owns `adm_users`, `adm_credentials`, `adm_sessions`, `adm_devices`, `adm_config`, and (with kernel) `sys_backups`. Sessions are **device‑local and not synced**; the login/logout **audit event** (`SessionOpened/Closed`) is retained in `sys_event_store` for accountability while the live token stays local.

---

## 8. Per‑Module Persistence Ownership

| Module | Owned tables (prefix) | Owned read models | Owned write model | Repository interface (port) | Persistence rules | Caching |
|---|---|---|---|---|---|---|
| Receiving | `rcv_*` | receipt/invoice/discrepancy views | invoice/receipt append | `InvoiceRepo`,`ReceiptRepo` | invoices insert‑only; FK batch→invoice | none (fresh) |
| Inventory | `inv_*` (+`srch_med_index` consumed) | batch/holding/expiry/cold/recall views | batch/holding fold | `BatchRepo`,`HoldingRepo`,`RecallRepo`,`ProductRepo`,`ReturnRepo` | qty = fold; FEFO composite index; cold log insert‑only | FEFO batch **read cache**, invalidated on stock events |
| Billing | `bil_*` | active/parked cart, sale views | sale/line insert (four knots) | `SaleRepo`,`ReturnRepo`,`DeliveryRepo` | sales/lines/register insert‑only; price ≤ MRP | none on the write path |
| Customers | `cust_*` | receivables/ageing, regimen | credit‑entry ledger | `CustomerRepo`,`UdharRepo`,`PatientRepo` | balance = fold; entries insert‑only | ageing read cache, invalidated on udhar events |
| Distributor | `dist_*` | orders, master, schemes | order/scheme | `DistributorRepo`,`OrderRepo`,`SchemeRepo` | — | distributor master cache |
| Payments | `pay_*` | dues, true‑net, pending CNs | payment/CN | `PaymentRepo`,`CreditNoteRepo` | true‑net = fold | dues cache, invalidated on payment/CN events |
| Compliance | `cmp_*` | register, readiness, licence, exposure | register/receipt/cash | `ComplianceRepo`,`CashRepo`,`LicenceRepo` | register/Rx insert‑only; produce read‑only | none (always fresh/defensible) |
| Search | `srch_*` | med/brand↔salt FTS index, provenance | own index | `SearchIndexRepo` | built from events; never reads other tables | the index **is** the cache |
| Reporting | `rpt_*` | day‑book, GST, ledgers, materialised views | own projections | `ReportRepo` | built from events; snapshots | materialised‑view cache, refreshed on events |
| Notifications | `ntf_*` | awareness, outbound queue | awareness projection | `AwarenessRepo`,`OutboxRepo` | built from events | in‑memory awareness cache |
| Administration | `adm_*`,`sys_*` | users/devices/backups/config | users/sessions/config | `UserRepo`,`SessionRepo`,`DeviceRepo`,`ConfigRepo`,`BackupRepo` | secrets in keychain; sessions local | config cache |

**Repository rule:** repositories are **ports in kernel**, implemented in `adapters/persistence`; the domain never touches SQLite (Standards §21.1). **Caching rule:** caches are read‑model projections or bounded in‑memory reads invalidated by events; **no cache is a source of truth** (Standards §25.2, PB‑4); every cache is reconstructable from events.

---

## 9. Read Models, Write Models & Repository Mapping

- **Write model:** the **event stream per aggregate** in `sys_event_store` (the only place mutations are recorded). A command loads the aggregate by folding its events (or a snapshot + tail), validates, and **appends** new events.
- **Read models:** the prefixed projection tables (§7) + the search/report/awareness projections, tuned to the API Contract's query DTOs (§11.4). Read models are **eventually** consistent only across contexts; **within** a command's transaction the writing context's own projection is updated synchronously (§10).
- **Repository mapping:** each API command (§11.1) maps to one aggregate repository method that appends events; each query (§11.2) maps to a read‑model repository method returning a DTO. The mapping is 1‑command → 1‑aggregate‑stream → N‑projections.

---

## 10. Transactions, Optimistic Locking & Conflict Resolution

- **Transaction boundary (API §9, ADR‑005):** one command = one SQLite transaction = { append event(s) → update the **writing context's own** projection(s) → enqueue outbox row(s) }. All‑or‑nothing. The **four‑knots settle** commits as **four events (`SaleSettled`, `StockDecremented`, `ScheduledRegisterEntryClosed`, `UdharExtended`) appended atomically to `sys_event_store`** — the event store is the atomic unit (all four or none, O‑1); the Inventory / Compliance / Customer projectors then materialise their own tables from the committed events.
- **Optimistic locking:** the event store's **UNIQUE `(aggregate, aggregate_id, seq)`** enforces per‑aggregate optimistic concurrency; a command carries `expectedSeq` and a mismatch → `AGGREGATE_CONFLICT` (API §8.2). Projection rows carry `version` for read‑model CAS where needed.
- **Conflict resolution (ADR‑014):** most aggregates are single‑writer (rare conflicts). Cross‑device merges apply events in **HLC order**; **quantities/balances fold** (both decrements count); immutable aggregates **union**; **LWW only for trivial master fields**. A fold that disagrees with a physical count raises a **drift** row for human reconciliation (PB‑4) — never silent loss.
- **Isolation:** WAL gives readers a consistent snapshot without blocking the writer; queries never take locks that stall the counter.

---

## 11. Migration Strategy

- **Two kinds (ADR‑010):** **event upcasters** (domain logic, owned in `core/contracts` beside event types) transform old event payloads to the current `schema_ver` **on read** — the append‑only log is never rewritten. **Schema migrations** (infrastructure, `migrations/`) evolve **projection/DB structure**, **forward‑only**, and run **only behind a verified backup** (§12).
- **Projection versioning:** a projection has a `version`; a breaking change bumps it and **rebuilds the projection from events** (never hand‑migrates data).
- **App/DB migration gate:** startup detects a pending migration, verifies the latest backup's hash (§12), applies forward‑only, then rebuilds affected projections. A failed migration rolls back (WAL) and restores from backup.

---

## 12. Backup & Restore Strategy (ADR‑023)

- **Backup:** **encrypted snapshots** of the SQLite file (WAL‑checkpointed) taken **hourly + on day‑close + before every migration**; each registered in `sys_backups` with a **SHA‑256 hash** and rotated (keep N recent + daily/weekly tiers). Snapshots may optionally sync off‑site via the sync relay.
- **Integrity:** on startup, verify a **sampled tail** of `sys_event_store` checksums + the latest snapshot hash; a mismatch raises a **loud readiness failure** (fails closed) rather than trading on corrupt data (PB‑4).
- **Restore:** from a **verified** snapshot only; after restore, projections are **replayed** from the restored event store to guarantee consistency. Restore is an Administration (admin‑role) operation, audited.
- **Recovery objective:** at most one hour of lost derived work; **no lost committed event** (WAL durability + idempotent replay).

---

## 13. Offline Storage, Sync Metadata, Sync Queue & Failure Recovery

- **13.1 Offline storage:** everything (event store, projections, infra) is local; the app is fully operable with no network (ADR‑001). Nothing on the write path awaits a link.
- **13.2 Sync metadata:** each event carries `hlc`, `device`, `correlation`, `causation` (§4). `sys_sync_state` tracks per‑peer cursors; sessions/config are **device‑local, not synced**.
- **13.3 Synchronization queue:** `sys_outbox` (transactional outbox) holds every event; a background worker ships to the relay and pulls peers, **append‑merging by HLC**; consumers are **idempotent** (dedupe by `event_id`). Sync is never on the serving critical path.
- **13.4 Conflict/drift:** per §10 — fold/union/LWW; drift surfaced for human resolution.
- **13.5 Failure recovery:** WAL guarantees zero‑or‑one committed event per crash; retry reuses `correlation` (dedupe via `sys_command_log`); on startup projections fast‑forward from `sys_projection_checkpoints` or **fully replay**; a poisoned event is quarantined with a loud alert without blocking the queue; carts/drafts reappear from events (U3).

---

## 14. Search Indexes

- **`srch_med_index`** — an **FTS5** full‑text index over Product brand, molecule, aliases, and pack, plus the **`srch_brand_salt`** map (brand→molecule, stocked flag) powering U1 resolve and the brand↔salt substitution proposal (O‑6). Built and maintained **by Search from consumed events** — never a read of another context's tables.
- **`srch_people_index`** — customers/patients by name/phone for U1.
- **Provenance** is a **fold**, not a stored index (U2): origin invoice → distributor → buyers → recall exposure.
- **Performance:** `search.resolve` p95 **< 100 ms** (C‑5); the index is rebuildable from events (a lost index is not truth).

---

## 15. Retention, Partitioning & Archival

- **Retention:** statutory artifacts (invoices, register, retained Rx, sales, cold‑chain logs, financial ledgers, and the event store) retained **≥ 5 years** (configurable, never below the legal minimum).
- **Partitioning:** logical, by `aggregate` (event store) and by context prefix (projections); physically one SQLite file for v1 (single premises, ADR‑005). Hot indexes (FEFO `(product_id,exp)`, register `(date)`, receivables `(oldest_days)`) keep reads flat.
- **Archival:** events and closed records older than the active window may be moved to **cold, read‑only, integrity‑checked archive snapshots** (still producible for inspection) while a **snapshot** preserves the derived state — bounding live‑DB size and replay time (Standards §25). Archival never deletes below the retention floor.

---

## 16. Consistency Verification & Table Index

- **Ownership —** every table carries exactly one context prefix; no context writes or reads another's tables (§2, Standards §21.10); all 27 aggregates (E01–E27) map to an owning module's tables (§7).
- **Immutability —** audit‑critical tables and the event store are insert‑only (§3.3); corrections are compensating events; a DB trigger enforces it.
- **Truth vs derived —** `sys_event_store` is the sole source of truth; every projection is rebuildable from it (§5); no cache or projection is authoritative (§8).
- **Transactions —** one command = one tx (event + projection + outbox); the four knots are atomic (§10).
- **Concurrency —** optimistic via `(aggregate,aggregate_id,seq)`; folds + HLC merge; drift surfaced (§10).
- **Recovery —** WAL + checksums + encrypted snapshots + replay; integrity mismatch fails closed (§12).
- **Offline —** all local; sync via outbox/HLC; sessions device‑local (§13).
- **Relationships —** foreign keys are **intra‑context only**; cross‑context links are **soft references validated by the domain from events**; no FK crosses a context prefix (§7 preamble).
- **Traceability —** batch→invoice (soft ref, domain‑validated), recall→exposure, sale→register/udhar all reconstructable (§7); retention ≥ statutory (§15).
- **Faithfulness —** types, ids, money‑in‑paise, and DTOs match API Contract §3/§11.4; entity lifecycles match the frozen E‑library; nothing depends on a network to persist a fact.

**Table index (by owner):** `sys_*` (event_store, command_log, outbox, sync_state, projection_checkpoints, backups) · `adm_*` (users, credentials, sessions, devices, config) · `rcv_*` (purchase_invoices, invoice_lines, goods_receipts, discrepancies) · `inv_*` (products, molecules, manufacturers, prescribers, batchlots, holdings, shelf_locations, cold_store_readings, recalls, recall_exposure, return_consignments) · `bil_*` (sales, sale_lines, customer_returns, deliveries) · `cust_*` (customers, patients, regimens, customer_patient, credit_accounts, credit_entries) · `dist_*` (distributors, purchase_orders, schemes) · `pay_*` (payments, credit_notes) · `cmp_*` (prescriptions, scheduled_register, cash_reconciliations, licences, inspections, readiness_receipts) · `srch_*` (med_index, brand_salt, people_index) · `rpt_*` (materialised views) · `ntf_*` (awareness, outbox_messages).

---

*End of Specification. This is the permanent persistence architecture for RxPharma v1 — event‑sourced truth with rebuildable projections, integer‑paise money, HLC‑ordered offline‑first storage, ACID four‑knot transactions, statutory retention, and recoverable, checksummed backups. No fact depends on a network to be persisted; every derived number folds from an immutable event.*
