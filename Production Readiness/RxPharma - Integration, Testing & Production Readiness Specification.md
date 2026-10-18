# RxPharma — Integration, Testing & Production Readiness Specification

**Phase 20 · Production Validation & Release Specification**

**Status:** Canonical validation & release checklist. This is the engineering team's **final gate before a live pharmacy**. It **validates** the frozen system — it redesigns nothing. **No code, no implementation — specification only.**

**Validates (frozen):** Product Philosophy · Design Principles · Problem Catalogue · Domain Design · Workflow Library · Entity State Machines · Information Architecture · UX Flows · Edge Cases · Solution Design · [Technical Architecture](../Engineering%20Design/RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) · [Repository Design](../Engineering%20Design/RxPharma%20-%20Repository%20Design%20Specification.md) · [Engineering Standards](../Engineering%20Design/RxPharma%20-%20Engineering%20Standards%20Manual.md) · [Module Specifications](../Module%20Specifications/) · [API Contract](../API%20Contracts/RxPharma%20-%20API%20&%20Contract%20Specification.md) · [Database & Persistence](../Database%20Design/RxPharma%20-%20Database%20&%20Persistence%20Specification.md) · [Backend Implementation](../Backend%20Implementation/RxPharma%20-%20Backend%20Implementation%20Specification.md) · [Frontend Implementation](../Frontend%20Implementation/RxPharma%20-%20Frontend%20Implementation%20Specification.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md).

---

## 0. Validation Model, Environments & Global Conventions

### 0.1 The validation principle
The system is **event‑sourced, deterministic, and offline‑first** (ADR‑001/003/006). Therefore validation is **evidence‑based and reproducible**: given the same input events and injected `Clock`/`IdGen`/`Rng`, the core must produce byte‑identical events, projections, and results. Every test is **deterministic, hermetic, and re‑runnable**; a flaky test is a defect (Standards §26). The event store is the audit truth — **compliance tests read the event store, never logs** (Standards §5.3).

### 0.2 Reference environments (frozen baselines)
| Env | Definition | Purpose |
|---|---|---|
| **REF‑PC** | 4 GB RAM Windows desktop, spinning‑or‑entry‑SSD, single premises | The performance/memory **floor**; all budgets prove here (Blueprint §10, C‑5). |
| **LAB rig** | REF‑PC + real device matrix: thermal bill printer (ESC/POS), label printer (TSPL/ZPL), HID barcode scanner, camera, cold‑chain sensor, a second PC + relay for sync | Hardware, sync, recovery, DR validation. |
| **PILOT** | One consenting live pharmacy: production build, shadow‑then‑cutover, daily support | Real‑world acceptance before wider rollout. |

### 0.3 Test taxonomy & homes (frozen — Repo Design §12, Standards §3.3)
`tests/unit` (beside code) · `tests/integration` · `tests/scenarios` (the pharmacist **O‑1…O‑18** acceptance suite) · `tests/performance` · `tests/compliance` · `tests/recovery` · `tests/architecture` (the **enforcing** suite: crate graph = Repo Design §5, `core/*` purity, **E01–E27 owned exactly once**). CI additionally runs the **network‑off** suite, coverage, security scans, and the **installer build** (Repo Design §11).

### 0.4 Global quality gates (frozen — Build Plan §C) — every gate below is a release blocker
- Domain‑core **coverage ≥ 95% line + branch**; every **INV/CON rule touched has a named test**.
- The **network‑off** suite passes with the link physically down.
- The **crash/replay** harness is green (zero‑or‑one committed event per crash; projections rebuild from events).
- **Performance budgets hold on REF‑PC** (§21).
- The **architecture test** is green (acyclic crate graph, core purity, entity ownership).
- The **O‑1…O‑18 scenario suite** passes end‑to‑end through the real command/query bus.
- `main` is always **installer‑buildable** and launches, serves its workspaces, and recovers from a crash.

### 0.5 The per‑test record (applies to every test in §1–§29)
Every test specifies: **Objective · Scope · Preconditions · Test Data · Execution Steps · Expected Result · Failure Behaviour · Recovery · Acceptance Criteria · Exit Criteria · Owner.** Where a field is uniform it references a **Global Convention (GC)** below rather than repeating it.

### 0.6 Global conventions (referenced by every test)
- **GC‑Determinism.** Injected `Clock`(HLC+wall)/`IdGen`(UUIDv7)/`Rng` are seeded; reruns are byte‑identical.
- **GC‑Failure.** A test failure **blocks the merge/release**; the failing input event stream + seed is captured as a regression fixture (Standards §26 regression).
- **GC‑Recovery (system under test).** On any infra fault the system **degrades, never blocks** (DP‑14); a domain rule firing is a *rejection*, not a failure (Standards §4).
- **GC‑Owner roles.** Core = domain/backend team; Devices = HAL team; Data = persistence team; SRE = release/ops; Sec = security lead; Perf = performance team; FE = frontend/UX; SME = pharmacist domain expert; QA = test lead.

---

## 1. Unit Testing Strategy
- **Objective.** Prove each pure unit — value objects, policies, specifications, factories, folders, state machines — is correct in isolation (Backend §3, §4).
- **Scope.** All `core/*` domain logic: `Money`/`Mrp`/`Quantity`/`Phone` parsing (parse‑don't‑validate), `FefoPolicy`, `PriceCeilingPolicy`, `RegisterPolicy`, `SubstitutionPolicy`, `RecallScopePolicy`, `ReturnWindowPolicy`, `ColdChainGatePolicy`, `BalanceFolder`, `QuantityFolder`, `TrueNetFolder`, E‑library transition guards.
- **Preconditions.** Pure crates compile; no I/O; injected ports stubbed.
- **Test Data.** Boundary tables per value object (0, 1, max, negative, null‑vs‑absent phone); each INV/CON rule's pass and fail case.
- **Execution Steps.** Table‑driven cases per unit; property‑based tests for folds (associativity/commutativity of quantity/balance merges) and value‑object round‑trips.
- **Expected Result.** Illegal states unrepresentable; every rule returns the exact frozen error code on violation; folds are order‑independent where the model requires (Database §10).
- **Failure Behaviour / Recovery.** GC‑Failure / GC‑Recovery.
- **Acceptance.** Domain‑core coverage **≥ 95% line+branch**; every INV/CON rule has a named passing test.
- **Exit Criteria.** No uncovered domain branch; no `SystemTime::now`/`Uuid::new_*` in `core/*` (architecture test).
- **Owner.** Core.

## 2. Integration Testing Strategy
- **Objective.** Prove a command flows end‑to‑end through the real **Command Bus → handler → one SQLite tx → event store → projectors** and a query returns the correct DTO (Backend §1).
- **Scope.** Every command handler (all API §11.1) and query handler (§11.2) against a real WAL SQLite file; the in‑process event bus; projector idempotency.
- **Preconditions.** `tests/integration` harness boots the composition root with real persistence + stub devices.
- **Test Data.** Seeded aggregates via event streams; correlation keys for idempotency.
- **Execution Steps.** Issue command → assert produced events (type/order/payload) → assert own projection updated in‑tx → assert cross‑context projectors converge after bus dispatch → assert query DTO + `asOfHlc`.
- **Expected Result.** 1 command = 1 UoW; four‑knots settle appends exactly four events atomically (O‑1); replaying the same `correlation` returns the original (idempotent).
- **Failure/Recovery.** GC.
- **Acceptance.** Every command/query has a green integration test; projector re‑apply is a no‑op.
- **Exit Criteria.** Full command/query catalogue covered; no cross‑context SQL (asserted).
- **Owner.** Core.

## 3. API Testing (IPC contract)
- **Objective.** Prove the frozen IPC surface (envelopes, error model, roles, idempotency, pagination) behaves exactly as API Contract §4–§13.
- **Scope.** Command envelope + `correlation`; success/`DomainRejection` shapes; the **Error Code Registry** (§7); role gate (§8.1); auth/session (§8.3); query pagination/sort/filter/`asOfHlc` (§13).
- **Preconditions.** Running core behind IPC; seeded users for staff/pharmacist/admin.
- **Test Data.** One request per command/query; malformed envelopes; unauthorized role; replayed correlation; oversized page.
- **Execution Steps.** Contract tests assert each response matches the frozen schema; unauthorized → `PERMISSION_DENIED`/`UNAUTHENTICATED`; retry reuses correlation; cursor paging is stable.
- **Expected Result.** No undocumented field/code; every rejection carries the frozen `{code, rule}`; actor is **session‑bound, never client‑asserted**.
- **Failure/Recovery.** GC.
- **Acceptance.** 100% of §11 commands/queries contract‑tested; schema drift fails CI.
- **Exit Criteria.** Generated UI contract types match the core (codegen check).
- **Owner.** Core + FE.

## 4. Database Testing
- **Objective.** Prove the persistence model: append‑only event store, projection rebuildability, per‑context prefixes, soft cross‑context refs, four‑knots atomicity, optimistic concurrency (Database §4–§10).
- **Scope.** `sys_event_store` UNIQUE `(aggregate,aggregate_id,seq)`; projector write‑ownership; `expectedSeq` conflict; migration/upcaster; retention.
- **Preconditions.** WAL enabled; real file.
- **Test Data.** Concurrent appends to one aggregate; a projection dropped mid‑life; an old‑schema event needing an upcaster.
- **Execution Steps.** Force a `seq` collision → `AGGREGATE_CONFLICT`; drop a projection → rebuild from events → assert identical; append four‑knots → assert all‑or‑none; run a forward‑only migration behind a verified backup.
- **Expected Result.** No event ever mutated/deleted; projections are byte‑identical after rebuild; no cross‑context FK; register materialised only by Compliance's projector.
- **Failure/Recovery.** A failed migration rolls back (WAL) and restores from backup (§18).
- **Acceptance.** Rebuild‑equals‑original for every projection; concurrency and atomicity proven.
- **Exit Criteria.** Retention ≥ 5y configured; archival preserves producibility.
- **Owner.** Data.

## 4a. Onboarding Data Migration Testing
- **Objective.** Prove a real pharmacy's existing state (opening stock, batches‑with‑expiry, customers/patients, distributors, outstanding **udhar** and **payables**) migrates into RxPharma **reconciled to source**, with nothing silently dropped — the precondition every pilot/rollout depends on (§27, §28.4, §35).
- **Scope.** The onboarding importer: source extraction → mapping → event‑stream seeding (opening balances captured as domain events, never hand‑written projections).
- **Preconditions.** A real (or realistic) source dataset from the incumbent system/paper; a signed mapping of source fields → domain entities.
- **Test Data.** A store's opening inventory (batch, expiry, MRP, qty), customer/patient list (incl. **no‑phone**, null ≠ empty), distributor terms, open udhar balances, open distributor payables/credit‑notes.
- **Execution Steps.** Run the importer → assert every migrated batch/receivable/payable **reconciles to the source total**; unmapped or ambiguous rows are **surfaced for human decision, never dropped or fabricated** (NN‑5); re‑running the import is idempotent (no duplicate opening events).
- **Expected Result.** Day‑zero stock/receivables/payables equal source; opening balances are proper domain events; scheduled‑drug and cold‑chain items carry their flags.
- **Failure Behaviour.** A reconciliation mismatch or a silently dropped row **blocks cutover** (GC‑Failure).
- **Recovery.** Import is transactional + idempotent; a failed import rolls back cleanly and is re‑runnable behind a verified backup.
- **Acceptance.** Migrated totals reconcile to source exactly; unmapped items enumerated; import idempotent.
- **Exit Criteria.** A verified onboarding migration exists for the pilot store (feeds §27/§28.4).
- **Owner.** Data + SME.

## 5. Offline‑first Testing
- **Objective.** Prove **every workflow works with the network physically down** (ADR‑001; the network‑off suite is a release gate).
- **Scope.** All 37 workflows / 11 workspaces; only genuinely remote egress (WhatsApp, sync, cloud‑OCR assist, distributor egress) may show a *queued* state.
- **Preconditions.** NIC disabled at the OS; relay unreachable.
- **Test Data.** A full day's operations (open → counter → receive → settle → close) offline.
- **Execution Steps.** Run the scenario suite with the link down; assert no workflow blocks; assert queued egress accumulates in `sys_outbox` and drains on reconnect.
- **Expected Result.** Serving path never awaits a link; nothing lost; reconnect ships the outbox and pulls peers idempotently.
- **Failure Behaviour.** Any network dependency on a serving path is a **defect** (blocks release).
- **Recovery.** On reconnect, outbox drains; no double‑send (idempotent by `event_id`).
- **Acceptance.** Network‑off suite 100% green.
- **Exit Criteria.** Gate wired into CI.
- **Owner.** Core + SRE.

## 6. Synchronization Testing
- **Objective.** Prove optional multi‑device sync via transactional outbox + dumb relay + HLC append‑merge (ADR‑012/013).
- **Scope.** Two‑PC topology; outbox shipper; sync pull; HLC ordering; poisoned‑event quarantine.
- **Preconditions.** LAB rig, two PCs + relay; sync feature enabled.
- **Test Data.** Divergent offline edits on both PCs; a malformed inbound event.
- **Execution Steps.** Edit both offline → reconnect → assert both converge by HLC; inject a poisoned event → assert quarantine + loud alert without blocking the queue.
- **Expected Result.** Convergence is deterministic (HLC); consumers idempotent; **sync‑off = identical single‑PC behaviour**.
- **Failure/Recovery.** Backoff on relay down; resume from `sys_outbox`/`sys_sync_state` cursors.
- **Acceptance.** Both nodes converge; no lost committed event; quarantine works.
- **Exit Criteria.** Sync adds **zero** serving‑path latency (queries never await sync).
- **Owner.** Core + SRE.

## 7. Conflict Resolution Testing
- **Objective.** Prove fold/union/LWW conflict rules and **human‑surfaced drift** (Database §10, ADR‑014, PB‑4).
- **Scope.** Quantity/balance **folds** (both decrements count), immutable **unions**, LWW for trivial master fields, drift rows.
- **Preconditions.** Two‑device divergence fixtures.
- **Test Data.** Same batch decremented on two PCs; a physical count disagreeing with the fold.
- **Execution Steps.** Merge → assert quantities fold (no lost decrement); create a count‑vs‑fold mismatch → assert a **drift row** surfaces for human reconciliation, never a silent overwrite.
- **Expected Result.** No silent loss; drift is explicit and resolvable; the UI shows a reconciliation card (Frontend FP‑7).
- **Failure/Recovery.** GC.
- **Acceptance.** Every conflict class has a fixture with the correct outcome.
- **Exit Criteria.** No merge path performs a silent overwrite.
- **Owner.** Core + SME.

## 8. Hardware Testing (HAL device matrix)
- **Objective.** Prove every device is addressed through its HAL port and **degrades to a fallback, never blocks** (ADR‑015).
- **Scope.** Bill printer, label printer, HID scanner, camera, cold‑chain sensor, (robot‑arm no‑op).
- **Preconditions.** LAB rig with the real device matrix; a device‑disconnect switch.
- **Test Data.** Each device present / absent / mid‑operation failure.
- **Execution Steps.** For each device: exercise the happy path, then disconnect mid‑operation; assert the workflow continues via fallback; assert a health event + status pill.
- **Expected Result.** Missing/degraded device → fallback path; **the floor never stops**; stubs from M0 keep every workflow runnable without hardware.
- **Failure/Recovery.** Device fault → queue/retry or hand path; auto‑resume on reconnect.
- **Acceptance.** Full device‑present and device‑absent matrix green.
- **Exit Criteria.** No workflow has a hard hardware dependency.
- **Owner.** Devices.

## 9. Barcode Testing
- **Objective.** Prove HID‑wedge + camera decode resolves identity and **flags loose/cut codes, never guesses** (ADR‑018, NN‑6).
- **Scope.** Counter identify; receiving batch verify (shelving blocked on batch≠label).
- **Preconditions.** LAB scanner + camera; a set of clean, damaged, and wrong‑product barcodes.
- **Test Data.** Valid strip; cut/partial code; a code whose product ≠ shelf label.
- **Execution Steps.** Scan each; assert clean → resolves Product+batch+MRP; damaged → **confirm prompt**, never a guess; at receiving, scanned batch ≠ labelled product → **shelving blocked until reconciled**.
- **Expected Result.** Never a fabricated identity; bad decode → hand‑key fallback.
- **Failure/Recovery.** GC.
- **Acceptance.** Loose‑code confirmation + receiving block proven.
- **Exit Criteria.** No auto‑guess path exists.
- **Owner.** Devices + SME.

## 10. OCR Testing
- **Objective.** Prove offline OCR is a **proposal that feeds the human verify gate, never a silent import** (ADR‑017, O‑8).
- **Scope.** Receiving invoice ingestion; per‑field confidence; low‑confidence routing.
- **Preconditions.** Local OCR engine; a corpus of real distributor invoices (clean, skewed, low‑contrast).
- **Test Data.** Invoices spanning fonts/layouts; a deliberately unreadable line.
- **Execution Steps.** Parse → assert a `DraftInvoice{lines[],confidence[]}`; low‑confidence field → flagged for **human entry**; parse failure → **manual entry**, workflow intact.
- **Expected Result.** No line enters stock without human verification; runs fully offline.
- **Failure/Recovery.** Parse fail → manual; never blocks receiving.
- **Acceptance.** O‑8 passes; measured field‑accuracy recorded (informational, not a gate).
- **Exit Criteria.** No path imports an OCR line without verification.
- **Owner.** Devices + SME.

## 11. Printing Testing
- **Objective.** Prove printing is **enqueue‑and‑forget and never blocks a sale**; documents re‑print from the retained record (DP‑14, API §14.13).
- **Scope.** Bill (ESC/POS), label (TSPL/ZPL), A4/PDF; the print queue (`getQueue`/`getJob`/`getPrinters`/`cancel`).
- **Preconditions.** LAB printers; a paper‑out / offline switch.
- **Test Data.** A settle with the printer down; a stuck job.
- **Execution Steps.** Settle with printer offline → **sale completes**, job queues + retries; hand‑write fallback offered; reprint from the bill; cancel a stuck job.
- **Expected Result.** `DEVICE_UNAVAILABLE` queues, never blocks; the bill **is** the receipt and re‑prints.
- **Failure/Recovery.** Queue + retry; manual fallback.
- **Acceptance.** Sale completes with printer down; reprint proven.
- **Exit Criteria.** No print call on the serving critical path awaits the device.
- **Owner.** Devices.

## 11a. Courier (WhatsApp) Testing
- **Objective.** Prove the messaging courier (WhatsApp Cloud API, ADR‑019) is **opt‑in, privacy‑preserving, offline‑queued, and never blocks a workflow**.
- **Scope.** Reminder/notification egress via `MessagingCourier`; opt‑in gate; no‑phone skip; API‑down/rate‑limit backoff; delivery/queued state.
- **Preconditions.** LAB rig; a courier stub that can simulate success, API‑down, and rate‑limit.
- **Test Data.** An opted‑in customer, an opted‑out customer, a **no‑phone** customer (phone=null, O‑16); courier reachable / down / rate‑limited.
- **Execution Steps.** Raise a reminder → assert opt‑in enforced (opted‑out never messaged); **no‑phone → skipped honestly**, never fabricated; courier down/rate‑limited → **queued in the outbox with backoff**, workflow unaffected; on recovery → drains idempotently (no duplicate send).
- **Expected Result.** Egress is off the serving path; privacy honoured; nothing lost, nothing double‑sent.
- **Failure/Recovery.** Courier fault → queue + backoff; auto‑drain on recovery.
- **Acceptance.** O‑16 honoured; opt‑in enforced; queue drains without duplication.
- **Exit Criteria.** Courier failure‑mode matrix green.
- **Owner.** Devices + SRE.

## 12. Recall Testing
- **Objective.** Prove a recall is **batch‑scoped** and fully traceable (hold/sold/to‑whom) with exposure computed from sales (INV‑20, U2).
- **Scope.** `recall.issue` → `computeExposure` → `withdraw`; buyer exposure; billing block on recalled batch.
- **Preconditions.** Seeded sales binding batches to buyers.
- **Test Data.** A batch sold to several buyers + still‑on‑shelf holdings.
- **Execution Steps.** Issue recall on the named batch → assert exposure = exact buyer set + holdings; withdraw → assert only that batch blocked at the counter; assert **no over‑wide** withdrawal of sibling batches.
- **Expected Result.** Trace assembles itself; recall never exceeds the named batch (`RECALL_NOT_FOUND` for others).
- **Failure/Recovery.** GC.
- **Acceptance.** Exposure exact; scope contained; Shield turns red until withdrawn.
- **Exit Criteria.** Recall scenario green; compliance record produced.
- **Owner.** Core + SME.

## 13. Cold‑chain Testing
- **Objective.** Prove excursion detection gates the open and renders affected stock **non‑dispensable before it can reach the counter** (O‑2, W1/W9).
- **Scope.** Sensor poll; excursion event (once); open‑gate; disposition; "no record" honesty.
- **Preconditions.** LAB cold‑chain sensor; a simulated overnight excursion + a silent‑sensor case.
- **Test Data.** Temperature trace crossing threshold; a sensor that reports nothing.
- **Execution Steps.** Simulate excursion → attempt open → **blocked** until disposition; affected lots segregated non‑dispensable; silent sensor → honest **"no record"**, never fabricated.
- **Expected Result.** Open cannot complete over an unresolved excursion; readiness receipt records the outcome.
- **Failure/Recovery.** Sensor down → "no record" + last‑good; disposition resolves.
- **Acceptance.** O‑2 passes; no non‑dispensable stock reaches billing.
- **Exit Criteria.** Cold gate wired to the open workflow.
- **Owner.** Devices + SME.

## 14. Inventory Testing
- **Objective.** Prove FEFO selection, expiry transitions, reconciliation drift, and physical‑truth‑aware availability (INV‑4/5/6/9/10).
- **Scope.** `findSaleableBatch` FEFO; ExpirySweep transitions; segregation; adjust/reconcile drift; return windows.
- **Preconditions.** Seeded batches spanning expiries/statuses.
- **Test Data.** Batches at boundary expiries; a physical‑vs‑record mismatch; a segregated/expired/recalled lot.
- **Execution Steps.** Query FEFO → first‑expiry, excluding segregated/expired/recalled; run ExpirySweep → correct Short‑Dated/Expired transitions (idempotent); force a count mismatch → **drift** surfaced, never silent.
- **Expected Result.** Availability never a bare screen number; transitions checkpointed (no double transition).
- **Failure/Recovery.** GC.
- **Acceptance.** O‑4/O‑7/O‑12 pass; FEFO p95 < 40 ms (§21).
- **Exit Criteria.** Inventory scenarios green.
- **Owner.** Core + SME.

## 15. Billing Testing
- **Objective.** Prove the counter spine and the **atomic four‑knots settle** (O‑1), substitution proposal (O‑6), register enforcement, park/resume.
- **Scope.** Identify→clear→batch→counsel→record→settle; `sale.settle` four events; scheduled register; udhar; void/return; park/resume.
- **Preconditions.** Seeded catalogue, customer/patient, a scheduled drug.
- **Test Data.** A cash sale, a scheduled sale, an udhar sale, a stockout→substitution, a return; two concurrent parked sales.
- **Execution Steps.** Settle → assert `SaleSettled`+`StockDecremented[]`+`ScheduledRegisterEntryClosed?`+`UdharExtended?` **atomic** (all‑or‑none); crash mid‑settle → **no partial** (replay clean); substitution proposes (never swaps); a scheduled sale cannot settle without its register entry; park a half‑sale → resume shows what was verified, **no cross‑contamination**.
- **Expected Result.** Four knots atomic; price ≤ batch MRP enforced (`PRICE_ABOVE_MRP`); refusal is recorded, never silent.
- **Failure/Recovery.** Crash → replay yields zero‑or‑one settle; cart reappears from events.
- **Acceptance.** O‑1, O‑6, O‑16 pass; settle < 200 ms (§21).
- **Exit Criteria.** Billing scenarios green.
- **Owner.** Core + SME.

## 16. Compliance Testing
- **Objective.** Prove continuous inspection‑readiness: artifacts **producible from where they were made**, register current, `produce` **read‑only** (O‑3), readiness = by‑product of work.
- **Scope.** Register, retained Rx, invoices, cold‑chain proof, licence, readiness status; recall & inspection walks.
- **Preconditions.** A simulated day's events; compliance tests read the **event store** (Standards §5.3).
- **Test Data.** Scheduled sales, receipts, an excursion, a licence near expiry.
- **Execution Steps.** Produce each artifact → assert **no mutation**; assert readiness green or gaps **explicit** (never fabricated, NN‑5); run the inspector‑walk → every asked artifact produced without a hunt.
- **Expected Result.** O‑3 holds; readiness reconstructs from events; register = Σ scheduled sales.
- **Failure/Recovery.** GC.
- **Acceptance.** Compliance suite green; artifacts produced offline.
- **Exit Criteria.** No compliance read touches logs; every statutory artifact producible.
- **Owner.** Core + SME.

## 17. Recovery Testing (crash/replay)
- **Objective.** Prove crash‑safety: **zero‑or‑one committed event** per crash; projections rebuild; carts/drafts reappear (Database §13.5).
- **Scope.** Kill‑at‑every‑step harness across settle, receive, disposition, sync.
- **Preconditions.** `tests/recovery` harness with fault injection.
- **Test Data.** Process kill during each tx phase; a corrupt projection.
- **Execution Steps.** Kill mid‑tx → restart → assert WAL left zero‑or‑one event; drop/corrupt a projection → rebuild from events → identical; resume a parked cart post‑crash.
- **Expected Result.** No partial four‑knots; no lost committed event; clean replay.
- **Failure/Recovery.** Fast‑forward from checkpoints or full replay.
- **Acceptance.** Crash/replay harness 100% green (release gate).
- **Exit Criteria.** Every write path fault‑injected.
- **Owner.** Core + SRE.

## 18. Disaster Recovery
- **Objective.** Prove full‑machine loss is recoverable to **≤ 1 hour of derived work, zero lost committed event** (Database §12).
- **Scope.** Restore from a verified snapshot onto a fresh REF‑PC; replay projections.
- **Preconditions.** A rotated, hashed backup set; a blank machine.
- **Test Data.** The most recent verified snapshot + subsequent WAL.
- **Execution Steps.** Wipe → install → restore verified snapshot → replay → assert state equals pre‑loss; assert restore **refuses** an unverified/corrupt snapshot.
- **Expected Result.** RPO ≤ 1h derived, **0** committed events lost; restore only from a verified snapshot.
- **Failure/Recovery.** Integrity mismatch **fails closed**; fall back to the prior snapshot.
- **Acceptance.** DR drill hits RPO/RTO on REF‑PC.
- **Exit Criteria.** DR runbook rehearsed and signed.
- **Owner.** SRE + Data.

## 19. Backup Validation
- **Objective.** Prove backups are **taken, hashed, rotated, and restorable** (hourly + day‑close + pre‑migration).
- **Scope.** `BackupWorker`; `sys_backups` hash registry; rotation tiers; optional off‑site.
- **Preconditions.** Backup schedule active.
- **Test Data.** A day of snapshots; a deliberately tampered snapshot.
- **Execution Steps.** Assert snapshots at each trigger with a SHA‑256; **restore‑test the latest** automatically (a backup never restore‑tested is treated as failed); tampered snapshot → rejected.
- **Expected Result.** Every backup is verifiable and restorable; rotation keeps N + daily/weekly tiers.
- **Failure/Recovery.** Failed snapshot → alert + keep prior; never overwrite the last good.
- **Acceptance.** Automated restore‑test green; hashes verified.
- **Exit Criteria.** Backup + restore‑test in the monitored schedule.
- **Owner.** SRE + Data.

## 20. Security Testing
- **Objective.** Prove authN/authZ, secret handling, integrity, and OWASP‑relevant hardening (ADR‑022, Standards §5, §8.3).
- **Scope.** Session‑bound actor (never client‑asserted); role gate; keychain secrets; event‑store tamper detection; no PII/secrets in logs; input parsing at the boundary; SQLite via prepared statements (no injection).
- **Preconditions.** Seeded roles; the security scan in CI.
- **Test Data.** A forged actor claim; an over‑privileged command; a tampered event tail; a log scrape.
- **Execution Steps.** Attempt privilege escalation → `PERMISSION_DENIED`; forge actor → `UNAUTHENTICATED`; tamper the event tail → **integrity fails closed** (loud readiness failure); scan logs → **no secrets/PII**; dependency + SAST scan clean.
- **Expected Result.** Authorization enforced at the core; secrets only in the keychain; integrity gate blocks corrupt data; no OWASP‑Top‑10 finding.
- **Failure/Recovery.** Integrity mismatch → fail closed; restore from verified snapshot.
- **Acceptance.** Security scans clean; escalation/tamper tests pass.
- **Exit Criteria.** No high/critical finding open; secret‑scan gate green.
- **Owner.** Sec.

## 21. Performance Testing
- **Objective.** Prove the frozen budgets hold on **REF‑PC** (Blueprint §10, C‑5).
- **Scope.** FEFO `findSaleableBatch` **p95 < 40 ms**; `search.resolve` **p95 < 100 ms**; **settle end‑to‑end < 200 ms**; UI first result < 100 ms; 60 fps table scroll.
- **Preconditions.** REF‑PC; a realistic dataset (≥ 2 years of events, full catalogue).
- **Test Data.** Production‑scale event store + projections.
- **Execution Steps.** Warm + cold runs; measure p50/p95/p99 per budgeted operation under a realistic working set.
- **Expected Result.** Every budget met at p95 on the 4 GB floor.
- **Failure Behaviour.** A missed budget **blocks release**; profile + fix (no budget relaxation without an ADR).
- **Recovery.** N/A (measurement).
- **Acceptance.** All budgets green on REF‑PC.
- **Exit Criteria.** Perf suite in CI with recorded baselines + regression thresholds.
- **Owner.** Perf.

## 22. Stress Testing
- **Objective.** Prove graceful behaviour beyond normal load — no crash, no corruption, no lost event.
- **Scope.** Rapid‑fire settles; a very large cart; a huge recall exposure; a multi‑year expiry sweep.
- **Preconditions.** REF‑PC; exaggerated datasets.
- **Test Data.** 10× peak sale rate; a 500‑line cart; a batch sold to thousands.
- **Execution Steps.** Drive sustained peak → assert no dropped/duplicated event, WAL stays consistent, UI stays responsive or degrades gracefully (skeletons, backpressure), memory bounded.
- **Expected Result.** Degrade, never break; every committed event durable.
- **Failure/Recovery.** Backpressure/queueing; no data loss.
- **Acceptance.** No crash/corruption at 10× peak.
- **Exit Criteria.** Stress profile recorded.
- **Owner.** Perf + Core.

## 23. Load Testing
- **Objective.** Prove sustained real‑world **daily volume** on one premises holds budgets and stays stable over a full day (and a peak festival day).
- **Scope.** A simulated 12‑hour trading day: opens, hundreds–thousands of sales, receiving, deliveries, close.
- **Preconditions.** REF‑PC; a scripted day generator with SME‑realistic mix.
- **Test Data.** A normal day + a 3× festival day.
- **Execution Steps.** Replay the day at real + accelerated rates; track latency drift, WAL growth, projection lag, memory.
- **Expected Result.** Budgets hold all day; projection lag bounded; no unbounded growth.
- **Failure/Recovery.** GC.
- **Acceptance.** A full day + festival day complete within budget.
- **Exit Criteria.** Day‑long soak green.
- **Owner.** Perf.

## 24. Memory Testing
- **Objective.** Prove bounded memory over long uptime on 4 GB — **no leaks** (Standards §25).
- **Scope.** Multi‑day continuous run; projection caches; UI webview; workers.
- **Preconditions.** REF‑PC; a ≥ 72‑hour soak.
- **Test Data.** Continuous synthetic activity.
- **Execution Steps.** Soak ≥ 72h → sample RSS/heap; assert steady‑state (no monotonic growth); caches bounded and event‑invalidated; archival/snapshot bounds live‑DB + replay time.
- **Expected Result.** Flat memory profile; caches reclaimable; no fragmentation runaway.
- **Failure/Recovery.** GC.
- **Acceptance.** No leak over 72h on 4 GB.
- **Exit Criteria.** Memory baseline recorded with a regression threshold.
- **Owner.** Perf.

## 25. Accessibility Testing
- **Objective.** Prove full **keyboard operability** and the a11y baseline (Frontend §4, FP‑8).
- **Scope.** Every screen keyboard‑only; focus order/rings; ARIA roles (rail/dialog/toast); contrast ≥ WCAG AA; status colour always paired with text/icon; reduced‑motion.
- **Preconditions.** Built UI; an automated a11y linter + manual keyboard pass.
- **Test Data.** Each screen; the counter settle by keyboard only.
- **Execution Steps.** Complete a full sale, a receive, and a close **mouse‑free**; run the a11y linter; verify focus traps in overlays; verify no colour‑only signal.
- **Expected Result.** Every workflow completable by keyboard; no AA contrast failure; every icon‑button labelled.
- **Failure/Recovery.** GC.
- **Acceptance.** Automated a11y green + manual keyboard pass signed.
- **Exit Criteria.** A11y checklist complete.
- **Owner.** FE + QA.

## 26. User Acceptance Testing (UAT)
- **Objective.** Prove the system does the pharmacist's real jobs the way the frozen product intends — the **O‑1…O‑18 think‑aloud** plus workflow walkthroughs.
- **Scope.** All 11 workspaces, the three universal capabilities, Standing Awareness.
- **Preconditions.** A staging build; the pharmacist SME + counter staff.
- **Test Data.** Real scripts from the ethnography (open, rush counter, van receipt, month‑end expiry, inspection drill).
- **Execution Steps.** SME performs each workflow think‑aloud; assert zero‑search/zero‑page context‑preservation, dignified refusals, honest availability, quiet‑until‑actionable awareness.
- **Expected Result.** Each workspace "feels like the assistant already knows"; every trust‑breaker dissolved.
- **Failure Behaviour.** A UAT miss → defect triaged against the frozen intent (not a redesign).
- **Recovery.** N/A.
- **Acceptance.** SME sign‑off on all 11 workspaces + O‑1…O‑18.
- **Exit Criteria.** UAT sign‑off recorded.
- **Owner.** Product + SME.

## 27. Pharmacy Pilot Validation
- **Objective.** Prove the system in **one live pharmacy** before wider rollout, without risking the shop.
- **Scope.** Full production build; real stock, real customers, real inspection exposure.
- **Preconditions.** UAT passed; DR rehearsed; support on call; **onboarding data‑migration of opening stock verified (§4a)**.
- **Test Data.** The pharmacy's real operations.
- **Execution Steps.** **Shadow week** (run alongside the incumbent process, reconcile daily) → **assisted cutover** (RxPharma primary, incumbent as safety net) → **independent run**; daily reconciliation of cash, register, and stock; a rehearsed inspection‑readiness drill.
- **Expected Result.** Daily cash/register/stock reconcile; no lost sale; no compliance gap; the pharmacist trusts it unaided.
- **Failure Behaviour.** Any trust‑breaking defect → rollback to incumbent (§29), fix, re‑enter.
- **Recovery.** Incumbent process remains available throughout shadow + assisted stages.
- **Acceptance.** ≥ 2 weeks independent run with clean daily reconciliation + a passed mock inspection.
- **Exit Criteria.** Pilot sign‑off by the pharmacist and the release board.
- **Owner.** Product + SME + SRE.

---

## 28. Rollout Strategy (release stages)

Each stage specifies **Environment · Deployment Steps · Verification Steps · Rollback · Monitoring · Success Criteria.**

### 28.1 Stage DEV (per‑merge)
- **Environment.** Developer machine + CI.
- **Deployment.** Merge to `main` builds a signed installer from `main`.
- **Verification.** Full CI: build, lint, unit, integration, network‑off, coverage ≥ 95%, scenario O‑1…O‑18, performance, security, architecture; installer launches + crash‑recovers.
- **Rollback.** Revert the merge; `main` stays installer‑buildable.
- **Monitoring.** CI dashboards; coverage/perf regression thresholds.
- **Success.** All gates green; installer artifact produced.

### 28.2 Stage LAB (hardware/sync/DR)
- **Environment.** LAB rig (device matrix + two‑PC sync + relay).
- **Deployment.** Install the CI artifact on REF‑PC + peer.
- **Verification.** Hardware matrix (§8–§13), sync/conflict (§6–§7), recovery/DR/backup (§17–§19), onboarding migration (§4a), courier failure modes (§11a), perf/soak (§21–§24), and an **in‑place upgrade drill**: install vN → generate a day of data → upgrade to vN+1 → assert projections rebuilt + data intact + budgets hold → exercise a **rollback** (§29) and assert no data loss.
- **Rollback.** Re‑image REF‑PC from the prior signed installer.
- **Monitoring.** Device health events; sync convergence; memory soak.
- **Success.** Hardware‑absent and hardware‑present matrices green; DR hits RPO/RTO; the upgrade + rollback drill is green.

### 28.3 Stage STAGING (UAT)
- **Environment.** A staging replica with representative data.
- **Deployment.** Install the candidate build; load anonymised representative data.
- **Verification.** UAT (§26) with the SME; a11y (§25).
- **Rollback.** Discard the staging build.
- **Monitoring.** UAT defect log; telemetry sanity.
- **Success.** SME sign‑off; no open P0/P1.

### 28.4 Stage PILOT (one live pharmacy)
- **Environment.** The pilot pharmacy on REF‑class hardware.
- **Deployment.** Verified opening‑stock migration (§4a); **shadow → assisted cutover → independent** (§27); hourly + day‑close backups on from hour one.
- **Verification.** Daily cash/register/stock reconciliation; a mock inspection; support ticket review.
- **Rollback.** §29 — revert to the incumbent process; the event store is retained and re‑playable.
- **Monitoring.** Readiness shield, backup age/hash, integrity check, crash telemetry, daily reconciliation variance.
- **Success.** ≥ 2 weeks clean independent run; pharmacist trust; passed mock inspection.

### 28.5 Stage GENERAL ROLLOUT (staged fleet)
- **Environment.** Additional pharmacies, onboarded in **small waves**.
- **Deployment.** Per‑site verified stock migration (§4a) + guided cutover; each site starts single‑PC (sync optional, §6).
- **Verification.** Per‑site day‑one checklist (open, settle, receive, close, backup, readiness); first‑week daily reconciliation.
- **Rollback.** Per‑site rollback (§29) without affecting other sites (single‑premises isolation).
- **Monitoring.** Per‑site readiness + backup + crash telemetry; wave health review before the next wave.
- **Success.** Each wave clean before the next opens; no systemic defect.

---

## 29. Rollback Strategy
- **Objective.** Guarantee a **safe, data‑preserving** reversion at any stage.
- **Scope.** App version rollback (reinstall prior signed installer); site rollback to the incumbent process; a bad migration rollback; **rollback after the newer version wrote forward‑`schema_ver` events**.
- **Preconditions.** Prior signed installer retained; every migration behind a **verified backup**; the event store is append‑only; **event evolution is additive/forward‑compatible** (ADR‑010) so an older reader tolerates unknown fields.
- **Execution Steps.** Detect a release‑blocking defect → stop the wave → reinstall the prior installer (or restore the pre‑migration verified snapshot) → replay projections → reconcile the day → resume on the incumbent if needed.
- **Forward‑schema rule (event‑sourced rollback).** If the newer version already appended events at a higher `schema_ver`, one of two paths applies: **(a)** if evolution was **additive/forward‑compatible**, the prior version reads them (ignoring unknown fields) and continues; **(b)** if a **breaking** change occurred, the rollback **restores the pre‑upgrade verified snapshot** and re‑applies only compatible events, quarantining forward‑only events for the fix — **never silently discarding a committed event**.
- **Expected Result.** **No committed event lost**; the pharmacy keeps trading; forward data remains replayable when the fix ships.
- **Failure Behaviour.** If a restore fails verification, escalate to DR (§18) from the last verified snapshot.
- **Recovery / Acceptance.** Day reconciles post‑rollback; zero committed‑event loss; a **rollback test** writes forward‑`schema_ver` events, rolls back, and asserts no loss/misread (path a or b).
- **Exit Criteria.** Rollback runbook + forward‑schema test rehearsed in LAB before pilot (§28.2).
- **Owner.** SRE + Data.

---

## 30. Monitoring
- **Objective.** Make shop health **glanceable and local‑first** (Standing Awareness is the operational surface; ADR‑001).
- **Scope.** Readiness Shield (cold/recall), backup age + hash, integrity‑check result, projection‑checkpoint lag, outbox depth + sync status, device health, crash count, daily reconciliation variance.
- **Preconditions.** The core emits `tracing` counters/durations (Backend §6); the UI renders live awareness.
- **Execution/Expected.** Each signal is visible **in‑app** (no external dependency required); a red state links to its resolving workspace; monitoring is a **by‑product of the events**, not a separate pipeline.
- **Failure/Recovery.** Loss of an optional off‑site telemetry sink never affects the shop.
- **Acceptance.** Every release‑critical signal has an in‑app surface.
- **Exit Criteria.** Monitoring checklist mapped to signals.
- **Owner.** SRE + FE.

## 31. Logging
- **Objective.** Structured, correlated diagnostics for **offline field triage** — **logging is not auditing** (Standards §5.3).
- **Scope.** `tracing` lines carrying `correlation`/`hlc`/`device`/`actor`; **no PII/secrets**; rotated/discardable.
- **Preconditions.** Log config validated at boot.
- **Execution/Expected.** A field issue is diagnosable from correlated logs without the network; compliance never reads logs (reads the event store).
- **Failure/Recovery.** Log sink full → rotate; never block a workflow.
- **Acceptance.** Secret/PII scan of logs clean; correlation present on every line.
- **Exit Criteria.** Log‑hygiene gate green.
- **Owner.** Core + Sec.

## 32. Telemetry
- **Objective.** Capture **non‑PII** interaction + system telemetry to improve the product without violating privacy (Frontend FP‑15).
- **Scope.** Screen views, action latency, error codes, device fallbacks, perf timings; **opt‑in**, offline‑queued, aggregate.
- **Preconditions.** Telemetry disabled = product unaffected (feature flag).
- **Execution/Expected.** Telemetry carries **no patient/customer identifiers**; it queues offline and ships opportunistically; it never gates a workflow.
- **Failure/Recovery.** Sink unreachable → queue/drop; no effect on serving.
- **Acceptance.** Privacy review passes; no identifier in any telemetry field.
- **Exit Criteria.** Telemetry schema privacy‑reviewed.
- **Owner.** SRE + Sec.

## 33. Alerting
- **Objective.** Turn a fact into a **loud, actionable** alert **only when it becomes consequential** (quiet‑until‑actionable; PB‑10).
- **Scope.** Cold excursion, un‑withdrawn recall, integrity failure, backup‑missed/aged, unreconciled day, poisoned sync event, licence near expiry.
- **Preconditions.** Thresholds defined per signal.
- **Execution/Expected.** Each alert is **in‑app first** (Shield/bell), escalates on persistence, links to its resolving workspace, and clears on resolution; alerts are ranked by consequence, never noisy.
- **Failure/Recovery.** A missed optional external notification never suppresses the in‑app alert.
- **Thresholds (SLOs — warn / critical).** Backup age > 90 min / > 3 h · projection‑checkpoint lag > 30 s / > 5 min · outbox depth > 100 / > 1000 or oldest item > 1 h · daily reconciliation variance > ₹0 (flagged) / unresolved at close · integrity check ≠ ok → **critical (fail closed)** · cold excursion or un‑withdrawn recall → **critical** · licence < 60 d / < 15 d. Each threshold is configurable per site with these defaults.
- **Acceptance.** Every release‑critical condition has a defined alert + **quantified threshold** + owner + runbook link.
- **Exit Criteria.** Alert catalogue + threshold table complete.
- **Owner.** SRE.

## 34. Incident Response
- **Objective.** A defined path from detection → containment → recovery → learning, protecting the shop and the pharmacist's name.
- **Scope.** Severity ladder (S1 = shop can't trade / compliance at risk; S2 = degraded; S3 = cosmetic); runbooks for the alert catalogue (§33).
- **Response targets (defaults, per site‑contract).** **S1** — acknowledge ≤ 15 min, restore‑to‑trading (via fallback/rollback) ≤ 1 h, fix/RCA ≤ 24 h. **S2** — acknowledge ≤ 1 h, workaround ≤ 1 business day, fix ≤ 5 business days. **S3** — acknowledge ≤ 1 business day, fix in the normal update cadence.
- **Preconditions.** On‑call rota; runbooks; the DR/rollback drills rehearsed.
- **Execution Steps.** Detect (alert/report) → triage severity → contain (fail closed / fallback / rollback) → recover (restore/replay/reconcile) → **blameless post‑incident review** → regression fixture added (GC‑Failure).
- **Expected Result.** S1 keeps the shop trading via fallback/rollback within the **response target above**; no committed‑event loss; a learning is captured.
- **Failure/Recovery.** Escalate to DR (§18) if containment fails.
- **Acceptance.** Every S1/S2 alert has a rehearsed runbook and meets its response target.
- **Exit Criteria.** Incident runbooks signed; on‑call ready; targets agreed.
- **Owner.** SRE.

## 35. Production Support
- **Objective.** Sustain the live shop: onboarding, day‑one support, updates, and the feedback loop back to the frozen backlog.
- **Scope.** Opening‑stock migration (§4a), staff training, update cadence (behind verified backups), support SLAs, defect intake.
- **Support SLAs (defaults, per site‑contract).** Trading‑hours support channel; incident acknowledgement/restore per the §34 severity targets; a **verified backup confirmed daily**; updates delivered in scheduled windows (never mid‑trading) behind a verified backup and a rehearsed rollback; onboarding migration (§4a) reconciled before cutover.
- **Preconditions.** Pilot passed; runbooks + training materials ready.
- **Execution Steps.** Guided onboarding + stock migration (§4a) → day‑one on‑site/remote support → periodic updates (backup → migrate forward‑only → verify → rollback‑ready, §29) → triage field defects against the frozen artifacts (a change to frozen behaviour requires an ADR, Standards §1.5).
- **Expected Result.** Updates never risk data (verified backup + forward‑only + rollback); field defects are reproduced from captured event streams.
- **Failure/Recovery.** Bad update → rollback (§29); data preserved.
- **Acceptance.** Support SLAs met; every field defect reproduced deterministically.
- **Exit Criteria.** Support model staffed and documented.
- **Owner.** SRE + Product.

---

## 36. Production Readiness Gate (go/no‑go — all mandatory)

The release board ships **only** when every item is green:

| # | Gate | Source |
|---|---|---|
| 1 | Unit + domain‑core coverage **≥ 95% line+branch**; every INV/CON rule has a named test | §1, Build Plan §C |
| 2 | Every command/query/event has a green integration test; four‑knots atomic | §2, O‑1 |
| 3 | IPC contract tests green; no schema/error‑code drift; actor session‑bound | §3 |
| 4 | Event store append‑only; every projection rebuild‑equals‑original | §4 |
| 5 | **Network‑off** suite 100% green | §5 |
| 6 | Sync converges by HLC; **sync‑off = single‑PC**; poisoned event quarantined | §6–§7 |
| 7 | Full hardware **present/absent** matrix green; nothing blocks the floor | §8–§13 |
| 8 | Barcode never‑guess; OCR never‑silent‑import; print never‑blocks | §9–§11 |
| 9 | Recall batch‑scoped + traceable; cold‑gate blocks open on excursion | §12–§13 |
| 10 | Inventory FEFO/expiry/drift correct; Billing four‑knots + register + park/resume | §14–§15 |
| 11 | Compliance artifacts producible; `produce` read‑only; readiness from events | §16 |
| 12 | Crash/replay green; **DR** hits RPO(≤1h derived)/RTO; backups restore‑tested; **upgrade + rollback drill green (forward‑schema safe)** | §17–§19, §28.2, §29 |
| 13 | Security scans clean; integrity fails closed; no PII/secret in logs | §20 |
| 14 | **Perf budgets** hold on REF‑PC; 72h memory soak flat; day + festival load stable | §21–§24 |
| 15 | Accessibility: keyboard‑complete + WCAG AA | §25 |
| 16 | **UAT** + **O‑1…O‑18** signed off; **Pilot** ≥ 2 weeks clean + mock inspection passed | §26–§27 |
| 17 | Rollout waves defined; **rollback** rehearsed; monitoring/alerting/incident runbooks signed with **quantified thresholds + response SLAs** | §28–§35 |
| 18 | Architecture test green (acyclic graph, core purity, **E01–E27 owned once**); `main` installer‑buildable | §0.4, Repo Design §12 |
| 19 | **Onboarding data migration** reconciles to source; **courier** opt‑in/no‑phone/queue proven | §4a, §11a |

**Definition of Production‑Ready.** RxPharma is production‑ready when all 19 gates are green **on REF‑PC and in one live pilot**, every frozen artifact is honoured (no contradiction, no un‑ADR'd change), and the pharmacist trusts the shop to open, serve, receive, reconcile, and face an inspector **without the network and without fear**.

---

*End of Integration, Testing & Production Readiness Specification. It validates the frozen system exactly as designed: deterministic and event‑sourced, offline‑first, four‑knots‑atomic, hardware‑degrading, compliance‑ready, crash‑ and disaster‑recoverable — proven on the 4 GB floor and in one real pharmacy before any second one opens. Nothing here redesigns; everything here proves.*
