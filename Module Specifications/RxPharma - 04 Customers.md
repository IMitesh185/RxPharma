# Module 04 · Customers & Udhar

**Context:** Customer Credit (Udhar) + Patient Relationship & Adherence · **Workspaces:** W2 (in‑counter), W7 (receivables) · **Milestones:** M1 (settle target) → M7 (complete) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Hold **Customer** and **Patient** identity without conflating them, the **Regimen** and refill rhythm of chronic patients, and the **Udhar** receivable — a dignified, reconciled ledger of who owes what, asked for with humanity (Ch14/15/17).

### 2. Responsibilities
- Maintain Customer (payer/presence) and Patient (clinical) identities and their link (proxy purchases, deliveries).
- Maintain Regimen, refill rhythm, adherence inference, duplication signals.
- Maintain the Udhar credit account and its append‑only entry ledger; ageing; **dignified private reminders**.
- Handle the **no‑phone** customer honestly ("remind in person").

### 3. Owned entities
Patient (E15) · Customer (E16) · Regimen (E14) · Credit Account / Udhar (E23) · Credit Entry (E24).

### 4. Screens
**W7 Customers** (`SCREENS.customers`): receivables with ageing, "Remind — private" per row, "No phone — remind in person" label; **Customer detail** (`SCREENS.customer`): balance, entries, regimen, patient history. Also surfaces inside W2 (person/patient panels).

### 5. State machines
- **Credit Account (E23):** `Active` (with append‑only entries) `→ BadDebt` (write‑off) `→ Settled` when cleared; recovery `BadDebt → Active` on payment.
- **Customer/Patient (E16/E15):** `Active ⇄ Dormant` (relationship pauses) — external/observational transition.
- **Regimen (E14):** `Active ⇄ Paused → Ended`.

### 6. Events
**Publishes:** `CustomerUpserted`, `UdharExtended`, `UdharReminded`, `UdharSettled`, `BadDebtMarked`. **Consumes:** `SaleSettled{udhar}` (adds to the book), `DeliverySettled`.

### 7. Commands
`customer.upsert` · `patient.link` · `udhar.extend` · `udhar.record` · `udhar.remind` · `udhar.settle` · `udhar.markBadDebt`.

### 8. Queries
`udhar.getReceivables(ageing)` · `customer.get(id)` · `patient.getRegimen(id)` · `patient.getAdherence(id)`.

### 9. Database tables
`customers` (`name`,`phone?`,`udhar`,`oldest_days`,`is_patient`,`note`) · `patients` (clinical identity, **never merged** with customers) · `regimens` · `credit_accounts` (`customer_id`,`balance`,`oldest_days`) · `credit_entries` (**append‑only**; `delta`,`reason`,`sale_id`). Balance is a **fold** of entries (ADR‑014).

### 10. Dependencies
Kernel; **Billing** (`SaleSettled{udhar}` posts to the book); ports: **WhatsApp courier** (Module 13/Notifications) for reminders. No cross‑module table access.

### 11. External interfaces
WhatsApp Cloud API for **opt‑in, private, one‑to‑one** reminders via the `MessagingCourier` port; a **no‑phone** customer routes to in‑person and the courier is **skipped honestly** (O‑16, ADR‑019). Queued offline.

### 12. Business rules
Customer ≠ Patient (load‑bearing, Domain §1). Udhar is a **receivable** (opposite of distributor credit). Reminders are **private, never public dunning** (PB‑16). Bad debt is an explicit, recoverable state. Adherence is inferred from refill rhythm (Ch14), surfaced as a signal, never a diagnosis.

### 13. Validation rules
Udhar settle/record requires an existing account; a reminder to a no‑phone customer must **not** attempt a send; balance never derived from a stored scalar (always folded); phone is an optional value object `Phone?`. Opt‑in flag enforced at send.

### 14. Edge cases
No‑phone customer (Ranga) → in‑person reminder, no courier. Proxy purchase → payer Customer, clinical Patient distinct. Same person is both Customer and Patient → one link, two roles. Partial udhar payment → entry, recompute ageing. Write‑off then later payment → `BadDebt → Active`. Duplicate‑molecule across two brands in a regimen → duplication signal.

### 15. Performance requirements
Per C‑5. Receivables/ageing query p95 < 80 ms; balance fold p95 < 30 ms.

### 16. Offline behaviour
Per C‑6 — **fully offline**. Reminders **queue** and send on reconnect; in‑person reminders need nothing.

### 17. Recovery behaviour
Per C‑7. Balances and ageing recompute by re‑folding `credit_entries`; queued reminders are events and survive restart without duplication.

### 18. Testing requirements
Unit (balance/ageing fold, no‑phone routing, opt‑in gate, Customer≠Patient invariants). Integration (settle{udhar} → book → remind; delivery → settle). Workflow (WF‑32). Scenario (**O‑16** no‑phone honest). Offline (queue + reconnect). Compliance (private‑reminder policy — no public channel).

### 19. Acceptance criteria
Udhar posts on `SaleSettled{udhar}` and the customer's balance/ageing update correctly; reminders are private and dignified; a **no‑phone customer** shows "remind in person" and never triggers a message; Customer and Patient remain distinct throughout; DoD per C‑8.
