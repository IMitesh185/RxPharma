# RxPharma — Engineering Build Plan & Delivery Roadmap

**Phase 11 · From an empty repository to v1.0**

**Status:** Canonical delivery plan. This document sequences the **implementation** of the frozen [Technical Architecture & Engineering Blueprint](RxPharma%20-%20Technical%20Architecture%20&%20Engineering%20Blueprint.md). It decides **order, not design**. Nothing here redesigns the product or the architecture; where either resists, the answer is an ADR, never a change.

**Scope discipline:** implementation sequencing only. No product decisions. Module names, events, entities (E*), workflows (WF‑*), rules (INV/CON/POL‑*), and workspaces (W1…W11, U1…U3) are used exactly as the frozen artifacts define them.

**Estimation convention:** complexity is expressed as **T‑shirt size (S/M/L/XL)** plus the drivers that make it large. **No time or calendar estimates are given** — sizing communicates relative effort and risk, sequencing communicates order.

---

## A. How this plan is sequenced

Six rules govern the order below. They are the acceptance test for the sequence itself.

1. **Every milestone leaves a deployable app.** A signed installer builds from `main` at each milestone exit; the app launches, serves its shipped workspaces, and recovers from a crash. "Deployable" is defined in §C.
2. **No partially‑implemented workflow ever ships.** A workflow (WF‑*) is **all‑or‑nothing within a single milestone**. If a milestone cannot finish a WF end‑to‑end, that WF moves to the next milestone whole — it is never split.
3. **Risk and learning are front‑loaded.** The walking skeleton (M0) exercises every architectural seam early; the Counter (M1) — the highest‑value, most‑scrutinised surface — is built second so the event‑sourced settle, idempotency, and park/resume are proven while the codebase is small.
4. **Hardware and OCR risk are isolated behind ports and spiked before they are depended upon.** A device‑matrix or OCR‑accuracy surprise can never block a workflow milestone because the port + stub exists from M0 and each real adapter lands with a dedicated hardening gate.
5. **Cross‑cutting layers grow, they are not half‑built.** The Standing Awareness projection and the test/CI harness expand as new event publishers come online. These are **derived layers and infrastructure, not workflows**, so incremental growth does not violate rule 2.
6. **Deferred value is genuinely deferrable.** Anything the single‑PC shop does not need to trade safely (sync, multi‑terminal) is sequenced last and changes no earlier behaviour.

---

## B. Module & port inventory (what gets built, once)

Built to the Blueprint's boundaries; each is introduced in exactly one milestone and only extended thereafter.

| Module (Blueprint §2/§8) | First built | Completed |
|---|---|---|
| Domain core + event store + command/query bus (infrastructure) | M0 | M0 |
| Billing & Dispense | M1 | M1 |
| Search (U1/U2) | M1 (U1) | M2 (U2) |
| Inventory & Batch | M2 | M3 |
| Receiving | M2 | M2 |
| Compliance & Readiness | M3 (register/readiness) | M4 |
| Payments (distributor) | M5 | M5 |
| Distributor & Procurement | M5 | M5 |
| Customer & Udhar | M1 (settle target) | M7 |
| Reporting | M8 | M8 |
| Notifications / Standing Awareness | M1 (minimal) | M7 |
| **Ports:** Barcode · OCR · Printer · Cold‑chain · Robot‑arm(no‑op) · WhatsApp | M0 (stubs) | per real adapter below |

**Real hardware/edge adapters land here:** Bill printer + HID barcode → **M1**; Label printer + camera decode + OCR → **M2**; Cold‑chain sensor → **M3**; WhatsApp courier → **M7**; Sync relay → **M9**.

---

## C. Standing definitions (apply to every milestone)

- **Deployable** = builds a signed installer from `main`; cold‑starts < 3 s; runs fully **offline**; survives process‑kill mid‑command with no partial state (WAL + idempotency); all shipped projections rebuild byte‑identically from `event_store`.
- **Whole workflow** = every WF the milestone claims passes an **end‑to‑end** test through the real command/query bus, and its E‑library transitions fire in order.
- **Done** = the Blueprint §12 Definition of Done, all eight points, for every module the milestone completes.
- **Quality gates (every milestone):** domain‑core coverage ≥ 95% line+branch; every INV/CON rule touched has a named test; the offline suite runs network‑off in CI; the crash/replay harness is green; perf budgets (Blueprint §10) hold on the 4 GB Windows reference PC.

---

## D. Dependency graph

```mermaid
flowchart LR
    M0["M0 · Walking Skeleton"] --> M1["M1 · The Counter (W2, U1, U3)"]
    M0 --> M2
    M1 --> M2["M2 · Receiving & Inventory (W3, U2)"]
    M2 --> M3["M3 · Open/Close/Cash/Cold‑chain (W1, W10)"]
    M2 --> M4["M4 · Compliance & Readiness (W9)"]
    M3 --> M4
    M2 --> M5["M5 · Procurement & Payments (W4, W5)"]
    M2 --> M6["M6 · Expiry & Returns (W6)"]
    M1 --> M7["M7 · Udhar & Delivery (W7, W8)"]
    M3 --> M7
    M4 --> M8["M8 · Standing Back & Reporting (W11)"]
    M5 --> M8
    M6 --> M8
    M7 --> M8
    M8 --> M9["M9 · Sync & Multi‑terminal (optional)"]
    M8 --> M10["M10 · Release Hardening → v1.0"]
    M9 --> M10
```

Critical path to a **usable shop**: **M0 → M1 → M2 → M3 → M4**. Everything after M4 adds breadth on a safe spine.

---

## E. Milestone summary

| ID | Milestone | Delivers (workspaces) | Size |
|---|---|---|---|
| **M0** | Walking Skeleton & Foundations | — (infrastructure) | L |
| **M1** | The Counter | W2 + U1 + U3 | XL |
| **M2** | Receiving & Inventory | W3 + U2 | XL |
| **M3** | Opening / Closing / Cash / Cold‑chain | W1 + W10 | L |
| **M4** | Compliance & Readiness | W9 | L |
| **M5** | Procurement & Payments | W4 + W5 | L |
| **M6** | Expiry & Returns | W6 | M |
| **M7** | Customer Credit (Udhar) & Home Delivery | W7 + W8 | L |
| **M8** | Standing Back & Reporting | W11 | M |
| **M9** | Sync & Multi‑terminal (optional) | — (backup/second counter) | L |
| **M10** | Release Hardening → v1.0 | — (whole product) | M |

---

## MILESTONE 0 — Walking Skeleton & Foundations

**Goal.** Prove every architectural seam end‑to‑end with one trivial command, and make the repo shippable — so no later milestone is surprised by the plumbing.

**Modules built.** Domain‑core scaffolding; `event_store` (append‑only + immutability trigger + checksum); projection framework + checkpoints; command/query bus with the idempotency `command_log`; HLC + `wall_time`; **all HAL ports as trait definitions with stub adapters** (Barcode, OCR, Printer, Cold‑chain, Robot‑arm no‑op, WhatsApp); Administration seed (users/accountable pharmacist, device registry); backup/restore + startup integrity check; the frozen design‑system ported to typed components (shell, rail, topbar, router, overlays).

**Dependencies.** Empty repository only.

**Deliverables.** Repo with CI (build, lint, test, coverage, network‑off suite, package); Tauri shell that boots the frozen UI shell; SQLite schema for `event_store`, projections, `outbox`, `sync_state`, `command_log`; one reference command (`admin.ping` → appends an event → projects → returns) demonstrating UI→bus→domain→event→projection→UI; crash‑recovery harness (kill‑at‑step); signed installer job; ADR log wired in.

**Acceptance criteria.** The reference command round‑trips through all layers; killing the process mid‑command leaves either zero or one committed event (never partial) and a retry with the same `correlation` is de‑duplicated; dropping a projection and replaying reproduces it byte‑identically; installer builds and the app cold‑starts offline.

**Risks.** Tauri↔Rust IPC ergonomics; SQLite WAL tuning on Windows; event‑store immutability enforcement. *Mitigation:* spike IPC + WAL in the first week of M0; enforce immutability by trigger **and** repository type (no update path compiled).

**Estimated complexity.** **L** — breadth of seams, but each seam is shallow.

**Required testing.** Unit (event store, idempotency, HLC); integration (append→project→query); crash/replay; offline boot; packaging smoke.

**Exit criteria.** Deployable per §C with only the reference command; CI enforces the §C quality gates from this point on; every port has a stub the later milestones can rely on.

---

## MILESTONE 1 — The Counter (W2) · Find‑Anything (U1) · Park/Resume (U3)

**Goal.** A safe, usable till: identify → clear → select batch (FEFO) → counsel → record → settle, with the atomic four knots, from day one.

**Modules built.** **Billing & Dispense** (E17 Dispense, E18 Sale, E20 Scheduled Register Entry, Sale Line); **Search** U1 (name/molecule/**brand↔salt** resolve — proposal only); **Notifications** minimal (Standing Awareness projection scaffold, quiet); **Customer & Udhar** as a **settle target only** (udhar balance moves on `SaleSettled{udhar}` — the module is completed later in M7). Real adapters: **Bill printer (ESC/POS)** and **HID barcode**.

**Workflows completed (whole).** WF‑25, 26, 27, 28, 29, 30, 31, 33 (the Counter set), including park/resume as the concurrency behaviour of W2.

**Dependencies.** M0 (bus, event store, ports).

**Deliverables.** Commands `sale.start/addLine/proposeSubstitute/confirmSubstitute/selectBatch/counsel/park/resume/settle{cash|upi|udhar}/void`; queries `sale.getActive/getParked`, `search.resolve`; `sales`/`sale_lines`/`scheduled_register`/`credit_entries` projections; FEFO batch selection; price‑≤‑MRP enforcement (INV‑14); scheduled‑register open/close (INV‑1/2); bill printing (queued, re‑printable); the W2 screen wired to live state.

**Acceptance criteria.** The **four‑knots settle** commits stock↓ + sale + register(if scheduled) + udhar in **one transaction** or none; a scheduled sale cannot settle without a register entry; price cannot exceed batch MRP; an un‑stocked brand (e.g. Crocin) **proposes** a same‑salt equivalent and never auto‑swaps; a cart survives a mid‑settle crash and resumes exactly; the Correction‑Board scenarios **O‑1** (settle persists) and **O‑6** (brand→salt) pass as executable tests.

**Risks.** Transaction boundary correctness (double‑settle); ESC/POS printer variety; substitution proposal correctness. *Mitigation:* idempotent settle keyed by `correlation`; printer behind the port with a queue so a bad printer never blocks a sale; substitution unit‑tested against INV‑17 equivalence.

**Estimated complexity.** **XL** — the safety‑critical heart, event‑sourced settle, first real hardware.

**Required testing.** Unit (FEFO, MRP cap, register requirement, substitution equivalence); integration (atomic settle, projection rebuild); workflow (WF‑25…33 end‑to‑end); pharmacist‑scenario (O‑1, O‑6); crash (kill at each spine step); offline (cash/udhar with network off); performance (`settle` p95 < 200 ms, `search.resolve` p95 < 100 ms); printer device smoke.

**Exit criteria.** Deployable app that can safely serve a customer end‑to‑end offline; all Counter WFs whole; quality gates green.

---

## MILESTONE 2 — Receiving & Inventory (W3) · Where‑Did‑This‑Come‑From (U2)

**Goal.** Stock truth enters correctly and every unit is traceable to its origin invoice.

**Modules built.** **Receiving** (E08 Invoice, E09 Goods Receipt, E10 Discrepancy, Invoice Line); **Inventory & Batch** (E03 BatchLot, E04 Inventory Holding, Shelf Location — expiry lifecycle scaffolding; recall/cold‑chain deferred to M3/M4); **Search** U2 (provenance pivot). Real adapters: **OCR** (invoice import), **camera barcode decode**, **label printer (TSPL/ZPL)**.

**Workflows completed (whole).** WF‑10, 11, 12, 13, 14, 15, 16 (receive → verify → discrepancy → batch → label → place, FEFO).

**Dependencies.** M0; M1 (Search index, product/batch references used by the Counter).

**Deliverables.** Commands `receiving.importInvoice/openReceipt/verifyLine/raiseDiscrepancy/expectCreditNote/acceptGoods`, `inventory.place/label/adjust`; queries `inventory.findSaleableBatch(FEFO)`, `search.provenance(batch)`; `purchase_invoices`(immutable)/`invoice_lines`/`goods_receipts`/`discrepancies`/`batchlots`/`inventory_holdings` projections; OCR draft‑then‑verify flow; barcode+MRP labelling; **FK integrity batch→invoice enforced at the DB** (the O‑17 dangling‑reference class prevented structurally).

**Acceptance criteria.** An OCR‑imported invoice becomes BatchLots only after **human verification**; a partial receipt keeps the shortfall open as a Discrepancy and seeds an expected Credit Note **without leaving the receiving chain** (scenario **O‑8**); provenance (U2) answers origin‑invoice → distributor → who‑sold‑to for any lot; no batch can reference a non‑existent invoice (**O‑17** regression fixture); FEFO returns the earliest‑expiring saleable lot to the Counter.

**Risks.** **OCR accuracy across distributor invoice formats** (highest risk in the plan); barcode decode on worn strips; label‑printer variety. *Mitigation:* OCR is a **proposal with a verify gate** (never silent); ship a format‑learning spike + low‑confidence→human‑field before depending on it; camera decode falls back to manual entry; label printer behind the port.

**Estimated complexity.** **XL** — two Core‑adjacent modules plus three real adapters including OCR.

**Required testing.** Unit (batch lifecycle, FEFO, discrepancy math, FK integrity); integration (OCR‑draft→verify→BatchLot; provenance fold); workflow (WF‑10…16); scenario (O‑8, O‑17); offline (local OCR); performance (provenance query, FEFO pick); device matrix (scanner + label printer).

**Exit criteria.** Stock can be received, labelled, placed, found (U1) and traced (U2), all offline; the Counter now draws real received stock; quality gates green.

---

## MILESTONE 3 — Opening / Closing / Cash / Cold‑chain (W1, W10)

**Goal.** The day has an honest start and end, and opening is gated on cold‑chain integrity.

**Modules built.** **Inventory** cold‑chain completion (E04 readings, excursion detection, segregation); **Compliance & Readiness** partial (readiness receipt, opening float); Daily Cash Reconciliation (E25). Real adapter: **Cold‑chain sensor** (with honest "no overnight record" when silent).

**Workflows completed (whole).** WF‑01 (open, incl. WF‑36 excursion inline), WF‑02, WF‑03 (close & reconcile).

**Dependencies.** M2 (batches/holdings to segregate).

**Deliverables.** Commands `shop.open`, `shop.close`, `cash.setFloat/count/reconcile`, `coldchain.confirmIntact`, background cold‑chain poll + expiry sweep (Saleable→ShortDated→Expired); `cash_reconciliations`/`readiness_receipts`/`cold_store_readings` projections; the W1 and W10 screens.

**Acceptance criteria.** Opening **cannot complete over an unresolved excursion**; a silent sensor shows honest "no overnight record", never a fabricated OK; opening float starts **blank** and variance derives from a real count (**O‑10**); close produces a reconciled day and a dated readiness receipt producible without a search.

**Risks.** Sensor hardware variety/absence; background‑job idempotency (sweeps must not double‑transition). *Mitigation:* sensor behind the port with a manual‑attestation fallback; sweeps checkpointed and replay‑safe.

**Estimated complexity.** **L**.

**Required testing.** Unit (float/variance, expiry thresholds, excursion detection); integration (open‑gate blocks on excursion; sweep transitions); workflow (WF‑01/02/03); scenario (O‑2 open‑gate, O‑10 blank float); crash (sweep mid‑run); offline; compliance (readiness receipt retained).

**Exit criteria.** A full open→trade→close cycle runs offline with cold‑chain gating and honest cash reconciliation; deployable.

---

## MILESTONE 4 — Compliance & Readiness (W9)

**Goal.** "Could I prove it today?" answered yes — recall, cold‑chain disposition, and inspector produce‑on‑demand.

**Modules built.** **Compliance & Readiness** completion (E05 Recall handling with Inventory, E13 retained Rx, E26 Licence, E27 Inspection); recall exposure & batch‑scoped withdrawal.

**Workflows completed (whole).** WF‑22, 23, 24 (recall), 35, 36 (cold‑chain disposition).

**Dependencies.** M2 (batches, provenance), M3 (cold‑chain, readiness).

**Deliverables.** Commands `recall.issue/computeExposure/withdraw`, `coldchain.disposition{held|disposed}`, `compliance.produce(kind)`, `licence.checkStatus`; `recalls`/`recall_exposure`/`inspections`/`licences` projections; W9 screens; inspector read‑only artifact rendering (invoices, register, licence, retained Rx, cold‑chain proof).

**Acceptance criteria.** Recall withdrawal is **batch‑scoped** and reaches the **full buyer list** (**O‑4, O‑12**); cold‑chain disposition (hold/dispose) **resolves the excursion and unblocks opening**; inspector **produce is read‑only** and reconstructs retained records without a search (**O‑3**); a withdrawn/segregated batch is blocked from the Counter.

**Risks.** Recall exposure completeness (must miss no buyer); read‑model consistency for produce. *Mitigation:* exposure computed by folding sale events (not a cached list); produce reads projections proven by replay tests.

**Estimated complexity.** **L**.

**Required testing.** Unit (batch‑scoped recall, exposure fold); integration (withdraw blocks Counter; disposition unblocks open); workflow (WF‑22…24, 35, 36); scenario (O‑2, O‑3, O‑4, O‑12); compliance (recall trace reaches every buyer; retained‑Rx producibility); offline.

**Exit criteria.** The usable‑shop spine (M0–M4) is complete and defensible; deployable.

---

## MILESTONE 5 — Procurement & Payments (W4, W5)

**Goal.** Buy with real margins and pay distributors with the true net.

**Modules built.** **Distributor & Procurement** (E06 Distributor, E07 Purchase Order, E02 Scheme); **Payments** (E19 Payment, E11 Credit Note application).

**Workflows completed (whole).** WF‑07, 08, 09 (order & schemes), WF‑06, 17 (pay distributors).

**Dependencies.** M2 (receiving raises expected credit notes; demand signals from stock).

**Deliverables.** Commands `order.compose/place`, `scheme.evaluate/accept/decline`, `payments.schedule/record/applyCreditNote/reconcileStatement`; `distributors`/`purchase_orders`/`schemes`/`payments`/`credit_notes` projections; W4/W5 screens; order transmission queued for online.

**Acceptance criteria.** A raised shortage claim **seeds a credit note that lowers the payable true‑net** and appears on the distributor (**O‑5**); scheme evaluation reflects landed cost vs expiry risk; a recorded payment reduces the due correctly and reconciles against a statement.

**Risks.** Credit‑note reconciliation correctness; order transmission channel variety. *Mitigation:* CN application as events folded into true‑net (auditable); transmission behind an adapter with a queue.

**Estimated complexity.** **L**.

**Required testing.** Unit (true‑net math, scheme valuation CON‑5); integration (expected‑CN → received‑CN → applied); workflow (WF‑06/07/08/09/17); scenario (O‑5); offline (compose offline, send later).

**Exit criteria.** Procurement‑to‑payment loop closed and reconciled; deployable.

---

## MILESTONE 6 — Expiry & Returns (W6)

**Goal.** Recover value from near‑expiry stock and destroy the expired lawfully.

**Modules built.** **Inventory** returns lifecycle (E12 Return Consignment, E21 Customer Return already scaffolded in M1); disposal.

**Workflows completed (whole).** WF‑19, 20, 21 (short‑dated → return‑window → dispatch), WF‑37 (disposal).

**Dependencies.** M2 (batch lifecycle), M5 (distributor return credit).

**Deliverables.** Commands `inventory.prepareReturn/dispatchReturn/dispose`, `return.accept`; `return_consignments` projection; W6 screens; return‑window eligibility from expiry + INV‑13.

**Acceptance criteria.** A short‑dated lot inside its **return window** can be prepared, dispatched, and credited; a lot **kept to sell in its last days** recovers correctly (the "three fates"); an expired lot is **segregated and disposed**, never returnable to saleable (INV‑4/CON‑9); coherent expiry data throughout (**O‑7** regression).

**Risks.** Return‑window edge math around expiry boundaries. *Mitigation:* window computed from batch expiry with named boundary tests.

**Estimated complexity.** **M**.

**Required testing.** Unit (window eligibility, disposal guard); integration (return → distributor credit); workflow (WF‑19/20/21/37); scenario (O‑7); offline.

**Exit criteria.** Value‑recovery and disposal paths whole; deployable.

---

## MILESTONE 7 — Customer Credit (Udhar, W7) & Home Delivery (W8)

**Goal.** Community‑trust operations — dignified receivables and blind delivery — plus the WhatsApp courier and the full Standing Awareness layer.

**Modules built.** **Customer & Udhar** completion (E23 Credit Account, E24 Credit Entry, ageing, reminders); **Billing** delivery path (E22 Delivery, proxy handover); **Notifications** completion (consequence‑ranked escalation + WhatsApp courier). Real adapter: **WhatsApp Cloud API**.

**Workflows completed (whole).** WF‑32 (udhar), WF‑34 (delivery).

**Dependencies.** M1 (settle→udhar target), M3 (day context for reminders).

**Deliverables.** Commands `udhar.extend/record/remind/settle/markBadDebt`, `delivery.schedule/dispatch/recordProxyHandover/settle`; `credit_accounts`/`credit_entries`/`deliveries` projections; W7/W8 screens; WhatsApp queue (opt‑in, one‑to‑one); full Standing Awareness escalation rules.

**Acceptance criteria.** Reminders are **private and dignified**, never public dunning; a **no‑phone** customer routes to "remind in person" and the courier is **skipped honestly** (**O‑16**); ageing receivables compute correctly; a blind delivery records **proxy handover** distinct from the patient; WhatsApp messages **queue offline** and send on reconnect.

**Risks.** WhatsApp API availability/limits; reminder tone/consent handling (engineering: opt‑in enforcement). *Mitigation:* courier behind the port with an offline queue; opt‑in flag enforced at send; no send path for no‑phone.

**Estimated complexity.** **L**.

**Required testing.** Unit (ageing, no‑phone routing, opt‑in gate); integration (settle→udhar→remind; delivery→proxy); workflow (WF‑32/34); scenario (O‑16); offline (queue + reconnect); Standing Awareness escalation tests.

**Exit criteria.** Trust operations whole; awareness layer complete; deployable.

---

## MILESTONE 8 — Standing Back & Reporting (W11)

**Goal.** The pharmacist sees weeks, not just today — day‑book, statutory outputs, and trends.

**Modules built.** **Reporting** (query‑only projections over the full event log).

**Workflows completed (whole).** WF‑04, WF‑05 (standing‑back/review).

**Dependencies.** M4–M7 (all publishers online so reports are complete).

**Deliverables.** Queries `report.dayBook/gst/receivables/payables/expiry/schemeMargin/adherence`; W11 screens; A4/PDF export; **KPI‑from‑ledger reconciliation** (the O‑18 fix — headline figures derive from the same events the detail sums).

**Acceptance criteria.** Every report is a **reconstruction of retained events** (no separate ledger); headline KPIs reconcile exactly with their drill‑down detail (**O‑18** regression); statutory extracts (register, GST) are complete and producible offline.

**Risks.** Report query performance over large event volumes. *Mitigation:* snapshot projections; indexed read models; perf budget in CI.

**Estimated complexity.** **M**.

**Required testing.** Unit (aggregations); integration (KPI = Σ detail); compliance (register/GST completeness); performance (report queries within budget on reference PC); offline.

**Exit criteria.** Full single‑PC product complete and internally reconciled; deployable; **feature‑complete for a single‑terminal shop.**

---

## MILESTONE 9 — Sync & Multi‑terminal (optional, deferred value)

**Goal.** Backup and a second counter — **without changing any single‑PC behaviour**.

**Modules built.** Sync engine (outbox shipper, peer pull, HLC append‑merge, fold‑based quantity reconciliation, drift surfacing); backup/restore hardening. Real adapter: **cloud sync relay**.

**Workflows completed (whole).** None new — this milestone adds an infrastructure capability beneath existing workflows.

**Dependencies.** M8 (a complete, stable event model to sync).

**Deliverables.** `outbox`/`sync_state` shipper + puller; conflict/drift surfacing UI; encrypted backup + restore; device pairing in Administration.

**Acceptance criteria.** Two terminals trading offline converge to the **same event log** on reconnect; immutable aggregates merge by union with no conflict; concurrent stock deltas **both count** and disagreement with a physical count surfaces as human‑resolvable **drift**; a single‑PC shop with sync disabled behaves **identically** to M8.

**Risks.** Clock drift, merge correctness, partition edge cases. *Mitigation:* HLC ordering; property‑based merge tests; single‑writer‑per‑aggregate keeps true conflicts rare; sync strictly off the serving critical path.

**Estimated complexity.** **L**.

**Required testing.** Unit (HLC, merge, fold); integration (two‑node converge); chaos/partition (offline‑both‑then‑reconnect); recovery (restore from backup); regression (single‑PC identical behaviour).

**Exit criteria.** Optional sync provably safe and non‑intrusive; deployable with sync on or off.

---

## MILESTONE 10 — Release Hardening → v1.0

**Goal.** Turn a feature‑complete build into a shippable v1.0.

**Modules built.** None new — cross‑cutting hardening only.

**Workflows completed.** None new — all WF‑01…37 already whole; this milestone certifies them together.

**Dependencies.** M8 (required); M9 (if sync ships in v1.0).

**Deliverables.** Full **device matrix** certification (scanner/printer/sensor models); **security pass** (IPC surface, at‑rest encryption, WhatsApp token handling); **performance certification** on the reference PC; installer/auto‑update; operator runbook (backup, restore, device setup); pilot‑shop sign‑off against the pharmacist scenario suite.

**Acceptance criteria.** **Release gate (Blueprint §12 system‑level):** Trust Breakers = 0; every WF green end‑to‑end; a full offline trading day passes; crash/replay clean; compliance suite green; perf budgets met; **no frozen artifact modified without an ADR**; the O‑1…O‑18 fixtures all green.

**Risks.** Late device‑matrix surprises; pilot‑discovered edge cases. *Mitigation:* device matrix begun incrementally from M1; pilot scenarios reuse the frozen think‑aloud scripts, so surprises are behavioural regressions, not unknowns.

**Estimated complexity.** **M**.

**Required testing.** Full regression; device matrix; security; performance; recovery; a supervised pilot day.

**Exit criteria.** **v1.0**: deployable, certified, and defensible; the release gate passes in CI and at the pilot shop.

---

## F. Cross‑milestone engineering practices (constant from M0)

- **Branching & CI:** trunk‑based on `main`; every PR runs build + lint + unit + integration + **network‑off** suite + coverage gate; `main` always installer‑buildable.
- **Definition of Done:** the Blueprint §12 eight‑point DoD is enforced per module, not per milestone convenience.
- **Regression as a ratchet:** every fixed Correction‑Board observation (O‑1…O‑18) and every bug becomes a permanent fixture; the suite only grows.
- **ADR‑or‑nothing:** any pressure to change Domain/Workflow/Entity/IA/UX/terminology halts the milestone and opens an ADR; the frozen artifacts are never edited to make a milestone easier.
- **Hardware/OCR isolation:** real adapters never gate a workflow milestone's logic; a device or parse failure degrades to a manual path, never a blocked sale.

---

*End of Build Plan. Sequence from M0; keep every milestone deployable; never split a workflow; when reality resists, raise an ADR — never redesign.*
