# RxPharma — Architecture Decision Records

**Phase 12 · The permanent architectural history of RxPharma**

**Status:** Canonical. This register records every **irreversible, architecture‑shaping** decision behind RxPharma v1.0. Each ADR is an immutable historical record: an accepted ADR is never edited to reflect a change of mind — it is **superseded** by a new ADR that references it. Together these are the "why" a future engineer must read before changing a load‑bearing wall.

**What qualifies as an ADR here.** Only decisions that (a) are expensive or impossible to reverse, **and** (b) genuinely shape the structure of the system. Feature choices, product rules, UX, and workflow are **not** ADRs — they live in the frozen product artifacts. No decision here is invented; each cites the frozen driver (a Law, `PB‑*`, `INV/CON/POL‑*`, `DC‑11`, or a hard constraint) that forced it.

**Format.** Every ADR carries: *Context · Problem · Constraints · Options Considered · Decision · Rationale · Consequences · Tradeoffs · Risks · Future Reconsideration Criteria*, plus a header (status, date, drivers, related ADRs).

**Supersession note.** The [Engineering Blueprint](RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) Appendix A carried six short inline ADRs while the architecture was being drafted. **This register supersedes that appendix** as the authoritative source. Mapping: Blueprint ADR‑001→ADR‑011 · ADR‑002→ADR‑002 · ADR‑003→ADR‑005/006 · ADR‑004→ADR‑016 · ADR‑005→ADR‑012/013 · ADR‑006→ADR‑021.

---

## Register (index)

| ADR | Title | Status | Group |
|---|---|---|---|
| **001** | Local‑first & offline‑first; the premises device is the system of record | Accepted | Platform |
| **002** | Tauri 2 desktop shell (Rust core + web UI) | Accepted | Platform |
| **003** | Pure, deterministic Rust domain core, isolated from UI and I/O | Accepted | Platform |
| **004** | Typed vanilla component kit (frozen design system) over an SPA framework | Accepted | Platform |
| **005** | SQLite (WAL) as the single embedded datastore | Accepted | Data |
| **006** | Event sourcing for audit‑critical aggregates + rebuildable projections | Accepted | Data |
| **007** | Append‑only immutability; corrections as compensating events | Accepted | Data |
| **008** | CQRS at the IPC boundary | Accepted | Data |
| **009** | Idempotent commands via client correlation keys + `command_log` | Accepted | Data |
| **010** | Event‑schema evolution via upcasters; forward‑only migrations | Accepted | Data |
| **011** | Modular monolith over microservices | Accepted | Distribution |
| **012** | Optional cloud sync via transactional outbox + dumb store‑and‑forward relay | Accepted | Distribution |
| **013** | Hybrid Logical Clocks for causal ordering; wall clock is display‑only | Accepted | Distribution |
| **014** | Conflict resolution: single‑writer + union/fold merge; LWW only for trivial fields | Accepted | Distribution |
| **015** | Hardware Abstraction Layer via ports & adapters | Accepted | Integration |
| **016** | Human‑in‑the‑loop at every safety boundary (propose, never dispose) | Accepted | Integration |
| **017** | Offline OCR with a human‑verify gate for invoice ingestion | Accepted | Integration |
| **018** | Barcode via HID keyboard‑wedge + camera decode; loose/cut identity flagged, never guessed | Accepted | Integration |
| **019** | WhatsApp Cloud API courier — opt‑in, offline‑queued, no‑phone honest | Accepted | Integration |
| **020** | Payment capture: record‑and‑reconcile, no payment‑gateway integration in v1 | Accepted | Integration |
| **021** | Future robot‑arm as a no‑op HAL port consuming `BatchPickRequested` | Accepted | Integration |
| **022** | Security: Tauri capability model, at‑rest encryption, accountable‑pharmacist identity | Accepted | Security |
| **023** | Backup & integrity: encrypted local snapshots + per‑event checksums + loud failure | Accepted | Security |
| **024** | One shop server for every PC and phone in the shop; real‑time clients on the shop network | Accepted | Distribution |
| **025** | Phones are paired scanners that read strips on the device; the server only matches and records | Accepted | Integration |

*ADR‑001 to ADR‑023 Accepted · 2026‑07‑23. ADR‑024 and ADR‑025 Accepted · 2026‑10‑08.*

---

# Group I — Platform, Runtime & Language

## ADR‑001 · Local‑first & offline‑first; the premises device is the system of record
**Drivers:** offline‑first non‑negotiable; PB‑4 (reconciliation); Ch2 (power cuts, dead links); DC‑11 (accountable premises). **Related:** 005, 012, 023.

- **Context.** An Indian pharmacy trades through daily power cuts and unreliable connectivity; the pharmacist is the only backup in the shop; care cannot wait for a network.
- **Problem.** Where does the truth live, and can the shop operate with no network indefinitely?
- **Constraints.** Serving a customer must never depend on a server or link; every workflow must complete offline; the accountable record must be producible on the premises without connectivity.
- **Options Considered.** (a) **Cloud‑primary SaaS** with an offline cache — rejected: connectivity becomes a dependency of care. (b) **Thin client to a LAN server** — rejected: adds a second box to fail in a one‑counter shop. (c) **Local‑first: the device is the system of record, cloud optional** — chosen.
- **Decision.** The **on‑premises device's local store is the authoritative system of record.** The network is an optional courier for backup and multi‑terminal sync (ADR‑012), never a dependency of any workflow.
- **Rationale.** Directly enacts offline‑first and PB‑1 (care before till). Truth stays where accountability and the shelf are (DC‑11, PB‑4).
- **Consequences.** Forces an embedded datastore (ADR‑005), event‑sourced recovery (ADR‑006), and a robust local backup story (ADR‑023). Sync becomes an additive concern, not a foundation.
- **Tradeoffs.** No effortless central analytics or remote administration; each device must be individually backed up and secured.
- **Risks.** Device loss/theft/failure = data loss without disciplined backups (mitigated by ADR‑023).
- **Future Reconsideration Criteria.** Reconsider only if the target market shifts to reliably‑connected chains where a cloud‑primary model would not compromise offline care — and even then via a **new** ADR, never by weakening the offline guarantee.

## ADR‑002 · Tauri 2 desktop shell (Rust core + web UI)
**Drivers:** modest shop hardware; native device access; reuse the validated web UX. **Related:** 003, 004, 015, 022. **Supersedes:** Blueprint ADR‑002.

- **Context.** RxPharma is a desktop application on modest Windows PCs, needing native access to scanners, printers, and sensors, while reusing the already‑validated prototype UI.
- **Problem.** What desktop shell hosts a web UI, grants native hardware access, and stays light on RAM?
- **Constraints.** Low memory/footprint on 4 GB PCs; secure IPC surface; native OS integration; reuse the frozen design system.
- **Options Considered.** (a) **Electron** — familiar, huge ecosystem, but heavy RAM/footprint on target hardware. (b) **Native (WinUI/Qt)** — best performance, but discards the validated web UX and slows delivery. (c) **Tauri 2 (Rust core + system webview)** — chosen: small footprint, strong security model, native access from Rust.
- **Decision.** Build on **Tauri 2**: a Rust core process hosting the web UI in the system webview, exposing typed IPC commands.
- **Rationale.** Best fit for low‑resource hardware + native hardware + UX reuse; pairs naturally with a Rust domain core (ADR‑003).
- **Consequences.** Hardware adapters and the domain live in Rust; the UI stays web tech (ADR‑004); IPC is the command/query boundary (ADR‑008).
- **Tradeoffs.** Smaller ecosystem than Electron; team must hold Rust competency.
- **Risks.** A required native integration proves impractical on Tauri's webview/plugin model.
- **Future Reconsideration Criteria.** A must‑have integration is unavailable or unstable on Tauri → fall back to **Electron** (documented alternative) via a superseding ADR; the web UI (ADR‑004) survives either way.

## ADR‑003 · Pure, deterministic Rust domain core, isolated from UI and I/O
**Drivers:** deterministic E‑library state machines; PB‑2 (correctness); testability. **Related:** 002, 006, 008.

- **Context.** The Entity State Machine Library specifies **deterministic** lifecycles; correctness is the product's spine.
- **Problem.** Where do the business rules and state machines live so they are provably correct and independently testable?
- **Constraints.** Rules must be testable without a UI, DB, or device; illegal state transitions must be hard to express; behaviour must be identical across runs.
- **Options Considered.** (a) **Rules in the UI/TypeScript** — rejected: couples safety logic to presentation, hard to test in isolation. (b) **Rules in DB procedures** — rejected: opaque, hard to version, poor state‑machine expression. (c) **Pure Rust domain crates** with ports for I/O — chosen.
- **Decision.** The domain core is **pure, deterministic Rust**, depending inward only; UI, DB, and devices are outside it behind ports.
- **Rationale.** Determinism mirrors the frozen state machines; purity makes the INV/CON rules unit‑testable and replay‑safe (ADR‑006).
- **Consequences.** Types make illegal transitions unrepresentable; validation lives in the core, not the UI (ADR‑008); ≥95% coverage is achievable.
- **Tradeoffs.** More upfront modelling; a Rust learning curve for contributors.
- **Risks.** Over‑abstraction if ports proliferate; mitigated by keeping ports few and coarse.
- **Future Reconsideration Criteria.** Only if the core language itself is abandoned (ADR‑002 reversed); the *purity/determinism* principle is not reconsidered — it is a correctness guarantee.

## ADR‑004 · Typed vanilla component kit (frozen design system) over an SPA framework
**Drivers:** UX continuity from the validated prototype; low footprint; preserve UX (no redesign). **Related:** 002.

- **Context.** The prototype's hash‑routed vanilla component kit was validated through usability testing and the Correction Board; it runs on `file://` with no build step.
- **Problem.** Adopt a heavy SPA framework, or harden and carry forward the validated kit?
- **Constraints.** Preserve the frozen UX exactly; keep the footprint small; avoid a rewrite that reopens settled UX.
- **Options Considered.** (a) **React/Svelte SPA** — rich tooling, but re‑implements a validated UI and adds bundle/complexity for little gain here. (b) **Harden the existing vanilla kit into typed (TypeScript) components** — chosen: continuity, small, fast.
- **Decision.** Carry the frozen design system forward as a **typed vanilla component kit** (TypeScript), not an SPA framework.
- **Rationale.** The UI is already correct and light; a framework would add risk and mass without changing behaviour.
- **Consequences.** No virtual‑DOM/reactivity runtime; explicit render on state change (as the prototype already does); typed props enforce contract with the IPC layer.
- **Tradeoffs.** Fewer off‑the‑shelf UI libraries; the team maintains its own primitives (already built and validated).
- **Risks.** Complex future screens may want richer reactivity.
- **Future Reconsideration Criteria.** If UI complexity grows past what explicit rendering handles cleanly, adopt a **lightweight** reactive layer (e.g., signals) via a superseding ADR — without discarding the design system.

---

# Group II — Data, Truth & Time

## ADR‑005 · SQLite (WAL) as the single embedded datastore
**Drivers:** ADR‑001 (local‑first); modest hardware; transactional safety. **Related:** 001, 006, 023.

- **Context.** A local‑first app needs one embedded, transactional store that survives power loss on ordinary hardware.
- **Problem.** Which embedded database backs both the event log and the projections?
- **Constraints.** Zero‑admin embedded; ACID; crash‑durable; performant on 4 GB PCs; ubiquitous and inspectable.
- **Options Considered.** (a) **Embedded key‑value (RocksDB/LMDB)** — fast, but weak ad‑hoc query/report ergonomics. (b) **Embedded document store** — schema‑loose, weaker transactional guarantees for the four‑knots settle. (c) **SQLite in WAL mode** — chosen: ACID, SQL for reports, WAL for crash safety, universal tooling.
- **Decision.** **SQLite (WAL, `synchronous=NORMAL`)** is the sole on‑device store for `event_store`, projections, outbox, and infrastructure tables.
- **Rationale.** Best balance of durability, query power (reporting), and simplicity for a single‑premises app; the atomic four‑knots settle maps to one SQLite transaction.
- **Consequences.** One file to back up and integrity‑check (ADR‑023); indexes tuned to hot queries; migrations are file‑local.
- **Tradeoffs.** Single‑writer semantics per file (acceptable — single premises, ADR‑011); not built for large concurrent multi‑user load (not our shape).
- **Risks.** File corruption on bad disks/power (mitigated by WAL + checksums + snapshots, ADR‑023).
- **Future Reconsideration Criteria.** Sustained data volumes or concurrency that outgrow SQLite on target hardware → evaluate an embedded server DB via a superseding ADR; the event‑sourced model (ADR‑006) ports across stores.

## ADR‑006 · Event sourcing for audit‑critical aggregates + rebuildable projections
**Drivers:** PB‑3 (carefulness leaves a receipt); PB‑4 (reconciliation); INV‑21/22 (retention); Law III/IV. **Related:** 003, 005, 007, 008, 010. **Supersedes:** Blueprint ADR‑003 (data half).

- **Context.** The product's spine is traceability and reconciliation; records are retained and must be reconstructable and defensible at inspection.
- **Problem.** How is truth stored so that every consequential act leaves an immutable, traceable receipt and any read model can be rebuilt?
- **Constraints.** Full auditability; perfect reconstruction; recovery after crash; retention (INV‑21/22).
- **Options Considered.** (a) **CRUD with an audit‑trail table** — rejected: the trail can drift from the state it claims to describe. (b) **Full event sourcing everywhere** — rejected: needless complexity for trivial master data. (c) **Event sourcing for audit‑critical aggregates + CRUD for trivial master data**, projections for reads — chosen.
- **Decision.** Sales, register entries, batch lifecycle, cold‑chain, recall, payments, credit, cash, and compliance are **event‑sourced** into an append‑only `event_store`; fast **projections** are derived and re‑derivable; simple master data (a customer's spelling) stays plain CRUD.
- **Rationale.** Events are facts, projections are opinions — exactly PB‑4. A lost/corrupt projection is recoverable by replay; the audit receipt is intrinsic, not bolted on (PB‑3).
- **Consequences.** Requires immutability + compensation (ADR‑007), schema evolution (ADR‑010), and idempotent handlers (ADR‑009). Reporting and Standing Awareness become projections.
- **Tradeoffs.** Higher conceptual complexity and storage than CRUD; confined to where it earns its keep.
- **Risks.** Event‑model mistakes are costly to correct; mitigated by strong M0 scaffolding and replay tests.
- **Future Reconsideration Criteria.** If audit/traceability obligations were ever removed (they will not be for a pharmacy), the scope of event sourcing could shrink — via a superseding ADR.

## ADR‑007 · Append‑only immutability; corrections as compensating events
**Drivers:** PB‑3; INV‑21/22 retention; Ch16 (the paper world corrects by counter‑entry); Correction Board O‑1. **Related:** 006, 010.

- **Context.** A pharmacy's ledgers, registers, and invoices are never erased; a mistake is corrected by a new entry, leaving both visible.
- **Problem.** How are mistakes corrected without destroying the audit truth?
- **Constraints.** No destructive edits to audit records; corrections must themselves be traceable; the register/invoice/sale are immutable.
- **Options Considered.** (a) **In‑place update/delete with history rows** — rejected: the primary record loses its original truth. (b) **Append‑only log with compensating events** (a void + a fresh record) — chosen, mirroring paper practice.
- **Decision.** `event_store` and immutable projections (`sales`, `sale_lines`, `scheduled_register`, `purchase_invoices`, `credit_entries`, `cold_store_readings`) are **insert‑only**. A correction is a **new compensating event** (e.g., `SaleVoided` + a new sale), never an `UPDATE`/`DELETE`. Trivial master data may soft‑delete via `voided_at`.
- **Rationale.** Keeps the five truths reconstructable and honest (PB‑4); matches how the domain already corrects itself (Ch16).
- **Consequences.** Every mutable‑looking read model is a fold over events; DB triggers forbid update/delete on the log; storage grows monotonically (bounded by snapshots).
- **Tradeoffs.** More events and storage; "current value" always requires a fold or a projection.
- **Risks.** Naïve queries against raw events could be slow; mitigated by projections + snapshots (ADR‑006).
- **Future Reconsideration Criteria.** Never for audit records. Retention‑window pruning of very old, statute‑expired events may be introduced via a superseding ADR, preserving legal minimums.

## ADR‑008 · CQRS at the IPC boundary
**Drivers:** ADR‑003 (core validation); ADR‑006 (events vs projections). **Related:** 003, 006, 009.

- **Context.** The UI both changes truth (settle, disposition) and reads it (search, awareness); these have opposite needs.
- **Problem.** Should reads and writes share one model, or be split?
- **Constraints.** Writes must pass domain validation and produce events; reads must be fast over projections; the boundary must be a clear contract.
- **Options Considered.** (a) **Unified CRUD model** — rejected: forces reads through write‑side rules and vice versa. (b) **CQRS: commands mutate via the domain, queries read projections** — chosen.
- **Decision.** The IPC surface separates **Commands** (validated, transactional, event‑producing) from **Queries** (read‑only over projections). Validation lives in the core (ADR‑003); the UI's checks are courtesy only.
- **Rationale.** Matches the event‑sourced core; keeps safety rules authoritative and reads cheap.
- **Consequences.** Every command is one transaction (append + project + outbox); rejections name the frozen rule they enforce (e.g., `PRICE_ABOVE_MRP·INV‑14`).
- **Tradeoffs.** Two shapes to maintain (command vs query DTOs); eventual‑consistency mindset for projections.
- **Risks.** Read‑after‑write lag if projections were async; mitigated by projecting **within** the command transaction.
- **Future Reconsideration Criteria.** If projection maintenance ever needs to move off the write path for performance, revisit consistency guarantees via a superseding ADR.

## ADR‑009 · Idempotent commands via client correlation keys + `command_log`
**Drivers:** crash recovery (Blueprint §4.5); ADR‑012 (sync replays); no double‑charge/double‑decrement (O‑1). **Related:** 006, 008, 012.

- **Context.** Commands can be retried by a crash, a double‑click, or the sync engine; a repeated settle must not double‑charge or double‑decrement stock.
- **Problem.** How do we make every mutation safe to repeat exactly once?
- **Constraints.** At‑least‑once delivery realities (crash/sync) with exactly‑once effects; no reliance on wall‑clock or network.
- **Options Considered.** (a) **Server‑generated dedupe** — rejected: no server on the critical path (ADR‑001). (b) **Natural‑key dedupe** — brittle across aggregates. (c) **Client‑generated `correlation` key recorded in `command_log`** — chosen.
- **Decision.** Every command carries a client‑generated `correlation` (UUIDv7); a unique `command_log` row makes replays collapse to one effect; per‑aggregate `seq` provides optimistic concurrency.
- **Rationale.** Makes crash recovery and sync merges safe by construction (Blueprint §4.5, §6).
- **Consequences.** The UI re‑issues the *same* correlation on retry; consumers are idempotent; safe automatic recovery.
- **Tradeoffs.** Clients must persist the in‑flight correlation until acked.
- **Risks.** A client that regenerates keys on retry breaks idempotency; mitigated by a shared command‑builder utility.
- **Future Reconsideration Criteria.** Only if the command/transaction substrate changes fundamentally.

## ADR‑010 · Event‑schema evolution via upcasters; forward‑only migrations
**Drivers:** ADR‑006/007 (immutable log must still evolve). **Related:** 006, 007.

- **Context.** An append‑only log lives for years while the code around it changes; old events must remain readable forever.
- **Problem.** How do event and projection schemas evolve without rewriting history?
- **Constraints.** The log is immutable (ADR‑007); old events must upgrade on read; migrations must be safe on a single device with a verified backup.
- **Options Considered.** (a) **Rewrite/migrate events in place** — rejected: violates immutability, risks corruption. (b) **Versioned events with upcasters on read** + forward‑only projection rebuilds — chosen.
- **Decision.** Events carry `schema_ver`; **upcasters** transform old payloads to the current shape at read time; projections are versioned and **rebuilt**, never hand‑migrated; app/DB migrations are **forward‑only** behind a verified‑backup gate.
- **Rationale.** Preserves the immutable log while letting the model evolve; rebuild‑by‑replay guarantees projection correctness after any change.
- **Consequences.** Every breaking event change ships an upcaster + tests; a migration cannot run without a good backup (ADR‑023).
- **Tradeoffs.** Upcaster chains accumulate over time; must be tested and occasionally consolidated (via snapshotting).
- **Risks.** A missing upcaster breaks replay; caught by replay tests in CI.
- **Future Reconsideration Criteria.** If upcaster chains become unwieldy, introduce **event snapshotting/versioned streams** via a superseding ADR.

---

# Group III — Distribution & Sync

## ADR‑011 · Modular monolith over microservices
**Drivers:** single accountable premises (DC‑11); offline‑first; operational simplicity. **Related:** 001, 015. **Supersedes:** Blueprint ADR‑001.

- **Context.** A pharmacy is one licensed premises under one accountable pharmacist; the whole system runs on one device.
- **Problem.** Do bounded contexts become network services or in‑process modules?
- **Constraints.** No network dependency for any workflow (ADR‑001); minimal operational surface; clear internal boundaries.
- **Options Considered.** (a) **Microservices** — rejected: distributes a single‑premises app, adding failure modes and ops burden for no domain benefit. (b) **Big ball of mud** — rejected: loses the bounded‑context clarity. (c) **Modular monolith**: contexts as in‑process modules over a local event bus — chosen.
- **Decision.** One process; each Domain context (Receiving, Inventory, Billing, Payments, Customer/Udhar, Distributor, Compliance, Reporting, Search, Notifications) is a **module** depending inward on the domain core and communicating **only via events**; no module imports another's tables.
- **Rationale.** Matches the single‑premises reality; keeps deployment trivial while preserving clean seams.
- **Consequences.** A future extraction (if a large chain ever needed it) is mechanical thanks to the event‑only coupling.
- **Tradeoffs.** No independent per‑service scaling/deploy (not needed at this shape).
- **Risks.** Module boundaries erode into a monolith‑of‑mud without discipline; enforced by the "events‑only, no cross‑module table access" rule in review/CI.
- **Future Reconsideration Criteria.** A verified need for independent scaling/deployment (e.g., a central multi‑branch service) → extract specific modules via a superseding ADR.

## ADR‑012 · Optional cloud sync via transactional outbox + dumb store‑and‑forward relay
**Drivers:** ADR‑001 (device is truth); multi‑terminal & backup as additive value. **Related:** 001, 009, 013, 014. **Supersedes:** Blueprint ADR‑005 (transport half).

- **Context.** Some shops run two counters or want off‑site backup, but a single‑PC shop must need no cloud at all.
- **Problem.** How do devices share events without moving domain logic off‑device?
- **Constraints.** All domain logic stays local (ADR‑001); sync is never on the serving critical path; delivery is at‑least‑once.
- **Options Considered.** (a) **Smart central server owning logic** — rejected: reintroduces a network dependency and a second source of truth. (b) **Peer‑to‑peer mesh** — rejected: discovery/NAT complexity for little gain. (c) **Transactional outbox → dumb store‑and‑forward relay** — chosen.
- **Decision.** Each command writes a local **transactional outbox** row alongside its event; a background loop ships outbox events to a **dumb cloud relay** and pulls peers' events, append‑merging locally. The relay stores and forwards; it holds **no** domain logic.
- **Rationale.** Keeps truth and logic on‑device (ADR‑001) while enabling backup/multi‑terminal as pure additive plumbing.
- **Consequences.** Requires causal ordering (ADR‑013) and conflict semantics (ADR‑014); idempotent consumers (ADR‑009) make replays safe.
- **Tradeoffs.** Eventual consistency across terminals; a relay to operate (optional).
- **Risks.** Outbox backpressure if long offline; bounded by batching and idempotent replay.
- **Future Reconsideration Criteria.** If real‑time cross‑terminal consistency became a requirement, evaluate a stronger coordination protocol via a superseding ADR — without surrendering offline operation.

## ADR‑013 · Hybrid Logical Clocks for causal ordering; wall clock is display‑only
**Drivers:** PB‑4 (honesty); Ch2 (drifting shop clocks); ADR‑012 (merge ordering). **Related:** 012, 014. **Supersedes:** Blueprint ADR‑005 (clock half).

- **Context.** Shop PCs' wall clocks drift and are sometimes wrong; yet events across devices must be ordered causally.
- **Problem.** How do we order events without trusting device clocks, while still showing honest times?
- **Constraints.** Deterministic cross‑device ordering; no central time authority; honest display of "when recorded."
- **Options Considered.** (a) **Wall‑clock timestamps** — rejected: drift produces wrong order and dishonest truth. (b) **Lamport clocks** — order without physical‑time proximity. (c) **Hybrid Logical Clocks** (HLC) — chosen: causal order **and** near‑physical time.
- **Decision.** Every event carries an **HLC** for ordering and a separate `wall_time` for **display only**. The system never presents a device clock as authoritative truth.
- **Rationale.** Enacts PB‑4 honesty and gives ADR‑012 a deterministic merge order without a central clock.
- **Consequences.** Merge and replay order by HLC; UI shows "recorded at 10:42 on counter‑1" as a claim, not a certainty.
- **Tradeoffs.** HLC is less familiar than timestamps; must be implemented carefully.
- **Risks.** Incorrect HLC implementation corrupts ordering; covered by property‑based tests.
- **Future Reconsideration Criteria.** Only if a trusted time source (e.g., reliable NTP on all devices) plus stronger consistency needs justified revisiting — via a superseding ADR.

## ADR‑014 · Conflict resolution: single‑writer + union/fold merge; LWW only for trivial fields
**Drivers:** ADR‑012 (multi‑terminal); PB‑4 (shelf is arbiter); no lost money/stock. **Related:** 012, 013.

- **Context.** Two terminals may act while offline and later converge; money, stock, and the register must not be corrupted by the merge.
- **Problem.** How are concurrent changes reconciled deterministically without silent loss?
- **Constraints.** No lost sales/register/stock; immutable aggregates must merge cleanly; disagreements must surface to a human, not be hidden.
- **Options Considered.** (a) **Blanket Last‑Writer‑Wins** — rejected: silently drops one terminal's money/stock. (b) **Operational transforms/CRDT everywhere** — heavy for this shape. (c) **Structural**: single‑writer aggregates, union‑merge immutables, **fold** deltas for quantities, **LWW only for trivial fields**, surface drift — chosen.
- **Decision.** Most aggregates are **single‑writer** (a counter serializes its own sales; a batch is touched by one terminal at a time). Immutable events **union**‑merge. Quantities are derived by **folding deltas** (both decrements count), never overwriting a scalar. **LWW is used only** for non‑critical master fields. Any fold that disagrees with a physical count raises a **Drift** for human resolution (PB‑4).
- **Rationale.** Makes conflicts rare by construction and safe by semantics; keeps the shelf as arbiter.
- **Consequences.** Quantities are event‑folds, not stored scalars (reinforces ADR‑006/007); a drift UI is needed in the sync milestone.
- **Tradeoffs.** Slightly more compute to fold; a human must resolve genuine drift.
- **Risks.** A truly concurrent edit of a shared mutable field falls to LWW — allowed only where loss is harmless.
- **Future Reconsideration Criteria.** If shared concurrent editing of critical fields ever becomes common, adopt targeted CRDTs via a superseding ADR.

---

# Group IV — Integration, Hardware & Safety

## ADR‑015 · Hardware Abstraction Layer via ports & adapters
**Drivers:** device variety in shops; ADR‑002 (native access in Rust); testability. **Related:** 002, 016, 017, 018, 019, 021.

- **Context.** Shops own a wide, cheap variety of scanners, printers, and sensors; the domain must not know any of them.
- **Problem.** How do we support diverse, swappable hardware without coupling the domain to drivers?
- **Constraints.** The domain emits intents and consumes device events, never imports a driver; devices are testable via stubs; a missing device degrades gracefully.
- **Options Considered.** (a) **Direct driver calls in modules** — rejected: couples domain to hardware, untestable. (b) **Ports (traits) + swappable adapters** — chosen.
- **Decision.** A Rust **HAL** defines ports (`BarcodeReader`, `DocumentPrinter`, `OcrEngine`, `ColdChainSensor`, `MessagingCourier`, `DispenseActuator`); concrete adapters implement each; the domain speaks only to ports.
- **Rationale.** Isolates hardware risk (Blueprint §11), enables stub‑driven tests from M0, and makes new devices drop‑in.
- **Consequences.** Every device integration is an adapter with a capability probe and a graceful‑degradation path; the robot arm (ADR‑021) is just another adapter.
- **Tradeoffs.** A layer of indirection for every device.
- **Risks.** Leaky ports that expose device specifics; mitigated by keeping ports coarse and intent‑shaped.
- **Future Reconsideration Criteria.** Stable, singular hardware would make the abstraction optional — but the testability benefit alone keeps it; revisit only via a superseding ADR.

## ADR‑016 · Human‑in‑the‑loop at every safety boundary (propose, never dispose)
**Drivers:** PB‑2 / PB‑19 / Law II; NN‑2; DC‑11. **Related:** 017, 018, 021. **Supersedes:** Blueprint ADR‑004.

- **Context.** The pharmacist is the last, personally‑accountable checkpoint; software is the second reader.
- **Problem.** Which actions may software take autonomously, and which require the human?
- **Constraints.** No irreversible safety/clinical/money/trust action without the pharmacist; the system may do mechanical, reversible steps alone.
- **Options Considered.** (a) **Automation‑first** (auto‑substitute, auto‑accept OCR, auto‑withdraw) — rejected: moves accountability to a machine that cannot hold it. (b) **Assistive: propose, verify, remember; human confirms** — chosen.
- **Decision.** OCR results, substitutions, recall withdrawals, cold‑chain dispositions, and batch selection are **proposals the pharmacist confirms**. Nothing irreversible is automatic (PB‑2/PB‑19).
- **Rationale.** Preserves the accountable checkpoint (DC‑11) and directly enacts Law II; validated by the Correction Board (O‑6 substitution proposes, never swaps).
- **Consequences.** Every safety integration has a confirm step; the future robot arm actuates only human‑confirmed decisions (ADR‑021).
- **Tradeoffs.** More taps than full automation; deliberately so.
- **Risks.** "Confirmation fatigue" if over‑applied; mitigated by confirming only genuine safety boundaries, not mechanical steps.
- **Future Reconsideration Criteria.** Never for safety‑bearing actions. The set of *mechanical* steps that may act alone can be refined via a superseding ADR.

## ADR‑017 · Offline OCR with a human‑verify gate for invoice ingestion
**Drivers:** ADR‑001 (offline); ADR‑016 (human‑in‑loop); receiving accuracy (Blueprint §11). **Related:** 001, 015, 016.

- **Context.** Distributor invoices arrive as varied PDFs/images/Excel and must become BatchLots — offline, and correctly.
- **Problem.** Where does OCR run, and how do we prevent silent mis‑ingestion?
- **Constraints.** Must work offline; must never silently trust a parse; low‑confidence fields must fall to human entry before goods are accepted.
- **Options Considered.** (a) **Cloud‑only OCR** — rejected: breaks offline‑first. (b) **Local OCR auto‑accepted** — rejected: silent errors corrupt stock truth. (c) **Local OCR (Tesseract) as a proposal + verify gate** — chosen.
- **Decision.** OCR runs **locally**; its output is a **draft** the pharmacist verifies at receiving; low‑confidence fields are forced to human entry; goods are accepted only after verification (WF‑10/11/13).
- **Rationale.** Satisfies offline‑first and human‑in‑the‑loop simultaneously; keeps the highest‑risk parse from silently poisoning inventory.
- **Consequences.** A verify UI is part of Receiving (M2); optional cloud OCR may assist **only** when online, never as a dependency.
- **Tradeoffs.** Manual verification effort; local OCR accuracy below best cloud engines.
- **Risks.** Poor accuracy on messy invoices slows receiving; mitigated by an OCR spike before M2 depends on it, and format learning over time.
- **Future Reconsideration Criteria.** A reliable structured **e‑invoice** feed from distributors would reduce OCR reliance — adopt via a superseding ADR while keeping the verify gate.

## ADR‑018 · Barcode via HID keyboard‑wedge + camera decode; loose/cut identity flagged, never guessed
**Drivers:** cheap common scanners; Domain "Loose/Cutting" identity loss; INV batch integrity. **Related:** 015, 016.

- **Context.** Most shops use inexpensive scanners that present as keyboards; strips are often worn or **cut**, losing batch identity.
- **Problem.** How do we read barcodes across devices, and what happens when a unit has lost its batch identity?
- **Constraints.** Support the common HID‑wedge scanner and camera decode; **never fabricate** a batch for a unit whose identity is lost (domain safety).
- **Options Considered.** (a) **Vendor‑SDK lock‑in** — rejected: device‑specific, brittle. (b) **HID keyboard‑wedge capture + camera decode behind the `BarcodeReader` port**, with explicit identity‑loss handling — chosen.
- **Decision.** Two adapters behind one port: HID‑wedge and camera (`rxing`/ZXing). A scan resolves to a Product + MRP‑at‑batch; a **loose/cut unit that has lost batch identity is flagged for the pharmacist**, never guessed (Domain "Loose/Cutting"; INV batch integrity).
- **Rationale.** Covers the real device population cheaply and upholds batch‑traceability safety.
- **Consequences.** The Counter/Receiving handle an "identity unknown — please confirm" path; no silent batch assignment.
- **Tradeoffs.** Camera decode is slower/less reliable than dedicated scanners; a manual path is always available.
- **Risks.** HID‑wedge focus/timing quirks; mitigated by a dedicated capture component and device smoke tests.
- **Future Reconsideration Criteria.** Wide adoption of serialized (2D/DataMatrix) pack coding could strengthen identity capture — extend adapters via a superseding ADR.

## ADR‑019 · WhatsApp Cloud API courier — opt‑in, offline‑queued, no‑phone honest
**Drivers:** W7 dignity; PB‑16; Ch15 (no‑phone customers); Ch17 (private reminders). **Related:** 001, 015.

- **Context.** Delivery updates, refill nudges, and udhar reminders are best delivered on WhatsApp — but with dignity, and many customers have no phone.
- **Problem.** How is outbound messaging delivered without breaking offline‑first or the dignity constraint?
- **Constraints.** Opt‑in only; one‑to‑one, never public dunning; queued offline; a no‑phone customer must be handled honestly, not faked.
- **Options Considered.** (a) **SMS gateway** — weaker UX, still needs opt‑in. (b) **Third‑party WhatsApp aggregator** — extra dependency/cost. (c) **WhatsApp Cloud API behind the `MessagingCourier` port** — chosen.
- **Decision.** Outbound messaging uses the **WhatsApp Cloud API** via a HAL adapter, **opt‑in**, **offline‑queued**, one‑to‑one; a **no‑phone** customer routes to "remind in person" and the courier is **skipped honestly** (Correction Board O‑16).
- **Rationale.** Meets the community‑trust workflows without compromising offline operation or dignity.
- **Consequences.** Messaging is never on a workflow's critical path; opt‑in and no‑phone are enforced at send.
- **Tradeoffs.** Dependence on Meta's API terms/limits; a token to secure (ADR‑022).
- **Risks.** API policy/limit changes; mitigated by the port (swap to SMS/aggregator without touching the domain).
- **Future Reconsideration Criteria.** API cost/policy changes, or a shift in the dominant messaging channel → swap adapters via a superseding ADR.

## ADR‑020 · Payment capture: record‑and‑reconcile, no payment‑gateway integration in v1
**Drivers:** PB‑1 (care before till); offline‑first; UPI is customer‑side rails; cash/udhar dominate. **Related:** 001, 006.

- **Context.** Payment is cash, customer‑initiated UPI (their app + bank), or udhar; the shop must settle offline and never gate care on a payment network.
- **Problem.** Do we integrate a payment gateway/PSP, or record the claimed method and reconcile?
- **Constraints.** Offline settlement must work; no PCI/gateway dependency on the serving path; reconciliation at close.
- **Options Considered.** (a) **Integrate a PSP/UPI gateway** — rejected: adds a network dependency to settlement, PCI scope, and cost for little gain (UPI already flows customer‑side). (b) **Record the claimed method (cash/UPI/udhar) and reconcile against the drawer/statement at close** — chosen.
- **Decision.** RxPharma **records** the payment method and amount as an event and **reconciles** at day‑close (E25); it does **not** integrate a payment gateway in v1. Udhar posts to the customer's book; UPI is recorded as claimed and reconciled.
- **Rationale.** Keeps settlement offline and simple (PB‑1), avoids PCI scope, matches how the shop already works.
- **Consequences.** Day reconciliation (M3) is where money truth is checked; no PSP credentials to hold.
- **Tradeoffs.** No automatic UPI confirmation; relies on the pharmacist's record + reconciliation.
- **Risks.** Mis‑recorded method until reconciliation; surfaced as cash/UPI variance at close.
- **Future Reconsideration Criteria.** If verified auto‑confirmation (e.g., a UPI callback) became reliably available offline‑tolerant, add it via a superseding ADR — without gating the sale on it.

## ADR‑021 · Future robot‑arm as a no‑op HAL port consuming `BatchPickRequested`
**Drivers:** future automation must not perturb the frozen dispensing model; PB‑2. **Related:** 015, 016. **Supersedes:** Blueprint ADR‑006.

- **Context.** A future physical dispensing arm is anticipated but must not change v1's human‑confirmed dispensing.
- **Problem.** How do we make the arm a later drop‑in with zero domain change?
- **Constraints.** No domain change when the arm arrives; the arm actuates only human‑confirmed decisions (ADR‑016).
- **Options Considered.** (a) **Design the arm into the domain now** — rejected: speculative coupling, risks the frozen model. (b) **A no‑op `DispenseActuator` port that consumes an existing intent** — chosen.
- **Decision.** Batch selection already emits `BatchSelected → BatchPickRequested`; v1 ships a **no‑op `DispenseActuator`** adapter. A future arm subscribes to `BatchPickRequested` and reports `BatchPicked`/`PickFailed` — **no domain code changes**.
- **Rationale.** Event‑driven, human‑confirmed dispensing means the arm is pure actuation of an already‑made decision (PB‑2 preserved).
- **Consequences.** The intent exists from M1; the arm is a Group‑IV adapter later.
- **Tradeoffs.** A dormant intent/port carried in v1 (negligible cost).
- **Risks.** Future arm semantics may need richer intents; additive, via a superseding ADR.
- **Future Reconsideration Criteria.** When an arm is actually integrated, refine the actuation contract via a superseding ADR — the human‑confirm gate stays.

---

# Group V — Security & Integrity

## ADR‑022 · Security: Tauri capability model, at‑rest encryption, accountable‑pharmacist identity
**Drivers:** DC‑11 (personal accountability); patient data sensitivity; ADR‑002 (Tauri). **Related:** 001, 002, 019.

- **Context.** The device holds patient, prescription, financial, and statutory data on‑premises, under a named accountable pharmacist.
- **Problem.** How are the IPC surface, data at rest, and user accountability secured on a local‑first device?
- **Constraints.** Minimal attack surface; encrypted sensitive data at rest; every consequential act attributable to a named user (DC‑11); secrets (WhatsApp/sync tokens) protected.
- **Options Considered.** (a) **Open IPC + plaintext local DB** — rejected: unacceptable for health/financial data. (b) **Tauri capability allow‑list + OS‑keychain secrets + encrypted DB/backups + role‑scoped accountable identity** — chosen.
- **Decision.** Restrict IPC via Tauri's **capability allow‑list**; store secrets in the OS keychain; **encrypt the database and backups at rest**; bind every command to an **accountable user** (pharmacist role for safety‑bearing actions), recorded in every event's `actor`.
- **Rationale.** Enacts DC‑11 accountability and protects sensitive data consistent with a local‑first design.
- **Consequences.** Roles gate safety commands (Blueprint §5.3); events are personally attributable; key management is required.
- **Tradeoffs.** Key/secret management complexity; recovery must not become a backdoor.
- **Risks.** Lost keys → lost data (ties to ADR‑023 recovery); mitigated by a documented, secure key‑recovery procedure.
- **Future Reconsideration Criteria.** New regulatory data‑protection requirements, or multi‑user shops with finer roles → extend via a superseding ADR.

## ADR‑023 · Backup & integrity: encrypted local snapshots + per‑event checksums + loud failure
**Drivers:** ADR‑001 (device is the only truth); PB‑4 (honesty over corrupt data); power‑loss reality. **Related:** 001, 005, 010, 022.

- **Context.** If the device is the system of record (ADR‑001), its loss or corruption is catastrophic unless defended.
- **Problem.** How do we guarantee recoverability and detect corruption before trading on bad data?
- **Constraints.** Frequent, safe backups on ordinary hardware; corruption must be detected and surfaced **loudly**, never silently traded upon (PB‑4).
- **Options Considered.** (a) **Trust the DB, back up occasionally** — rejected: too fragile for a sole system of record. (b) **Rolling encrypted snapshots + per‑event checksums + startup integrity check with loud failure** — chosen.
- **Decision.** Take **encrypted snapshots** (hourly + on close); store a **SHA‑256 checksum** per event; on startup verify a sampled tail of the log and the latest snapshot hash; a mismatch raises a **loud readiness failure** rather than opening for trade. Migrations run only behind a verified backup (ADR‑010).
- **Rationale.** Makes the local‑first bet survivable and keeps the system honest about its own integrity (PB‑4).
- **Consequences.** A restore path and integrity dashboard are part of Administration; readiness can fail closed on corruption.
- **Tradeoffs.** Snapshot storage and a small startup‑check cost.
- **Risks.** Backups themselves corrupt/lost; mitigated by rotation and (optionally) syncing snapshots off‑site via ADR‑012.
- **Future Reconsideration Criteria.** Introduction of reliable off‑site/cloud backup could change snapshot cadence/retention — via a superseding ADR, preserving the loud‑failure principle.

---

# Group VI — Several PCs and Phones in One Shop

## ADR‑024 · One shop server for every PC and phone in the shop; real‑time clients on the shop network
**Status:** Accepted · 2026‑10‑08. **Drivers:** shops running 1–5 PCs and 1–5 phones at once (receiving on one device while selling at another); PB‑4 / Law V (no false record, no hidden oversell); the counter's speed (a customer is waiting). **Related:** 001, 005, 009, 012, 013, 014, 022, 023, 025. **Supersedes:** ADR‑012 for terminals *inside one shop* (ADR‑012 remains for off‑site backup and relay); refines ADR‑001 option (b).

- **Context.** A shop may run up to five PCs and five phones together: two counters selling, a phone receiving a delivery, a second phone on another crate of the same bill. Measured on the M1 code, two commands committing at the same moment could reach the read models out of order, and a settled sale then never left the shelf (7 of 30 parallel sales in a stress test).
- **Problem.** How do several PCs and phones share one truth in real time, without the counter waiting and without two counters unknowingly selling the same last strip?
- **Constraints.** No internet dependency (ADR‑001). Counter actions stay within their budget (p95 ≤ 150 ms). No scan is lost or applied twice. Ordinary shop PCs. A one‑PC shop must not change at all.
- **Options Considered.** (a) **Each PC keeps its own store and syncs later** (ADR‑012/014) — rejected for terminals in one shop: PCs disagree for seconds to minutes, two counters can sell the same stock, and one receiving bill splits across devices. (b) **Cloud server** — rejected (ADR‑001). (c) **One of the shop's own PCs holds the only store; every other PC and phone is a client over the shop network** — chosen.
- **Decision.** The *shop server* is one of the shop's PCs — in a one‑PC shop, that PC, so nothing changes there. It holds the only store. Other PCs and all phones are clients over HTTPS on the shop network (a second listener, port 8766, with the server's own certificate pinned by fingerprint; loopback for the server PC's own screen is untouched). The backend admits **one writer at a time**, held across the transaction and the post‑commit fan‑out, so event time (HLC), commit order and projection order are identical; a command that lost a race for the same record is run again on fresh state. Every client learns of changes through live change notices (`/events`, server‑sent events, coalesced ~300 ms, resumable). Reading photos never runs inside the backend process (ADR‑025).
- **Rationale.** The counter and receiving both need one truth *now*: stale stock and double‑selling are exactly what the shop cannot afford. SQLite admits one writer anyway (ADR‑005), so serialising writes costs nothing it was not already paying, and no second box is added — the "LAN server" ADR‑001 rejected was an extra machine; this is an existing PC.
- **Consequences.** The server PC must stay on through trading (UPS, no sleep, cabled to the router). Client PCs show "server not reachable" within seconds and keep unsaved work; selling while the server is down is a separate, later decision. Counter tabs belong to a station (PC). When two counters sell the last strip at once both sales stand and stock goes below zero with a "count this shelf" flag (ADR‑014's drift, surfaced) instead of a silent floor. Start‑up verifies only the event‑log tail since the last verified point and re‑checks the whole log in the background (ADR‑023), so a restart at peak hour does not grow with the shop's history. Large single writes are split so no write holds the store for long.
- **Tradeoffs.** The server PC is a single point of failure during trading; shop network quality now matters.
- **Risks.** Server down at peak → clients cannot save (mitigated by UPS, fast restart, and a later emergency‑billing mode). A client on a poor network sees changes late (mitigated by resume and reload‑on‑gap).
- **Future Reconsideration Criteria.** If shops must routinely trade through server outages, revisit per‑PC stores with ADR‑014 merges for billing only, via a superseding ADR — keeping one truth for stock.

## ADR‑025 · Phones are paired scanners that read strips on the device; the server only matches and records
**Status:** Accepted · 2026‑10‑08. **Drivers:** counter speed; DC‑11 (every act attributable); ADR‑016/017 (a person confirms; OCR proposes); low‑spec shop PCs. **Related:** 015, 016, 017, 018, 022, 024.

- **Context.** Measured on an Intel i5‑1245U (better than most shop PCs): one strip read takes ~2.4 s of CPU, a PC reads about 0.6 strips/s with every core busy, and five phones at peak produce ~1 strip/s. Reading inside the backend process raised a small counter query's worst case from 15 ms to 197 ms; in a separate low‑priority process, 10 ms. The reader needs ~0.6 GB at its peak per phone photo, which a 2 GB PC cannot spare.
- **Problem.** Where are strip photos read, and how does a phone prove which shop and which person it is, with no internet?
- **Constraints.** The counter never waits for reading or uploads. Nothing a phone does may change a counter bill or stock without passing the same rules as the PC. Every act attributable to a person. Works on 2 GB PCs.
- **Options Considered.** (a) **Phones upload photos; the server PC reads them** — rejected: cannot keep up with two or more phones and slows the counter. (b) **Phones read on the device with the same reading models; the server parses, matches and records** — chosen. (c) **Shared shop passcode for phones** — rejected: no per‑device attribution or revocation, and sessions die on restart.
- **Decision.** A phone pairs once by scanning a QR on a shop PC (one‑time code valid two minutes, the server's addresses, its certificate fingerprint). It receives a device key — stored on the server only as a hash, revocable from any shop PC, scoped to scanner work — and every action it takes is attributed server‑side to that device and its owner, whatever the request claims. The phone reads strips itself and sends the text, a small crop and the reader version, stamped with the bill the photo was taken for; the server matches only against that bill's lines and records a proposal a person confirms. PCs read their own cameras in a separate low‑priority process, only where memory allows — never on 2 GB PCs.
- **Rationale.** Reading cost grows with the number of phones instead of landing on the counter PC; matching against the bill's short list is what lets a partial reading still land on the right batch; pairing makes the phone accountable like a person at the counter.
- **Consequences.** An Android app to build and keep in step (version handshake on `/health`). Reader parity between phone and PC must be tested. When a phone cannot read a strip it falls back to re‑capture, a partial read matched against the bill, picking the batch from the bill, or typing it — never to a 2 GB PC. Selling from a crate that is still being checked goes through checking that one line ("fast‑track"), never provisional stock, so ADR‑017's verify gate holds.
- **Tradeoffs.** Two reader runtimes (PC and phone) to keep equivalent.
- **Risks.** Accuracy varies by phone model — tracked per device in trials; a weak phone can be set so that every reading needs review.
- **Future Reconsideration Criteria.** If phones cannot match the PC reader's accuracy on real strips, or a dedicated scanner device proves better, revisit via a superseding ADR — the human‑confirm gate stays.

---

## Closing note

These 25 decisions are the **irreversible walls** of RxPharma. Everything else — screens, rules, workflows, terminology — is either frozen product (which ADRs must never contradict) or reversible implementation detail (which needs no ADR). When reality resists one of these walls, the response is a **new, superseding ADR** that preserves the frozen product and the North Star (Law I integrity‑first, Law II human‑last‑checkpoint, Law IV reconciliation‑not‑storage, and offline‑first). This register is append‑only, exactly like the system it describes.
