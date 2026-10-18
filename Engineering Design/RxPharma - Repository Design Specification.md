# RxPharma — Repository Design Specification

**Status:** Canonical. Enforced by the repository architecture test (`tests/architecture`). This document is the single source of truth for the repository structure of RxPharma v1.0 and supersedes every prior, distributed statement of repository layout. It is consistent with the frozen Product, Domain, Workflow, Entity State Machine, Information Architecture, UX, Blueprint, ADR, Standards, Module, and API artifacts, and modifies none of them.

**Enforcement:** the crate graph in §5 is law — `tests/architecture` fails the build on any violation; `cargo-deny` forbids cross-context and forbidden dependencies; the terminology and rule-map linters run in CI.

---

## 1. Purpose & Scope

This specification fixes the repository hierarchy, project boundaries, layering, dependency direction, ownership, shared libraries, infrastructure separation, build system, test organization, configuration, assets, scripts, migration strategy, documentation, plugin architecture, and future-extensibility rules for RxPharma v1.0. It describes structure only; behaviour lives in the frozen product and engineering artifacts it references.

Binding architectural anchors: **ADR-001** (local-first/offline-first), **ADR-002** (Tauri), **ADR-003** (pure Rust domain core), **ADR-006/007** (event-sourced, append-only), **ADR-008** (CQRS), **ADR-011** (modular monolith, inward dependencies, events-only), **ADR-015** (ports & adapters), **ADR-021** (robot-arm no-op port).

---

## 2. Repository Hierarchy

```
rxpharma/                         # Cargo workspace root + JS toolchain root
├─ Cargo.toml                     # workspace members (all Rust crates)
├─ package.json / pnpm-workspace  # UI toolchain root
├─ core/                          # PURE domain + shared kernel (no I/O — ADR-003)
│  ├─ contracts/                  # SHARED library: value objects, DTOs, command/query/event
│  │                             #   type definitions, error codes, event upcasters (pure)
│  ├─ kernel/                     # bus, EventStore trait, HLC, Clock/IdGen/Rng + HAL port
│  │                             #   traits, CQRS dispatch, projection framework (→ contracts)
│  ├─ receiving/                  # domain context crates (→ kernel, contracts)
│  ├─ inventory/
│  ├─ billing/
│  ├─ payments/
│  ├─ customer/
│  ├─ distributor/
│  ├─ compliance/
│  ├─ admin/                      # thin: users/roles, backup/restore/integrity, config policy
│  ├─ reporting/                  # read-side (owns no entities)
│  ├─ search/                     # read-side (brand↔salt index, provenance)
│  └─ notifications/              # derived (standing-awareness projection)
├─ adapters/                      # port implementations (devices + infrastructure) (→ kernel, contracts)
│  ├─ persistence/                # SQLite event store + projections + outbox (impl EventStore)
│  ├─ sync/                       # cloud relay client (outbox shipper/puller)
│  ├─ secrets/                    # OS keychain
│  ├─ backup/                     # encrypted snapshots + integrity verification
│  ├─ config/                     # layered configuration provider
│  ├─ barcode/                    # HID keyboard-wedge + camera decode
│  ├─ ocr/                        # local OCR engine
│  ├─ printing/                   # ESC/POS, TSPL/ZPL, PDF/A4
│  ├─ coldchain/                  # temperature sensor
│  ├─ messaging/                  # WhatsApp courier
│  └─ dispense/                   # DispenseActuator (no-op default; future robot arm)
├─ app/                           # Tauri composition root (the only many-dependency crate)
│  ├─ src/                        # DI wiring, IPC command/query surface, device registry
│  ├─ tauri.conf.json             # bundler + code signing + auto-update
│  └─ packaging/                  # installer assets & profiles
├─ ui/                            # TypeScript UI (ADR-002/004)
│  ├─ src/
│  │  ├─ contracts/               # GENERATED from core/contracts — do not hand-edit
│  │  ├─ design-system/           # frozen design tokens & primitives
│  │  ├─ workspaces/              # W1–W11
│  │  └─ capabilities/            # U1–U3 overlays + standing awareness chrome
│  └─ package.json
├─ assets/                        # print/label/report templates, fonts, non-UI icons
├─ migrations/                    # DB/projection SCHEMA migrations only (forward-only)
├─ tests/
│  ├─ integration/                # module + persistence
│  ├─ scenarios/                  # pharmacist think-aloud O-1…O-18 (acceptance)
│  ├─ performance/                # budget thresholds on the reference PC
│  ├─ compliance/                 # over the event store
│  ├─ recovery/                   # crash / replay / restore
│  └─ architecture/               # crate-graph + core-purity enforcement (the enforcing test)
├─ tools/                         # custom linters: terminology, rule-map, arch-graph
├─ scripts/                       # dev / build / release / codegen orchestration
├─ docs/
│  ├─ adr/                        # ADR log (append-only)
│  ├─ architecture/               # Blueprint, this spec, Module Specs, API Contract
│  └─ ubiquitous-language.md      # canonical glossary
├─ .github/workflows/             # CI pipelines (all Standards gates)
├─ Cargo.lock
└─ pnpm-lock.yaml
```

---

## 3. Workspace & Project Boundaries

- The repository is one **Cargo workspace** (all Rust crates) plus one **JS toolchain root** for `ui/`. There is one deployable: the Tauri desktop application built from `app/`.
- **One bounded context = one crate.** Each domain context is exactly one crate under `core/`. No context spans two crates; no crate spans two contexts.
- **`app/` is the only crate permitted to depend on many crates** — it is the composition root where all adapters are wired to core ports (ADR-015, Standards §6).
- **`ui/` is a separate TypeScript project** that communicates with `app/` only through the frozen IPC command/query surface; it shares types only through the generated `ui/src/contracts` (§10).

---

## 4. Layering & The Dependency Rule

Four layers; dependencies point **inward only** (Clean Architecture, ADR-003/011):

1. **Contracts** (`core/contracts`) — innermost. Pure types: value objects, DTOs, command/query/event definitions, error codes, and event upcasters. Depends on **nothing**.
2. **Kernel** (`core/kernel`) — bus, `EventStore`/`Clock`/`IdGen`/`Rng` and HAL **port traits**, CQRS dispatch, projection framework. Depends on **contracts only**.
3. **Domain** (`core/<context>`) — business logic and state machines. Depends on **kernel + contracts only**; **never** on another context, an adapter, or `app`.
4. **Edges** — `adapters/*` implement kernel ports (depend on kernel + contracts); `app/` composes everything; `ui/` consumes generated contracts.

**The dependency rule (enforced):** a crate may depend on layers **at or below** it only. No inward layer references an outer one. Cross-context communication is **exclusively** via events on the kernel bus, using types owned by `contracts` — **never** a direct crate dependency between contexts.

---

## 5. Dependency Graph (acyclic)

```mermaid
flowchart TB
  contracts["core/contracts — types · value objects · error codes · upcasters"]
  kernel["core/kernel — bus · EventStore trait · HLC · HAL port traits · CQRS dispatch"]
  subgraph domain["core/<context> — domain crates"]
    ctx["receiving · inventory · billing · payments · customer · distributor · compliance · admin · reporting · search · notifications"]
  end
  subgraph edges["adapters/<port> — devices + infrastructure"]
    adp["persistence · sync · secrets · backup · config · barcode · ocr · printing · coldchain · messaging · dispense"]
  end
  app["app — Tauri composition root + packaging"]
  ui["ui — TypeScript (generated contracts)"]

  kernel --> contracts
  ctx --> kernel
  ctx --> contracts
  adp --> kernel
  adp --> contracts
  app --> ctx
  app --> adp
  app --> kernel
  app --> contracts
  contracts -. codegen .-> ui
```

`A --> B` reads "A depends on B." `contracts` has no outgoing edge; `app` is the single sink. **No context depends on another context; no adapter depends on another adapter; no cycle exists.** Cross-context event flow is runtime message-passing over the kernel bus, not a compile-time edge.

---

## 6. Module Ownership Map

| Module | Home crate(s) | Owns entities |
|---|---|---|
| Receiving | `core/receiving` | E08, E09, E10 |
| Inventory | `core/inventory` | E01, E03, E04, E05, E12 |
| Billing | `core/billing` | E17, E18, E20, E21, E22 |
| Customers | `core/customer` | E14, E15, E16, E23, E24 |
| Distributor | `core/distributor` | E02, E06, E07 |
| Payments | `core/payments` | E19, E11 (application) |
| Compliance | `core/compliance` | E13, E25, E26, E27 |
| Search | `core/search` | none (read-side) |
| Reporting | `core/reporting` | none (read-side) |
| Notifications | `core/notifications` | none (derived) |
| Administration | `core/admin` + `adapters/{config,secrets,backup}` | Users, Roles, Device registry, Config, Backup |
| OCR | `adapters/ocr` | none |
| Barcode | `adapters/barcode` | none |
| Printing | `adapters/printing` | none |
| Hardware | `core/kernel` (port traits) + `adapters/*` + `app` (device registry) | none |

Every module has exactly one home; there is no duplicated or orphan ownership, and every domain entity E01–E27 is owned by exactly one crate. Read-side modules (Search, Reporting, Notifications) hold pure domain logic (equivalence, ranking, aggregation) and therefore reside in `core/` while owning no entities; they build their own projections from events consumed on the bus and never query another context's tables. In the Administration row, `core/admin` defines configuration/backup **policy** over kernel ports; the listed adapters **implement** those ports and are wired at `app/` — `core/admin` does not depend on them (§4 inward rule). Reference/near-entities (Molecule, Manufacturer, Prescriber, Shelf Location, Cold Store) are owned by `core/inventory` as catalogue/reference data; Search consumes Molecule for equivalence.

---

## 7. Shared Libraries

- **`core/contracts` (the shared type library).** Single owner of every cross-boundary type: value objects (`Money`, `Mrp`, `Quantity`, `BatchNumber`, `Phone`), DTOs, command/query definitions, **event definitions**, the error-code registry, and **event upcasters** (ADR-010). It has no dependencies and is depended upon by kernel, every context, every adapter, and (via codegen) the UI. It is the structural reason the graph is acyclic: contexts share event/DTO types **through** `contracts`, never through each other.
- **`core/kernel` (the runtime substrate).** The event bus, `EventStore` trait, HLC, `Clock`/`IdGen`/`Rng` ports, the HAL **port traits**, CQRS command/query dispatch, and the projection framework. Depends on `contracts` only.

No other shared/common/util crate exists; utility code lives with its owner or in `kernel` if genuinely cross-cutting.

---

## 8. Domain Isolation

`core/*` is **pure** (ADR-003): no crate under `core/` may depend on a database, filesystem, network, device, system clock, or RNG. Time, identity, randomness, persistence, and devices enter only through kernel **port traits** injected at `app/`. The `EventStore` is a **trait in `core/kernel`**; its SQLite implementation lives in `adapters/persistence`. `tests/architecture` fails the build if any `core/*` crate acquires a forbidden dependency or calls a banned method (`SystemTime::now`, `Uuid::new_*`).

---

## 9. Infrastructure Separation

All outbound implementations are **adapters** behind kernel ports (ADR-015). Device adapters (`barcode`, `ocr`, `printing`, `coldchain`, `messaging`, `dispense`) and non-device infrastructure adapters (`persistence`, `sync`, `secrets`, `backup`, `config`) sit side by side under `adapters/`, each depending inward on `kernel + contracts` and wired only at `app/`. Infrastructure never depends on a domain context, and no domain context depends on an adapter.

---

## 10. UI Separation

`ui/` is an independent TypeScript project (ADR-002/004) holding the frozen design system, the eleven workspaces (W1–W11), and the three universal capabilities (U1–U3). It reaches the core solely through the frozen IPC command/query surface exposed by `app/`. Shared types are **generated** from `core/contracts` into `ui/src/contracts` by a build step (§11); the UI imports generated types only and never hand-declares a wire type, eliminating cross-language contract drift. UI CSS/tokens live in `ui/`; printable templates live in `assets/`.

---

## 11. Build System

- **Rust:** one Cargo workspace; `app/` produces the Tauri binary; `rustfmt` + `clippy -D warnings` + `cargo-deny` gate every crate.
- **UI:** the TypeScript toolchain builds `ui/`; `tsc --strict`, `eslint`, `prettier` gate it.
- **Contract codegen:** a build step (invoked from `scripts/`) generates `ui/src/contracts` from `core/contracts`; a drift check fails CI on mismatch.
- **Packaging:** `app/tauri.conf.json` owns bundling, **code signing**, and **auto-update**; installer assets live in `app/packaging/`. A signed installer builds from `main` at every milestone (Build Plan M0/M10).
- **Custom enforcement:** `tools/` hosts the terminology linter, the INV/CON rule-map gate, and the crate-graph checker used by `tests/architecture`.
- **CI:** `.github/workflows/` runs build, lint, unit, integration, the **network-off** suite, coverage, scenario, performance, security scans, and the architecture test; `main` is always installer-buildable.

---

## 12. Test Organization

- **Unit tests** live beside the code they test (in each crate).
- **Cross-cutting tests** live under `tests/`, one folder per intent: `integration/`, `scenarios/` (O-1…O-18 acceptance), `performance/`, `compliance/`, `recovery/`, and `architecture/`.
- `tests/architecture/` is the **enforcing** suite: it asserts the crate graph equals §5 (acyclic, inward-only, one-context-one-crate), that `core/*` is pure, and that **every domain entity E01–E27 is owned by exactly one crate in §6**. Domain-core coverage ≥ 95%; every touched INV/CON rule maps to a named test.

---

## 13. Configuration Management

Configuration is provided by the `adapters/config` adapter behind a kernel port, layered as: code defaults → bundled file → environment → per-device settings (persisted). `core/admin` owns configuration **policy** (what is valid, who may change it); the adapter owns **retrieval**. Configuration is validated at startup and fails loud on error. **Secrets never appear in config** — they live in the OS keychain via `adapters/secrets` (ADR-022). No configuration may require the network to run (ADR-001).

---

## 14. Assets

`assets/` holds print/label/report templates (ESC/POS, TSPL/ZPL, A4/PDF), fonts, and non-UI icons consumed by `adapters/printing` and reporting. The UI design system's CSS, tokens, and UI icons remain in `ui/`. No binary asset is committed to a domain crate.

---

## 15. Scripts

`scripts/` holds dev, build, release, and codegen orchestration (contract generation, installer/signing invocation, local CI parity). Scripts are thin wrappers over the workspace tools; they contain no business logic and no secrets.

---

## 16. Migration Strategy

Two distinct, separately-homed migration kinds (ADR-010):

- **Event upcasters** (domain logic) live in `core/contracts` beside the event types they upgrade; old events are upcast **on read**; the append-only log is never rewritten.
- **Schema migrations** (infrastructure) live in `migrations/`, are **forward-only**, and run only behind a verified backup (ADR-023). Projections are rebuilt from events, never hand-migrated.

`migrations/` contains **no** event upcasters; `core/contracts` contains **no** DB DDL.

---

## 17. Documentation

The frozen canon lives **in-repo** under `docs/`: `docs/adr/` (append-only ADR log), `docs/architecture/` (Blueprint, this Repository Design Specification, Module Specifications, API Contract), and `docs/ubiquitous-language.md` (the glossary the terminology linter enforces). Documentation versions with the code.

---

## 18. Plugin Architecture

Extensibility is **compile-time ports & adapters** (ADR-015). Every device and infrastructure capability is a kernel **port trait** with one or more adapters selected and wired at `app/`. The future robot arm is a `DispenseActuator` adapter consuming the existing `BatchPickRequested` intent — a drop-in with **zero** domain change (ADR-021). Dynamic/third-party runtime plugin loading is **not** part of v1 and would require a superseding ADR; it is explicitly out of scope here.

---

## 19. Feature Flags & Build-time Gating

Optional capabilities (e.g., sync on/off, cloud-OCR assist) are gated by **configuration** (`adapters/config`) and **Cargo features**, not by any external feature-flag service (offline-first, ADR-001). A shop with a capability disabled behaves identically to one that never had it; no runtime dependency on a remote flag source exists.

---

## 20. Future Extensibility

- **New bounded context:** add one `core/<context>` crate depending only on `kernel + contracts`; it integrates via events — no existing context changes.
- **New device/infrastructure:** add one `adapters/<port>` crate implementing a kernel port; wire it at `app/`.
- **New event/DTO or version:** add it to `core/contracts` (additive, with an upcaster if an existing event evolves); UI types regenerate automatically.
- **Multi-terminal / cloud backup:** already provisioned via `adapters/sync` behind the outbox; enabling it changes no single-terminal behaviour.
- **Robot arm / dynamic plugins:** the `DispenseActuator` port is ready; dynamic loading is a future ADR.

---

## 21. Repository Rules (enforceable invariants)

1. One bounded context = one crate under `core/`; no context spans crates.
2. Dependencies point inward only: `contracts ← kernel ← core/context`, `adapters → kernel/contracts`, `app → all`, `ui → generated contracts`.
3. No context depends on another context; no adapter on another adapter — cross-context communication is events on the kernel bus.
4. `core/*` is pure — no DB, filesystem, network, device, clock, or RNG dependency; these are kernel ports injected at `app/`.
5. All event/DTO/command/query types and upcasters are owned solely by `core/contracts`.
6. The UI shares types only via generated `ui/src/contracts`; no hand-authored wire types.
7. Secrets only in the OS keychain; assets only in `assets/`/`ui/`; schema migrations only in `migrations/`; upcasters only in `core/contracts`.
8. `app/` is the only composition root and the only crate wiring adapters.
9. The dependency graph is acyclic and equals §5; `tests/architecture` enforces it and `cargo-deny` forbids cross-context and forbidden dependencies.
10. Each context writes only its own namespaced projection tables and never `SELECT`s another context's tables; because the crate-graph test cannot see SQL, this is enforced by table namespacing plus a repository lint and review. Read-side modules obtain data only from events, never from another context's tables.

---

## 22. Internal Consistency Verification

- **Folder hierarchy —** every folder in §2 is referenced by a rule or ownership entry; every folder referenced elsewhere (contracts, kernel, adapters, app, ui, assets, migrations, tests, tools, scripts, docs, workflows) exists in §2. **No missing folder.**
- **Module ownership —** all fifteen modules map to exactly one home in §6; Administration and Hardware are homed (no orphans); no module appears twice; **every domain entity E01–E27 is owned by exactly one crate** (enforced by `tests/architecture`, §12). **No duplicated or orphan ownership.**
- **Dependency graph —** §5 has `contracts` as sole source and `app` as sole sink; no context→context or adapter→adapter edge; **no cycle**.
- **Layering —** §4's inward rule is consistent with §5 and §21; no inward layer references an outer one.
- **Build process —** Cargo workspace, UI toolchain, contract codegen, Tauri packaging, custom tools, and CI are each homed (§11) and reference only folders that exist.
- **Infrastructure separation —** all infrastructure (persistence, sync, secrets, backup, config) and devices are adapters (§9); the `EventStore` implementation is in `adapters/persistence`, its trait in `core/kernel` — no infrastructure in `core/*`.
- **Shared libraries —** exactly two (`core/contracts`, `core/kernel`); every cross-boundary type has a single owner (`contracts`); **no duplicated ownership** of types.
- **Test organization —** unit beside code; all cross-cutting intents homed under `tests/*`; the enforcing architecture suite exists.
- **Configuration —** policy in `core/admin`, retrieval in `adapters/config`, secrets in `adapters/secrets`; no secret in config; no network required.
- **Future extensibility —** adding a context, adapter, event, or the robot arm requires no change to existing contexts; compile-time plugin model consistent with ADR-015/021.
- **Data-access enforcement —** projections share one SQLite file, but each context writes only its own namespaced tables and no context reads another's (§21.10); read-side modules build projections from consumed events — enforced by lint and review.
- **Cross-references —** every referenced artifact (ADRs, Blueprint, Standards, Module Specs, API Contract) is unmodified by this document; no contradictory dependency rule remains; no circular reference exists.

Verification result: **consistent** — no broken references, no contradictory dependency rules, no circular references, no duplicated ownership, no orphan modules, no missing folders, and all domain entities E01–E27 owned exactly once.
