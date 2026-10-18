# Module 01 · Receiving

**Context:** Procurement & Supplier Relations (receipt half) · **Workspace:** W3 · **Milestone:** M2 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Turn an arriving distributor consignment into **verified truth**: import the invoice, verify batch/expiry/MRP/quantity against the order, raise discrepancies, capture expected credit notes, and hand accepted `BatchLot`s to Inventory. It is the doorway through which all stock and its provenance enter the system (WF‑10…16).

### 2. Responsibilities
- Import a Purchase Invoice (via OCR or manual entry) as a **draft** for human verification.
- Open a Goods Receipt and verify each line: batch number, expiry, MRP‑at‑batch, quantity, scheme goods.
- Raise **Discrepancies** (short supply, wrong/expired batch, unordered substitute, missing scheme qty, breakage) and seed the **expected Credit Note**.
- Accept goods and emit `BatchLotReceived` so Inventory creates holdings; trigger labelling (Barcode/Printer).
- Preserve the immutable Purchase Invoice as the statutory purchase record.

### 3. Owned entities
Purchase Invoice (E08, immutable once accepted) · Goods Receipt (E09) · Discrepancy (E10) · Invoice Line.

### 4. Screens
Within **W3 Receiving** (V2 `SCREENS.receiving`): inbound list → **verify** (`?step=verify`) → **discrepancy** → **shelve** (`?step=shelve`); Invoice detail (`SCREENS.invoice`, read‑only, also used by Payments/Provenance). Draft‑verify surfaces OCR confidence per field (Module 11).

### 5. State machines
- **Goods Receipt (E09):** `Opened → Verifying → (Accepted | AcceptedWithDiscrepancy)`. Terminal states retained.
- **Discrepancy (E10):** `Raised → CreditNoteExpected → Resolved` (resolution owned with Payments when the CN lands).
- **Purchase Invoice (E08):** `Imported(draft) → Verified → Accepted(immutable)`.

### 6. Events
**Publishes:** `InvoiceImported`, `GoodsReceiptOpened`, `BatchLotReceived`, `DiscrepancyRaised`, `CreditNoteExpected`, `GoodsAccepted`. **Consumes:** `PurchaseOrderPlaced` (verify against order), `CreditNoteReceived` (close the discrepancy loop).

### 7. Commands
`receiving.importInvoice` · `receiving.openReceipt` · `receiving.verifyLine` · `receiving.raiseDiscrepancy` · `receiving.expectCreditNote` · `receiving.acceptGoods`. Envelope per C‑1; `acceptGoods` is the transactional boundary that creates BatchLots.

### 8. Queries
`receiving.getInbound` · `receiving.getOpenReceipts` · `receiving.getReceipt(id)` · `receiving.getDiscrepancies(status)` · `receiving.getInvoice(id)`.

### 9. Database tables
`purchase_invoices` (immutable; `dist`,`date`,`amount`,`status`,`source`) · `invoice_lines` (`med`,`qty`,`batch`,`rate`,`mrp`; FK invoice) · `goods_receipts` (`invoice_id`,`status`) · `discrepancies` (`kind`,`qty`,`status`,`expected_cn`,`today`). Audit fields per C‑3; **FK `batchlots.source_invoice_id → purchase_invoices` enforced** (prevents the O‑17 dangling class).

### 10. Dependencies
Kernel (bus, event store); **Inventory** (creates BatchLots on `BatchLotReceived`); **Distributor** (order to verify against, distributor master); **Payments** (consumes `CreditNoteExpected`); ports: **OCR** (Module 11), **Barcode** (12), **Printer/label** (13).

### 11. External interfaces
OCR engine (invoice parse, Module 11); distributor invoice artifacts (PDF/image/Excel) — treated as **untrusted input** (Standards §4.4). No network dependency.

### 12. Business rules
Verify against the Purchase Order (WF‑10/12); a **partial receipt is first‑class** — accept what came, keep the shortfall open as a Discrepancy that **stays in the receiving chain** (O‑8). Scheme free goods are received, batched, recorded and taxed (CON‑11). MRP is captured **per BatchLot** (INV‑14). The invoice is retained as the statutory purchase record (INV‑22).

### 13. Validation rules
Each accepted line must carry batch number, expiry (coherent future/near date), MRP > 0, quantity ≥ 0; price/MRP sanity; batch↔product consistency; low‑OCR‑confidence fields **force human entry** before accept (ADR‑017). Value objects: `BatchNumber`, `Mrp`, `Quantity`.

### 14. Edge cases
OCR parse failure → full manual path. Duplicate invoice import → dedupe by (distributor, invoice no). Unordered substitute / wrong batch / expired‑on‑arrival → discrepancy, not acceptance. Breakage/short → discrepancy + expected CN. Split delivery → multiple receipts against one invoice. Scheme goods missing → discrepancy. Invoice with an unknown Product → catalogue it first (WF‑07/11).

### 15. Performance requirements
Per C‑5. Invoice OCR parse runs **async** (does not block the UI); line verification interactions p95 < 150 ms; `acceptGoods` p95 < 200 ms for a typical crate.

### 16. Offline behaviour
Per C‑6 — **fully offline**, including OCR (local engine, Module 11). Nothing in receiving needs a network.

### 17. Recovery behaviour
Per C‑7. A draft/in‑progress receipt is event‑backed and reappears after a crash exactly as left; `acceptGoods` is idempotent by `correlation` (no double BatchLot creation).

### 18. Testing requirements
Unit (discrepancy math, partial‑receipt logic, FK integrity, validation). Integration (OCR‑draft → verify → `BatchLotReceived` → Inventory holding; CN‑expected → Payments). Workflow (WF‑10…16). Scenario (**O‑8** claim stays in chain, **O‑17** no dangling invoice). Offline (local OCR). Crash (kill mid‑accept). Compliance (invoice retained & producible).

### 19. Acceptance criteria
An OCR‑imported invoice becomes BatchLots **only after human verification**; a partial receipt keeps its shortfall open as a Discrepancy and seeds an expected Credit Note **without leaving W3**; every received lot links to a real, retained invoice (U2 provenance resolves); FEFO in Billing immediately sees newly‑received saleable stock; DoD per C‑8.
