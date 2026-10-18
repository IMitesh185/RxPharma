# Module 06 · Payments

**Context:** Procurement & Supplier Relations (money half) · **Workspace:** W5 · **Milestone:** M5 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Track what the pharmacy **owes distributors** — schedule and record payments, apply **Credit Notes** to the payable ("true net"), and reconcile distributor statements (WF‑06/17). This is the payable side of the ledger, the mirror of Udhar's receivable.

### 2. Responsibilities
- Maintain each distributor's payable and **true net** (gross − applied credit notes).
- Schedule and record payments; apply Credit Notes raised at Receiving.
- Reconcile a distributor statement against local records; surface disagreements.

### 3. Owned entities
Payment (E19) · Credit Note application (E11, application side; the CN's receipt lifecycle is shared with Receiving).

### 4. Screens
**W5 Paying the Distributors** (`SCREENS.payments`): who is owed, how much really, what's pending; **Distributor statement / detail** (`SCREENS.distributor` panel ⑤ pending CNs); **Invoice** (`SCREENS.invoice`, read‑only); **Settlement** (`SCREENS.settlement`).

### 5. State machines
- **Payment (E19):** `Scheduled → Recorded → Reconciled`.
- **Credit Note (E11):** `Expected → Received → Applied` (Expected raised by Receiving; Applied reduces true‑net here).

### 6. Events
**Publishes:** `PaymentScheduled`, `PaymentRecorded`, `CreditNoteReceived`, `CreditNoteApplied`, `DistributorStatementReconciled`. **Consumes:** `CreditNoteExpected` (from Receiving — seeds the chase, O‑5), `GoodsAccepted`.

### 7. Commands
`payments.schedule` · `payments.record` · `payments.applyCreditNote` · `payments.reconcileStatement`.

### 8. Queries
`payments.getDue` · `payments.getTrueNet(distributor)` · `payments.getPendingCreditNotes(distributor)`.

### 9. Database tables
`payments` (`dist`,`amount`,`method`,`status`,`due`) · `credit_notes` (`dist`,`item`,`qty`,`amount`,`status`,`today`). Distributor `trueNet`/`cns` are **folds** over payments + applied CNs (ADR‑014), not overwritten scalars.

### 10. Dependencies
Kernel; **Receiving** (`CreditNoteExpected`, `GoodsAccepted`); **Distributor** (shares the payable view); no cross‑module table writes.

### 11. External interfaces
None required (payment execution is out of scope — recorded, not transacted, mirroring ADR‑020 on the buy side). Optional future bank/UPI‑business rails would be a superseding ADR.

### 12. Business rules
Distributor Credit is a **payable** (opposite of Udhar). A raised shortage claim **seeds a credit note that lowers the true‑net** and appears on the distributor (O‑5). True‑net = gross − applied CNs. A recorded payment reduces the due; statement reconciliation surfaces (not hides) disagreement (PB‑4).

### 13. Validation rules
Payment amount > 0 and ≤ outstanding (warn on over‑pay); apply‑CN requires a received CN; reconcile requires a statement reference. Value object `Money`. Idempotent by `correlation`.

### 14. Edge cases
CN promised but never issued → stays `Expected`, surfaced as "unchased" on the dashboard. Over‑payment/advance → recorded, negative payable surfaced. Statement mismatch → drift for human resolution. CN applied to the wrong distributor → compensating event. Partial payment → due reduces by fold.

### 15. Performance requirements
Per C‑5. `getDue`/`getTrueNet` p95 < 80 ms (dashboard KPI source).

### 16. Offline behaviour
Per C‑6 — **fully offline**; a recorded payment is a local fact synced later.

### 17. Recovery behaviour
Per C‑7. True‑net and dues recompute by re‑folding payments + applied CNs; applications are idempotent.

### 18. Testing requirements
Unit (true‑net math, CN application, over‑pay handling). Integration (`CreditNoteExpected` → received → applied → true‑net drop; O‑5). Workflow (WF‑06/17). Scenario (**O‑5** claim seeds payable). Offline. Compliance (payable reconstructable from events).

### 19. Acceptance criteria
A raised shortage claim seeds a credit note that **lowers the payable true‑net** and appears on the distributor; recorded payments reduce the due correctly; statement reconciliation surfaces disagreement rather than hiding it; the "To pay this week" KPI derives from the same events as the detail; DoD per C‑8.
