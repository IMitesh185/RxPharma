# RxPharma — API & Contract Specification

**Phase 16 · The Contract Freeze**

**Status:** Canonical and **frozen** at contract version **v1**. This is the single source of truth for every contract in RxPharma — Commands, Queries, Events, DTOs, error codes, permissions, idempotency, transaction boundaries, serialization, versioning, and backward compatibility. It specifies **contracts only** — no implementation. Once a contract appears here it may change **only additively** and **only via an ADR** (§13).

**Grounded in:** [Blueprint §5](../Engineering%20Design/RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md) (006, 007, 008, 009, 010, 011) · [Standards §4–9](../Engineering%20Design/RxPharma%20-%20Engineering%20Standards%20Manual.md) · [Module Specifications](../Module%20Specifications/RxPharma%20-%2000%20Index%20&%20Conventions.md) (per‑module commands/queries/events).

---

## 0. API topology — what contracts exist (and what does not)

RxPharma is **local‑first with no application server** (ADR‑001/011). Therefore:

- **There are NO public REST/HTTP APIs in the core.** The entire application API surface is **local IPC** between the TypeScript UI and the Rust core, expressed as **CQRS**: **Commands** (mutations) and **Queries** (reads).
- **Internal APIs** are the in‑process **event bus** (Events) and the **HAL ports** (device traits). Ports are internal Rust contracts, not remotely callable; they are frozen in the Module Specs and summarized here.
- **The only network‑facing contracts** are two **egress adapters**, both optional and off the critical path: the **Sync Relay protocol** and the **WhatsApp Courier** (§12).

```mermaid
flowchart LR
  UI["TypeScript UI"] -- "Command (IPC)" --> CORE["Rust Core (CQRS)"]
  UI -- "Query (IPC)" --> CORE
  CORE -- "Event (in‑process bus)" --> CORE
  CORE -- "Port call" --> HAL["HAL ports"]
  CORE -. "outbox (optional)" .-> RELAY["Sync Relay (egress)"]
  CORE -. "queued (optional)" .-> WA["WhatsApp Courier (egress)"]
```

**Four contract kinds are frozen here:** `Command`, `Query`, `Event`, `DTO`. Two egress protocols are frozen in §12.

---

## 1. Contract kinds & their guarantees (the meta‑contracts)

| Kind | Direction | Mutates? | Idempotent | Transactional | Versioned by |
|---|---|---|---|---|---|
| **Command** | UI → Core | Yes (via domain → events) | Yes, by `correlation` | Yes — one SQLite tx | envelope `v` + additive fields |
| **Query** | UI → Core | No (read projections) | N/A (safe, read‑only) | Snapshot read | envelope `v` + additive fields |
| **Event** | Core → Core (bus) + outbox | Is the mutation record | Applied at‑least‑once, idempotently | Emitted inside the command tx | per‑type `schemaVer` + upcasters |
| **DTO** | payload of the above | — | — | — | additive fields + tolerant reader |

---

## 2. Naming conventions (frozen)

- **Commands:** `module.verb` (or `module.subject.verb`), **imperative**, lowerCamel verb. e.g., `sale.settle`, `coldchain.disposition`, `recall.withdraw`.
- **Queries:** `module.getX` / `module.findX`, read‑only. e.g., `inventory.findSaleableBatch`, `udhar.getReceivables`.
- **Events:** **PascalCase past‑tense fact.** e.g., `SaleSettled`, `ExcursionDetected`, `CreditNoteApplied`. Never imperative.
- **DTOs / fields:** **lowerCamelCase** JSON keys. Types PascalCase (`Money`, `BatchRef`, `SaleView`).
- **Error codes:** `SCREAMING_SNAKE_CASE` (§7).
- **Enums (wire):** lower `snake_case` string values (`"cash"`, `"short_dated"`).
- **Terminology:** the Ubiquitous Language is binding — `Bill`≠`Invoice`, `Customer`≠`Patient`, `BatchLot`, `Udhar` (Standards §2.1). Contract names use canonical terms only.

---

## 3. Serialization & canonical types (frozen)

Wire format is **UTF‑8 JSON**. Canonical encodings:

| Type | Encoding | Example |
|---|---|---|
| **Money / Mrp / Price** | integer **paise** (minor units), never float | `3050` = ₹30.50 |
| **Quantity** | non‑negative integer | `2` |
| **BusinessDate** (expiry, due) | ISO‑8601 date `YYYY-MM-DD` | `"2027-03-01"` |
| **Timestamp** (`wallTime`) | ISO‑8601 with offset — **display only**, not ordering | `"2026-07-20T10:42:05+05:30"` |
| **HLC** (ordering) | canonical string `millis.counter.node` | `"1753003325000.7.counter-1"` |
| **Id** (`eventId`,`correlation`) | UUIDv7 string | `"01J…"` |
| **Domain id** (`saleId`,`batchId`) | opaque string (human‑meaningful allowed) | `"S-2047"`, `"DL650-2411"` |
| **Enum** | lower snake string | `"udhar"` |
| **Money split** | object of paise ints | `{ "cash": 21600, "upi": 109400, "udhar": 35300 }` |

**Null vs absent (frozen semantic):** **absent** field = *unknown / not provided*; **`null`** = *known to be absent*. This is load‑bearing: a `Customer.phone: null` means **verified no phone** (the no‑phone customer, O‑16) and suppresses the courier; a missing `phone` means simply unknown. Readers MUST honour the distinction.

**Numbers:** money and quantity are integers; no floats on the wire (avoids rounding drift in a system of record). **Booleans** are explicit. **Unknown fields** are ignored by readers (tolerant reader, §10).

---

## 4. Command contract (write side)

### 4.1 Request envelope (frozen)
```jsonc
{
  "v": 1,                         // contract major version (frozen at 1)
  "command": "sale.settle",       // §2 naming
  "correlation": "01J…",          // UUIDv7 — idempotency key (required)
  "session": "sess_01J…",         // authenticated session token (required, §8.3)
  "actor": "pharmacist:priya",    // accountable identity — BOUND BY the session, never trusted from the client (§8.3, DC‑11)
  "device": "counter-1",          // origin device (required)
  "expectedSeq": 41,              // OPTIONAL optimistic-concurrency guard per aggregate
  "payload": { /* command DTO */ }
}
```

### 4.2 Success response (frozen)
```jsonc
{
  "ok": true,
  "correlation": "01J…",
  "replayed": false,              // true if this was a de-duplicated retry
  "events": ["SaleSettled","ScheduledRegisterEntryClosed","UdharExtended"],
  "result": { /* result DTO — the facts produced */ },
  "hlc": "1753003325000.7.counter-1"
}
```

### 4.3 Rejection response (frozen) — a rule fired, not a crash
```jsonc
{
  "ok": false,
  "correlation": "01J…",
  "error": {
    "code": "PRICE_ABOVE_MRP",   // §7 registry
    "rule": "INV-14",            // frozen domain rule (if domain rejection)
    "category": "validation",
    "message": "Price exceeds batch MRP; cap to MRP.",
    "recoverable": true,
    "retriable": false,
    "details": { "lineId": "L2", "mrp": 3050, "entered": 3400 }
  }
}
```

**Command guarantees:** validated in the core (ADR‑008); **one SQLite transaction** (event append + projection update + outbox enqueue, §9); **idempotent** by `correlation` (§8); bound to an **accountable actor** with a **role gate** (§8). Commands never partially apply.

---

## 5. Query contract (read side)

### 5.1 Request / response (frozen)
```jsonc
// Request
{ "v": 1, "query": "udhar.getReceivables", "actor": "staff:meena",
  "params": { "ageing": true, "limit": 50, "cursor": null } }
// Response
{ "ok": true, "data": [ /* DTOs */ ], "nextCursor": "…", "asOfHlc": "…" }
```

**Query guarantees:** **read‑only** (no events, no mutation); served from **projections** (ADR‑006); **snapshot‑consistent** as of `asOfHlc`; **safe to retry** (no idempotency key needed). Lists use **cursor pagination** (`limit` ≤ 200 default 50; opaque `cursor`). Queries never block on the network (C‑6). A query that references a missing id returns `ok:true` with `data:null` (not an error), except explicit `getX(id)` which may return `NOT_FOUND`.

---

## 6. Event contract (the record of truth)

### 6.1 Event envelope (frozen — matches Index C‑2)
```jsonc
{
  "eventId": "01J…",              // UUIDv7, unique
  "aggregate": "Sale",
  "aggregateId": "S-2047",
  "seq": 42,                       // per-aggregate strictly increasing
  "type": "SaleSettled",
  "schemaVer": 1,                  // per-type; upcast on read (§10)
  "payload": { /* event DTO */ },
  "hlc": "1753003325000.7.counter-1",
  "wallTime": "2026-07-20T10:42:05+05:30",
  "actor": "pharmacist:priya",
  "device": "counter-1",
  "correlation": "01J…",           // originating command
  "causation": "01J…",             // event/command that caused this
  "checksum": "sha256:…"           // payload integrity
}
```

**Event guarantees:** **append‑only & immutable** (ADR‑007); **past‑tense fact**; ordered per aggregate by `seq` and globally by `hlc`; delivered **in‑process synchronously within the emitting command's transaction**, and **at‑least‑once** to the outbox/peers with **idempotent** handlers (§8/§9). Events are the audit record — **never** reconstructed from logs.

---

## 7. Error model & canonical Error Code Registry (frozen)

**Categories:** `validation` (a rule fired / bad input) · `state` (illegal transition) · `not_found` · `permission` · `conflict` (concurrency/idempotency) · `infra` (device/io) · `integrity` (corruption). `recoverable` = the user can act to fix it; `retriable` = a naïve retry may succeed.

| Code | Category | Rule | Recoverable | Retriable | Meaning |
|---|---|---|---|---|---|
| `VALIDATION_FAILED` | validation | — | yes | no | Generic payload/value‑object validation failure. |
| `PRICE_ABOVE_MRP` | validation | INV‑14 | yes | no | Line price exceeds batch MRP (cap offered). |
| `REGISTER_REQUIRED` | validation | INV‑1/2 | yes | no | Scheduled sale needs a register entry before settle. |
| `NOT_EQUIVALENT` | validation | INV‑17 | yes | no | Proposed substitute is not molecule/strength/form‑equivalent. |
| `NOTHING_TO_SETTLE` | validation | — | yes | no | Sale has no lines. |
| `INVALID_AMOUNT` | validation | — | yes | no | Money/quantity out of range. |
| `NO_ACCOUNT` | not_found | — | yes | no | Udhar action on a non‑existent credit account. |
| `RECALL_NOT_FOUND` | not_found | — | yes | no | Withdraw/trace on a non‑existent recall. |
| `RECEIPT_CLOSED` | state | — | yes | no | Discrepancy raised on a closed goods receipt. |
| `NO_EXCURSION` | state | — | yes | no | Disposition with no open cold‑chain excursion. |
| `ILLEGAL_TRANSITION` | state | (varies) | yes | no | Aggregate cannot make this transition (E‑library guard). |
| `UNKNOWN_ARTIFACT` | validation | — | yes | no | `compliance.produce` kind not in the allowed set. |
| `NOT_FOUND` | not_found | — | yes | no | `getX(id)` target does not exist. |
| `UNAUTHENTICATED` | permission | DC‑11 | yes | no | No valid session; `auth.login` required (§8.3). |
| `PERMISSION_DENIED` | permission | DC‑11 | yes | no | Actor lacks the required role (§8). |
| `AGGREGATE_CONFLICT` | conflict | — | yes | yes | `expectedSeq` mismatch (concurrent write); re‑read and retry. |
| `IDEMPOTENT_REPLAY` | conflict | — | — | — | Not an error: the original response is returned with `replayed:true`. |
| `DEVICE_UNAVAILABLE` | infra | — | yes | yes | HAL port/device down; a fallback path exists (never blocks a sale). |
| `INTEGRITY_FAILURE` | integrity | — | no | no | Checksum/backup mismatch → **loud readiness failure** (ADR‑023). |

Rules: a rejection **always** carries a stable `code`; domain rejections **also** carry the frozen `rule`. Messages are human guidance and may be localized; **codes are the contract** and never change meaning.

---

## 8. Permissions, roles & idempotency

### 8.1 Roles (frozen)
`pharmacist` (accountable, DC‑11) · `staff` (assistant — mechanical steps) · `admin` (setup/ops). Every command carries `actor`; **safety‑, money‑, and compliance‑bearing** commands require `pharmacist` (or `admin` for setup). Mechanical steps and all queries allow `staff`.

| Requires **pharmacist** | Allows **staff** | Requires **admin** |
|---|---|---|
| `sale.settle`, `sale.void`, `sale.confirmSubstitute`, `sale.selectBatch`, `return.accept`, `coldchain.disposition`, `coldchain.confirmIntact`, `recall.issue/withdraw`, `inventory.adjust/segregate/reconcile`, `receiving.acceptGoods`, `payments.record/applyCreditNote`, `udhar.settle/markBadDebt`, `compliance.produce`, `order.place`, `scheme.accept/decline` | `sale.start/addLine/proposeSubstitute/counsel/park/resume`, `receiving.importInvoice/openReceipt/verifyLine/raiseDiscrepancy`, `customer.upsert`, `udhar.extend/record`, `order.compose`, all `*.get*` queries, `search.*`, `notifications.*` | `admin.setRole`, `admin.registerDevice`, `admin.backupNow`, `admin.restore`, `admin.runIntegrityCheck`, `admin.setConfig`, `admin.setSync`, `hardware.*` |

### 8.2 Idempotency (frozen, ADR‑009)
- Every command **MUST** carry a client‑generated `correlation` (UUIDv7). The core records it in `command_log` (unique).
- A repeat with the **same** `correlation` returns the **original** response with `replayed:true` and applies **no** new effect — safe across crash, double‑click, and sync.
- Clients MUST persist the in‑flight `correlation` and reuse it on retry (never regenerate).
- Optional `expectedSeq` gives per‑aggregate optimistic concurrency; a mismatch yields `AGGREGATE_CONFLICT` (retriable after re‑read).
- Queries are naturally idempotent and need no key.

### 8.3 Authentication & session (frozen)
- **Local, offline‑first — no remote auth server.** A user authenticates to the device with `auth.login` (`{userId, secret}`), verified against the Administration user store (Module 15); the secret is checked against a keychain‑held credential (ADR‑022) and never leaves the device.
- **`auth.login` establishes a session** (`{sessionId, actor, role, expiresAt}`); `sessionId` is attached to every subsequent command as `session` (§4.1). **The core derives `actor` and `role` from the session — a client‑asserted `actor` is never trusted.**
- **No mutating command is accepted without a valid, unexpired session** → `UNAUTHENTICATED` (§7); the role check (§8.1) then applies to the session's `role`.
- **`auth.logout`** (`{sessionId}`) ends the session; sessions expire on inactivity and at shop close. Queries also require a session; any authenticated role suffices unless §8.1 restricts.
- **Offline & local:** authentication never contacts the network (C‑6); sessions are device‑local and are not synced.

---

## 9. Transaction boundaries (frozen)

- **One command = one SQLite transaction** = { append event(s) → update projection(s) → enqueue outbox row(s) }. All‑or‑nothing (Standards §8.2).
- **A command may emit multiple events across aggregates within that single transaction when they form one atomic business invariant.** The canonical case is `sale.settle` — the **four knots** (stock decrement, sale/bill, scheduled register, udhar) commit **together or not at all** (O‑1). This atomic set is enumerated per command in §11.
- **Derived reactions are not part of the command's atomic boundary.** Cross‑cutting projections (Notifications/Standing Awareness, Reporting) are built from the **committed** events and are **idempotent**; they never widen a command's transaction and never block it.
- **Events cannot cross a transaction to a partial state:** a subscriber that emits a *new* command/event does so in its **own** subsequent transaction (a saga step), keyed by `causation`+`correlation` for idempotency.
- **Queries** run outside write transactions on a consistent snapshot; they take no locks that could stall the counter.

---

## 10. Versioning & backward‑compatibility strategy (frozen)

**Three independent version axes:**
1. **Envelope `v`** — the command/query contract major. **Frozen at `v1`.** A breaking envelope change bumps to `v2` (new surface, both supported during migration).
2. **Event `schemaVer`** — per event **type**, integer. Old events are **upcast on read** (ADR‑010); the append‑only log is **never rewritten**.
3. **Command/Query surface** — evolves **additively** within `v1`.

**Compatibility rules (binding):**
- **Additive‑only within a major:** you may **add** optional fields, new commands/queries/events, new enum values, new error codes. You may **not** remove, rename, retype, or repurpose an existing field/enum/code.
- **Tolerant reader:** every consumer **ignores unknown fields** and tolerates **unknown enum values** by routing to a safe default or an explicit `UNSUPPORTED` rejection — never a crash.
- **Optional‑by‑default:** new fields are optional with a defined default; absence is valid (respect the null‑vs‑absent semantic, §3).
- **Deprecation:** a field/command is marked `deprecated` in this document with a reason and a replacement; it remains supported for **no less than one major version** and is removed only via an ADR + `v`‑bump.
- **Events are forever:** because the store is immutable, an event type once emitted is supported for the lifetime of the data via its upcaster chain.
- **Frozen means:** the catalogues in §11 are the contract. Any change is a PR that (a) is additive, (b) updates this document, and (c) — if it touches a frozen boundary or a major — carries an ADR (§13).

---

## 11. The frozen catalogues

> Payloads list **key fields** with canonical types (§3). `Emits` lists the atomic event set (§9). `Role` per §8. Full JSON envelopes wrap per §4–6. Value‑object and read DTOs are defined in §11.4.

### 11.1 Command Catalogue

| Command | Payload (key fields) | Emits (atomic set) | Role | Primary errors |
|---|---|---|---|---|
| `receiving.importInvoice` | `artifactRef`, `distId` | `InvoiceImported` (draft) | staff | `VALIDATION_FAILED` |
| `receiving.openReceipt` | `invoiceId` | `GoodsReceiptOpened` | staff | `NOT_FOUND` |
| `receiving.verifyLine` | `receiptId`,`lineId`,`batchNo`,`exp`,`mrp`,`qty` | — (draft update) | staff | `VALIDATION_FAILED` |
| `receiving.raiseDiscrepancy` | `receiptId`,`kind`,`qty` | `DiscrepancyRaised`,`CreditNoteExpected` | staff | `RECEIPT_CLOSED` |
| `receiving.expectCreditNote` | `distId`,`amount`,`item` | `CreditNoteExpected` | staff | `NOT_FOUND` |
| `receiving.acceptGoods` | `receiptId` | `GoodsAccepted`,`BatchLotReceived[]` | pharmacist | `VALIDATION_FAILED` |
| `inventory.place` | `batchId`,`locationId` | `BatchMarkedSaleable` | staff | `ILLEGAL_TRANSITION` |
| `inventory.label` | `batchId` | `BatchLabelRequested` | staff | `NOT_FOUND` |
| `inventory.adjust` | `batchId`,`delta`,`reason` | `InventoryAdjusted` | pharmacist | `INVALID_AMOUNT` |
| `inventory.reconcile` | `batchId`,`countedQty` | `StockReconciled` | pharmacist | — |
| `inventory.segregate` | `batchId`,`reason` | `BatchSegregated` | pharmacist | `ILLEGAL_TRANSITION` |
| `coldchain.confirmIntact` | — | `ColdChainConfirmedIntact` | pharmacist | — |
| `coldchain.disposition` | `mode:"held"\|"disposed"` | `ColdChainDispositioned`,`BatchSegregated[]` | pharmacist | `NO_EXCURSION` |
| `recall.issue` | `batchId`,`issuer` | `RecallIssued`,`RecallExposureComputed` | pharmacist | `NOT_FOUND` |
| `recall.computeExposure` | `recallId` | `RecallExposureComputed` | pharmacist | `RECALL_NOT_FOUND` |
| `recall.withdraw` | `recallId` | `RecallWithdrawn`,`BatchRecalled` | pharmacist | `RECALL_NOT_FOUND` |
| `inventory.catalogueProduct` | `brand`,`molecule`,`strength`,`form`,`pack`,`schedule` | `ProductCatalogued` | pharmacist | `VALIDATION_FAILED` |
| `inventory.prepareReturn` | `batchId`,`qty` | `ReturnPrepared` | pharmacist | `ILLEGAL_TRANSITION` |
| `inventory.dispatchReturn` | `consignmentId` | `ReturnDispatched` | pharmacist | `NOT_FOUND` |
| `inventory.dispose` | `batchId`,`qty` | `BatchDisposed` | pharmacist | `ILLEGAL_TRANSITION` |
| `sale.start` | `customerId?`,`patientId?` | `SaleStarted` | staff | — |
| `sale.addLine` | `saleId`,`medId`,`batchId?`,`qty` | `LineAdded` (+`BatchSelected`) | staff | `NOT_FOUND` |
| `sale.proposeSubstitute` | `saleId`,`brandQuery` | `SubstitutionProposed` | staff | — |
| `sale.confirmSubstitute` | `saleId`,`equivMedId` | `SubstitutionConfirmed`,`LineAdded` | pharmacist | `NOT_EQUIVALENT` |
| `sale.selectBatch` | `saleId`,`lineId`,`batchId` | `BatchSelected` | pharmacist | `ILLEGAL_TRANSITION` |
| `sale.counsel` | `saleId`,`note` | `CounselGiven` | staff | — |
| `sale.park` | `saleId` | `SaleParked` | staff | — |
| `sale.resume` | `saleId` | `SaleResumed` | staff | `NOT_FOUND` |
| `sale.settle` | `saleId`,`method:"cash"\|"upi"\|"udhar"` | **`SaleSettled` + `StockDecremented[]` + `ScheduledRegisterEntryClosed?` + `UdharExtended?`** (atomic four knots) | pharmacist | `NOTHING_TO_SETTLE`,`PRICE_ABOVE_MRP`,`REGISTER_REQUIRED` |
| `sale.void` | `saleId`,`reason` | `SaleVoided` (compensating) | pharmacist | `NOT_FOUND` |
| `return.accept` | `saleId?`,`batchId`,`qty`,`restock:bool` | `CustomerReturnAccepted` | pharmacist | `INVALID_AMOUNT` |
| `delivery.schedule` | `customerId`,`patientId?`,`items[]`,`byTime` | `DeliveryScheduled` | staff | `VALIDATION_FAILED` |
| `delivery.dispatch` | `deliveryId` | `DeliveryDispatched` | staff | `NOT_FOUND` |
| `delivery.recordProxyHandover` | `deliveryId`,`receiver` | `ProxyHandoverRecorded` | pharmacist | `NOT_FOUND` |
| `delivery.settle` | `deliveryId`,`method:"cash"\|"upi"\|"udhar"` | `DeliverySettled` (+`UdharExtended?`) | pharmacist | `NOTHING_TO_SETTLE` |
| `customer.upsert` | `name`,`phone?`(null=no‑phone),`isPatient` | `CustomerUpserted` | staff | `VALIDATION_FAILED` |
| `patient.link` | `customerId`,`patientId` | `PatientLinked` | staff | `NOT_FOUND` |
| `udhar.extend` | `customerId`,`amount` | `UdharExtended` | staff | `NO_ACCOUNT` |
| `udhar.record` | `customerId`,`amount`,`reason` | `UdharExtended` | staff | `NO_ACCOUNT` |
| `udhar.remind` | `customerId` | `UdharReminded` (or skip if phone=null) | staff | — |
| `udhar.settle` | `customerId`,`amount` | `UdharSettled` | pharmacist | `NO_ACCOUNT` |
| `udhar.markBadDebt` | `customerId`,`amount` | `BadDebtMarked` | pharmacist | `NO_ACCOUNT` |
| `order.compose` | `distId`,`lines[]` | — (draft) | staff | — |
| `order.place` | `orderId` | `PurchaseOrderPlaced` | pharmacist | `VALIDATION_FAILED` |
| `scheme.evaluate` | `schemeId`,`demandEstimate` | `SchemeEvaluated` | staff | — |
| `scheme.accept` | `schemeId`,`qty` | `SchemeAccepted` | pharmacist | `VALIDATION_FAILED` |
| `scheme.decline` | `schemeId` | `SchemeDeclined` | pharmacist | — |
| `distributor.upsert` | `name`,`terms` | `DistributorUpserted` | admin | `VALIDATION_FAILED` |
| `payments.schedule` | `distId`,`amount`,`due` | `PaymentScheduled` | pharmacist | `INVALID_AMOUNT` |
| `payments.record` | `distId`,`amount`,`method` | `PaymentRecorded` | pharmacist | `INVALID_AMOUNT` |
| `payments.applyCreditNote` | `distId`,`cnId` | `CreditNoteReceived`,`CreditNoteApplied` | pharmacist | `NOT_FOUND` |
| `payments.reconcileStatement` | `distId`,`statementRef` | `DistributorStatementReconciled` | pharmacist | — |
| `compliance.produce` | `kind` | `InspectionRecordProduced` (read‑only) | pharmacist | `UNKNOWN_ARTIFACT` |
| `readiness.buildReceipt` | `phase:"open"\|"close"` | `ReadinessReceiptFiled` | pharmacist | `NO_EXCURSION`* |
| `licence.checkStatus` | — | `LicenceStatusChecked` | staff | — |
| `shop.open` | — | `ShopOpened` | pharmacist | `NO_EXCURSION`* |
| `shop.close` | — | `DayClosed` | pharmacist | — |
| `cash.setFloat` | `amount` | `FloatSet` | pharmacist | `INVALID_AMOUNT` |
| `cash.count` | `counted` | `CashCounted` | pharmacist | `INVALID_AMOUNT` |
| `cash.reconcile` | `date` | `DayReconciled` | pharmacist | — |
| `notifications.acknowledge` | `itemId` | `AwarenessAcknowledged` | staff | — |
| `notifications.sendReminder` | `kind`,`targetId` | `ReminderQueued` (skip if no‑phone) | staff | — |
| `print.enqueue` | `docRef`,`profile` | `PrintJobQueued` | staff | `DEVICE_UNAVAILABLE`† |
| `print.reprint` | `jobId` | `PrintJobQueued` | staff | `NOT_FOUND` |
| `print.cancel` | `jobId` | `PrintJobCancelled` | staff | `NOT_FOUND` |
| `auth.login` | `userId`,`secret` | `SessionOpened` | any (pre‑session) | `UNAUTHENTICATED` |
| `auth.logout` | `sessionId` | `SessionClosed` | session actor | — |
| `hardware.probe` | — | — | admin | `DEVICE_UNAVAILABLE` |
| `hardware.register` | `port`,`adapter` | `DeviceRegistered` | admin | `VALIDATION_FAILED` |
| `hardware.setActive` | `port`,`adapter` | — | admin | `NOT_FOUND` |
| `hardware.test` | `port` | — | admin | `DEVICE_UNAVAILABLE` |
| `admin.upsertUser` | `name`,`role` | `UserUpserted` | admin | `VALIDATION_FAILED` |
| `admin.setRole` | `userId`,`role` | `RoleChanged` | admin | `PERMISSION_DENIED` |
| `admin.registerDevice` | `port`,`adapter` | `DeviceRegistered` | admin | `VALIDATION_FAILED` |
| `admin.backupNow` | — | `BackupTaken` | admin | — |
| `admin.restore` | `snapshotId` | `RestorePerformed` | admin | `INTEGRITY_FAILURE` |
| `admin.runIntegrityCheck` | — | `IntegrityCheckFailed?` | admin | `INTEGRITY_FAILURE` |
| `admin.setConfig` | `key`,`value` | `ConfigChanged` | admin | `VALIDATION_FAILED` |
| `admin.setSync` | `enabled`,`relay?` | `ConfigChanged` | admin | — |

\* `readiness.buildReceipt` for `open` rejects while an excursion is unresolved (gates W1). † print never blocks a workflow; `DEVICE_UNAVAILABLE` queues for retry.

### 11.2 Query Catalogue

| Query | Params | Returns |
|---|---|---|
| `receiving.getInbound` | — | `InboundView[]` |
| `receiving.getOpenReceipts` | — | `ReceiptView[]` |
| `receiving.getReceipt` | `id` | `ReceiptView` |
| `receiving.getDiscrepancies` | `status?` | `DiscrepancyView[]` |
| `receiving.getInvoice` | `id` | `InvoiceView` |
| `inventory.findSaleableBatch` | `medId` | `BatchRef` (FEFO) |
| `inventory.getHolding` | `batchId` | `HoldingView` |
| `inventory.getExpiring` | `window` | `BatchView[]` |
| `inventory.getColdState` | — | `ColdStateView` |
| `recall.getBuyers` | `recallId` | `BuyerView[]` |
| `sale.getActive` | — | `SaleView` |
| `sale.getParked` | — | `SaleView[]` |
| `sale.getSale` | `id` | `SaleView` |
| `register.getOpenEntries` | — | `RegisterEntryView[]` |
| `udhar.getReceivables` | `ageing?`,`limit`,`cursor` | `ReceivableView[]` |
| `customer.get` | `id` | `CustomerView` |
| `patient.getRegimen` | `id` | `RegimenView` |
| `patient.getAdherence` | `id` | `AdherenceView` |
| `order.getIncoming` | — | `OrderView[]` |
| `order.get` | `id` | `OrderView` |
| `distributor.getMaster` | — | `DistributorView[]` |
| `distributor.get` | `id` | `DistributorView` |
| `scheme.getActive` | — | `SchemeView[]` |
| `payments.getDue` | — | `PayableView[]` |
| `payments.getTrueNet` | `distId` | `Money` |
| `payments.getPendingCreditNotes` | `distId` | `CreditNoteView[]` |
| `compliance.getRegister` | `period?` | `RegisterEntryView[]` |
| `compliance.getRetainedRx` | `period?` | `RxView[]` |
| `readiness.status` | — | `ReadinessView` |
| `compliance.getLicence` | — | `LicenceView` |
| `recall.getExposure` | `recallId` | `ExposureView` |
| `search.resolve` | `q` | `{ exact: MedView[], substitute?: SubstituteProposal }` |
| `search.provenance` | `batchId` | `ProvenanceView` |
| `report.dayBook` | `date` | `DayBookView` |
| `report.gst` | `period` | `GstView` |
| `report.receivables` / `report.payables` | — | `LedgerView` |
| `report.expiry` | — | `ExpiryLedgerView` |
| `report.schemeMargin` | `period` | `MarginView` |
| `report.adherence` | — | `AdherenceView[]` |
| `report.salesSplit` | `date` | `Money split` |
| `notifications.getAwareness` | — | `AwarenessItem[]` (ranked) |
| `notifications.getQueue` | — | `OutboundView[]` |
| `hardware.getDevices` / `getHealth` | — | `DeviceView[]` |
| `admin.getUsers`/`getBackups`/`getIntegrityStatus`/`getConfig` | — | respective views |

### 11.3 Event Catalogue (publisher → subscribers, `schemaVer` 1)

| Event | Publisher | Key payload | Principal subscribers |
|---|---|---|---|
| `PurchaseOrderPlaced` | Distributor | `orderId`,`distId`,`lines[]` | Receiving, Notifications, Reporting |
| `InvoiceImported` | Receiving | `invoiceId`,`distId`,`lines[]`,`source` | Inventory, Payments, Compliance |
| `GoodsReceiptOpened` | Receiving | `receiptId`,`invoiceId` | Notifications |
| `DiscrepancyRaised` | Receiving | `receiptId`,`kind`,`qty` | Payments, Notifications |
| `CreditNoteExpected` | Receiving | `distId`,`amount`,`item` | Payments (seeds chase) |
| `GoodsAccepted` | Receiving | `receiptId` | Inventory, Distributor, Reporting |
| `BatchLotReceived` | Receiving | `batchId`,`productId`,`batchNo`,`exp`,`mrp`,`sourceInvoiceId` | Inventory, Search |
| `BatchMarkedSaleable` | Inventory | `batchId`,`locationId` | Search, Notifications, Reporting |
| `BatchShortDated` | Inventory | `batchId`,`exp` | Distributor, Notifications |
| `BatchExpired` | Inventory | `batchId` | Compliance, Notifications |
| `BatchSegregated` | Inventory | `batchId`,`reason` | Billing (block), Compliance |
| `InventoryAdjusted` | Inventory | `batchId`,`delta`,`reason` | Reporting |
| `StockReconciled` | Inventory | `batchId`,`countedQty`,`drift` | Notifications, Reporting |
| `ExcursionDetected` | Inventory | `from`,`to`,`lots[]` | Compliance, Notifications, Billing, W1 |
| `ColdChainDispositioned` | Inventory | `mode`,`lots[]` | Compliance, Notifications |
| `ColdChainConfirmedIntact` | Inventory | — | Compliance |
| `RecallIssued` | Inventory | `recallId`,`batchId`,`issuer` | Compliance, Notifications |
| `RecallExposureComputed` | Inventory/Compliance | `recallId`,`buyers[]` | Notifications, Reporting |
| `BatchRecalled` | Inventory | `batchId` | Billing (block), Notifications |
| `RecallWithdrawn` | Inventory | `recallId`,`batchId`,`qty` | Compliance, Reporting |
| `SaleStarted` | Billing | `saleId`,`customerId?`,`patientId?` | Notifications |
| `LineAdded` | Billing | `saleId`,`lineId`,`medId`,`batchId`,`qty`,`price`,`mrp` | Reporting |
| `SafetyCheckRaised` | Billing | `saleId`,`kind` | Notifications |
| `SubstitutionProposed` | Billing | `saleId`,`brand`,`salt`,`equivMedId?` | — |
| `SubstitutionConfirmed` | Billing | `saleId`,`equivMedId` | Reporting |
| `BatchSelected` | Billing | `saleId`,`lineId`,`batchId` | Robot‑arm port (`BatchPickRequested`) |
| `CounselGiven` | Billing | `saleId`,`note` | Compliance |
| `ScheduledRegisterEntryOpened` | Billing | `saleId`,`entryId` | Compliance, Notifications |
| `ScheduledRegisterEntryClosed` | Billing/Compliance | `entryId`,`saleId` | Compliance |
| `SaleParked` / `SaleResumed` | Billing | `saleId` | Notifications |
| `SaleSettled` | Billing | `saleId`,`method`,`total`,`lines[]`,`scheduled` | Inventory, Customers, Payments/Cash, Reporting, Printer |
| `StockDecremented` | Billing→Inventory (same tx) | `batchId`,`qty` | Inventory projection |
| `UdharExtended` | Customers | `customerId`,`amount`,`balance` | Notifications, Reporting |
| `BillPrinted` | Billing | `saleId` | — |
| `SaleVoided` | Billing | `saleId`,`reason` | Inventory, Reporting |
| `CustomerReturnAccepted` | Billing | `batchId`,`qty`,`restock` | Inventory, Reporting |
| `CustomerUpserted` / `PatientLinked` | Customers | ids, `phone?` | Search, Notifications |
| `UdharReminded` / `UdharSettled` / `BadDebtMarked` | Customers | `customerId`,`amount?` | Notifications, Reporting |
| `SchemeEvaluated`/`Accepted`/`Declined` | Distributor | `schemeId`,… | Notifications, Reporting |
| `PaymentScheduled`/`PaymentRecorded` | Payments | `distId`,`amount` | Notifications, Reporting |
| `CreditNoteReceived`/`CreditNoteApplied` | Payments | `distId`,`cnId`,`amount` | Distributor, Reporting |
| `DistributorStatementReconciled` | Payments | `distId`,`statementRef` | Reporting |
| `ReadinessReceiptFiled` | Compliance | `date`,`coldOk`,`floatOk` | Reporting, Notifications |
| `InspectionRecordProduced` | Compliance | `kind` | Reporting |
| `LicenceStatusChecked` | Compliance | `valid`,`renewMonths` | Notifications |
| `DeliveryScheduled`/`Dispatched`/`ProxyHandoverRecorded`/`DeliverySettled` | Billing/Delivery | `deliveryId`,… | Notifications, Customers, Reporting |
| `FloatSet`/`CashCounted`/`ShopOpened`/`DayReconciled`/`DayClosed` | Cash/Compliance | `date`,`amounts` | Compliance, Reporting, Notifications |
| `AwarenessChanged`/`ReminderQueued`/`ReminderSent` | Notifications | `items[]` / `target` | UI, Customers |
| `DeviceConnected`/`Degraded`/`Disconnected` | Hardware | `port`,`status` | Notifications |
| `UserUpserted`/`RoleChanged`/`DeviceRegistered`/`BackupTaken`/`RestorePerformed`/`IntegrityCheckFailed`/`ConfigChanged` | Administration | — | Reporting, Notifications |
| `SessionOpened`/`SessionClosed` | Administration (auth) | `sessionId`,`actor`,`role` | Notifications, Reporting |

### 11.4 DTO Catalogue (shared value objects & key read DTOs)

**Value objects (frozen encodings, §3):**
```jsonc
Money        = int      // paise; e.g., 3050
Mrp          = int      // paise (per BatchLot, INV-14)
Quantity     = int      // ≥ 0
BusinessDate = string   // "YYYY-MM-DD"
Phone        = string | null   // null = verified no-phone (O-16)
Method       = "cash" | "upi" | "udhar"
BatchStatus  = "received"|"saleable"|"short_dated"|"expired"|"segregated"|"recalled"|"return_prepared"|"returned"|"disposed"|"depleted"|"withdrawn"|"held"
```
```jsonc
BatchRef       = { batchId, productId, batchNo, exp: BusinessDate, mrp: Mrp, qty: Quantity, status: BatchStatus, locationId }
SaleLineView   = { lineId, medId, medName, batchId, qty: Quantity, price: Money, mrp: Mrp }
SaleView       = { saleId, customerId?, patientId?, method?: Method, scheduled: bool,
                   lines: SaleLineView[], total: Money, time?, status }
CustomerView   = { customerId, name, phone: Phone, isPatient: bool, udhar: Money, oldestDays }
ReceivableView = { customerId, name, balance: Money, oldestDays, lastMovement, phone: Phone }
SubstituteProposal = { brand, salt, equiv?: { medId, name, molecule } }   // proposal only (O-6)
ProvenanceView = { batchId, sourceInvoiceId, distId, distName, scheme?, buyers: BuyerView[], recallExposure: bool }
ColdStateView  = { status: "intact"|"excursion"|"resolved", disposition?: "held"|"disposed", lots: BatchRef[], record: "present"|"absent" }
ReadinessView  = { coldOk: bool, floatExpected: Money, floatCounted: Money|null, duties: string[], green: bool }
DiscrepancyView= { receiptId, kind, qty, status, expectedCn?: Money }
InvoiceView    = { invoiceId, distId, date: BusinessDate, amount: Money, status, lines: InvoiceLineView[] }
DayBookView    = { date, total: Money, split: {cash,upi,udhar}, bills: number }
AwarenessItem  = { id, cat, tone: "red"|"amber"|"neutral", text, route, actionable: bool }
```
All read DTOs are **projections** (ADR‑006), additive‑only (§10), and honour null‑vs‑absent (§3).

**Request DTOs.** Each command's payload is a named request DTO `<Command>Cmd` (e.g., `SettleCmd`, `DispositionCmd`, `LoginCmd`) whose fields are the payload key‑fields in §11.1/§14, typed per §3; unknown fields are ignored (tolerant reader §10).

---

## 12. Egress adapter contracts (the only network contracts)

Both are **optional**, **off the serving critical path**, and defined behind HAL ports.

### 12.1 Sync Relay protocol (ADR‑012) — optional backup / multi‑terminal
- **Transport:** authenticated HTTPS to a **dumb store‑and‑forward relay** (no domain logic on the server).
- **Push:** `POST /events` — body = a batch of §6 event envelopes from the outbox. Idempotent by `eventId` (relay dedupes). Response `{ accepted: [eventId…] }`.
- **Pull:** `GET /events?sinceHlc=<hlc>&device=<id>` → `{ events: [envelope…], nextHlc }`. Merge is **append‑merge by HLC**; projections rebuild idempotently (§9, ADR‑014).
- **Auth:** device token from the OS keychain (ADR‑022); token never in payload.
- **Guarantee:** at‑least‑once; ordering by `hlc`; the relay stores opaque envelopes only. A shop with sync disabled behaves identically (never calls this).

### 12.2 WhatsApp Courier contract (ADR‑019) — optional outbound messaging
- **Direction:** **egress only** (RxPharma sends; it does not expose an inbound webhook in v1).
- **Contract:** `MessagingCourier.send({ to: Phone, template, params })` via WhatsApp Cloud API; **opt‑in required**; `to = null` (no‑phone) ⇒ **skipped**, returns `{ status: "skipped_no_phone" }` (O‑16).
- **Queue:** offline‑queued with backoff; `Queued → Sent → (Delivered | Failed → Retry)`; idempotent by message id.
- **Privacy:** one‑to‑one, never public dunning (PB‑16); token in keychain; no PII in logs (Standards §5.2).

**HAL port contracts (internal, frozen in Module 14):** `BarcodeReader`, `DocumentPrinter`, `OcrEngine`, `ColdChainSensor`, `MessagingCourier`, `DispenseActuator`(no‑op v1), `Clock`, `IdGen`, `Rng`. These are Rust traits — internal APIs, not remotely callable — and change only via ADR.

---

## 13. Global Read & Retry Behaviours

Applies to every endpoint; §14 module sections reference this rather than restating.

- **Pagination (frozen).** List queries are **cursor‑paginated**: `params.limit` (≤ 200, default 50) + opaque `params.cursor`; responses return `nextCursor` (null = end) and `asOfHlc`. Offset paging is never used (unstable under an append‑only store).
- **Filtering (frozen).** Each list query accepts an **allowlisted** `params` object (e.g., `status`, `window`, `ageing`, `date`, `period`, `distId`); unknown filter keys are ignored (tolerant reader §10); a filter never reaches another context's data (§21.10 of Repository Design).
- **Sorting (frozen).** Each list query has a **defined default sort** (documented per query — receivables by ageing desc, expiry by exp asc, sales by time desc, dues by date asc) and an allowlisted `params.sort` = `field:asc|desc`; an unknown sort field falls back to the default.
- **Retry (frozen).** Commands: the client **reuses the same `correlation`** on retry; a duplicate returns the original result with `replayed:true` (§8.2). `retriable:true` errors — `AGGREGATE_CONFLICT` (re‑read `expectedSeq`, then retry) and `DEVICE_UNAVAILABLE` (bounded exponential backoff via the outbox/queue) — may be retried; `retriable:false` errors (validation, permission, state, not‑found) must not be blindly retried. Queries are inherently safe to retry.
- **Concurrency & Conflict (frozen).** Single‑writer per aggregate + optimistic `expectedSeq` (§8.2); cross‑device merges resolve by **HLC order, fold‑based quantities, union of immutable events, LWW only for trivial fields** (§6.3); genuine divergence surfaces as human‑resolvable **drift**, never silent loss.
- **Offline (frozen).** Every command and query completes offline (§6, C‑6); egress (sync, courier, print, order transmission) queues and never gates a workflow.
- **Versioning (frozen).** Per §10 — envelope `v`, event `schemaVer` + upcasters, additive‑only, ADR‑gated.
- **Authorization / Idempotency / Errors (frozen).** Roles per §8.1; idempotency per §8.2; error codes per §7. Each §14 command names only its role and primary errors.
- **Timeout (frozen).** Local IPC commands/queries have no wall‑clock timeout on the serving path and are expected within the C‑5 budgets; **egress** (sync, courier, print, order transmission) uses a bounded timeout → **queue + backoff**, never blocking a workflow.
- **Rate limiting (frozen).** N/A for local IPC (a single accountable user, no multi‑tenant surface); **egress adapters** (WhatsApp courier §12.2, sync relay §12.1) honour their providers' limits via their outbound queues with backoff.
- **Performance (frozen).** Per‑endpoint expectations are the C‑5 budgets (`search.resolve` p95 < 100 ms, `sale.settle` p95 < 200 ms, generic command p95 < 150 ms, query p95 < 80 ms); reads hit projections and quantities fold.

---

## 14. Per‑Module API Contracts

> For every command: **Purpose · Input (Request DTO, §11.4) · Output · Business Rules · Failure Cases · Role**. Recovery is idempotent replay (§8.2, C‑7); cross‑cutting behaviours are per §13. DTOs are defined in §11.4; enums/types per §3.

### 14.1 Receiving — `core/receiving` · E08/E09/E10 · WF‑10…16
**Commands**
| Command | Purpose | Input | Output | Business Rules | Failure |
|---|---|---|---|---|---|
| `receiving.importInvoice` | OCR‑draft an arriving invoice | `{artifactRef,distId}` | `{invoiceId}` | OCR is a proposal; low‑confidence → human (ADR‑017) | `VALIDATION_FAILED` |
| `receiving.openReceipt` | Open a goods receipt | `{invoiceId}` | `{receiptId}` | verify against a placed order where present | `NOT_FOUND` |
| `receiving.verifyLine` | Human‑verify a draft line | `{receiptId,lineId,batchNo,exp,mrp,qty}` | `{ok}` | batch/exp/mrp/qty present & coherent | `VALIDATION_FAILED` |
| `receiving.raiseDiscrepancy` | Record short/wrong/breakage | `{receiptId,kind,qty}` | `{discrepancyId}` | stays in the chain; seeds expected CN (O‑8) | `RECEIPT_CLOSED` |
| `receiving.expectCreditNote` | Register an expected CN | `{distId,amount,item}` | `{cnId}` | ties to a discrepancy | — |
| `receiving.acceptGoods` (pharmacist) | Accept → create BatchLots | `{receiptId}` | `{batchIds[]}` | every line verified; FK batch→invoice (O‑17) | `VALIDATION_FAILED` |
**Queries:** `getInbound` (filter `date` · sort eta), `getOpenReceipts`, `getReceipt(id)→ReceiptView`, `getDiscrepancies` (filter `status`), `getInvoice(id)→InvoiceView`.
**Events:** pub `InvoiceImported`,`GoodsReceiptOpened`,`DiscrepancyRaised`,`CreditNoteExpected`,`GoodsAccepted`,`BatchLotReceived[]`; con `PurchaseOrderPlaced`,`CreditNoteReceived`.
**Acceptance:** goods become BatchLots only after human verification; a partial receipt keeps its shortfall open with an expected CN; every lot links to a retained invoice.

### 14.2 Inventory — `core/inventory` · E01/E03/E04/E05/E12 + reference · WF‑19,20,21,24,36,37
**Commands**
| Command | Purpose | Input | Output | Business Rules | Failure |
|---|---|---|---|---|---|
| `inventory.place` | Shelve & mark saleable | `{batchId,locationId}` | `{ok}` | FEFO placement (INV‑9) | `ILLEGAL_TRANSITION` |
| `inventory.label` | Request barcode+MRP label | `{batchId}` | `{jobId}` | label MRP = batch MRP (INV‑14) | `NOT_FOUND` |
| `inventory.adjust` (pharmacist) | Correct qty/condition | `{batchId,delta,reason}` | `{qty}` | qty ≥ 0; reason required | `INVALID_AMOUNT` |
| `inventory.reconcile` (pharmacist) | Count vs recorded | `{batchId,countedQty}` | `{variance}` | shelf is arbiter (PB‑4) | — |
| `inventory.segregate` (pharmacist) | Make non‑dispensable | `{batchId,reason}` | `{ok}` | INV‑5 | `ILLEGAL_TRANSITION` |
| `inventory.catalogueProduct` (pharmacist) | Create/confirm a Product | `{brand,molecule,strength,form,pack,schedule}` | `{productId}` | identity = brand+strength+form+pack | `VALIDATION_FAILED` |
| `inventory.prepareReturn` (pharmacist) | Pull short‑dated for return | `{batchId,qty}` | `{consignmentId}` | within return window (INV‑13) | `ILLEGAL_TRANSITION` |
| `inventory.dispatchReturn` (pharmacist) | Dispatch a return | `{consignmentId}` | `{ok}` | — | `NOT_FOUND` |
| `inventory.dispose` (pharmacist) | Destroy expired stock | `{batchId,qty}` | `{ok}` | expired only (CON‑9) | `ILLEGAL_TRANSITION` |
| `coldchain.confirmIntact` (pharmacist) | Record intact overnight | — | `{ok}` | honest "no record" if silent | — |
| `coldchain.disposition` (pharmacist) | Hold/dispose excursion | `{mode}` | `{ok}` | requires open excursion; batch‑scoped | `NO_EXCURSION` |
| `recall.issue` (pharmacist) | Open a batch‑scoped recall | `{batchId,issuer}` | `{recallId}` | batch‑scoped (INV‑20, O‑4) | `NOT_FOUND` |
| `recall.computeExposure` (pharmacist) | Full buyer list | `{recallId}` | `{buyers[]}` | folds sale events (O‑12) | `RECALL_NOT_FOUND` |
| `recall.withdraw` (pharmacist) | Withdraw the recalled batch | `{recallId}` | `{qty}` | only the named batch | `RECALL_NOT_FOUND` |
**Queries:** `findSaleableBatch(medId)→BatchRef` (FEFO, excludes segregated/expired/recalled), `getHolding(batchId)→HoldingView`, `getExpiring(window)→BatchView[]` (sort exp asc), `getColdState→ColdStateView`, `recall.getBuyers(recallId)→BuyerView[]`, `getProduct(id)→ProductView`, `getReturns` (filter `status`).
**Events:** pub `BatchMarkedSaleable`,`BatchShortDated`,`BatchExpired`,`BatchSegregated`,`InventoryAdjusted`,`StockReconciled`,`ExcursionDetected`,`ColdChainDispositioned`,`ColdChainConfirmedIntact`,`RecallIssued`,`RecallExposureComputed`,`BatchRecalled`,`RecallWithdrawn`,`ProductCatalogued`,`ReturnPrepared`,`ReturnDispatched`,`ReturnAccepted`; con `BatchLotReceived`,`SaleSettled`,`CustomerReturnAccepted`.
**Concurrency:** concurrent batch decrements fold (ADR‑014). **Acceptance:** FEFO never returns a segregated/expired/recalled lot; recall is batch‑scoped with the full buyer set; expired stock is disposed, never saleable.

### 14.3 Billing & Dispense — `core/billing` · E17/E18/E20/E21/E22 · WF‑25…31,33,34
**Commands**
| Command | Purpose | Input | Output | Business Rules | Failure |
|---|---|---|---|---|---|
| `sale.start` | Begin a sale | `{customerId?,patientId?}` | `{saleId}` | Customer ≠ Patient | — |
| `sale.addLine` | Add a line | `{saleId,medId,batchId?,qty}` | `{lineId}` | FEFO default; MRP cap | `NOT_FOUND` |
| `sale.proposeSubstitute` | Offer a same‑salt equivalent | `{saleId,brandQuery}` | `SubstituteProposal` | proposal only (INV‑17, O‑6) | — |
| `sale.confirmSubstitute` (pharmacist) | Accept the substitute | `{saleId,equivMedId}` | `{lineId}` | molecule/strength/form equivalent | `NOT_EQUIVALENT` |
| `sale.selectBatch` (pharmacist) | Choose a batch | `{saleId,lineId,batchId}` | `{ok}` | FEFO / POL‑2 reach‑behind | `ILLEGAL_TRANSITION` |
| `sale.counsel` | Record counsel | `{saleId,note}` | `{ok}` | — | — |
| `sale.park` / `sale.resume` | Park / resume (U3) | `{saleId}` | `{ok}` | nothing lost | `NOT_FOUND` |
| `sale.settle` (pharmacist) | Settle (four knots) | `{saleId,method}` | `{billId,total,udharBalance?}` | atomic stock+sale+register+udhar (O‑1); price ≤ MRP; scheduled ⇒ register | `NOTHING_TO_SETTLE`,`PRICE_ABOVE_MRP`,`REGISTER_REQUIRED` |
| `sale.void` (pharmacist) | Compensating void | `{saleId,reason}` | `{ok}` | never edits; new event | `NOT_FOUND` |
| `return.accept` (pharmacist) | Accept a customer return | `{saleId?,batchId,qty,restock}` | `{ok}` | restock or segregate | `INVALID_AMOUNT` |
| `delivery.schedule` | Schedule a home delivery | `{customerId,patientId?,items[],byTime}` | `{deliveryId}` | off‑counter fulfilment (W8) | `VALIDATION_FAILED` |
| `delivery.dispatch` | Dispatch it | `{deliveryId}` | `{ok}` | — | `NOT_FOUND` |
| `delivery.recordProxyHandover` (pharmacist) | Record proxy receipt | `{deliveryId,receiver}` | `{ok}` | receiver ≠ patient recorded | `NOT_FOUND` |
| `delivery.settle` (pharmacist) | Settle a delivery | `{deliveryId,method}` | `{ok}` | cash/UPI/udhar | `NOTHING_TO_SETTLE` |
**Queries:** `getActive→SaleView`, `getParked→SaleView[]`, `register.getOpenEntries→RegisterEntryView[]`, `getSale(id)→SaleView`, `delivery.getToday→DeliveryView[]`, `delivery.get(id)→DeliveryView`.
**Events:** pub `SaleStarted`,`LineAdded`,`SafetyCheckRaised`,`SubstitutionProposed/Confirmed`,`BatchSelected`,`CounselGiven`,`ScheduledRegisterEntryOpened/Closed`,`SaleParked/Resumed`,`SaleSettled`,`StockDecremented[]`,`BillPrinted`,`SaleVoided`,`CustomerReturnAccepted`,`DeliveryScheduled/Dispatched/ProxyHandoverRecorded/Settled`; con `BatchRecalled`/`BatchSegregated`,`PriceCeilingChanged`.
**Concurrency:** each sale is single‑writer; settle idempotent by `correlation`. **Acceptance:** four‑knots settle is atomic (O‑1); substitution proposes, never swaps (O‑6); carts survive crash.

### 14.4 Customers & Udhar — `core/customer` · E14/E15/E16/E23/E24 · WF‑32
**Commands:** `customer.upsert` (`{name,phone?(null=no‑phone),isPatient}`→`CustomerUpserted`), `patient.link`, `udhar.extend`, `udhar.record`, `udhar.remind` (skips if `phone=null`), `udhar.settle` (pharmacist), `udhar.markBadDebt` (pharmacist). *Failures:* `NO_ACCOUNT`,`VALIDATION_FAILED`.
**Queries:** `udhar.getReceivables` (filter `ageing` · **sort ageing desc** · page) →`ReceivableView[]`; `customer.get(id)→CustomerView`; `patient.getRegimen(id)→RegimenView`; `patient.getAdherence(id)→AdherenceView`.
**Events:** pub `CustomerUpserted`,`PatientLinked`,`UdharExtended`,`UdharReminded`,`UdharSettled`,`BadDebtMarked`; con `SaleSettled{udhar}`,`DeliverySettled`.
**Business rules:** Customer ≠ Patient; reminders private (PB‑16); no‑phone → "remind in person" (O‑16). **Acceptance:** udhar posts on settle; no‑phone never messaged; balances fold.

### 14.5 Distributor & Procurement — `core/distributor` · E02/E06/E07 · WF‑07,08,09
**Commands:** `order.compose` (draft), `order.place` (pharmacist→`PurchaseOrderPlaced`), `scheme.evaluate`, `scheme.accept` (pharmacist), `scheme.decline` (pharmacist), `distributor.upsert` (admin). *Failures:* `VALIDATION_FAILED`.
**Queries:** `order.getIncoming→OrderView[]`, `order.get(id)`, `distributor.getMaster→DistributorView[]`, `distributor.get(id)`, `scheme.getActive→SchemeView[]`.
**Events:** pub `PurchaseOrderPlaced`,`SchemeEvaluated/Accepted/Declined`; con demand signals (`BatchShortDated`,`SaleSettled`),`GoodsAccepted`.
**Business rules:** scheme value only if sold before expiry (CON‑5). **Acceptance:** short‑dated bait can be declined; a placed order is verifiable by Receiving; transmission queues offline.

### 14.6 Payments — `core/payments` · E11/E19 · WF‑06,17
**Commands:** `payments.schedule`,`payments.record` (pharmacist), `payments.applyCreditNote` (pharmacist→`CreditNoteReceived`,`CreditNoteApplied`), `payments.reconcileStatement`. *Failures:* `INVALID_AMOUNT`,`NOT_FOUND`.
**Queries:** `getDue→PayableView[]` (sort due asc), `getTrueNet(distId)→Money`, `getPendingCreditNotes(distId)→CreditNoteView[]`.
**Events:** pub `PaymentScheduled`,`PaymentRecorded`,`CreditNoteReceived`,`CreditNoteApplied`,`DistributorStatementReconciled`; con `CreditNoteExpected`,`GoodsAccepted`.
**Business rules:** true‑net = gross − applied CNs. **Acceptance:** a raised claim seeds a CN that lowers true‑net (O‑5).

### 14.7 Compliance & Readiness — `core/compliance` · E13/E25/E26/E27 · WF‑01,02,03,22,23,35
**Commands:** `compliance.produce(kind)` (pharmacist, read‑only), `readiness.buildReceipt(phase)` (gated on excursion for `open`), `licence.checkStatus`, `recall.trace`, `shop.open`/`shop.close` (pharmacist), `cash.setFloat`/`cash.count`/`cash.reconcile` (pharmacist). *Failures:* `UNKNOWN_ARTIFACT`,`NO_EXCURSION`,`INVALID_AMOUNT`.
**Queries:** `getRegister` (filter `period`), `getRetainedRx` (filter `period`), `readiness.status→ReadinessView`, `getLicence→LicenceView`, `recall.getExposure(id)→ExposureView`, `cash.getReconciliation(date)`.
**Events:** pub `ReadinessReceiptFiled`,`InspectionRecordProduced`,`LicenceStatusChecked`,`ShopOpened`,`FloatSet`,`CashCounted`,`DayReconciled`,`DayClosed`; con `RecallExposureComputed` (Inventory owns E05), register, cold‑chain, invoices.
**Business rules:** produce is read‑only (O‑3); open gated on unresolved excursion (O‑2). **Acceptance:** proof producible without a search; cash reconciles at open/close.

### 14.8 Search — `core/search` · U1/U2 (no owned entity)
**Commands:** none (the palette's "add equivalent" delegates to `sale.addLine`).
**Queries:** `search.resolve(q)→{exact:MedView[],substitute?:SubstituteProposal}` (brand→salt→in‑stock equivalent, propose‑only, O‑6); `search.provenance(batchId)→ProvenanceView`.
**Events:** con projection‑update events (maintains its **own** index); pub none.
**Business rules:** substitution proposes, never swaps; loose/cut identity flagged. **Acceptance:** `resolve` p95 < 100 ms; provenance resolves origin→distributor→buyers.

### 14.9 Reporting — `core/reporting` · WF‑04,05 (no owned entity)
**Commands:** none (query‑only).
**Queries:** `dayBook(date)→DayBookView`, `gst(period)→GstView`, `receivables`/`payables→LedgerView`, `expiry→ExpiryLedgerView`, `schemeMargin(period)→MarginView`, `adherence→AdherenceView[]`, `salesSplit(date)→Money split`. All read‑only, cursor‑paginated, snapshot‑consistent.
**Events:** con all (own materialised views); pub none.
**Business rules:** reports reconstruct retained events; KPI = Σ detail (O‑18). **Acceptance:** headline KPIs reconcile exactly with drill‑down; statutory extracts complete offline.

### 14.10 Notifications & Standing Awareness — (no owned entity)
**Commands:** `notifications.acknowledge(itemId)`, `notifications.sendReminder(kind,targetId)` (skips if no‑phone).
**Queries:** `getAwareness→AwarenessItem[]` (ranked by consequence), `getQueue→OutboundView[]`.
**Events:** pub `AwarenessChanged`,`ReminderQueued`,`ReminderSent`; con **all** domain events.
**Business rules:** quiet until actionable; shield red iff real cold excursion or un‑withdrawn recall; reminders private, opt‑in, offline‑queued. **Acceptance:** awareness clears on resolution; no‑phone never messaged (O‑16).

### 14.11 OCR — `adapters/ocr` (subsystem; no owned entity)
**Interface:** internal port `OcrEngine.parse(artifact)→DraftInvoice{lines[],confidence[]}`; **not** a domain‑authoritative command — it feeds the Receiving verify gate. **Events:** internal `InvoiceOcrDrafted`,`OcrParseFailed`. **Business rules:** proposal only; low confidence → human entry; runs locally offline (ADR‑017). **Acceptance:** never a silent import; parse failure → manual entry.

### 14.12 Barcode — `adapters/barcode` (subsystem; no owned entity)
**Interface:** internal port `BarcodeReader.capture()/decodeImage(frame)→Scan`; a resolved scan becomes a Billing/Receiving/Search action via the human. **Business rules:** a loose/cut unit with lost identity is **flagged, not guessed** (ADR‑018). **Acceptance:** resolves to Product+MRP; bad/foreign scan → manual.

### 14.13 Printing — `adapters/printing` (subsystem; no owned entity)
**Commands:** `print.enqueue(docRef,profile)`, `print.reprint(jobId)`, `print.cancel(jobId)`. **Queries:** `print.getQueue→OutboundView[]`, `print.getJob(id)`, `print.getPrinters()`. **Events:** `PrintJobQueued`,`DocumentPrinted`,`PrintFailed`. **Business rules:** printing never blocks a workflow; `DEVICE_UNAVAILABLE` queues + retries (§13). **Acceptance:** a sale completes with the printer down; documents re‑print from the retained record.

### 14.14 Hardware (HAL) — `core/kernel` ports + `adapters/*` + `app` (no owned entity)
**Commands (admin):** `hardware.probe`, `hardware.register(port,adapter)`, `hardware.setActive(port,adapter)`, `hardware.test(port)`. **Queries:** `getDevices→DeviceView[]`, `getCapabilities(port)`, `getHealth`. **Events:** `DeviceConnected`,`DeviceDegraded`,`DeviceDisconnected`. **Business rules:** domain speaks only ports; a missing device degrades to a fallback (ADR‑015). **Acceptance:** every subsystem runs on stubs from M0; a degraded device never blocks a workflow.

### 14.15 Administration — `core/admin` + `adapters/{config,secrets,backup}`
**Authentication:** `auth.login`(`{userId,secret}`→`SessionOpened{sessionId,actor,role,expiresAt}`) / `auth.logout`(`{sessionId}`→`SessionClosed`) — local, keychain‑verified, offline (§8.3); the session binds `actor` for every command.
**Commands (admin):** `admin.upsertUser`, `admin.setRole`, `admin.registerDevice`, `admin.backupNow`, `admin.restore` (`INTEGRITY_FAILURE`), `admin.runIntegrityCheck`, `admin.setConfig`, `admin.setSync`. **Queries:** `getUsers`, `getLicence`, `getDevices`, `getBackups`, `getIntegrityStatus`, `getConfig`. **Events:** `UserUpserted`,`RoleChanged`,`DeviceRegistered`,`BackupTaken`,`RestorePerformed`,`IntegrityCheckFailed?`,`ConfigChanged`. **Business rules:** accountable actor on every command; safety/setup roles (DC‑11); secrets in keychain (ADR‑022); config never requires the network; migration behind a verified backup (ADR‑010/023). **Acceptance:** integrity mismatch fails readiness closed; restore from a verified snapshot works; sync‑off = identical single‑PC behaviour.

---

## 15. Freeze & change control

- **Frozen surface:** §11 & §14 (Commands, Queries, Events, DTOs), §7 (Error Registry), §8 (authentication, roles, idempotency), §12 (egress), §13 (read/retry). These are the contract.
- **How to change:** open a PR that is **additive** (§10), updates **this document**, and adds tests. A change that removes/renames/retypes anything, bumps envelope `v`, or alters an egress protocol **requires an ADR** and a deprecation entry.
- **Never:** rewrite the event log, repurpose a field, change an error code's meaning, or gate a workflow on the network.
- **Consumer duty:** tolerant reader (ignore unknown fields, tolerate unknown enums), reuse `correlation` on retry, honour null‑vs‑absent.

---

*End of Contract Freeze. This is the canonical API specification for RxPharma v1. Contracts are additive‑only and ADR‑gated; the wire is JSON with integer money; commands are idempotent and transactional; events are immutable past‑tense facts; and nothing here depends on a network to serve a customer.*
