# RxPharma — Backend Implementation Specification

**Phase 18 · Production Backend Design**

**Status:** Canonical implementation specification. Engineers build the backend directly from this. It **implements** the frozen architecture — it invents nothing. **No code, no pseudocode — specification only.**

**Implements (frozen):** [Blueprint](../Engineering%20Design/RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) (Rust core, Tauri, event‑sourced, CQRS, HAL) · [Repository Design](../Engineering%20Design/RxPharma%20-%20Repository%20Design%20Specification.md) (crate graph) · [API Contract](../API%20Contracts/RxPharma%20-%20API%20&%20Contract%20Specification.md) (commands/queries/events/DTOs/auth) · [Database & Persistence](../Database%20Design/RxPharma%20-%20Database%20&%20Persistence%20Specification.md) (event store, projections, soft refs, atomicity) · [Engineering Standards](../Engineering%20Design/RxPharma%20-%20Engineering%20Standards%20Manual.md) · [Module Specifications](../Module%20Specifications/RxPharma%20-%2000%20Index%20&%20Conventions.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md).

---

## 1. The Execution Model

Everything runs **in‑process in the Rust core** behind the Tauri IPC boundary; nothing is a network service (ADR‑011). Two buses:

**Command flow (write):** UI → IPC → **Authentication gate** (resolve `session`→`actor`,`role`; reject `UNAUTHENTICATED`, API §8.3) → **Command Bus** → **Idempotency gate** (dedupe by `correlation` in `sys_command_log`; replay returns the original) → **Command Handler** → load aggregate (fold events from `EventStore`, or snapshot + tail) → **authorization policy** (role, API §8.1) → **validators + business policies + specifications** → produce domain events → **one SQLite transaction** { append events → update the handler's **own** projection → enqueue `sys_outbox` } → build result **from the produced events** → commit → the **in‑process Event Bus** dispatches the committed events to subscribers (other contexts' **projectors** and **reactions**), each idempotent.

**Query flow (read):** UI → IPC → Authentication gate → **Query Bus** → **Query Handler** → **Repository** (read model / projection) → apply filter · sort · pagination → **DTO** (API §11.4) → return with `asOfHlc`. Queries never append events, never take write locks (WAL snapshot).

**Determinism (ADR‑003):** handlers depend only on injected ports — `Clock` (HLC + wall), `IdGen` (UUIDv7), `Rng`. No handler calls the system clock/uuid directly (Standards §6.3).

```mermaid
flowchart LR
  UI --> AUTH["AuthN gate"] --> CBUS["Command Bus"]
  CBUS --> IDEM["Idempotency gate"] --> CH["Command Handler"]
  CH --> AGG["Aggregate (fold events)"] --> POL["Policies+Validators"]
  POL --> TX["1 SQLite tx: append events → own projection → outbox"]
  TX --> EBUS["In‑process Event Bus"]
  EBUS --> PROJ["Projectors + Reactions (idempotent)"]
  UI --> QBUS["Query Bus"] --> QH["Query Handler"] --> REPO["Repository → read model"] --> DTO
```

---

## 2. Dependency Injection & Service Lifetimes

**Composition root:** the `app` crate wires every port to its adapter and every handler to the buses (ADR‑015, Standards §6). Constructor injection only; **no global mutable statics / service locators** (Standards §6.2).

| Lifetime | Examples | Rule |
|---|---|---|
| **Singleton** (process‑lived) | `EventStore`, Event Bus, Command/Query Bus, all Repositories, all Adapters (persistence, OCR, barcode, printer, sensor, courier, sync, clock, idgen, rng), Config, Cache stores, Background Workers | created once at boot; thread‑safe (interior mutability via the store/WAL) |
| **Scoped** (per‑command) | Command handler context + **Unit of Work** (the SQLite transaction), the loaded aggregate | created per command, disposed at commit/rollback |
| **Transient** | Validators, Factories, Specifications, Policies | cheap, created per use |

**Ports (kernel traits) → adapters (composition root):** `EventStore`, `Clock`, `IdGen`, `Rng`, `BarcodeReader`, `OcrEngine`, `DocumentPrinter`, `ColdChainSensor`, `MessagingCourier`, `DispenseActuator`, `SecretsStore`, `BackupStore`, `SyncRelay`, `ConfigProvider`. The domain never names an adapter.

---

## 3. Cross‑Cutting Building Blocks (global — referenced per module)

- **BP‑1 · Validators.** Value objects are **parse‑don't‑validate** (`Money`, `Mrp`, `Quantity`, `BatchNumber`, `Phone`) with fallible constructors; illegal values are unrepresentable (Standards §9.1). Command‑level validators compose value objects + rule guards; a failure returns a **`DomainRejection{code, rule}`** (API §7), not a panic.
- **BP‑2 · Policies (authorization + business).** *Authorization policy* maps `role`→permitted commands (API §8.1). *Business policies* encapsulate the frozen rules: `FefoPolicy` (INV‑9 + POL‑2 reach‑behind), `SubstitutionPolicy` (INV‑17 propose‑only, O‑6), `PriceCeilingPolicy` (INV‑14 cap), `RegisterPolicy` (INV‑1/2), `RecallScopePolicy` (INV‑20 batch‑scoped), `ReturnWindowPolicy` (INV‑13), `ColdChainGatePolicy` (open gated on excursion).
- **BP‑3 · Specifications.** Reusable query predicates over read models: `SaleableBatchSpec` (FEFO, excludes segregated/expired/recalled), `ExpiringSpec(window)`, `OverdueUdharSpec(ageing)`, `DueThisWeekSpec`, `OpenRegisterEntrySpec`.
- **BP‑4 · Factories.** Aggregate/event factories build well‑formed events with injected `IdGen`/`Clock` (`SaleFactory`, `BatchLotFactory`, `RecallFactory`, `SessionFactory`) — the only place `event_id`/`hlc` are minted.
- **BP‑5 · Error handling.** `Result<T, AppError>` everywhere; `AppError = DomainRejection | InfraError` (Standards §4.2). Rejections carry the frozen rule code (API §7); infra errors degrade gracefully; **one catch‑unwind panic boundary** at the dispatcher rolls back the tx and files a loud readiness failure (Standards §8.2). Nothing is swallowed.
- **BP‑6 · Logging.** `tracing` structured logs; every line carries `correlation`, `hlc`, `device`, `actor`; **no PII/secrets** (Standards §5.2). Logging ≠ audit (the event store is the audit record).
- **BP‑7 · Caching.** Caches are **read‑model projections or bounded in‑memory reads invalidated by events**; never a source of truth (Standards §25.2). Named caches: `FefoCache` (per medId, invalidated on stock events), `AgeingCache` (udhar, on udhar events), `DuesCache` (payments), `AwarenessCache` (in‑memory), `ConfigCache`, `SearchIndex` (the index *is* the cache). Every cache is reconstructable from events.
- **BP‑8 · Configuration.** Layered via `ConfigProvider` (code defaults → bundled file → env → `adm_config`), validated at boot (fail loud), safe offline defaults (Standards §7). Secrets only in the keychain (`SecretsStore`).
- **BP‑9 · Feature flags.** Optional capabilities (sync on/off, cloud‑OCR assist) gated by **config + Cargo features** — no external flag service (Repository Design §19). Disabled = identical to absent.
- **BP‑10 · Idempotency & retry.** Every command deduped by `correlation` (`sys_command_log`); retries reuse the key (API §8.2). `retriable` infra errors back off via queues; domain rejections are not retried (API §13).

---

## 4. Handler Patterns (the templates every module instantiates)

- **Command Handler (BP‑CH):** *(1)* authorize (role) *(2)* load aggregate (fold/snapshot) *(3)* validate via value objects + policies *(4)* on success, produce events; on rule failure, return `DomainRejection` *(5)* within **one Unit of Work tx**: append events (per‑aggregate `seq`, optimistic `expectedSeq`) + update own projection + enqueue outbox *(6)* return result computed **from the produced events** (not a possibly‑lagging cross‑context projection). *Failure:* rejection (no tx) or infra rollback. *Recovery:* idempotent replay. *Retry:* `AGGREGATE_CONFLICT`→re‑read+retry.
- **Query Handler (BP‑QH):** authorize → repository read of the owning context's projection → apply spec/filter/sort/cursor‑page → map to DTO (§11.4). Read‑only, snapshot‑consistent, safe to retry; cache per BP‑7.
- **Event Handler (BP‑EH):** two kinds — **Projectors** (apply a committed event to the owning context's **own** projection; idempotent by `event_id`+`seq`; checkpointed) and **Reactions** (a subscriber that emits a *new* command in its own follow‑on UoW, keyed by `causation`+`correlation` for idempotency — e.g., Notifications updating awareness, Reporting refreshing a view).

---

## 5. Repositories & Unit of Work

- **Repository ports live in their owning context (`core/<context>`), not the kernel.** The kernel exposes **only** the cross‑cutting ports (`EventStore`, `Clock`, `IdGen`, `Rng`, HAL); each context declares the trait(s) for the aggregates **it owns** (Repository Design §4/§5/§7). Owner → repos: Receiving `InvoiceRepo`,`ReceiptRepo`; Inventory `BatchRepo`,`HoldingRepo`,`RecallRepo`,`ProductRepo`,`SupplierReturnRepo`; Billing `SaleRepo`,`CustomerReturnRepo`,`DeliveryRepo`; Customers `CustomerRepo`,`UdharRepo`,`PatientRepo`; Distributor `DistributorRepo`,`OrderRepo`,`SchemeRepo`; Payments `PaymentRepo`,`CreditNoteRepo`; Compliance `ComplianceRepo`,`CashRepo`,`LicenceRepo`; Search `SearchIndexRepo`; Reporting `ReportRepo`; Notifications `AwarenessRepo`; Administration `UserRepo`,`SessionRepo`,`DeviceRepo`,`ConfigRepo`,`BackupRepo`; kernel infrastructure `OutboxRepo`. Each is implemented in `adapters/persistence`; the domain sees only its **own** trait (Standards §21.1).
- **Write side:** a repo loads an aggregate by folding its `EventStore` stream (or snapshot + tail) and appends new events; it **never** issues cross‑context SQL and **never** depends on another context's repo (Database §7 soft refs; Repository Design §4). A handler that needs another context's data reads it from **event‑carried payloads folded into its own aggregate/projection** or via the **query bus** — never a foreign repository.
- **Unit of Work:** the per‑command SQLite transaction; a command handler opens one UoW, and all appends/projections/outbox for that command commit or roll back together (four‑knots atomic, Database §10).

---

## 6. Background Workers & Schedulers

All workers are **singleton async tasks** on a local scheduler; each is **idempotent, checkpointed, replay‑safe, and offline** (never awaits a link on the critical path). Telemetry = structured `tracing` counters/durations; monitoring surfaces via Standing Awareness + readiness.

| Worker | Schedule | Failure handling | Retry | Recovery | Monitoring / Telemetry |
|---|---|---|---|---|---|
| **ExpirySweepWorker** (Inventory) | on boot + hourly + at open | log + continue per batch | next tick | checkpoint (`sys_projection_checkpoints`); no double transition | count of Short‑Dated/Expired transitions |
| **ColdChainPollWorker** (Inventory) | sensor interval (e.g., 5 min) | silent sensor → "no record" (never fabricated) | next tick | last‑good reading; excursion event once | temp readings, excursion flag → shield |
| **OutboxShipperWorker** (Sync) | when online, every N s | mark `attempts++`, backoff | exponential backoff (queue) | resume from `sys_outbox` status | queued/sent/failed counts |
| **SyncPullWorker** (Sync) | when online | quarantine poisoned event, alert | backoff | append‑merge by HLC; idempotent | merged events, drift raised |
| **ReminderSchedulerWorker** (Notifications) | daily + on demand | no‑phone → skip; courier down → queue | courier backoff | queue is events | reminders queued/sent/skipped |
| **BackupWorker** (Admin) | hourly + on day‑close + pre‑migration | failed snapshot → alert, keep prior | next tick | rotation; hash in `sys_backups` | snapshot age, hash, size |
| **ReadinessBuilderWorker** (Compliance) | at open/close | — | — | re‑derive from events | readiness green/red |
| **IntegrityCheckWorker** (Admin) | boot + periodic | mismatch → **loud readiness failure (fail closed)** | — | verify tail checksums + snapshot hash | integrity ok/failed |
| **ProjectionRebuildWorker** (kernel) | on demand / version bump | — | — | drop + replay from `EventStore` | rebuild duration |

---

## 7. Adapters (HAL implementations)

Each adapter implements a kernel port, is wired at `app`, and **degrades to a fallback** rather than blocking a workflow (ADR‑015).

| Adapter | Port | Notes | Failure → fallback |
|---|---|---|---|
| **SqlitePersistenceAdapter** | `EventStore`+repos | WAL, `synchronous=NORMAL`, prepared statements | integrity gate fails closed |
| **TesseractOcrAdapter** | `OcrEngine` | local parse, per‑field confidence | parse fail → manual entry (Receiving) |
| **BarcodeAdapter** | `BarcodeReader` | HID keyboard‑wedge + camera (`rxing`) | bad/loose → confirm/manual |
| **EscposPrinterAdapter / LabelPrinterAdapter / PdfPrinterAdapter** | `DocumentPrinter` | thermal/TSPL/ZPL/A4 profiles | device down → queue + retry |
| **ColdChainSensorAdapter** | `ColdChainSensor` | polls temperature | silent → "no record" |
| **WhatsAppCourierAdapter** | `MessagingCourier` | Cloud API, opt‑in, offline queue | no‑phone → skip; offline → queue |
| **SyncRelayAdapter** | `SyncRelay` | HTTPS to dumb relay, HLC merge | offline → outbox holds |
| **NoopDispenseAdapter** | `DispenseActuator` | v1 no‑op; future robot arm | — |
| **KeychainSecretsAdapter** | `SecretsStore` | OS keychain | — |
| **HlcClockAdapter / Uuid7IdGen / SystemRng** | `Clock`/`IdGen`/`Rng` | injected everywhere | — |

---

## 8. Per‑Module Implementation

> Each module lists its **Application Services**, **Command Handlers** (Validation · Business rules · Tx · Events · Repos · Errors; Acceptance = API §14 / Module‑spec criteria), **Query Handlers** (Repos/read‑model · Sort·Filter·Page · Authz · Cache), **Event handlers (projectors/reactions)**, **Workers/Adapters**, and its **Domain Services / Factories / Policies / Validators**. Cross‑cutting components are per §3 unless noted.

### 8.1 Receiving
**App services:** `ReceivingService`. **Domain:** goods‑receipt verification, discrepancy resolution. **Factories:** `InvoiceFactory`, `BatchLotFactory` (on accept). **Policies:** `DiscrepancyPolicy`, `OcrVerifyPolicy` (low‑confidence→human). **Validators:** batch/exp/mrp/qty value objects.
**Command Handlers**
| Handler | Validation | Rules | Tx | Events | Repos | Errors |
|---|---|---|---|---|---|---|
| `ImportInvoiceH` | artifactRef present | OCR = proposal | draft (no domain event until accept) | `InvoiceImported` | InvoiceRepo, OcrEngine | `VALIDATION_FAILED` |
| `OpenReceiptH` | invoiceId exists | opens a receipt against the imported invoice | 1 UoW | `GoodsReceiptOpened` | ReceiptRepo, InvoiceRepo | `NOT_FOUND` |
| `VerifyLineH` | batch/exp/mrp/qty coherent | low‑conf→manual | draft update | — | ReceiptRepo | `VALIDATION_FAILED` |
| `RaiseDiscrepancyH` | receipt open | stays in chain; seeds CN | 1 UoW | `DiscrepancyRaised`,`CreditNoteExpected` | ReceiptRepo | `RECEIPT_CLOSED` |
| `ExpectCreditNoteH` | distId; amount > 0 | proactive CN (independent of a discrepancy); seeds chase | 1 UoW | `CreditNoteExpected` | ReceiptRepo | `NOT_FOUND` |
| `AcceptGoodsH` (pharmacist) | all lines verified | FK batch→invoice (soft, domain‑validated, O‑17) | 1 UoW | `GoodsAccepted`,`BatchLotReceived[]` | ReceiptRepo (Inventory creates the batch from `BatchLotReceived`) | `VALIDATION_FAILED` |
**Query Handlers:** `GetInbound` (filter date · sort eta · page), `GetOpenReceipts`, `GetReceipt(id)`, `GetDiscrepancies(status)`, `GetInvoice(id)` → InvoiceView; authz staff; cache none.
**Event handlers:** projector maintains `rcv_*`; publishes to Inventory (BatchLotReceived) and Payments (CreditNoteExpected). **Acceptance:** O‑8 (claim stays in chain), O‑17 (no dangling invoice).

### 8.2 Inventory
**App services:** `InventoryService`, `RecallService`, `ColdChainService`, `CatalogueService`, `SupplierReturnService`. **Domain services:** `FefoSelector`, `QuantityFolder`, `ExpiryEvaluator`, `RecallExposureComputer`. **Policies:** `FefoPolicy`, `RecallScopePolicy`, `ReturnWindowPolicy`, `ColdChainGatePolicy`. **Factories:** `BatchLotFactory`, `RecallFactory`.
**Command Handlers** (all pharmacist except place/label): `PlaceH`, `LabelH`, `AdjustH`(qty≥0), `ReconcileH`(drift), `SegregateH`, `CatalogueProductH`(identity unique), `PrepareReturnH`(INV‑13 window), `DispatchReturnH`, `DisposeH`(expired only, CON‑9), `ConfirmIntactH`, `DispositionH`(open excursion; batch‑scoped), `RecallIssueH`, `ComputeExposureH`(fold sales), `RecallWithdrawH`(named batch only). **Tx:** 1 UoW each; **Events:** per API §14.2; **Errors:** `ILLEGAL_TRANSITION`,`NO_EXCURSION`,`RECALL_NOT_FOUND`,`INVALID_AMOUNT`.
**Query Handlers:** `FindSaleableBatch(medId)` (FEFO spec; **FefoCache**, p95 < 40 ms), `GetHolding`, `GetExpiring(window)` (sort exp asc), `GetColdState`, `GetBuyers(recallId)`, `GetProduct(id)`, `GetReturns(status)`.
**Event handlers:** projectors for `inv_*`; **QuantityFolder** applies `StockDecremented`/`CustomerReturnAccepted`; consumes `BatchLotReceived`. **Workers:** ExpirySweep, ColdChainPoll (§6). **Acceptance:** O‑2/O‑3/O‑4/O‑7/O‑12.

### 8.3 Billing & Dispense
**App services:** `CounterService`, `SettlementService`, `DeliveryService`, `CustomerReturnService`. **Domain services:** `CartAssembler` (active/parked from events), `SafetyChecker` (duplication/interaction/schedule), `FourKnotsComposer`. **Policies:** `PriceCeilingPolicy`, `RegisterPolicy`, `SubstitutionPolicy`, `FefoPolicy`. **Factories:** `SaleFactory`, `DeliveryFactory`.
**Command Handlers**
| Handler | Validation | Rules | Tx | Events | Repos |
|---|---|---|---|---|---|
| `StartH`/`AddLineH`/`ParkH`/`ResumeH`/`CounselH` | ids exist; qty≥0 | Customer≠Patient; FEFO default; scheduled line opens register | 1 UoW | Sale* events (`AddLineH` scheduled ⇒ +`ScheduledRegisterEntryOpened`) | SaleRepo; batch via `inventory.findSaleableBatch` (query bus) |
| `ProposeSubstituteH` | brand query | propose‑only (INV‑17, O‑6) | — | `SubstitutionProposed` | `search.resolve` (query bus) |
| `ConfirmSubstituteH` (ph) | equivalence | molecule/strength/form | 1 UoW | `SubstitutionConfirmed`,`LineAdded` | SaleRepo |
| `SelectBatchH` (ph) | batch saleable | manual FEFO override; batch‑scoped | 1 UoW | `BatchSelected` | SaleRepo |
| `SettleH` (ph) | ≥1 line; price≤MRP (own line mrp); scheduled⇒register | **four knots** | **1 UoW, atomic 4 events** | `SaleSettled`,`StockDecremented[]`,`ScheduledRegisterEntryClosed?`,`UdharExtended?` | SaleRepo (price/mrp from own line; no foreign repo) |
| `VoidH`/`ReturnAcceptH`/`Delivery*H` | — | compensation; proxy≠patient | 1 UoW | Void/Return/Delivery events | SaleRepo, DeliveryRepo |
*Errors:* `NOTHING_TO_SETTLE`,`PRICE_ABOVE_MRP`,`REGISTER_REQUIRED`,`NOT_EQUIVALENT`,`ILLEGAL_TRANSITION`. **Settle result** computed from produced events (bill id, total, udharBalance).
**Query Handlers:** `GetActive`,`GetParked`,`GetOpenEntries`,`GetSale(id)`,`Delivery.getToday/get`; authz staff (settle pharmacist); no write‑path cache.
**Event handlers:** projector `bil_*`; emits `BatchSelected→BatchPickRequested` (robot‑arm port). **Acceptance:** O‑1 (four‑knots atomic), O‑6.

### 8.4 Customers & Udhar
**App services:** `CustomerService`, `UdharService`, `PatientService`. **Domain:** `BalanceFolder`, `AgeingCalculator`, `AdherenceInferrer`. **Policies:** `ReminderDignityPolicy` (private; no‑phone skip). **Validators:** `Phone?` (null=no‑phone).
**Command Handlers:** `UpsertCustomerH`, `LinkPatientH`, `ExtendUdharH`, `RecordUdharH`, `RemindH` (skip if phone=null), `SettleUdharH`(ph), `MarkBadDebtH`(ph). *Errors:* `NO_ACCOUNT`,`VALIDATION_FAILED`. **Events:** per API §14.4.
**Query Handlers:** `GetReceivables` (**OverdueUdharSpec**; filter ageing · **sort ageing desc** · page; **AgeingCache**), `GetCustomer`, `GetRegimen`, `GetAdherence`.
**Event handlers:** projector `cust_*` (consumes `DeliverySettled` for delivery history); the **`BalanceFolder` folds the udhar balance from `UdharExtended` only** — emitted atomically in the settle four‑knots by Billing on Customers' behalf, and by `ExtendUdharH`/`RecordUdharH`/delivery settle — never re‑derived from `SaleSettled`. **Reactions:** Notifications reminder queue. **Acceptance:** O‑16 (no‑phone honest).

### 8.5 Distributor & Procurement
**App services:** `OrderService`, `SchemeService`, `DistributorService`. **Domain:** `SchemeValuator` (landed cost vs expiry risk, CON‑5), `ReorderSuggester` (demand signals). **Command Handlers:** `ComposeOrderH`, `PlaceOrderH`(ph), `EvaluateSchemeH`, `AcceptSchemeH`(ph), `DeclineSchemeH`, `UpsertDistributorH`(admin). **Query Handlers:** `GetIncoming`, `GetOrder`, `GetMaster`, `GetDistributor`, `GetActiveSchemes`; DistributorMaster cache. **Events:** per API §14.5. **Adapter:** order transmission (queued egress). **Acceptance:** decline short‑dated bait; PO verifiable by Receiving.

### 8.6 Payments
**App services:** `PaymentService`. **Domain:** `TrueNetFolder` (gross − applied CNs). **Command Handlers:** `ScheduleH`, `RecordH`(ph), `ApplyCreditNoteH`(ph), `ReconcileStatementH`. *Errors:* `INVALID_AMOUNT`,`NOT_FOUND`. **Query Handlers:** `GetDue` (**DueThisWeekSpec**; sort due asc; **DuesCache**), `GetTrueNet(distId)`, `GetPendingCreditNotes(distId)`. **Event handlers:** projector `pay_*`; **consumes `CreditNoteExpected`** (seeds chase). **Acceptance:** O‑5 (claim seeds payable).

### 8.7 Compliance & Readiness
**App services:** `ComplianceService`, `ReadinessService`, `CashService`, `LicenceService`, `RecallGovernanceService` (consumes Inventory exposure). **Domain:** `ArtifactProducer` (read‑only), `CashReconciler`. **Policies:** `ColdChainGatePolicy` (open blocked on excursion), `ProduceReadOnlyPolicy`. **Command Handlers:** `ProduceH`(ph, read‑only), `BuildReceiptH`(gated), `CheckLicenceH`, `TraceRecallH`, `ShopOpenH`/`ShopCloseH`(ph), `CashSetFloatH`/`CashCountH`/`CashReconcileH`(ph). *Errors:* `UNKNOWN_ARTIFACT`,`NO_EXCURSION`,`INVALID_AMOUNT`. **Query Handlers:** `GetRegister(period)`, `GetRetainedRx(period)`, `ReadinessStatus`, `GetLicence`, `GetExposure(id)`, `GetCashReconciliation(date)`; always fresh (no cache). **Event handlers:** **materialises `cmp_scheduled_register`** from Billing's `ScheduledRegisterEntryClosed`; readiness from cold/float/duty events. **Worker:** ReadinessBuilder. **Acceptance:** O‑2 (open‑gate), O‑3 (produce read‑only).

### 8.8 Search (U1/U2)
**App services:** `SearchService`. **Domain:** `BrandSaltResolver` (exact→salt→in‑stock equivalent, O‑6), `ProvenanceFolder` (U2). **Query Handlers only:** `Resolve(q)`→{exact,substitute?} (**SearchIndex**, p95 < 100 ms), `Provenance(batchId)`→ProvenanceView (fold). **Event handlers:** builds its **own** `srch_*` FTS index + brand↔salt map from consumed events (`BatchMarkedSaleable`,`CustomerUpserted`,`SaleSettled`) — never reads other tables. **No commands** (add‑equivalent delegates to Billing). **Acceptance:** Crocin→Dolo proposal; provenance resolves.

### 8.9 Reporting
**App services:** `ReportService`. **Query Handlers only:** `DayBook(date)`, `Gst(period)`, `Receivables`/`Payables`, `Expiry`, `SchemeMargin`, `Adherence`, `SalesSplit`; cursor‑paginated, snapshot‑consistent; **materialised‑view cache** refreshed by events. **Event handlers:** maintains `rpt_*` materialised views from all events. **Rule:** KPI = Σ detail (O‑18). **No commands.**

### 8.10 Notifications & Standing Awareness
**App services:** `AwarenessService`, `CourierService`. **Domain:** `ConsequenceRanker`, `ShieldEvaluator` (red iff excursion or un‑withdrawn recall). **Command Handlers:** `AcknowledgeH`, `SendReminderH` (skip no‑phone). **Query Handlers:** `GetAwareness` (ranked; **AwarenessCache**), `GetQueue`. **Event handlers (reactions):** subscribes to **all** events → **incrementally** recomputes `ntf_*` awareness + shield **from its checkpoint (debounced, not a full recompute per event)**; enqueues WhatsApp. **Worker:** ReminderScheduler (§6). **Adapter:** WhatsApp courier. **Acceptance:** quiet‑until‑actionable; O‑16.

### 8.11 OCR (subsystem)
**Adapter service:** `TesseractOcrAdapter` implementing `OcrEngine.parse(artifact)→DraftInvoice{lines[],confidence[]}`. **Not a domain command** — feeds Receiving's verify gate. **Failure:** parse fail → manual; **offline** local. **Telemetry:** parse duration, confidence histogram. **Acceptance:** never a silent import.

### 8.12 Barcode (subsystem)
**Adapter service:** `BarcodeAdapter` (HID + camera) → resolved via Search. **Domain rule:** loose/cut identity **flagged, not guessed** (ADR‑018). **Failure:** bad decode → manual. **Acceptance:** resolves Product+MRP; loose → confirm.

### 8.13 Printing (subsystem)
**App service:** `PrintQueueService`. **Command Handlers:** `EnqueueH`, `ReprintH`, `CancelH`. **Query Handlers:** `GetQueue`, `GetJob`, `GetPrinters`. **Worker:** print dispatcher (retry on `DEVICE_UNAVAILABLE`; never blocks a sale). **Adapters:** ESC/POS, label, PDF. **Acceptance:** sale completes with printer down; re‑print from retained record.

### 8.14 Hardware (HAL)
**App service:** `DeviceRegistryService`. **Command Handlers (admin):** `ProbeH`, `RegisterH`, `SetActiveH`, `TestH`. **Query Handlers:** `GetDevices`, `GetHealth` (device capabilities included). **Event handlers:** device health → Notifications. **Rule:** domain speaks only ports; missing device → fallback. **Acceptance:** stubs from M0; degraded device never blocks.

### 8.15 Administration (incl. Authentication)
**App services:** `AuthService`, `UserService`, `BackupService`, `ConfigService`. **Domain:** `SessionFactory`, `RolePolicy`, `IntegrityVerifier`. **Command Handlers:** `LoginH` (pre‑session; verify secret vs keychain → `SessionOpened`), `LogoutH`, `UpsertUserH`(admin), `SetRoleH`(admin), `RegisterDeviceH`, `BackupNowH`, `RestoreH`(verified snapshot), `RunIntegrityCheckH`, `SetConfigH`, `SetSyncH`. *Errors:* `UNAUTHENTICATED`,`PERMISSION_DENIED`,`INTEGRITY_FAILURE`,`VALIDATION_FAILED`. **Query Handlers:** `GetUsers`, `GetBackups`, `GetIntegrityStatus`, `GetConfig`. **Workers:** Backup, IntegrityCheck (§6). **Adapters:** keychain, backup. **Acceptance:** actor session‑bound (never client‑asserted); integrity mismatch fails closed; restore from verified snapshot; sync‑off = identical single‑PC.

---

## 9. Definition of Done (backend)

A backend module is Done when: every command has a handler with validation + policy + one‑UoW transaction + the exact events (API §14); every query has a handler with spec/filter/sort/page/authz/cache; every event has a projector/reaction; all workers are idempotent/checkpointed/offline; adapters degrade to fallbacks; determinism holds (injected clock/id/rng); coverage ≥ 95% on the domain core; the pharmacist scenario suite (O‑1…O‑18) passes end‑to‑end through the buses; the network‑off suite passes; perf budgets (C‑5) hold on the 4 GB reference PC; crash/replay is clean; and no frozen artifact is contradicted.

---

## 10. Consistency Verification (against every frozen artifact)

| Frozen artifact | Verified consistent |
|---|---|
| **API Contract** (§11.1/11.2/11.3, §14) | Every command has a handler — including `OpenReceiptH` (`GoodsReceiptOpened`), `ExpectCreditNoteH` (`CreditNoteExpected`), `SelectBatchH` (`BatchSelected`); every query has a handler; every event a projector/reaction. Roles, error codes, and atomic event sets match §11. |
| **Database & Persistence** (§7/§9/§10) | One command = one UoW { append events → own projection → outbox }; four‑knots settle = four events appended atomically, other contexts materialise via their **own** projectors; cross‑context = soft refs, no cross‑context SQL; the udhar balance folds from `UdharExtended`. |
| **Repository Design** (§4/§5/§6/§7/§8) | Repository ports live in their **owning `core/<context>`**; the kernel holds only `EventStore`/`Clock`/`IdGen`/`Rng` + HAL ports; cross‑context data flows via event‑carried payloads or the query bus — **never** a foreign repo; entity ownership (E01–E27) and read‑side isolation preserved; graph acyclic. |
| **Engineering Standards** (§4/§5/§6/§7/§20/§21/§25) | Constructor DI, no global statics; `Result<AppError>` = `DomainRejection | InfraError` + one panic boundary; structured logs with no PII; caches are event‑invalidated projections, never truth; inward‑only layering. |
| **ADRs** (003/005/006‑008/009/011/012‑023) | Determinism via injected `Clock`/`IdGen`/`Rng`; event‑sourced + CQRS; SQLite WAL; idempotency by `correlation`; in‑process modular monolith; ports & adapters degrade to fallbacks; human‑in‑the‑loop safety. |
| **Module Specifications** (C‑1…C‑13) | All 15 modules carry App/Domain services, handlers, projectors, workers, and factories/policies/validators; read‑side modules (Search/Reporting/Notifications) build their own projections only. |
| **Correction‑Board scenarios** | O‑1 (atomic four‑knots), O‑5, O‑6, O‑8, O‑16 (no‑phone), O‑17 (no dangling invoice), O‑18 (KPI = Σ detail) wired to acceptance; the O‑1…O‑18 suite gates the DoD (§9). |

**Result:** consistent — no frozen artifact is modified or contradicted.

---

*End of Backend Implementation Specification. This implements the frozen architecture exactly: in‑process CQRS over an event‑sourced core, deterministic handlers behind ports, one‑transaction four‑knot settles, idempotent projectors and offline workers, and graceful hardware fallbacks — engineers build directly from it, and nothing here invents architecture.*
