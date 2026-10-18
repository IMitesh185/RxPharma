# Module 13 · Printing

**Context:** HAL subsystem (documents & labels) · **Serves:** Billing (Bill), Receiving/Inventory (labels), Compliance/Reporting (A4) · **Milestones:** M1 (bill) → M2 (label) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Produce the shop's printed by‑products — the customer **Bill** (thermal), **barcode+MRP labels**, and **A4/PDF** (GST invoice, register extracts, reports, readiness receipts) — as a **queued, re‑printable by‑product that never blocks a workflow** (NN‑3).

### 2. Responsibilities
- Render and print through three profiles behind one `DocumentPrinter` port: **thermal ESC/POS** (Bill), **label TSPL/ZPL** (WF‑15 labels), **A4/PDF** (compliance/reports).
- Queue jobs, retry on failure, and allow re‑print; never make a Sale or accept depend on a printer.

### 3. Owned entities
None — owns the `DocumentPrinter` adapter and the **print job queue**.

### 4. Screens
No destination — a **print preview/queue** in Administration/Settings; print actions are triggered from Billing (Bill), Receiving (labels), Compliance/Reporting (A4). A failed job surfaces in the queue and Standing Awareness.

### 5. State machines
- **Print Job:** `Queued → Printing → (Done | Failed → Retry)`; `Cancelled`. Re‑print spawns a new job referencing the same source.

### 6. Events
**Publishes:** `DocumentPrinted`, `PrintFailed`. **Consumes:** `BillPrinted` intent (Billing), `BatchLabelRequested` (Receiving/Inventory), `ReportExportRequested` (Reporting/Compliance).

### 7. Commands
Internal port ops via the queue: `print.enqueue(doc, profile)` · `print.reprint(jobId)` · `print.cancel(jobId)`. Callers emit intents; Printing owns the queue.

### 8. Queries
`print.getQueue()` · `print.getJob(id)` · `print.getPrinters()` (capabilities).

### 9. Database tables
`print_jobs` (`kind`,`profile`,`source_ref`,`status`,`attempts`) — operational queue, not audit‑critical (the **record** is the event/projection, not the printout).

### 10. Dependencies
Kernel; **Billing/Receiving/Inventory/Compliance/Reporting** (intents); port: **Hardware/HAL** (Module 14) for device access. No cross‑module table writes.

### 11. External interfaces
Thermal printers (ESC/POS), label printers (TSPL/ZPL), and system/PDF printers (A4). Driver variety absorbed by the port + capability probe. No network.

### 12. Business rules
Printing is a **by‑product**, never a gate — a Sale/accept completes even with the printer down (NN‑3). The printed Bill is a copy of the retained Sale (the record is the event, not the paper). Labels carry Product identity + MRP‑at‑batch (WF‑15, INV‑14).

### 13. Validation rules
A job references an existing source record; profile matches the target device capability; MRP on a label equals the BatchLot MRP. Malformed/oversized documents rejected with a clear error, not a crash.

### 14. Edge cases
Printer offline/out of paper → job `Failed`, queued for retry, workflow unaffected. Wrong profile/device → capability mismatch surfaced. Duplicate print → idempotent by job; re‑print explicit. Label MRP change → new label job. A4 export with no printer → PDF to disk.

### 15. Performance requirements
Per C‑5. Enqueue is instant and **non‑blocking**; rendering happens off the serving path; a Bill prints promptly when the device is healthy but never delays `settle`.

### 16. Offline behaviour
Per C‑6 — **fully offline**; all printing is local. The queue holds jobs across outages.

### 17. Recovery behaviour
Per C‑7. The job queue persists; after a crash, incomplete jobs are re‑queued; re‑print is always available because the source record is retained.

### 18. Testing requirements
Unit (job state, profile matching, MRP‑on‑label). Integration (Bill/label/A4 render; printer‑down does not block settle/accept). Device matrix (ESC/POS, TSPL/ZPL, PDF). Offline. Recovery (queue survives restart; re‑print).

### 19. Acceptance criteria
A Sale/accept completes even with the printer down, and the document re‑prints later from the retained record; labels carry correct identity + MRP; three profiles work behind one port; jobs queue, retry, and survive restart; DoD per C‑8.
