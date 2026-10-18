# Module 11 · OCR

**Context:** HAL subsystem (invoice ingestion) · **Serves:** Receiving (W3) · **Milestone:** M2 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Ingest varied distributor **Purchase Invoices** (PDF/image/Excel) **offline** and turn them into a **draft** invoice + lines + batches that the pharmacist verifies. OCR is a **proposal with a verify gate**, never a silent source of stock truth (ADR‑017, PB‑2).

### 2. Responsibilities
- Run local OCR/parse over an invoice artifact; emit structured draft lines with **per‑field confidence**.
- Force **human entry** for low‑confidence fields before Receiving can accept.
- Learn/support common distributor formats over time; expose an optional online OCR only as an assist.

### 3. Owned entities
None — owns OCR **jobs** and the `OcrEngine` adapter; the resulting Invoice/lines belong to Receiving.

### 4. Screens
No screen of its own — it populates the **Receiving verify** UI (Module 01, `?step=verify`) with draft values and confidence indicators; low‑confidence fields render as required inputs.

### 5. State machines
- **OCR Job:** `Received → Parsing → Draft(confidence) → (VerifiedByHuman | Rejected)`; `ParseFailed → ManualEntry`.

### 6. Events
**Publishes:** `InvoiceOcrDrafted`(internal, feeds Receiving), `OcrParseFailed`. **Consumes:** `receiving.importInvoice` request. (The authoritative `InvoiceImported` is emitted by Receiving on human verification, not by OCR.)

### 7. Commands
Exposed through Receiving; internal port ops: `ocr.parse(artifact) → DraftInvoice{ lines[], confidence[] }`. OCR never emits a domain‑authoritative command.

### 8. Queries
`ocr.getDraft(jobId)` · `ocr.getConfidence(field)` (consumed by the verify UI).

### 9. Database tables
`ocr_jobs` (`artifact_ref`,`status`,`confidence`,`draft_json`) — transient/working data, not audit‑critical. The accepted invoice lives in Receiving's immutable `purchase_invoices`.

### 10. Dependencies
Kernel; **Receiving** (its only consumer); port: **OCR engine** (Tesseract local; optional cloud OCR when online). Depends on the Hardware/HAL substrate (Module 14).

### 11. External interfaces
Local OCR engine (Tesseract); optional cloud OCR (assist only, never required). Input artifacts are **untrusted** (Standards §4.4). No network dependency for the offline path.

### 12. Business rules
OCR output is **always a proposal**; goods are accepted only after human verification (ADR‑017). Low‑confidence fields **must** be human‑entered. OCR never writes to stock or the invoice ledger directly.

### 13. Validation rules
Parsed batch/expiry/MRP/qty are candidate values validated at the Receiving gate; confidence below threshold forces manual entry; malformed artifacts route to full manual entry. No silent acceptance.

### 14. Edge cases
Unreadable scan → `ParseFailed` → manual. Multi‑page/multi‑invoice file → split. Rotated/skewed image → best‑effort + low confidence. Unknown format → manual with learning capture. Excel/native digital invoice → structured parse (higher confidence). Handwritten annotations → ignored/flagged.

### 15. Performance requirements
Per C‑5. Parsing runs **async** and never blocks the UI; a typical invoice drafts within the background budget; the verify interaction stays snappy regardless of parse time.

### 16. Offline behaviour
Per C‑6 — **fully offline** via the local engine. Cloud OCR is an online‑only assist that is never depended upon.

### 17. Recovery behaviour
Per C‑7. An OCR job is re‑runnable and idempotent; a crash during parse loses only working data (re‑parse), never an accepted invoice (which is Receiving's immutable record).

### 18. Testing requirements
Unit (confidence thresholds, field mapping, malformed handling). Integration (parse → draft → Receiving verify → `InvoiceImported`). Offline (local engine). Accuracy (a corpus of distributor formats with expected extractions; regression on parse quality). Scenario (**O‑17** accepted invoice always real & retained via Receiving).

### 19. Acceptance criteria
An invoice becomes BatchLots **only after human verification**; low‑confidence fields force manual entry; parsing never blocks the UI and runs fully offline; a parse failure degrades to manual entry, never a silent bad import; DoD per C‑8.
