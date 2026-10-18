# RxPharma — Module Specifications · Index & Conventions

**Phase 15 · Implementation specifications for every engineering module**

**Status:** Canonical. This folder contains one **independently implementable** specification per engineering module. This index defines the **shared conventions** every module spec references, so each module file stays focused on what is unique to it. Read this first, then any module file can be picked up on its own.

**Grounded in (frozen + engineering):** [Domain Design](../Domain%20Design/RxPharma%20-%20Domain%20Design%20Specification.md) (entities E01–E27, INV/CON/POL) · [Entity State Machine Library](../State%20Machine%20Design/RxPharma%20-%20Entity%20State%20Machine%20Library.md) · [Information Architecture](../Information%20Architecture/RxPharma%20-%20Information%20Architecture.md) (W1–W11, U1–U3) · [Workflow Library](../Workflow%20Design/RxPharma%20-%20Workflow%20Library.md) (WF‑01…37) · [Blueprint](../Engineering%20Design/RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) · [Build Plan](../Engineering%20Design/RxPharma%20-%20Engineering%20Build%20Plan%20&%20Delivery%20Roadmap.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md) · [Standards Manual](../Engineering%20Design/RxPharma%20-%20Engineering%20Standards%20Manual.md).

---

## The module map

| # | Module | Context / Workspace | Milestone | Owns entities |
|---|---|---|---|---|
| 01 | **Receiving** | Procurement (receipt) · W3 | M2 | E08, E09, E10, Invoice Line |
| 02 | **Inventory** | Inventory & Batch (Core) · W1/W3/W6/W9 | M2–M3 | E03, E04, E05, Shelf, Cold readings |
| 03 | **Billing** | Dispensing & Commerce (Core) · W2/W8 | M1 | E17, E18, E20, E21, Sale Line |
| 04 | **Customers** | Customer Credit + Patient · W2/W7 | M1→M7 | E15, E16, E14, E23, E24 |
| 05 | **Distributor** | Procurement (ordering) · W4 | M5 | E06, E07, E02 |
| 06 | **Payments** | Procurement (money) · W5 | M5 | E19, E11 (application) |
| 07 | **Compliance** | Regulatory (Core duty) · W1/W9/W10 | M3–M4 | E13(ret.), E26, E27, Readiness |
| 08 | **Search** | Universal U1/U2 (all) | M1→M2 | brand↔salt index (read model) |
| 09 | **Reporting** | Standing Back · W11 | M8 | none (projections) |
| 10 | **Notifications** | Standing Awareness (all) | M1→M7 | none (derived) |
| 11 | **OCR** | HAL subsystem | M2 | none (adapter + jobs) |
| 12 | **Barcode** | HAL subsystem | M1–M2 | none (adapter) |
| 13 | **Printing** | HAL subsystem | M1–M2 | none (adapter + jobs) |
| 14 | **Hardware** | HAL substrate | M0 | none (ports + registry) |
| 15 | **Administration** | Cross‑cutting · Settings | M0 | Users, Device, config, backup |

**Dependency direction (ADR‑011).** Every module depends **inward** on the domain kernel and communicates **outward only via events**. No module reads or writes another module's tables. Subsystems (OCR/Barcode/Printing/Hardware) are reached only through HAL **ports**.

```mermaid
flowchart LR
  HW[14 Hardware ports] --> OCR[11 OCR]
  HW --> BAR[12 Barcode]
  HW --> PRN[13 Printing]
  BAR --> BILL[03 Billing]
  BAR --> RCV[01 Receiving]
  OCR --> RCV
  RCV --> INV[02 Inventory]
  INV --> BILL
  BILL --> CUST[04 Customers]
  RCV --> PAY[06 Payments]
  DIST[05 Distributor] --> RCV
  INV --> COMP[07 Compliance]
  BILL --> COMP
  SRCH[08 Search] --- BILL
  ALL[all modules] --> NOTIF[10 Notifications]
  ALL --> RPT[09 Reporting]
  ADMIN[15 Administration] --- HW
```

---

## Shared conventions (referenced by every module)

### C‑1 · Command envelope (CQRS write side, ADR‑008)
```jsonc
// Request
{ "command":"<module.verb>", "correlation":"<uuidv7>", "actor":"pharmacist:<id>",
  "device":"<device-id>", "payload":{ … } }
// Success
{ "ok":true, "events":["<Event>", …], "result":{ … }, "hlc":"<hlc>" }
// Rejected (a rule fired — not a crash)
{ "ok":false, "error":{ "code":"<MACHINE_CODE>", "rule":"<INV/CON id>",
  "message":"<human guidance>", "recoverable":true } }
```
Commands are **transactional** (one SQLite tx: event append + projection + outbox) and **idempotent** by `correlation` (ADR‑009). Validation is in the domain core (ADR‑008); the UI's checks are courtesy only.

### C‑2 · Event metadata (append‑only store, ADR‑006/007)
Every event row carries: `event_id`(uuidv7), `aggregate`, `aggregate_id`, `seq`, `type`, `payload`(versioned JSON), `schema_ver`, `hlc`, `wall_time`, `actor`, `device`, `correlation`, `causation`, `checksum`(SHA‑256). Events are **past‑tense facts**; the store is insert‑only.

### C‑3 · Table conventions (ADR‑007)
Projection rows carry audit fields: `created_at/by`, `updated_at/by`, `source_event_id`, `hlc`, `version`. **Audit‑critical tables are insert‑only** (`sales`, `sale_lines`, `scheduled_register`, `purchase_invoices`, `credit_entries`, `cold_store_readings`, `event_store`); corrections are **compensating events**. Trivial master data may soft‑delete via `voided_at/reason`. Money/MRP/quantity are typed value objects, never raw primitives (Standards §9.1).

### C‑4 · Test taxonomy (every module's "Testing requirements" uses these)
**Unit** (domain rules), **Integration** (module + SQLite), **Workflow** (WF‑* end‑to‑end), **Scenario** (pharmacist think‑aloud O‑1…O‑18), **Crash** (kill mid‑command), **Offline** (network‑off), **Recovery** (drop projection → replay), **Performance** (budgets C‑5), **Compliance** (over the event store), **Regression** (permanent fixtures). Domain‑core coverage ≥ 95%; every touched INV/CON id maps to a named test.

### C‑5 · Performance budgets (on the 4 GB Windows reference PC, Blueprint §10)
`search.resolve` p95 < 100 ms · `sale.settle` p95 < 200 ms · generic command p95 < 150 ms · query p95 < 80 ms · cold start < 3 s · replay 1M events < 60 s. Reads hit projections; quantities are incremental folds; hot paths are indexed.

### C‑6 · Default Offline behaviour (ADR‑001, unless a module states otherwise)
**Fully offline.** All logic and data are local; no workflow awaits the network. Network I/O exists only in adapters behind a queue/outbox and never on the serving critical path.

### C‑7 · Default Recovery behaviour (Blueprint §4.5)
Crash mid‑command leaves **zero or one** committed event (WAL); retry with the same `correlation` de‑duplicates; projections fast‑forward from checkpoint or fully replay; carts/drafts are events and reappear as left; a checksum mismatch raises a **loud readiness failure** rather than trading on corrupt data.

### C‑8 · Definition of Done (every module's "Acceptance criteria" implies these)
Blueprint §12 + Standards §19: implemented to the frozen spec, tested (C‑4), workflow‑ and scenario‑validated, offline‑validated, performance‑validated, compliance‑validated, recoverable, regression‑free, secure/private, documented, and **no frozen artifact changed without an ADR**.

### C‑9 · Owned Workflows (per IA workspace map; every module's "Owned Workflows" is read here)
**Receiving:** WF‑10,11,12,13,14,15,16 · **Inventory:** WF‑19,20,21,24,36,37 · **Billing:** WF‑25,26,27,28,29,30,31,33,34 · **Customers:** WF‑32 · **Distributor:** WF‑07,08,09 · **Payments:** WF‑06,17 · **Compliance:** WF‑01,02,03,22,23,35 · **Reporting:** WF‑04,05 · **Search:** U1/U2 (universal capability, no WF) · **Notifications:** Standing Awareness (no WF) · **OCR / Barcode / Printing / Hardware / Administration:** subsystems / cross‑cutting (no WF).

### C‑10 · Concurrency (default per Standards §23 / ADR‑014 / API §8)
Single‑writer per aggregate with optimistic concurrency (`expectedSeq`); no shared mutable global state; quantities/balances are event folds, merges are union/fold, LWW only for trivial fields. A module notes only its exceptions (e.g., Billing serialises each sale; Inventory folds concurrent batch decrements; read‑side modules are lock‑free).

### C‑11 · Security Requirements (default per Standards §10/§27 + API §8 role matrix)
Every command carries an accountable actor; safety‑, money‑, and compliance‑bearing commands require the **pharmacist** role, setup requires **admin** (DC‑11). Secrets live only in the OS keychain; no PII/secrets in logs; parameterized SQL; least‑privilege IPC. A module notes only its role specifics.

### C‑12 · Error Handling (default per §14 Edge cases + Standards §4)
Domain rejections carry a rule code and are guidance, not crashes; infra errors degrade gracefully; nothing is swallowed; external input (OCR, barcode, scan, file, IPC) is validated at the edge.

### C‑13 · Dependency semantics (Repository Design §4/§20/§21)
A module's §10 Dependencies denote **runtime event/data‑flow over the kernel bus and injected ports**, not compile‑time crate references. Contexts never depend on each other at compile time; the crate graph is acyclic. Read‑side modules build their **own** projections from consumed events and never read another context's tables or query APIs.

> **How to read a module spec.** Each file has the same 19 sections. Where a section is fully covered by a convention above, the module writes "per C‑x" and adds only what is unique. This keeps every spec self‑contained yet non‑repetitive.
