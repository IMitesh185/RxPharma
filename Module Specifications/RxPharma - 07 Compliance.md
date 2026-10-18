# Module 07 · Compliance & Readiness

**Context:** Regulatory & Compliance (**Core duty**) · **Workspaces:** W1/W9/W10 · **Milestones:** M3 (readiness) → M4 (recall/inspection) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Make the defensible record a **by‑product** of doing the work, so the answer to *"could I prove it today?"* is always yes — scheduled register, retained prescriptions, batch traceability, cold‑chain defensibility, licence, recall handling, and **inspector produce‑on‑demand** (W9; INV‑21/22, DC‑11, NN‑3).

### 2. Responsibilities
- Build the dated **readiness receipt** at open/close (cold‑chain + float + duties, W1/W10).
- **Govern** recall handling — Inventory owns E05 and executes issue/exposure/withdrawal/disposition; Compliance traces exposure and produces the record (O‑4/O‑12).
- Retain prescriptions; track licence status and inspections.
- **Produce** read‑only artifacts on demand: purchase invoices, scheduled register, licence, retained Rx, cold‑chain proof.
- Run **daily cash reconciliation** (E25): opening float, takings, and close variance (W1/W10, WF‑02/03).

### 3. Owned entities
Retained Prescription (E13 retention side) · Licence (E26) · Inspection (E27) · **Daily Cash Reconciliation (E25)** · Readiness Receipt (derived) · Recall governance (consumes Inventory's E05 — Inventory owns the entity).

### 4. Screens
**W9** (`SCREENS.readiness`, `SCREENS.inspector`, `SCREENS.recall`, `SCREENS.recallDispatch`): recall with full buyer list + batch‑scoped withdraw; inspector produce buttons → **read‑only** artifact render; cold‑chain disposition (shared with Inventory). Readiness surfaces in W1 Opening and W10 Closing.

### 5. State machines
- **Recall (E05):** `Issued → ExposureComputed → Withdrawn(batch‑scoped) → (Returned | Disposed)`.
- **Cold‑chain disposition:** `Excursion → Dispositioned(Held|Disposed) → Resolved` (unblocks W1 open).
- **Inspection (E27):** `Announced/Arrived → ArtifactsProduced → Closed` (read‑only production).
- **Licence (E26):** `Valid → NearExpiry → (Renewed | Lapsed)` (external/regulatory transitions).
- **Daily Cash Reconciliation (E25):** `Opened(float) → Trading → Counted → Reconciled(variance) → Closed` (W1 open / W10 close).

### 6. Events
**Publishes:** `ReadinessReceiptFiled`, `InspectionRecordProduced`, `LicenceStatusChecked`, `ShopOpened`, `FloatSet`, `CashCounted`, `DayReconciled`, `DayClosed`. **Consumes:** `RecallExposureComputed` (Inventory owns E05 and publishes exposure; Compliance traces/produces), register from Billing, cold‑chain from Inventory, invoices from Receiving — it is **read‑mostly** over retained events.

### 7. Commands
`compliance.produce(kind)` · `readiness.buildReceipt` · `licence.checkStatus` · `recall.trace` · `shop.open` · `shop.close` · `cash.setFloat` · `cash.count` · `cash.reconcile` · (recall issue/withdraw and cold‑chain disposition are Inventory commands consumed here).

### 8. Queries
`compliance.getRegister` · `compliance.getRetainedRx` · `readiness.status` · `compliance.getLicence` · `recall.getExposure(id)` · `cash.getReconciliation(date)`.

### 9. Database tables
`readiness_receipts` (`date`,`cold_ok`,`float_ok`,`duties`) · `licences` (`number`,`valid`,`renew_months`) · `inspections` (`date`,`produced`) · `cash_reconciliations` (E25: `date`,`float_expected`,`float_counted`,`takings`,`variance`) · retained‑Rx references (in `prescriptions.retained`). Reads are folds over consumed events and its own projections; it never reads another context's tables (C‑13).

### 10. Dependencies
Kernel; **Inventory** (cold‑chain, recall, batches); **Billing** (register, retained Rx); **Receiving** (invoices); ports: **Printer/A4** (13). Read‑mostly; publishes little.

### 11. External interfaces
Drug Inspector interaction is **in‑person**; the module produces artifacts for viewing/printing. No network dependency (proof is already on hand, NN‑3).

### 12. Business rules
Every scheduled dispense has a register entry (INV‑1/2); prescriptions retained and producible (INV‑21); invoices retained (INV‑22); recall is **batch‑scoped** with **full buyer trace** (INV‑20, O‑4/O‑12); cold‑chain excursion is defensible; **produce is read‑only** (never mutates, O‑3); accountability is personal (DC‑11).

### 13. Validation rules
Produce `kind` ∈ allowed set; readiness cannot be "green" over an unresolved excursion; recall trace requires an existing recall. Artifacts are reconstructions of retained events (no separate ledger).

### 14. Edge cases
Inspector arrives mid‑excursion → produce shows the excursion **and** its disposition honestly. No overnight cold record → "no record" stated, not faked. Licence near expiry → surfaced in W1 only when relevant. Recall of an already‑depleted batch → exposure still lists past buyers. Missing retained Rx for a scheduled sale → compliance gap flagged.

### 15. Performance requirements
Per C‑5. `compliance.produce` renders p95 < 120 ms; `readiness.status` p95 < 80 ms.

### 16. Offline behaviour
Per C‑6 — **fully offline**; the entire point is proof on hand without a search or a network.

### 17. Recovery behaviour
Per C‑7. Readiness and artifacts are re‑derived from the event store; nothing to lose because nothing is a separate store.

### 18. Testing requirements
Unit (produce kinds, readiness gating, recall exposure). Integration (register from settle; cold‑chain proof; withdraw blocks Counter). Workflow (WF‑22/23/24/35/36). Scenario (**O‑2** open‑gate, **O‑3** produce read‑only, **O‑4/O‑12** recall trace). Compliance (register/Rx/invoice/cold‑chain all producible). Crash/replay (artifacts reconstruct identically).

### 19. Acceptance criteria
Opening cannot go green over an unresolved excursion; recall withdrawal is batch‑scoped and traces the **full buyer list**; inspector **produce is read‑only** and reconstructs retained records without a search; a dated readiness receipt is filed at open/close and producible later; DoD per C‑8.
