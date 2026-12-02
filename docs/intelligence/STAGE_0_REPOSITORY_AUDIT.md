# Stage 0 — RxPharma Repository Audit

**Status:** Complete (source inspection only; runtime validation remains pending)  
**Audit date:** 2026-12-03  
**Audited repository:** `IMitesh185/RxPharma`  
**Base branch:** `main`  
**Base commit:** `19356b232984b4b38cb121235b77f8748fb354f5`  
**Audit branch:** `feature/deterministic-command-pipeline-stage-0-audit`  
**Scope:** Existing implementation relevant to the proposed deterministic command pipeline. No production code, database schema, or existing workflow was changed in this stage.

**Roadmap alignment:** The master engineering context on the audited baseline records its earlier intelligence Stage 1 and Stage 2 as complete, with **Stage 3 — Pharmacist Intent Catalogue** next. This Stage 0 is a fresh source verification for the newly scoped deterministic command-pipeline work; it does not invalidate or restart those earlier completed stages. The implementation stages below are the work breakdown for this pipeline and should be mapped onto the existing roadmap rather than treated as a competing roadmap.

## 1. Executive finding

RxPharma already contains most of the foundations needed for a deterministic command pipeline:

- A typed command/query boundary and separate command/query buses.
- A backend-owned business-rule boundary.
- An event-sourced SQLite persistence model with idempotent command dispatch.
- Deterministic medicine parsing, catalogue matching, and batch interpretation.
- A voice transcript relay from paired phone to shop PC.
- A pharmacist confirmation step before a spoken medicine request becomes a sale line.
- Existing customer, household, Udhaar, billing, inventory, and recall capabilities.

**The missing piece is not another parser or another database.** It is a single, explicit orchestration layer that converts a text utterance into a typed interpretation, resolves references and follow-up context, validates an approved intent, and routes it to existing queries or commands without bypassing their business rules.

The proposed layer should initially be a thin application service over existing contexts. It must not replace CQRS, the event store, domain handlers, or the existing counter UI.

## 2. Repository baseline and evidence

The audit used the GitHub `main` snapshot at the base commit above. The recursive tree contains 504 tracked files. The runtime implementation is under `app/`; the repository's engineering context identifies historical/export folders as non-runtime material.

Relevant verified source files:

| Area | Files | Finding |
|---|---|---|
| Contracts | `app/backend/rxpharma/contracts/envelopes.py` | Typed `Command`, `Query`, `CommandResult`, `QueryResult`, and `Rejection` envelopes already exist |
| Execution | `app/backend/rxpharma/kernel/buses.py` | CommandBus and QueryBus are already the application execution boundary |
| Persistence | `kernel/db.py`, `kernel/event_store.py` | SQLite WAL, SQLAlchemy, event store and projections already exist |
| Composition | `app/backend/rxpharma/api/__init__.py` | Domain contexts and adapters are wired at the composition root |
| Medicine parsing | `contexts/inventory/spoken.py` | Deterministic transcript parser handles medicine names, quantity, units, number words and batch references |
| Medicine identity | `contexts/inventory/identity.py` | Canonical identity and strength/form/pack normalization |
| Candidate retrieval | `contexts/inventory/name_index.py` | Indexed candidate generation with deterministic scoring |
| Voice outcomes | `contexts/voice/__init__.py` | Voice outcome command and aggregate metrics |
| Phone relay | `kernel/voice_inbox.py`, `api/voice_api.py` | Short-lived, bounded, deduplicated transcript inbox; phone cannot consume PC queue |
| Counter input | `frontend/src/components/RequestLine.tsx` | Text and voice converge on medicine interpretation; spoken suggestions await confirmation |
| Speech hook | `frontend/src/hooks/useSpeech.ts` | Browser SpeechRecognition abstraction; typed fallback remains |
| Counter UI | `frontend/src/screens/Counter.tsx` | Counter owns UI orchestration and a small fixed command handler |
| Customer | `contexts/customer/__init__.py`, `customer/udhar.py`, `customer/projectors.py` | Customer, household, customer search, purchase recall, receivables and Udhaar capabilities exist |
| Billing | `contexts/billing/handlers.py`, `billing/projectors.py` | Sale lifecycle, line changes, customer association, settlement and related queries exist |

The repository also contains focused tests including `test_spoken_counter.py`, `test_spoken_indic.py`, `test_name_index.py`, `test_voice_relay.py`, `test_voice_metrics.py`, `test_recall_customers.py`, `test_pharmacy_workflows_e2e.py`, `test_idempotency.py`, and `test_concurrent_commands.py`.

**Verification boundary:** this was a GitHub source audit. The test suite was not executed, the Windows desktop application was not launched, the microphone was not exercised, and no live shop database was opened or inspected. Test-file existence is not evidence that tests currently pass.

## 3. Existing request path

### 3.1 Current spoken medicine request

The existing sales path is effectively:

```text
Microphone / typed input
  -> useSpeech (browser SpeechRecognition) or keyboard input
  -> RequestLine
  -> Counter's optional onCommand callback
  -> inventory.interpretSpoken query
  -> medicine candidates + quantity/unit/batch plan
  -> pharmacist reviews / chooses / confirms
  -> existing Counter callback invokes existing billing commands
  -> voice.recordOutcome records the spoken interaction outcome
```

The paired-phone path adds a short-lived relay:

```text
Paired phone STT
  -> POST /voice/heard
  -> VoiceInbox (TTL, queue bound, deduplication, per-device rate limit)
  -> shop PC GET /voice/next
  -> RequestLine
  -> same interpretation and confirmation path
```

The relay carries text and alternatives, not raw audio. The inbox is intentionally in-memory and expires old unconsumed utterances.

### 3.2 Existing deterministic medicine interpreter

`inventory.spoken` already parses English and supported Indic number words, quantities, sale units, and batch references. It searches only the shop's catalogue and held stock. Ambiguous product matches remain choices; multiple saleable batches require explicit batch choice. Out-of-stock items are not treated as available for sale.

This is a useful domain-specific interpreter and should remain the authority for medicine-line interpretation. The new pipeline should call it, not fork its parsing rules.

### 3.3 Current limitation

The existing counter has a small fixed English command set (documented in `docs/intelligence/VOICE_CAPTURE_ARCHITECTURE.md`) and a separate medicine interpretation path. That is not yet a general intent catalogue or a reusable multi-turn command orchestrator.

The current path is screen-led: `RequestLine` calls the optional `onCommand` callback before the medicine query. That makes the Counter a current orchestration location, but it is not a suitable long-term home for domain interpretation and policy.

## 4. Existing capabilities to reuse

The pipeline should discover and invoke existing public context capabilities through the buses. It should not query foreign context tables or manipulate aggregates itself.

### Inventory and medicine

- `inventory.interpretSpoken`
- `inventory.matchSpokenBatch`
- `inventory.getProduct`
- `inventory.getBatch`
- `inventory.findSaleableBatch`
- `inventory.resolveProduct`

The exact set of registered inventory handlers/queries must be enumerated from source during Stage 1 before any routing table is finalized.

### Customer and household

The customer context registers customer get/list/search, household search/details, purchase recall, repeat previews, receivables, family details, and credit review queries. It also registers customer upsert, household membership, Udhaar extension/record/settlement/write-off/reminder, and credit approval commands.

### Billing and other domains

Billing already owns sale and line operations, customer association, discounts, settlement, returns and sale read models. The exact registered names and payload contracts must be confirmed from each handler and contract before a natural-language intent is mapped to them.

**Important:** names in this audit are illustrative capability references, not an approved intent catalogue. No new command names or payloads should be invented from UI labels.

## 5. Architectural constraints for the new layer

1. **One input boundary:** typed text, desktop speech transcripts, and paired-phone transcripts should enter the same application-level interpretation path.
2. **No direct SQL from language:** interpretation may use registered read queries; it must never construct SQL or write database rows.
3. **Existing buses remain authoritative:** all business reads and writes go through existing QueryBus/CommandBus capabilities.
4. **No duplicate domain rules:** FEFO, MRP, schedule/H1, stock, batch, customer-credit, and settlement rules remain in their owning domain handlers.
5. **Explicit confirmation:** speech recognition or intent matching alone must never add a sale line, extend Udhaar, settle a balance, or commit another consequential write.
6. **Ambiguity is a first-class outcome:** return clarification/choice requirements rather than guessing customer, medicine, batch, quantity, or financial action.
7. **Conversation state is not business state:** ephemeral follow-up context must be separate from event-sourced customer, sale, inventory, and Udhaar records.
8. **Bounded and expiring state:** station-scoped state needs TTL, limits, and deterministic reset/expiry behavior.
9. **Idempotent execution:** a confirmed write must use a fresh stable correlation key and existing command idempotency; retries must not duplicate effects.
10. **Offline-first:** no mandatory cloud LLM, network dependency, model download, or external database.
11. **Privacy:** do not silently transmit audio or customer details to a third party.
12. **Backward compatibility:** existing typed workflows, current voice path, phone relay, and current API contracts must continue to work during incremental rollout.

## 6. Gaps and risks

| Gap / risk | Why it matters | Stage |
|---|---|---|
| No unified intent contract | UI-specific command handling and medicine interpretation are separate paths | 1 |
| No authoritative intent-to-capability registry | Prevents safe, reviewable routing and makes unsupported actions difficult to reject consistently | 1 |
| No common structured interpretation result | Clarification, ambiguity, missing slots and confirmation policy need a stable response shape | 1 |
| No general follow-up state model | "two more", "that customer", and "the second one" need explicit, expiring references | 2 |
| Counter UI currently owns command callback | Domain orchestration should move behind a reusable backend service without breaking UI | 3 |
| Existing voice language selector is not wired in the current UI path | Speech hook supports language values but current documented component flow defaults to English | Separate UX decision; not a blocker for text pipeline |
| Browser SpeechRecognition engine availability/offline behavior varies | STT is a replaceable input adapter, not part of deterministic command semantics | Separate capture/STT stage |
| Runtime tests not run in this audit | Source review cannot prove integration behavior or Windows packaging | Before merge/release |
| Existing engineering context contains historical working-tree caveat | GitHub audit sees committed snapshot only; local uncommitted files cannot be inferred | Confirm with user before implementation |

## 7. Recommended implementation sequence

### Stage 0 — Repository audit
**Complete.** This document records the source baseline, existing capabilities, trust boundaries, and constraints. No runtime code changed.

### Pipeline Stage 1 — Intent contracts and capability inventory (aligns with the existing Stage 3 intent-catalogue milestone)
Deliverables:
- Enumerate every relevant registered command/query and its exact input/output contract.
- Define a finite intent catalogue with required slots, optional slots, read/write classification, confirmation policy, and allowed capability mapping.
- Define typed interpretation outcomes: understood, needs-slot, ambiguous, unsupported, expired-context, and rejected.
- Add contract tests only; do not execute business commands from free-form text.

Exit criteria: every proposed intent maps to an existing, inspected capability or is explicitly marked unsupported. No new domain behavior is introduced.

### Stage 2 — Deterministic interpretation and entity resolution
Deliverables:
- Normalize utterances and parse intent/slots deterministically.
- Reuse `inventory.interpretSpoken` for medicine requests.
- Reuse existing customer and household search queries for identity resolution.
- Return candidate lists and clarification requests; never silently pick among ambiguous customers or medicines.

Exit criteria: deterministic fixture tests cover supported language patterns, ambiguous entities, malformed inputs, and safe misses.

### Stage 3 — Conversation state and follow-up resolution
Deliverables:
- Station-scoped, bounded, expiring state.
- Store references to prior candidate sets and pending clarification only; do not store authoritative business state.
- Deterministic handling of ordinal references and follow-up quantity changes.
- Reset on completion, cancellation, timeout, station change, or conflicting new request.

Exit criteria: tests prove no cross-station leakage, no stale-context execution, and safe behavior after restart.

### Stage 4 — Validated execution adapter
Deliverables:
- Convert a confirmed, validated interpretation into an existing Query or Command.
- Require explicit confirmation for consequential writes.
- Reuse existing correlation/idempotency and error envelopes.
- Keep all domain validation in existing handlers.

Exit criteria: replay/retry tests show no duplicate writes; invalid, ambiguous, and unconfirmed actions produce no business events.

### Stage 5 — UI and voice convergence
Deliverables:
- Route typed and speech text through the same interpretation endpoint/service.
- Keep current transcript preview and pharmacist confirmation UI.
- Preserve phone relay and typed fallback.
- Introduce no mandatory change to STT engine in this stage.

Exit criteria: typed, desktop voice, and phone transcript inputs yield equivalent interpretation outcomes for the same text.

### Stage 6 — Regression, performance and deployment verification
Deliverables:
- Full backend and frontend tests.
- Windows Electron runtime checks, including voice permission and device lifecycle.
- Representative low-resource measurements.
- Migration/upgrade and offline behavior verification.

Exit criteria: no regression in existing pharmacy workflows and measured performance within agreed target-hardware budgets.

## 8. Explicit non-goals

- Replacing the existing event store, CQRS buses, SQLite database, or domain contexts.
- Building a second medicine catalogue or parser.
- Direct SQL generated from speech or language models.
- Autonomous execution of billing, Udhaar, settlement, substitution, or regulated workflows.
- Adding an LLM, vector database, RAG, cloud speech service, wake-word engine, or VAD as part of this deterministic pipeline.
- Rewriting the React counter or replacing the POS.
- Treating a transcript as authorization.

## 9. Stage 0 acceptance checklist

- [x] Confirm repository, default branch and audited commit.
- [x] Identify runtime root and core technology boundaries from repository documentation.
- [x] Inspect command/query envelopes and buses.
- [x] Inspect SQLite/event-store composition.
- [x] Inspect existing medicine interpreter and name index.
- [x] Inspect voice inbox, API relay, frontend speech hook and request line.
- [x] Inspect customer/Udhar and billing context entry points.
- [x] Identify relevant existing regression test files.
- [x] Record constraints, gaps, risks and staged implementation plan.
- [x] Make no runtime code or database changes.
- [ ] Run the backend/frontend test suites locally (not possible through source-only GitHub audit).
- [ ] Confirm whether local uncommitted changes exist on the user's Windows working copy.

## 10. Handoff to Stage 1

Pipeline Stage 1 should begin by building a **capability inventory**, not by creating the command router immediately. Inspect context registration functions and handler/query classes, then inspect the corresponding Pydantic contracts and frontend payloads. Produce a traceable matrix:

`intent -> required slots -> resolver/query -> confirmation policy -> existing command/query -> response contract -> tests`

Do not implement an intent until every link in that chain is source-verified.

**Decision:** proceed with a thin deterministic orchestration service over the existing backend buses. Preserve the current medicine interpreter and existing domain handlers as the source of truth.
