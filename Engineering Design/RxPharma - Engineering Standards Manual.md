# RxPharma — Engineering Standards Manual

**Phase 14 · The Engineering Constitution**

**Status:** Canonical and enforced. This manual makes every engineer write RxPharma the same way. It is **specific to our stack** — Tauri 2 (Rust core + TypeScript web UI), SQLite/WAL, event‑sourced audit core, CQRS, HAL ports & adapters, offline‑first, modular monolith — and to the frozen product. Generic advice is omitted; only rules with teeth are kept.

**Companion artifacts:** [Technical Architecture & Engineering Blueprint](RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md) · [Build Plan & Delivery Roadmap](RxPharma%20-%20Engineering%20Build%20Plan%20&%20Delivery%20Roadmap.md) · [Architecture Decision Records](RxPharma%20-%20Architecture%20Decision%20Records.md).

---

## Prime directives (the spine every rule serves)

1. **Integrity over convenience** (Law I, PB‑1). If a standard and a shortcut conflict, the standard wins.
2. **The human is the last checkpoint** (Law II, PB‑2). Code proposes; the pharmacist disposes. No standard permits autonomous safety action.
3. **Truth is reconciliation, not storage** (Law IV, PB‑4). State is events + rebuildable projections; nothing claims a single settled number where drift is possible.
4. **Offline is the default, not a mode.** Any dependency on the network in a workflow is a defect (ADR‑001).
5. **Faithful to the frozen product.** Domain, Workflow, Entities, IA, UX, business rules, and terminology change **only** via an ADR — never to make code easier.

**Enforcement philosophy — automate or it isn't a standard.** Every rule below states how compliance is **Verified**. A rule that cannot be checked by a **tool, a test, or a named review‑checklist item** is a suggestion, not a standard, and does not belong here. CI is the primary enforcer; review is the secondary; tribal memory is not an enforcer.

**Governance of this manual.** It is versioned in‑repo. A change requires a PR, one Engineering‑Director approval, and — if it touches a frozen‑product boundary — an ADR. Waivers are explicit, time‑boxed, and recorded in the PR; there are no silent exceptions.

---

## 1. Coding Standards

**1.1 — Formatters and linters are non‑negotiable and run in CI.** Rust: `rustfmt` (repo config) + `clippy` at `-D warnings` with the `pedantic` group enabled. TypeScript: `prettier` + `eslint` (strict) with `--max-warnings=0`.
- *Why:* one mechanical style removes taste debates and diff noise.
- *Prevents:* format‑only diffs, bikeshedding, inconsistent code that hides real changes in review.
- *Verified:* `cargo fmt --check`, `cargo clippy -D warnings`, `eslint`, `prettier --check` are required CI gates; merge is blocked on failure.

**1.2 — The domain core is pure and deterministic.** Domain crates carry `#![forbid(unsafe_code)]` and may **not** import I/O, DB, UI, networking, the system clock, or an RNG; those enter only through injected ports (ADR‑003, §7 DI).
- *Why:* determinism mirrors the frozen state machines and makes rules replay‑ and test‑safe.
- *Prevents:* non‑reproducible behaviour, untestable logic, hidden coupling to hardware/time.
- *Verified:* crate‑dependency allow‑list enforced by `cargo-deny` + an architecture test (`tests/architecture.rs`) that fails if a domain crate depends on a forbidden crate; `forbid(unsafe_code)` is compiler‑enforced.

**1.3 — No panics on production paths.** No `unwrap()`, `expect()`, `panic!`, `todo!`, or array‑index panics in domain or module code; return `Result` instead. `unwrap` is allowed only in tests and in the composition root over statically‑known invariants with a comment.
- *Why:* a pharmacy must not crash mid‑sale; errors are values to handle (§4).
- *Prevents:* white‑screen crashes, lost carts, partial transactions.
- *Verified:* `clippy::unwrap_used`, `clippy::expect_used`, `clippy::panic` denied in non‑test code; grep gate in CI for `todo!`/`unimplemented!`.

**1.4 — TypeScript is strict; `any` is banned.** `tsconfig` uses `strict`, `noUncheckedIndexedAccess`, `noImplicitOverride`; `any` and non‑null `!` assertions are eslint‑errors; promises may not float.
- *Why:* the UI is the safety second‑reader's face; type holes become runtime surprises at the counter.
- *Prevents:* undefined‑at‑runtime bugs, unhandled rejections, silent contract drift with the IPC layer.
- *Verified:* `tsc --noEmit` + eslint rules (`no-explicit-any`, `no-floating-promises`, `no-non-null-assertion`) as CI gates.

**1.5 — Dead code and TODOs are tracked, not committed loose.** No unreferenced code; every `TODO`/`FIXME` carries an issue id.
- *Why:* dead code rots and misleads; untracked TODOs are forgotten debt.
- *Prevents:* confusion in review, silent scope creep, forgotten gaps.
- *Verified:* `clippy::dead_code`/eslint `no-unused` denied; CI regex requires `TODO(#\d+)` form.

---

## 2. Naming Conventions

**2.1 — The Ubiquitous Language is law; use canonical terms verbatim.** Types, functions, tables, events, and UI copy use the Domain §1 dictionary exactly: `BatchLot` (not "lot/stock"), `Udhar` (not "credit/loan"), **Bill** vs **Invoice**, **Customer** vs **Patient**, **MRP** vs **Price**, `Dispense` vs `Sale`. Forbidden/discouraged terms ("SKU", "POS", "vendor", "logbook", conflating Customer/Patient) are banned in code and copy.
- *Why:* collapsing these distinctions corrupts the domain (Domain §1.1 "load‑bearing").
- *Prevents:* the exact model‑corruption the Domain warns against; mismatched mental models between code, product, and pharmacist.
- *Verified:* a repo **terminology linter** (`deny‑words` + `require‑canonical` list) runs in CI over identifiers and UI strings; review checklist item 2.1; glossary lives in `/docs/ubiquitous-language.md`.

**2.2 — Language‑idiomatic casing.** Rust: `snake_case` items, `CamelCase` types, `SCREAMING_SNAKE` consts, `kebab-case` crates. TS: `camelCase` values, `PascalCase` types/components, `UPPER_SNAKE` consts. Files: Rust `snake_case.rs`, TS components `PascalCase.ts`.
- *Why:* predictable names lower cognitive load and let tooling reason about code.
- *Prevents:* inconsistent, unsearchable identifiers.
- *Verified:* `rustfmt`/clippy naming lints and eslint `naming-convention` as CI gates.

**2.3 — Events are past‑tense facts; commands are imperative.** `SaleSettled`, `BatchRecalled` (events); `settle`, `withdrawRecall` (commands). Never mix.
- *Why:* the event‑sourced core depends on the fact/intent distinction (ADR‑006/008).
- *Prevents:* command/event confusion that muddies the log and the bus.
- *Verified:* architecture test asserts every type in `events::*` ends in a past‑tense participle from an allow‑list; review item 2.3.

**2.4 — Only sanctioned abbreviations.** `MRP, FEFO, Rx, CN, MR, HLC` are allowed; invent no new abbreviations.
- *Why:* domain abbreviations are shared vocabulary; ad‑hoc ones are private jargon.
- *Prevents:* unreadable, unsearchable names.
- *Verified:* terminology linter allow‑list; review.

---

## 3. Folder Conventions

**3.1 — One bounded context = one crate; the tree follows the frozen Repository Design Specification (authoritative for structure).** `core/contracts` (shared types: value objects, DTOs, command/query/event definitions, error codes, event upcasters), `core/kernel` (event bus, `EventStore`/`Clock`/`IdGen`/`Rng` and HAL **port traits**, CQRS dispatch, projection framework), `core/<context>` (domain crates: receiving, inventory, billing, payments, customer, distributor, compliance, admin, reporting, search, notifications), `adapters/<port>` (device **and** infrastructure adapters: persistence, sync, secrets, backup, config, barcode, ocr, printing, coldchain, messaging, dispense), `app` (Tauri composition root + packaging), `ui` (TypeScript design system + generated `ui/src/contracts`), `assets`, `migrations` (schema only), `tests`, `tools`, `scripts`, `docs`. The `EventStore` **trait** lives in `core/kernel`; its SQLite **implementation** lives in `adapters/persistence`.
- *Why:* structure that matches the architecture makes "where does this go?" unambiguous (Blueprint §8).
- *Prevents:* logic leaking across boundaries; a monolith‑of‑mud.
- *Verified:* architecture test enforces the crate graph; `cargo-deny` forbids cross‑context deps.

**3.2 — No module imports another module's tables or internals; modules talk via events.** Cross‑context communication is the event bus only (ADR‑011).
- *Why:* preserves modular seams and future extractability.
- *Prevents:* hidden coupling, cascading breakage, untestable modules.
- *Verified:* architecture test denies cross‑context type/table references; review item 3.2.

**3.3 — Tests live beside code (unit) and in `/tests` (integration/scenario).** Pharmacist scenario tests (the Correction‑Board O‑1…O‑18) live in `tests/scenarios`.
- *Why:* proximity keeps unit tests honest; scenario tests are first‑class acceptance.
- *Prevents:* orphaned tests, missing end‑to‑end coverage.
- *Verified:* coverage gate; CI requires the scenario suite to run.

---

## 4. Error Handling

**4.1 — Everything fallible returns `Result`; errors are typed with `thiserror`.** No stringly‑typed errors; each error variant is explicit.
- *Why:* errors are values the caller must handle (Rust has no exceptions, §8).
- *Prevents:* swallowed failures, ambiguous error handling.
- *Verified:* clippy denies `unwrap`/`expect` (1.3); `must_use` on `Result`; review.

**4.2 — Distinguish a domain rejection from an infrastructure error.** A **DomainRejection** (a rule fired — expected) names the frozen rule (`INV‑14`, `INV‑1`) and is surfaced to the UI as *guidance*; an **InfraError** (disk, device, parse — unexpected) is logged and degrades gracefully. They are different types.
- *Why:* a price‑over‑MRP is not a bug — it is the system doing its job (PB‑2); a crashed printer is.
- *Prevents:* treating rules as crashes (and vice versa); scary errors for normal guidance.
- *Verified:* `DomainRejection` carries a `rule:&'static str`; a test asserts every INV/CON guard yields a rejection with a rule code; review item 4.2.

**4.3 — Never swallow; convert at the boundary.** No empty `catch`/`let _ =` on fallible calls; the IPC boundary converts `Result` into the typed command envelope (Blueprint §5.1).
- *Why:* silent failures are the worst failures in a system of record.
- *Prevents:* lost writes with a green UI.
- *Verified:* eslint `no-empty`, clippy `let_underscore_must_use`; review.

**4.4 — External input is untrusted and validated at the edge.** OCR, barcode, scanner, file, and IPC payloads are parsed into typed value objects before use (§9).
- *Why:* the highest‑risk data (a mis‑parsed invoice) must never silently enter stock truth (ADR‑017).
- *Prevents:* corrupt inventory/finance from bad input.
- *Verified:* boundary parsers + property tests; review item 4.4.

---

## 5. Logging

**5.1 — Structured logging via `tracing`; levels are disciplined.** `error` (infra failure needing attention), `warn` (degraded/fallback), `info` (lifecycle: shop open/close, sync), `debug`/`trace` (diagnostics, off in release). Every line carries `correlation`, `hlc`, `device`, `actor`.
- *Why:* correlated structured logs make offline field diagnosis possible.
- *Prevents:* unsearchable print‑debugging; unattributable events.
- *Verified:* a logging‑lint forbids `println!/eprintln!/console.log` outside the log facade; CI grep gate; review.

**5.2 — No PII or secrets in logs, ever.** Patient names, phone numbers, prescriptions, udhar amounts by name, tokens, and keys are never logged; use ids/hashes.
- *Why:* dignity and data‑protection (PB‑16, ADR‑022); logs leave the trust boundary.
- *Prevents:* privacy breaches, leaked secrets.
- *Verified:* a redaction lint + a test that scans emitted logs for seeded canary PII/secret patterns; review item 5.2.

**5.3 — Logging is not auditing.** The **event store** is the audit record (ADR‑006); logs are diagnostics and may be rotated/discarded. Never rely on logs for compliance.
- *Why:* conflating the two produces both bad audit and bloated logs.
- *Prevents:* "we'll grep the logs for the register" anti‑pattern.
- *Verified:* review; compliance tests read the event store, never logs.

---

## 6. Dependency Injection

**6.1 — Depend on ports (traits), inject adapters at the composition root.** Domain/modules take `impl Port` (or `Arc<dyn Port>`); concrete adapters (SQLite, Tesseract, ESC/POS, WhatsApp, clock, RNG) are wired only in `/app` (ADR‑003/015).
- *Why:* keeps the core pure and swappable; enables stub‑driven tests from M0.
- *Prevents:* hard‑coupling to hardware/time/DB; untestable code.
- *Verified:* architecture test forbids constructing adapters inside `/core`; DI wiring is a single reviewed module.

**6.2 — No global mutable singletons or ambient statics for services.** No `lazy_static`/`OnceCell` service locators; dependencies are passed explicitly (constructor injection).
- *Why:* hidden globals break determinism and testability.
- *Prevents:* order‑dependent bugs, un‑mockable dependencies, cross‑test contamination.
- *Verified:* clippy lint against disallowed global service statics; review item 6.2.

**6.3 — Clock, RNG, and IDs are injected ports.** `Clock` (HLC/wall), `IdGen` (UUIDv7), `Rng` are traits; the domain never calls `SystemTime::now()`/`Uuid::new` directly.
- *Why:* time and identity must be controllable for replay and tests (ADR‑013).
- *Prevents:* flaky time‑dependent tests; wall‑clock leaking into ordering.
- *Verified:* clippy `disallowed_methods` bans `SystemTime::now`, `Instant::now`, `Uuid::new_v*` in `/core`.

---

## 7. Configuration

**7.1 — Layered config with safe local defaults; validated at startup.** Precedence: code defaults → bundled config file → environment → per‑device settings in SQLite. Missing/invalid config fails **loud** at boot, never mid‑day.
- *Why:* the shop must start correctly offline with sane defaults (ADR‑001).
- *Prevents:* silent misconfiguration surfacing during a sale.
- *Verified:* a typed `Config` struct with a `validate()` gate + startup test; boot fails on invalid config in an integration test.

**7.2 — Secrets never live in config files or the repo.** Tokens/keys (WhatsApp, sync, DB encryption) are stored in the OS keychain and read at runtime (ADR‑022).
- *Why:* config files get committed and copied; secrets must not.
- *Prevents:* credential leakage.
- *Verified:* `gitleaks`/secret‑scanning in CI; a test asserts no secret‑shaped strings in config; review item 7.2.

**7.3 — No configuration may require the network to run.** Any config whose absence blocks offline operation is forbidden.
- *Why:* offline‑first (ADR‑001).
- *Prevents:* a "server URL required" boot failure in a shop with no link.
- *Verified:* the network‑off CI suite boots with only local config.

---

## 8. Exceptions (and the panic boundary)

**8.1 — Rust has no exceptions: use `Result`. Panics mean "impossible invariant violated."** `panic!` is reserved for genuine bugs (a broken invariant), never for control flow or expected failure.
- *Why:* separates recoverable outcomes (values) from programmer errors (bugs).
- *Prevents:* panics used as `goto`; crashes on expected conditions.
- *Verified:* clippy panic lints (1.3); review.

**8.2 — There is exactly one panic boundary, and it fails safe.** A catch‑unwind boundary at the command dispatcher logs the panic, marks the in‑flight transaction rolled back (WAL), files a **loud readiness failure**, and keeps the app alive — never a silent white screen.
- *Why:* the pharmacist must never be left with a frozen till and no explanation (PB‑2/PB‑4).
- *Prevents:* opaque crashes, partial transactions trading on.
- *Verified:* a crash test injects a panic mid‑`settle` and asserts rollback + readiness failure + process survival.

**8.3 — TypeScript exceptions are converted to typed results at the IPC edge.** UI code does not throw across module boundaries; it returns typed outcomes.
- *Why:* uniform error surface between UI and core.
- *Prevents:* unhandled rejections reaching the user.
- *Verified:* eslint `no-throw-literal` + `no-floating-promises`; IPC wrapper returns `Result`‑shaped envelopes.

---

## 9. Validation

**9.1 — Validation lives in the domain core, not the UI (parse, don't validate).** Construct typed **value objects** that cannot hold an invalid state — `Mrp`, `Money`, `BatchNumber`, `Quantity`, `Phone?` — via fallible constructors; illegal values are unrepresentable.
- *Why:* the core is authoritative (ADR‑008); the UI's checks are courtesy only.
- *Prevents:* invalid data slipping past a bypassed UI; duplicated, drifting validation.
- *Verified:* value objects have private fields + `try_new`; a test asserts constructors reject invalid input; architecture test forbids raw primitives for money/mrp/qty in domain signatures.

**9.2 — Every INV/CON business rule has a guard and a named test.** `price ≤ MRP` (INV‑14), register‑required‑for‑scheduled (INV‑1/2), FEFO, batch‑scoped recall (INV‑20), no‑dispense‑expired (INV‑4), return window (INV‑13), etc.
- *Why:* rules are the product's safety; untested rules rot.
- *Prevents:* regressions in the exact behaviours the Correction Board fixed (O‑1…O‑18).
- *Verified:* a coverage map asserts every INV/CON id appears in a test name; CI fails if a rule id has no test.

**9.3 — Reject with the rule code; never coerce silently.** A rejection returns the machine code + frozen rule; the one sanctioned coercion (price cap to MRP) is explicit and visible.
- *Why:* explainable refusals build trust (PB‑2); silent coercion hides truth (PB‑4).
- *Prevents:* mysterious behaviour, hidden data changes.
- *Verified:* rejection envelope test (4.2); UI shows the rule; review.

---

## 10. Security

**10.1 — Least‑privilege IPC via the Tauri capability allow‑list.** Only explicitly‑allowed commands are exposed to the webview; the surface is reviewed.
- *Why:* the webview is the largest attack surface (ADR‑022).
- *Prevents:* unauthorized native calls from compromised UI.
- *Verified:* capability manifest is code‑reviewed; a test asserts no command outside the allow‑list is reachable.

**10.2 — Parameterized SQL only; no string‑built queries.** All SQL uses bound parameters.
- *Why:* injection is trivial and catastrophic in a system of record.
- *Prevents:* SQL injection, data corruption/exfiltration.
- *Verified:* a lint/grep gate forbids string concatenation into SQL; review item 10.2.

**10.3 — Encrypt data and backups at rest; secrets in the keychain; no PII in logs.** (ADR‑022/023, §5.2, §7.2).
- *Why:* health + financial data on‑premises must be protected even if the device is stolen.
- *Prevents:* data breach on device loss; secret/PII leakage.
- *Verified:* startup asserts encryption enabled; secret scanning; PII log canary test.

**10.4 — Every consequential command is bound to an accountable actor; safety actions require the pharmacist role.** (DC‑11).
- *Why:* accountability is personal and non‑transferable.
- *Prevents:* unattributable actions; staff performing pharmacist‑only safety steps.
- *Verified:* command envelope requires `actor`; role guard tests on settle/disposition/withdraw.

**10.5 — Dependencies are scanned and pinned; new ones need approval.** `cargo-deny` (advisories, licenses, bans) + `npm audit`/`osv` in CI; lockfiles committed.
- *Why:* supply‑chain risk is real and silent.
- *Prevents:* known‑vuln and license‑incompatible dependencies.
- *Verified:* CI gates; a new dependency requires PR approval and, if architectural, an ADR.

---

## 11. Performance

**11.1 — Honour the performance budgets on the 4 GB reference PC.** `search.resolve` p95 < 100 ms; `sale.settle` p95 < 200 ms; cold start < 3 s; replay of 1M events < 60 s (Blueprint §10).
- *Why:* the counter's speed lives where safety does not; a slow till fails the pharmacist.
- *Prevents:* regressions that make the shop feel sluggish.
- *Verified:* CI perf tests with hard thresholds on the reference profile; a regression fails the build.

**11.2 — Reads hit projections, not the raw event log; snapshot to bound replay.** Hot queries use indexed read models; quantities are incremental folds, not recomputations.
- *Why:* event replay is O(history); projections keep reads flat (ADR‑006).
- *Prevents:* O(n) hot paths, N+1 queries, unbounded startup replay.
- *Verified:* query‑plan tests assert index usage; a replay‑time test enforces the snapshot bound; review item 11.2.

**11.3 — Measure before optimizing; no speculative complexity.** Optimizations must cite a benchmark.
- *Why:* premature optimization adds risk without proof (and violates simplicity).
- *Prevents:* unjustified complexity, harder review.
- *Verified:* perf PRs must include before/after benchmark output; review.

---

## 12. Offline‑first Rules

**12.1 — No workflow may depend on the network.** Network I/O exists only inside adapters, always behind a queue/outbox, always with a local fallback (ADR‑001/012).
- *Why:* offline is the default; care cannot wait for a link.
- *Prevents:* a dead link blocking a sale, receipt, or reminder.
- *Verified:* architecture test forbids `reqwest`/`fetch`/socket use in `/core` and modules; the **entire test suite runs network‑off in CI** and must pass.

**12.2 — Sync is never on the serving critical path.** Outbox shipping/pulling runs in a background worker; commands never await sync.
- *Why:* the customer in front must not wait on a peer.
- *Prevents:* UI stalls tied to connectivity.
- *Verified:* a test asserts `settle` completes with sync disabled/blocked; review item 12.2.

**12.3 — Order by HLC, display by wall clock.** Domain ordering uses the injected `Clock`'s HLC; wall time is display‑only and labelled as a claim (ADR‑013).
- *Why:* shop clocks drift; truth must not.
- *Prevents:* wrong event order, dishonest timestamps.
- *Verified:* clippy bans direct `now()` in core (6.3); ordering property tests.

---

## 13. State Management

**13.1 — The event store is the only source of truth; projections are derived and rebuildable.** Never mutate a projection except inside its projector, from an event.
- *Why:* PB‑4 reconciliation; a projection is an opinion, an event is a fact (ADR‑006/007).
- *Prevents:* drift between "current state" and history; unrecoverable corruption.
- *Verified:* projectors are the only writers to projection tables (architecture test); a replay test asserts projections rebuild byte‑identically.

**13.2 — Every mutation flows Command → domain → Event → projection; nothing edits state directly.** No back‑door writes.
- *Why:* one auditable path keeps the four knots and the log honest (O‑1).
- *Prevents:* untraceable changes, broken audit, double‑writes.
- *Verified:* architecture test forbids raw `INSERT/UPDATE` to audit tables outside projectors; review item 13.2.

**13.3 — Mutations are idempotent by `correlation`; carts/parked work are events.** Retries collapse to one effect; active/parked state survives crash (ADR‑009, IA U3).
- *Why:* crashes, double‑clicks, and sync must not double‑charge; a half‑done sale must survive (PB‑5).
- *Prevents:* double settlement, lost drafts.
- *Verified:* idempotency test (retry same correlation → one event); crash‑recovery test restores carts.

**13.4 — UI state is disposable and re‑derived.** Session/overlay/focus state is never a source of truth; it rebuilds from the route + projections on reload.
- *Why:* the app must survive reloads/crashes without lost truth (IA 1.4).
- *Prevents:* UI‑held state becoming an accidental ledger.
- *Verified:* reload test asserts no truth lives only in the DOM; review.

---

## 14. Documentation

**14.1 — Public commands, queries, events, and ports carry doc comments citing the WF/rule they serve.** Rustdoc/TSDoc on every public item; missing docs on public items are denied.
- *Why:* traceability to the frozen product is part of the code (PB‑7).
- *Prevents:* orphaned code whose purpose is lost.
- *Verified:* `#![deny(missing_docs)]` on public crates; `eslint jsdoc/require-jsdoc` on exported APIs.

**14.2 — Architectural decisions are ADRs; the ADR log is append‑only.** No architecture change without an ADR (Prime directive 5).
- *Why:* the "why" must outlive the author.
- *Prevents:* silent, unexplained architectural drift.
- *Verified:* review item 14.2; a PR touching a load‑bearing boundary without an ADR is blocked.

**14.3 — Don't over‑document; keep docs beside code and current.** Document the non‑obvious and the public; do not add comments/docstrings to code you did not change; no stale duplicated prose.
- *Why:* stale docs mislead worse than none.
- *Prevents:* documentation rot, noise.
- *Verified:* docs build in CI; review flags stale/comment‑noise.

---

## 15. Git Branching

**15.1 — Trunk‑based on `main`; branches are short‑lived.** `main` is always green and installer‑buildable; feature branches merge quickly and are deleted.
- *Why:* small, frequent integration lowers merge risk (Build Plan §F).
- *Prevents:* long‑lived divergence, integration hell.
- *Verified:* branch‑age check warns/blocks on stale branches; `main` protection requires green CI.

**15.2 — Branch names are typed and reference work.** `feat/… , fix/… , chore/… , refactor/… , perf/… , test/… , adr/…` + issue/milestone id.
- *Why:* scannable history and automation.
- *Prevents:* mystery branches.
- *Verified:* a pre‑push/CI hook validates the branch‑name pattern.

**15.3 — `main` is protected.** Merge requires PR, green CI, and review (§18); force‑push and direct commits to `main` are forbidden.
- *Why:* the trunk is the release surface.
- *Prevents:* unreviewed or broken code shipping.
- *Verified:* branch‑protection settings; no direct‑push allowed.

---

## 16. Commit Conventions

**16.1 — Conventional Commits, imperative, scoped to a context.** `type(scope): subject` — types `feat|fix|refactor|perf|test|docs|build|ci|chore`; scope = bounded context/module; body references the WF/ADR/issue.
- *Why:* machine‑readable history enables changelogs and traceability.
- *Prevents:* opaque history, un‑releasable changelog.
- *Verified:* `commitlint` in CI rejects non‑conforming messages.

**16.2 — Commits are small, atomic, and green.** One logical change per commit; the build/tests pass at each commit on the branch tip.
- *Why:* reviewable diffs and clean bisects.
- *Prevents:* tangled changes, un‑bisectable regressions.
- *Verified:* review; CI on the tip; `git bisect`‑ability spot‑checked.

**16.3 — No secrets, no PII, no large binaries in history; commits are signed.** 
- *Why:* history is forever and public within the org.
- *Prevents:* leaked credentials/data, bloated repo, unattributable commits.
- *Verified:* `gitleaks` + file‑size hook + required commit signing.

---

## 17. Pull Request Checklist

Every PR description must confirm each item (a template enforces it; unchecked = not ready):

- [ ] **Linked** to an issue/WF/ADR; scope matches the branch type. *(Why: traceability. Prevents: scope creep. Verified: template + review.)*
- [ ] **Tests added** — unit + any touched WF end‑to‑end; a **regression fixture** for every fixed bug (O‑style). *(Prevents: silent regressions. Verified: coverage gate + review.)*
- [ ] **Domain‑core coverage ≥ 95%**, and every touched INV/CON rule has a named test. *(Verified: coverage + rule‑map gate.)*
- [ ] **Offline suite green** (network‑off). *(Prevents: hidden network deps. Verified: CI.)*
- [ ] **Perf budgets** checked if a hot path changed (benchmark attached). *(Verified: perf CI.)*
- [ ] **No new dependency** without approval/ADR; lockfiles updated; `cargo-deny`/audit clean. *(Verified: CI + review.)*
- [ ] **No PII/secrets in logs or config**; parameterized SQL only. *(Verified: scanners + review.)*
- [ ] **Ubiquitous language** used; events past‑tense; commands imperative. *(Verified: terminology linter.)*
- [ ] **Migrations** are forward‑only behind a backup gate; projections rebuild. *(Verified: migration test.)*
- [ ] **Frozen artifacts untouched** — or an ADR is included. *(Prevents: silent product drift. Verified: review + diff check on frozen folders.)*
- [ ] **Docs updated** for public APIs/decisions. *(Verified: doc build + review.)*

*Why this checklist exists:* it turns the constitution into a per‑change gate. *What it prevents:* the recurring failure modes above shipping unnoticed. *How verified:* the PR template is required; CI enforces the automatable items; review enforces the rest.

---

## 18. Code Review Checklist

At least **one** approving reviewer for any change; **two** for safety‑critical modules (Billing, Inventory, Compliance) and any migration. The reviewer verifies:

- [ ] **Domain purity** — no I/O, DB, time, or RNG in `/core`; dependencies injected. *(Prevents: non‑determinism, untestable code.)*
- [ ] **Validation in the core**, via value objects; every rule rejects with its code. *(Prevents: bypassed‑UI corruption.)*
- [ ] **Result‑based errors**, no `unwrap`/panic on production paths; rejection vs infra‑error correct. *(Prevents: crashes, swallowed failures.)*
- [ ] **Transactional integrity** — the four knots (stock, cash/register, udhar) commit atomically; idempotent by correlation. *(Prevents: partial settles, double‑charge — O‑1.)*
- [ ] **Offline‑safe** — no workflow network dependency; sync off the critical path. *(Prevents: link‑blocked care.)*
- [ ] **State discipline** — mutations go Command→Event→projection; no back‑door writes; projections rebuildable. *(Prevents: audit drift.)*
- [ ] **Naming & terminology** — canonical Ubiquitous Language; Customer≠Patient, Bill≠Invoice. *(Prevents: model corruption.)*
- [ ] **Security** — parameterized SQL, least‑privilege IPC, no PII/secret logs, accountable actor + role guard. *(Prevents: injection, breach, unattributable acts.)*
- [ ] **Tests are meaningful** — assert behaviour and rules, not implementation; scenario tests updated where relevant. *(Prevents: coverage theatre.)*
- [ ] **Faithful to frozen product** — no Domain/Workflow/Entity/IA/UX/terminology change without an ADR. *(Prevents: silent redesign.)*

*Why:* review is the human backstop to CI. *Prevents:* the judgement‑dependent failures tools can't catch. *Verified:* required‑reviewer settings; the checklist is a saved PR review template; safety‑critical paths require the second reviewer via CODEOWNERS.

---

## 19. Definition of Done

A change/module is **Done** only when **all** hold (extends Blueprint §12):

1. **Implemented** to the frozen spec; illegal states unrepresentable. *(Verified: architecture + type tests.)*
2. **Tested** — unit + integration + touched WF end‑to‑end green; domain‑core coverage ≥ 95%; every touched INV/CON rule has a named test. *(Verified: CI coverage + rule‑map.)*
3. **Workflow‑validated** — the relevant pharmacist scenario tests (O‑1…O‑18) pass. *(Verified: scenario suite.)*
4. **Offline‑validated** — full suite passes network‑off. *(Verified: CI.)*
5. **Performance‑validated** — budgets met on the reference PC. *(Verified: perf CI.)*
6. **Compliance‑validated** — defensible records produced as a by‑product, read‑only, retained; no INV/register/recall/MRP rule can be violated. *(Verified: compliance tests over the event store.)*
7. **Recoverable** — crash mid‑command leaves no partial state; projections replay byte‑identically. *(Verified: crash + replay tests.)*
8. **Regression‑free** — new fixtures added; full regression green. *(Verified: CI.)*
9. **Secure & private** — scanners clean; no PII/secrets; accountable actor enforced. *(Verified: CI + review.)*
10. **Documented & faithful** — public APIs/decisions documented; no frozen artifact changed without an ADR. *(Verified: doc build + review.)*

*Why:* Done means shippable, safe, and defensible — not "it runs on my machine." *Prevents:* half‑built workflows, hidden regressions, and product drift reaching a pharmacy. *Verified:* the DoD is encoded as the union of CI gates + the review template; a PR cannot merge with any gate red.

---

## 20. Layering & Dependency Rules

**20.1 — Dependencies point inward only; Repository Design §4/§21 is authoritative for structure.** Layer order: `contracts ← kernel ← core/<context>`; `adapters → kernel/contracts`; `app → all`; `ui → generated contracts`. No `core/*` crate depends on a database, filesystem, network, device, clock, or RNG.
- *Why:* Clean Architecture keeps the domain pure and testable (ADR‑003/011).
- *Prevents:* circular references, architecture erosion, untestable code.
- *Verified:* `tests/architecture` asserts the crate graph is acyclic and inward‑only; `cargo-deny` forbids cross‑context and forbidden dependencies.

**20.2 — Cross‑context communication is events‑only; no context imports or reads another context's tables.** Contexts exchange facts on the kernel bus using `core/contracts` types; read‑side modules build their own projections from consumed events.
- *Why:* preserves modular seams and acyclicity (Repository Design §21.3/§21.10).
- *Prevents:* hidden coupling, cascading breakage.
- *Verified:* architecture test + the cross‑context table‑access lint (§21).

---

## 21. Database Access Rules

**21.1 — All persistence goes through `adapters/persistence` behind the `EventStore`/repository ports; no `core/*` crate opens a connection or issues SQL.** (Consolidates §13.2.)
- *Why:* keeps the core pure (ADR‑003) and the store swappable (ADR‑005).
- *Prevents:* infrastructure leaking into the domain.
- *Verified:* architecture test bans DB crates in `core/*`.

**21.2 — SQL is parameterized; each context writes only its own namespaced tables and never `SELECT`s another context's tables; reads come from projections, writes only from a projector.** (Consolidates §10.2.)
- *Why:* injection safety and boundary integrity over the shared SQLite file (Repository Design §21.10).
- *Prevents:* SQL injection, cross‑context coupling, back‑door writes.
- *Verified:* SQL‑concat lint; per‑context table‑namespace lint + review.

**21.3 — SQLite runs in WAL with `synchronous=NORMAL`; schema migrations are forward‑only behind a verified backup.**
- *Why:* crash durability on modest hardware (ADR‑005/023).
- *Prevents:* corruption on power loss; unsafe migrations.
- *Verified:* startup config assertion; migration test gate.

---

## 22. Transaction Rules

**22.1 — One command = one transaction (event append + projection update + outbox enqueue), all‑or‑nothing.** API Contract §9 is authoritative.
- *Why:* a system of record must never partially apply (PB‑4).
- *Prevents:* partial writes, torn state.
- *Verified:* integration test asserts atomic commit; crash test asserts no partial state.

**22.2 — The four knots (stock, cash/register, udhar) settle atomically or not at all; derived reactions are outside the boundary and idempotent.**
- *Why:* the bill ties four knots together (Ch16, O‑1).
- *Prevents:* double‑charge, unrecorded stock, drifted udhar.
- *Verified:* the settle scenario test (O‑1) + crash‑at‑each‑step test.

---

## 23. Concurrency Rules

**23.1 — Single‑writer per aggregate with optimistic concurrency (`expectedSeq`); no shared mutable global state.** ADR‑014 and API Contract §8 are authoritative (complements §6.2, §13.3).
- *Why:* makes conflicts rare and deterministic across offline terminals.
- *Prevents:* lost updates, races, double‑settle.
- *Verified:* concurrency test (conflicting `expectedSeq` → `AGGREGATE_CONFLICT`); clippy ban on service statics.

**23.2 — Quantities are folds over events, not overwritten scalars; merges are union/fold, with LWW only for trivial fields.**
- *Why:* concurrent decrements must both count (ADR‑014).
- *Prevents:* silent stock/money loss on merge.
- *Verified:* property‑based merge test.

---

## 24. Event Handling Standards

**24.1 — Events are past‑tense, immutable facts; the append‑only log is never rewritten; corrections are compensating events.** (Extends §2.3, §13.) ADR‑007 is authoritative.
- *Why:* carefulness leaves a receipt (PB‑3).
- *Prevents:* audit corruption, lost history.
- *Verified:* insert‑only trigger + architecture test (event types in `contracts`, past‑tense naming).

**24.2 — Handlers are idempotent; ordering is per‑aggregate `seq` + global `hlc`; schemas evolve via versioned upcasters, never in‑place.** API Contract §6/§10 and ADR‑010 are authoritative.
- *Why:* at‑least‑once delivery and long‑lived logs (ADR‑006/009).
- *Prevents:* duplicate effects, unreadable old events.
- *Verified:* idempotency test; replay test exercises every upcaster.

---

## 25. Memory Management

**25.1 — Large artifacts are streamed in bounded chunks, not buffered whole; OCR images and exports never load fully into memory.**
- *Why:* the reference PC has 4 GB; OCR/report inputs can be large.
- *Prevents:* out‑of‑memory on modest hardware.
- *Verified:* a memory‑ceiling test on the reference profile.

**25.2 — No unbounded in‑memory caches or projections; event‑replay memory is bounded by snapshots; caches declare a maximum size.**
- *Why:* projections and replay must scale with years of data (ADR‑006).
- *Prevents:* memory growth to OOM over time.
- *Verified:* replay‑memory test asserts the snapshot bound.

**25.3 — Resources are released deterministically (RAII); long‑running workers leak nothing across a trading day.**
- *Why:* the app runs all day without restart.
- *Prevents:* slow leaks degrading the counter.
- *Verified:* a day‑long soak test.

---

## 26. Testing Standards

**26.1 — The test taxonomy is fixed (Module‑Index C‑4 / Blueprint §10, authoritative):** unit, integration, workflow, scenario (O‑1…O‑18), crash, offline, recovery, performance, compliance, regression — homed per Repository Design §12.
- *Why:* safety and integrity must be tested hardest.
- *Prevents:* coverage theatre, untested rules.
- *Verified:* CI runs all suites; `tests/architecture` checks the layout.

**26.2 — Domain‑core coverage ≥ 95%; every INV/CON rule maps to a named test; every fixed defect adds a permanent regression fixture; the full suite runs network‑off.**
- *Why:* rules rot without tests; regressions must not recur (O‑1…O‑18).
- *Prevents:* silent regressions, offline breakage.
- *Verified:* coverage gate + rule‑map gate + network‑off CI.

---

## 27. Secrets Management

**27.1 — Secrets live only in the OS keychain (ADR‑022); never in config, code, logs, or git history.** (Promotes §7.2/§10.3 to a named standard.)
- *Why:* a device holding health/financial tokens must not leak them.
- *Prevents:* credential leakage.
- *Verified:* `gitleaks` + secret scan of config + PII/secret log‑canary test.

**27.2 — Secrets are rotatable without a rebuild; access is least‑privilege and attributable to an actor.**
- *Why:* compromise must be recoverable (DC‑11).
- *Prevents:* hard‑coded, unrotatable credentials.
- *Verified:* a rotation test; role‑guard tests.

---

## 28. Release & Versioning Strategy

**28.1 — Every release is a signed installer built from `main` with auto‑update; `main` is always installer‑buildable.** Build Plan M0/M10 is authoritative.
- *Why:* deployable at every milestone.
- *Prevents:* an unreleasable trunk, unsigned artifacts.
- *Verified:* CI builds and signs the installer on `main`.

**28.2 — The application is SemVer'd; contract and event schemas evolve additively with upcasters; breaking changes require an ADR and a major bump.** API Contract §10 and ADR‑010 are authoritative.
- *Why:* long‑lived data and a stable UI↔core surface.
- *Prevents:* contract drift, unreadable history.
- *Verified:* contract‑drift test; upcaster replay test.

---

## 29. Feature Flag Standards

**29.1 — Optional capabilities are gated by configuration (`adapters/config`) and Cargo features — never an external flag service.** Repository Design §19 and offline‑first (ADR‑001) are authoritative.
- *Why:* the shop must run offline with deterministic behaviour.
- *Prevents:* runtime dependence on a remote flag source.
- *Verified:* network‑off suite; a disabled capability behaves identically to its absence (test).

---

## Appendix — Automated enforcement summary (the teeth)

| Concern | Primary enforcer |
|---|---|
| Format/lint | `rustfmt`, `clippy -D warnings`, `prettier`, `eslint --max-warnings=0` |
| Domain purity & boundaries | `cargo-deny` + `tests/architecture.rs` (crate‑graph, no cross‑context, no forbidden deps, no `now()`/`Uuid::new` in core) |
| Panics/unwrap | `clippy::unwrap_used/expect_used/panic` denied off‑test |
| Terminology | repo terminology linter (deny‑words + require‑canonical) |
| Rules coverage | INV/CON rule‑id ↔ test‑name map gate |
| Offline | full suite executed network‑off in CI |
| Perf | benchmark thresholds on the 4 GB reference profile |
| Security | Tauri capability manifest review, SQL‑concat lint, `gitleaks`, `cargo-deny`, `npm/osv audit`, PII log‑canary test |
| Commits/branches | `commitlint`, branch‑name hook, signed‑commit + branch protection |
| Coverage/DoD | coverage gate + required PR template + CODEOWNERS second reviewer for safety‑critical paths |
| Layering & transactions | `tests/architecture` (acyclic/inward) + integration atomic‑commit + crash tests |
| Concurrency | optimistic‑concurrency test (`AGGREGATE_CONFLICT`) + property‑based merge test |
| Event handling | insert‑only trigger + replay test exercising every upcaster |
| Memory | memory‑ceiling + day‑long soak test on the 4 GB reference profile |
| Database access | SQL‑concat lint + per‑context table‑namespace lint |
| Secrets & release | `gitleaks` + secret/config scan; signed‑installer CI + contract‑drift test |
| Feature flags | network‑off suite + disabled‑capability equivalence test |

*If a standard in this manual is not represented by a row here or a named review‑checklist item, it is a gap to be closed — a standard without an enforcer is only a wish.*

---

## Consistency Verification

- **Coding, Naming, DI, Error, Logging, Validation, Security, Performance, Offline, State, Documentation, Git/Branch/Commit/PR/Review, DoD (§1–§19)** — unchanged; each carries a Why/Prevents/Verified triad and an appendix enforcer.
- **Folder conventions (§3)** — now match the frozen Repository Design Specification (contracts crate, `EventStore` trait‑vs‑impl, full folder set); **no contradiction with Repository Design or Technical Architecture.**
- **Layering & Dependency (§20)** — consistent with Repository Design §4/§21 and ADR‑003/011; inward‑only and acyclic.
- **Database Access, Transaction, Concurrency, Event Handling (§21–§24)** — consistent with API Contract §6/§8/§9 and ADR‑006/007/009/010/014; consolidate §10.2/§13.2 and extend §2.3/§13 without duplicating them.
- **Memory (§25)** — complements Performance (§11); no conflict.
- **Testing (§26)** — single taxonomy shared with the DoD (§19), Module‑Index C‑4, and Blueprint §10; no duplication.
- **Secrets (§27)** — single source of secret rules, consistent with Security (§10), Configuration (§7), ADR‑022.
- **Release & Versioning (§28)** — consistent with Build Plan M0/M10, API Contract §10, ADR‑010; Git standards (§15–§16) unchanged.
- **Feature Flags (§29)** — consistent with Repository Design §19 and Offline‑first (§12, ADR‑001).
- **Cross‑references —** every referenced artifact is unmodified by this document; all 31 standard areas are covered by a named section or an explicit cross‑reference.

Verification result: **consistent** — all 31 areas covered, every standard measurable and enforceable; no conflicting standards, no duplicated guidance, no ambiguous requirements, no broken references, and no contradiction with Repository Design or Technical Architecture.

---

*End of Manual. This is the engineering constitution of RxPharma. Consistency is enforced by tools and review, not memory; when a rule and a shortcut conflict, the rule wins; when the product resists, raise an ADR — never redesign.*
