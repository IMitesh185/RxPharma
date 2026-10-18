# Module 12 · Barcode

**Context:** HAL subsystem (identity capture) · **Serves:** Billing (W2), Receiving (W3), Search (U1) · **Milestones:** M1–M2 · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Read barcodes across the cheap, varied scanners real shops own, and resolve a scan to a **Product identity + MRP‑at‑batch** — while treating a **loose/cut strip that has lost batch identity as flagged, not guessed** (Domain "Loose/Cutting", INV batch integrity, ADR‑018).

### 2. Responsibilities
- Capture scans from two adapters behind one port: **HID keyboard‑wedge** and **camera decode**.
- Resolve a scan (via Search) to a Product/batch; surface identity‑unknown for confirmation.
- Feed the Counter (add line), Receiving (verify/label), and Search (U1) with reliable input.

### 3. Owned entities
None — owns the `BarcodeReader` adapter and scan events; identities belong to Inventory/Search.

### 4. Screens
No screen of its own — feeds the **identify bar** in Billing, the verify/label steps in Receiving, and U1. Renders an "identity unknown — confirm" affordance when a strip has lost identity.

### 5. State machines
- **Scan:** `Idle → Captured → (Resolved | IdentityUnknown → Confirmed | Unresolved)`. IdentityUnknown never auto‑assigns a batch.

### 6. Events
**Publishes:** `BarcodeScanned`(internal), `ScanUnresolved`. **Consumes:** none domain‑authoritative (a resolved scan becomes a Billing/Receiving command via the human).

### 7. Commands
Internal port ops: `barcode.capture() → Scan`, `barcode.decodeImage(frame) → Scan`. Domain effects go through Billing/Receiving/Search commands, human‑initiated.

### 8. Queries
`barcode.getLastScan()` (transient); resolution is delegated to `search.resolve`.

### 9. Database tables
None persistent required (scans are transient input). Device pairing/config lives in Administration (Module 15). No audit‑critical writes.

### 10. Dependencies
Kernel; **Search** (resolve scan → object); **Billing/Receiving** (consume resolved scans); port: **Hardware/HAL** (Module 14) for device access; camera decode via a local library (`rxing`/ZXing).

### 11. External interfaces
HID keyboard‑wedge scanners (appear as keyboards); camera devices for image decode. Scan input is **untrusted** and validated. No network.

### 12. Business rules
A cut/loose unit that has lost batch identity is **flagged for the pharmacist, never guessed** (Domain, INV batch integrity, ADR‑018). A scan proposes; the human confirms the resulting action (PB‑2). MRP‑at‑batch comes from the resolved BatchLot (INV‑14).

### 13. Validation rules
Decoded payload validated (symbology/length/checksum); ambiguous/low‑quality decode → confirm path; no batch assignment without a resolvable identity.

### 14. Edge cases
Worn/partial strip → best‑effort + confirm. HID‑wedge focus/timing quirks → dedicated capture component. Camera glare/blur → retry/manual. Unknown/foreign barcode → unresolved, manual. Multiple rapid scans → debounced/queued. Loose unit (no batch) → identity‑unknown path, never a fabricated batch.

### 15. Performance requirements
Per C‑5. HID capture is instantaneous; camera decode returns within an interactive budget or falls back to manual; scan→resolve round‑trip within the U1 100 ms budget for indexed items.

### 16. Offline behaviour
Per C‑6 — **fully offline**; both capture paths and decode are local.

### 17. Recovery behaviour
Per C‑7. Scans are transient — nothing to recover beyond the in‑flight input; no double‑action because the human confirms the command.

### 18. Testing requirements
Unit (symbology decode, checksum, identity‑unknown routing). Integration (scan → resolve → add‑line/verify). Device matrix (representative HID + camera devices). Edge (worn strip, loose unit). Offline. Scenario (loose/cut identity flagged, not guessed).

### 19. Acceptance criteria
A scan resolves to the right Product/batch and MRP; a loose/cut unit with lost identity is **flagged for confirmation, never assigned a guessed batch**; both HID and camera adapters work behind one port; a bad/foreign scan degrades to manual; DoD per C‑8.
