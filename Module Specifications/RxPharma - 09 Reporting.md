# Module 09 · Reporting

**Context:** Standing Back & Planning · **Workspace:** W11 · **Milestone:** M8 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Let the pharmacist **see weeks, not just today** — day‑book, statutory extracts (register, GST), receivables/payables, expiry, scheme margin, and adherence — as **re‑derivable reconstructions of retained events**, never a separate ledger (PB‑3/PB‑14).

### 2. Responsibilities
- Produce read‑only reports and exports over the event log's projections.
- Guarantee **KPI‑to‑ledger reconciliation** (headline figures equal the sum of their drill‑down detail — the O‑18 fix).
- Provide statutory extracts (scheduled register, GST) complete and producible offline.

### 3. Owned entities
None — Reporting owns only **query projections/materialised views**; all facts belong to other modules.

### 4. Screens
**W11 Standing Back** (`SCREENS.sales` day‑book with cash/UPI/udhar split, `SCREENS.review` trends): day‑book, receivables/payables, expiry ledger, scheme margin, adherence; A4/PDF export. KPIs on the Dashboard source from here.

### 5. State machines
None (stateless read side). Reports are pure functions of the event log at a point in time.

### 6. Events
**Publishes:** none. **Consumes:** all (via projections/materialised views); subscribes to updates to refresh materialised aggregates.

### 7. Commands
None (query‑only module).

### 8. Queries
`report.dayBook(date)` · `report.gst(period)` · `report.receivables` · `report.payables` · `report.expiry` · `report.schemeMargin` · `report.adherence` · `report.salesSplit`.

### 9. Database tables
Read‑only **materialised views / snapshot projections** for heavy aggregates (e.g., `mv_daybook`, `mv_receivables`), rebuilt from events. No audit‑critical writes; snapshots are disposable and re‑derivable.

### 10. Dependencies
Kernel; **consumes events from every module** on the bus and maintains its **own** report projections/materialised views — it never reads another context's tables or query APIs (Repository Design §20.2/§21.10, C‑13); port: **Printer/A4** (13) for export. Depends on M4–M7 publishers being complete so reports are whole (Build Plan).

### 11. External interfaces
Export to PDF/A4 and (optional, online) GST filing formats — filing transmission is out of scope for v1 (recorded/exported, not filed).

### 12. Business rules
Every report is a **reconstruction of retained events** — no parallel books (PB‑4). Headline KPIs **reconcile exactly** with detail (O‑18). Statutory extracts (register, GST) must be **complete**. Numbers are honest reconstructions, not cached guesses.

### 13. Validation rules
Report inputs (date/period) validated; a KPI query and its detail query share the same source events (a test asserts KPI = Σ detail). No mutation to validate.

### 14. Edge cases
Empty period → honest zero, not blank. Cross‑midnight/day‑boundary sales. Voided sale → excluded via its compensating event, not deleted. Large history → snapshot to bound query time. Mixed method day → split reconciles to total (O‑18).

### 15. Performance requirements
Per C‑5. Report queries within budget on the reference PC via snapshots/materialised views; day‑book p95 < 200 ms; no full‑log scan on the hot path.

### 16. Offline behaviour
Per C‑6 — **fully offline**; reports reconstruct from local events.

### 17. Recovery behaviour
Per C‑7. Materialised views are disposable projections — dropped and **rebuilt from events**; a report never holds unique truth.

### 18. Testing requirements
Unit (aggregations, split math). Integration (**KPI = Σ detail** for every headline; O‑18). Compliance (register/GST completeness). Performance (report queries within budget). Offline. Recovery (view rebuild equals live).

### 19. Acceptance criteria
Every headline KPI reconciles exactly with its drill‑down (O‑18); statutory extracts are complete and producible offline; reports are reconstructions of retained events with no parallel ledger; voided sales are excluded via compensation; DoD per C‑8.
