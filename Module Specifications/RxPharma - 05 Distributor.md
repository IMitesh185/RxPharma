# Module 05 · Distributor & Procurement

**Context:** Procurement & Supplier Relations (ordering half) · **Workspace:** W4 · **Milestone:** M5 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Decide **what to buy, from whom, and whether a deal is real** — order composition, distributor master, and disciplined **Scheme** evaluation that discounts expiry risk (CON‑5). It feeds Receiving (what is expected) and Payments (what will be owed).

### 2. Responsibilities
- Maintain the Distributor master and each distributor's terms.
- Compose and place **Purchase Orders** from demand signals (running‑out, short‑dated).
- Evaluate **Schemes** on true landed cost vs expiry risk; accept at a disciplined quantity or decline.
- Transmit orders (queued for online), and hand the expectation to Receiving.

### 3. Owned entities
Distributor (E06) · Purchase Order (E07) · Scheme (E02).

### 4. Screens
**W4 Ordering & Schemes** (`SCREENS.orders`): incoming/order composition, running‑out list, scheme evaluation; **Distributor detail** (`SCREENS.distributor`): master, open invoices, pending credit notes (shared read with Payments).

### 5. State machines
- **Purchase Order (E07):** `Draft → Placed → (PartiallyReceived | Received) → Closed`.
- **Scheme (E02):** `Offered → Evaluated → (Declined | Accepted) → Active → (Fulfilled | Expired)`. Guards: a declined/expired scheme is never activated (a new offer is a new Scheme).

### 6. Events
**Publishes:** `PurchaseOrderPlaced`, `SchemeEvaluated`, `SchemeAccepted`, `SchemeDeclined`. **Consumes:** `BatchShortDated`, `BatchExpired`, `SaleSettled` (demand signal), `GoodsAccepted` (order fulfilment).

### 7. Commands
`order.compose` · `order.place` · `scheme.evaluate` · `scheme.accept` · `scheme.decline` · `distributor.upsert`.

### 8. Queries
`order.getIncoming` · `order.get(id)` · `distributor.getMaster` · `distributor.get(id)` · `scheme.getActive`.

### 9. Database tables
`distributors` (`name`,`terms`,`cns`,`trueNet` shared read) · `purchase_orders` (`dist`,`lines`,`status`) · `schemes` (`terms`,`status`,`expiry_risk`).

### 10. Dependencies
Kernel; **Receiving** (consumes `PurchaseOrderPlaced` to verify against); **Inventory** (demand signals); **Payments** (shares distributor payable view); order‑transmission adapter (email/portal, queued).

### 11. External interfaces
Order transmission channel (distributor portal/email) behind an adapter — **queued until online**; order **composition** is fully local.

### 12. Business rules
A Scheme yields value **only if scheme stock sells before expiry** (CON‑5); free goods are received/batched/recorded/taxed (CON‑11). Order quantity is disciplined by demand that discounts expiry risk. Distributor Credit is a **payable** (opposite of Udhar). Ordering never fabricates demand.

### 13. Validation rules
An order needs a distributor and ≥ 1 line; scheme acceptance requires an evaluation with a demand estimate; quantities non‑negative; a superseded/unknown Product must be catalogued before ordering (WF‑07/11).

### 14. Edge cases
Short‑dated "bait" scheme → decline. Partial fulfilment → order stays `PartiallyReceived` (Receiving raises the discrepancy). Offline order → composed now, transmitted later. Duplicate offer → new Scheme, not a revived one. Distributor with pending unresolved CN → surfaced at order time.

### 15. Performance requirements
Per C‑5. Order composition and scheme evaluation are interactive (< 100 ms); transmission is async.

### 16. Offline behaviour
Per C‑6 — order **composition** fully offline; **transmission** queues until a link exists (never blocks planning).

### 17. Recovery behaviour
Per C‑7. Draft orders and scheme evaluations are event‑backed; a queued transmission is idempotent and survives restart.

### 18. Testing requirements
Unit (scheme valuation CON‑5, demand‑discounted quantity, PO state). Integration (`PurchaseOrderPlaced` → Receiving verification; `GoodsAccepted` closes PO). Workflow (WF‑07/08/09). Offline (compose offline, send later). Regression (scheme expiry‑risk math).

### 19. Acceptance criteria
Scheme evaluation reflects landed cost vs expiry risk and can decline short‑dated bait; a placed order is verifiable against by Receiving; partial fulfilment is handled without loss; transmission queues offline and sends on reconnect; DoD per C‑8.
