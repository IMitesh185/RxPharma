# Module 08 · Search (Find‑Anything · Provenance)

**Context:** Universal capabilities U1 (Find‑Anything) & U2 (Where‑Did‑This‑Come‑From) · **Workspaces:** inside all · **Milestones:** M1 (U1) → M2 (U2) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Resolve a **name, scanned strip, or spoken fragment** into the right object and answer, in one breath: *do I have it, where, which batch and how fresh, at what lawful price, for whom last, from which distributor* (U1); and pivot from any strip/lot to its **provenance** (U2). Includes **brand↔salt** knowledge so an un‑stocked brand proposes a same‑salt equivalent (O‑6).

### 2. Responsibilities
- Maintain a local search index over Products, molecules, batches, people, bills, and the **brand↔salt map**.
- Resolve queries to exact matches or, for un‑stocked brands, a **substitute proposal** (molecule‑equivalent, in‑stock) — never an auto‑swap.
- Provide the provenance fold for any batch (origin invoice → distributor → scheme → buyers → recall exposure).

### 3. Owned entities
None as domain entities. Owns the **search index** and the `brand_salt_map` read model (a knowledge base, not an aggregate — recorded honestly, like the E‑library's near‑entities).

### 4. Screens
No destination screen — an **overlay**: U1 command palette (⌘K, `openCmd`) and the **Provenance** drawer (U2, `DRAWERS.provenance`). It never navigates away; it overlays the current task and returns to it (IA U1).

### 5. State machines
- **Resolution:** `Empty → Typing → (ExactMatch | SubstituteProposal | NoMatch)`. A substitute proposal has sub‑states `HasEquivalent | NoEquivalent(honest)`.

### 6. Events
**Publishes:** none (read‑only capability). **Consumes:** projection‑update signals (`BatchMarkedSaleable`, `CustomerUpserted`, `SaleSettled`, …) to keep the index fresh.

### 7. Commands
None that mutate domain state. `search.resolve(q)` and `search.provenance(batch)` are **queries** (below); `search` also exposes an `addEquiv` intent that is really a Billing command (`sale.addLine`) — Search only **proposes**.

### 8. Queries
`search.resolve(q)` → `{ exact[], substitute? }` · `search.provenance(batch)` → origin/distributor/buyers/recall. Resolution order: exact (name/molecule/alias) → brand→salt → in‑stock equivalent.

### 9. Database tables
`brand_salt_map` (`brand`,`molecule_id`,`stocked`) · a search index (FTS5 virtual table over product/molecule/alias/person/bill projections). No audit‑critical writes.

### 10. Dependencies
Kernel; **consumes events** (`BatchMarkedSaleable`, `CustomerUpserted`, `SaleSettled`, …) on the bus and maintains its **own** search index/projections — it never reads another context's tables or query APIs (Repository Design §20.2/§21.10, C‑13); port: **Barcode** (12) for scanned input.

### 11. External interfaces
Barcode scan and (future) speech fragment as input; both are untrusted and validated. Fully local index — no network.

### 12. Business rules
Substitution is a **proposal the pharmacist confirms**, grounded in molecule/strength/form equivalence (INV‑17); an un‑stocked brand with no in‑stock equivalent returns an **honest "no equivalent"** (O‑6). A loose/cut unit with lost identity is surfaced for confirmation, never guessed. Search never mutates truth.

### 13. Validation rules
Query normalised (case/space); equivalence requires matching molecule (and strength/form where decisive); provenance requires an existing batch. No write path to validate — reads only.

### 14. Edge cases
Un‑stocked brand → salt → propose in‑stock equivalent (Crocin→Dolo). Un‑stocked brand, no equivalent → honest no‑match (Combiflam). Molecule query ("para") → exact across brands. Worn/partial strip scan → best‑effort + confirm. Ambiguous fragment → ranked candidates. Recalled/expired lot in results → shown non‑saleable, not offered.

### 15. Performance requirements
Per C‑5 — **`search.resolve` p95 < 100 ms** is the headline budget (the "answer in one breath" guarantee). Provenance fold p95 < 80 ms. Index updates are incremental, off the hot path.

### 16. Offline behaviour
Per C‑6 — **fully offline**; the index and brand↔salt knowledge are local.

### 17. Recovery behaviour
Per C‑7. The index is a projection — dropped and **rebuilt from events**; no truth lives only in the index.

### 18. Testing requirements
Unit (resolution order, equivalence, honest no‑match, normalisation). Integration (index freshness after settle/receive; provenance fold). Scenario (**O‑6** Crocin→Dolo proposal, honest no‑equivalent). Performance (resolve p95 < 100 ms). Offline. Recovery (index rebuild equals live).

### 19. Acceptance criteria
An un‑stocked brand proposes a same‑salt in‑stock equivalent (and never auto‑swaps), or says so honestly; a molecule query returns exact matches; provenance answers origin→distributor→buyers for any lot; resolution meets the 100 ms budget; the index rebuilds from events; DoD per C‑8.
