# Module 02 · Inventory & Batch

**Context:** Inventory & Batch Integrity (**Core**) · **Workspaces:** W1/W3/W6/W9 · **Milestones:** M2 (base) → M3 (cold‑chain) → M4 (recall) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Hold the **physical truth** per `BatchLot` — quantity, condition, location, expiry, cold‑chain state, saleability — and keep it reconciled against the shelf (the arbiter, PB‑4). This is the domain's central difficulty: damage is invisible (cold‑chain, near‑expiry) and identity is fragile (loose units).

### 2. Responsibilities
- Create holdings from `BatchLotReceived`; enforce **FEFO** placement/selection (INV‑9).
- Run the **expiry lifecycle** (Saleable → Short‑Dated → Expired) via a background sweep (INV‑13).
- Execute **cold‑chain** excursion detection, segregation, and disposition (WF‑36).
- Execute **batch‑scoped recall** withdrawal and compute buyer exposure (INV‑20, WF‑24).
- Decrement stock on `SaleSettled` (the first knot); adjust and **reconcile** recorded vs physical (INV‑10/16).
- Maintain the **Product catalogue** (E01) and reference data (molecule/manufacturer/prescriber); catalogue new identities at first receipt (WF‑07/11).
- Prepare, dispatch, and credit **expiry returns** (E12) within the return window (INV‑13, WF‑20/21); dispose expired stock (WF‑37).

### 3. Owned entities
BatchLot (E03) · Inventory Holding (E04) · Recall (E05) · **Product/Medicine catalogue (E01)** · **Return Consignment (E12)** · reference data (Molecule, Manufacturer, Prescriber) · Shelf Location · Cold Store readings.

### 4. Screens
**W3/W6/W9:** Stock list & Medicine detail (`SCREENS.stock`, `SCREENS.medicine`), Expiry (`SCREENS.expiry`), Cold Store / cold‑chain (`SCREENS.coldchain`), **Provenance** drawer (U2, `DRAWERS.provenance`). Cold‑chain card and disposition appear in W1 Opening (Module 07 gates on its state).

### 5. State machines
- **BatchLot (E03):** `Received → Saleable → {ShortDated → ReturnPrepared → Returned | Depleted | Expired → Disposed} | Recalled → {Returned|Disposed}`; any held state `→ Segregated` on excursion. Guards: **no `Expired/Recalled → Saleable`** (INV‑4/20/CON‑9).
- **Inventory Holding (E04):** `Placed → Saleable ⇄ Segregated → (Adjusted | Depleted)`.
- **Cold state (E04 + readings):** `Intact ⇄ Excursion → Dispositioned(Held|Disposed) → Resolved`.
- **Product (E01):** `Active ⇄ Dormant → Superseded` (catalogue identity; a new pack/brand is a new Product).
- **Return Consignment (E12):** `Prepared → Dispatched → Accepted` (expiry return for distributor credit, INV‑13).

### 6. Events
**Publishes:** `BatchMarkedSaleable`, `BatchShortDated`, `BatchExpired`, `BatchSegregated`, `InventoryAdjusted`, `StockReconciled`, `ExcursionDetected`, `ColdChainDispositioned`, `ColdChainConfirmedIntact`, `RecallIssued`, `RecallExposureComputed`, `BatchRecalled`, `RecallWithdrawn`, `ProductCatalogued`, `ReturnPrepared`, `ReturnDispatched`, `ReturnAccepted`. (Inventory owns E05 and publishes `RecallExposureComputed`; Compliance consumes it.) **Consumes:** `BatchLotReceived`, `SaleSettled`, `CustomerReturnAccepted`.

### 7. Commands
`inventory.place` · `inventory.label` · `inventory.adjust` · `inventory.reconcile` · `inventory.segregate` · `coldchain.confirmIntact` · `coldchain.disposition{held|disposed}` · `recall.issue` · `recall.computeExposure` · `recall.withdraw` · `inventory.catalogueProduct` · `inventory.prepareReturn` · `inventory.dispatchReturn` · `inventory.dispose`.

### 8. Queries
`inventory.findSaleableBatch(medId)` (FEFO, excludes segregated/expired/recalled) · `inventory.getHolding(batch)` · `inventory.getExpiring(window)` · `inventory.getColdState` · `recall.getBuyers(recallId)` · `inventory.getProduct(id)` · `inventory.getReturns(status)` · `search.provenance(batch)` support.

### 9. Database tables
`batchlots` (`product_id`,`batch_no`,`mfg`,`exp`,`mrp`,`status`,`source_invoice_id`; idx `(product_id,exp)`,`(status)`,`(exp)`) · `inventory_holdings` (`batch_id`,`location_id`,`qty`,`condition`,`saleable`; idx `(batch_id)`) · `shelf_locations` · `cold_store_readings` (**append‑only**; `taken_at`,`temp_c`,`in_range`) · `recalls` · `recall_exposure` (recall×sale×patient — full buyer list) · `products` (E01: `brand`,`molecule`,`strength`,`form`,`pack`,`schedule`) · `return_consignments` (E12: `batch_id`,`qty`,`status`,`credit`). Quantities are **event folds**, not overwritten scalars (ADR‑014).

### 10. Dependencies
Kernel; **Receiving** (`BatchLotReceived`); **Billing** (`SaleSettled` decrement; blocks lines on recalled/segregated); **Compliance** (recall directives, cold‑chain proof); **Search** (index updates); ports: **Cold‑chain sensor** (Module 14), **Barcode** (12).

### 11. External interfaces
Cold‑chain temperature sensor via the `ColdChainSensor` port; when silent, state is honest **"no overnight record"**, never a fabricated OK (W1). No network dependency.

### 12. Business rules
INV‑4 (never dispense/hold expired), INV‑5 (segregate expired/recalled/excursed), INV‑8 (cold chain), INV‑9 (FEFO), INV‑13 (return window), INV‑14 (MRP per BatchLot), INV‑20 (recall withdraw & trace), CON‑9 (expired disposal). Recall and excursion are **batch‑scoped**, never molecule‑wide (O‑4). A cut/loose unit that has lost batch identity is **flagged, not guessed** (Domain "Loose/Cutting").

### 13. Validation rules
Quantity never negative; a batch cannot transition to Saleable while Expired/Recalled/Segregated; disposition requires an open excursion; recall withdrawal requires an existing recall + named batch; expiry dates coherent to the app clock. Value objects `Quantity`, `Mrp`, `BatchNumber`.

### 14. Edge cases
Silent sensor → "no record". Excursion during trading → immediate segregation, block at Counter. Recall of a partially‑sold batch → withdraw remaining + full buyer exposure. Expired but physically present → segregate + dispose, never saleable. Negative reconciliation (physical < recorded) → Drift surfaced. Loose‑strip identity unknown → confirm path. Concurrent decrement on two terminals → fold both (ADR‑014).

### 15. Performance requirements
Per C‑5. `findSaleableBatch` (FEFO) p95 < 40 ms (hot Counter path); expiry sweep processes the full catalogue within the background budget; provenance fold p95 < 80 ms.

### 16. Offline behaviour
Per C‑6 — **fully offline**; the shelf is the arbiter regardless of link. Background sweeps run locally.

### 17. Recovery behaviour
Per C‑7. Sweeps are checkpointed and replay‑safe (no double transition); quantities recompute correctly by re‑folding events; segregation/recall state is reconstructed from events.

### 18. Testing requirements
Unit (FEFO ordering, batch state guards, batch‑scoped recall, exposure fold, expiry thresholds, quantity fold). Integration (received → saleable → decrement on settle; excursion → segregate → block). Workflow (WF‑19/20/21/24/36/37). Scenario (**O‑2** open‑gate via cold state, **O‑3/O‑12** recall exposure, **O‑4** batch‑scoped, **O‑7** coherent expiry). Crash (sweep mid‑run). Compliance (recall trace reaches every buyer; cold‑chain provable).

### 19. Acceptance criteria
FEFO returns the earliest‑expiring saleable lot and never a segregated/expired/recalled one; a cold excursion makes lots non‑dispensable and **gates W1 opening** until dispositioned; recall withdrawal is **batch‑scoped** and lists the **full buyer set**; expired stock is segregated and lawfully disposed, never returned to saleable; quantities reconcile by fold and surface drift honestly; DoD per C‑8.
