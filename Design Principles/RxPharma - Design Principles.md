# RxPharma — Design Principles

**Status:** Canonical and binding. These are **executable design rules**, not opinions. They convert the frozen **Product Philosophy** into engineering constraints that govern Information Architecture, UX, Automation, Hardware, Backend, APIs, AI — everything. **Every future decision must either comply with these principles or explicitly justify the violation.** Any decision that violates a **Non-negotiable Rule** (or an Immutable Law) must be rejected.
**Discipline:** Derivation, not invention. Every principle descends from a specific frozen belief (**PB-x**) or **Immutable Law**, and is grounded in observed behaviour from the research. Where the corpus is silent, the derivation is stated openly rather than dressed as evidence.
**Sources of truth (only):** the frozen **Product Philosophy** (PB-1…22, Laws I–X); *Living as Pharmacist* (Ch1–23); *Ethnographic Extraction* (Ch1–23); the frozen **Domain Design**, **Workflow Library**, and **Entity State Machine Library**. Bracketed references such as **[Ch10]**, **PB-5**, **INV-8**, **WF-13**, **E03** point back to those sources.

> **Provenance note.** Earlier phases recorded that a *Design Principles* artifact did not yet exist in the workspace; this document **is** that artifact, authored now by converting the frozen Product Philosophy into rules. A *Problem Catalogue* referenced elsewhere is **still absent** and was therefore not used. This document reconciles **to** the frozen artifacts; it does not alter them. Where a principle needed grounding the frozen artifacts do not provide (offline behaviour, hardware, AI), evidence was drawn directly from the chapters and any gap is disclosed in that principle's *Evidence*.

---

## How these principles were derived

The Product Philosophy answered *what kind of product RxPharma is*. These principles answer the next question — *what rules must every screen, service, device, and model obey so the product stays that kind of product.* Each philosophy belief was interrogated: **what does this belief forbid; what does it require; how would a reviewer catch a violation.** The recurring, testable answers became the principles below. Nothing here prescribes a specific screen, framework, or language; each principle is written to remain valid as those change.

Every principle is specified with the same twelve fields:

**Principle Name · Statement · Problem it solves · Evidence from research · Derived Philosophy · Rules · Anti-patterns · Good Examples · Bad Examples · Trade-offs · Exceptions · Verification Checklist.**

Principles are grouped into six tiers — **Cognitive, Interaction, Operational, Compliance, Engineering, Future Evolution** — and the document closes with the **Non-negotiable Rules**: the hard gate against which every future phase is judged.

> **How to read the Rules field.** *MUST / MUST NOT* are binding constraints; a violation requires either an explicit recorded justification (for a Design Principle) or rejection (for a Non-negotiable Rule). *SHOULD / MAY* express strong defaults and permitted latitude.

---

## Group A — Cognitive Principles
*How the product must fit the pharmacist's mind, memory, and attention.*

### DP-1 · Task-First, Not Feature-First

**Statement**
Every surface is organised around the pharmacist's real task-in-progress — *receive this shipment*, *dispense this prescription*, *reconcile this day* — never around database entities, modules, or a menu of features.

**Problem it solves**
Feature- and menu-oriented software forces the human to disassemble a single real task into system nouns and reassemble it across screens. During the constant interruptions of the floor, that disassembly is exactly where steps are dropped.

**Evidence from research**
"Just download the invoice" hides ~30 minutes of archaeology, logins, and a hundred corruptible identity decisions **[Ch07 cross-cut]**; the bill "ties four knots — stock, cash, tax, traceability" in one act **[Ch16]**; receiving is one continuous task fractured by four interruptions **[Ch07 INT-1..4]**.

**Derived Philosophy**
PB-1 (integrity task, not a till), PB-5 (hold the place), PB-10 (remember so he can think).

**Rules**
- R1 — Surfaces MUST be built around a named task with a goal state, not around an entity list or a feature menu.
- R2 — A task MUST carry everything it needs (its context, sub-steps, related records) into one place; the human MUST NOT navigate away to gather what the task requires.
- R3 — Task progress (*not-started / in-progress / blocked / done*) MUST be modelled as first-class state, not inferred.
- R4 — Tasks MUST be named in the pharmacist's language (the WF-xx verbs, the ubiquitous-language nouns), not in schema terms.

**Anti-patterns**
A CRUD admin panel as the primary UI; making the human open *Products*, then *Batches*, then *Invoices* separately to receive one shipment; a home screen that is a menu of tables.

**Good Examples**
A single *Receive Shipment* task holding invoice + goods + batch verification + discrepancy end-to-end (WF-10 → WF-13); a *Dispense* task carrying prescription, patient, batch, register, and bill together (WF-27).

**Bad Examples**
A receipt that requires visiting Inventory, then Purchase, then Tax modules; a dispense that ends at the printed bill and leaves the register entry as a separate, forgettable chore.

**Trade-offs**
Task-shaped software is harder to build than generic CRUD and resists arbitrary reuse; each task must be deliberately designed and maintained.

**Exceptions**
Pure administrative configuration (one-time master-data setup) MAY be entity-oriented, since it is not a floor task.

**Verification Checklist**
- [ ] Can a reviewer name the single task each surface serves?
- [ ] Does the task carry everything it needs without navigating away?
- [ ] Is task progress modelled as explicit state?
- [ ] Is the task named in domain verbs, not schema nouns?

### DP-2 · Consequence-Ranked Information Hierarchy

**Statement**
On any surface, what is shown first, largest, and loudest is ranked by *consequence-if-missed* — safety > compliance > money > convenience — never by data availability or visual convenience.

**Problem it solves**
Flat or arbitrarily-ranked layouts bury the one fact that carries a life or a licence under commercial trivia. Attention is the scarcest resource; a wrong hierarchy spends it on the wrong thing.

**Evidence from research**
The fridge check "looks like a man getting a cold drink and is the most important act of the day" **[Ch03]**; "never sticker over a batch, expiry, or insulin-box print" **[Ch10 DEC-1]**; the scheduled register entry is the highest-consequence step of a sale **[Ch13]**.

**Derived Philosophy**
PB-1 (integrity first), PB-9 (invisible damage is first-class), PB-18 (surface / hide), Law IV.

**Rules**
- R1 — Elements MUST be ranked by consequence-if-missed; the highest-consequence fact MUST be the most prominent.
- R2 — Safety- and compliance-bearing facts (cold-chain state, expiry, schedule class, batch identity) MUST NOT be visually subordinate to commercial facts (price, margin) on a decision surface.
- R3 — Ranking MUST be stable and predictable across surfaces; the same fact MUST NOT change rank from screen to screen.
- R4 — No safety or compliance fact that is decision-relevant on a surface may be hidden below the fold, behind a hover, or in an easily-missed affordance.

**Anti-patterns**
Price shown boldest on a dispense screen while schedule class hides in grey; a cold-chain excursion delivered as a dismissible toast.

**Good Examples**
A dispense surface where schedule duty and batch are primary and price is secondary; an expiring-lot flag more prominent than that lot's margin.

**Bad Examples**
A receiving screen foregrounding the invoice total over batch/expiry verification; an excursion buried behind a tab.

**Trade-offs**
Consequence-ranking can make commercially-interesting numbers less prominent, which may frustrate a margin-focused operator.

**Exceptions**
On a purely commercial surface with no safety or compliance content (e.g., the supplier-payment calendar), money MAY rank first.

**Verification Checklist**
- [ ] Is the most consequential fact the most prominent element?
- [ ] Is any safety/compliance fact subordinate to a commercial one on a decision surface?
- [ ] Is rank consistent for the same fact across surfaces?
- [ ] Is any decision-relevant safety fact hidden below the fold or behind a hover?

### DP-3 · Progressive Disclosure by Default

**Statement**
Show the minimum needed to act now; reveal depth only on demand, or automatically when consequence rises. Complexity is always available, never imposed.

**Problem it solves**
The domain is vast — batches, schedules, schemes, tax, credit. Showing all of it at once recreates the very overload the product exists to cure.

**Evidence from research**
Interruptions "leave gaps too short to use" **[Ch05]**; the ten-second customer needs "a real burst of speed" where it is safe **[Ch12]**; "is it available" is answered simply, from memory and a physical look **[Ch07 DEC-2]**.

**Derived Philosophy**
PB-18 (proactively surface, intentionally hide), PB-12 (speed where safety does not live).

**Rules**
- R1 — The default view MUST contain only what is needed to complete the current step; secondary detail MUST be one deliberate action away.
- R2 — Disclosure MUST escalate automatically when consequence rises (a scheduled item, an excursion, a recall named); the human MUST NOT have to dig for a fact that has just become critical.
- R3 — Expanding detail MUST preserve context (DP-6); it MUST NOT navigate away from the task.
- R4 — The number of choices presented at once MUST be bounded; rarely-used actions MUST NOT crowd the primary path.

**Anti-patterns**
A 40-field form for a two-field sale; a dashboard of forty simultaneous warnings; hiding a now-critical fact under a disclosure the human must know to open.

**Good Examples**
A fast non-scheduled sale showing item + price + total, with batch/tax on demand; a scheduled sale that automatically expands to require register fields (WF-27).

**Bad Examples**
Forcing full batch entry for a ₹2 OTC sale; a recall alert that still requires drilling three levels to see the affected batches.

**Trade-offs**
Hiding risks omission; the escalation logic must be trustworthy, or experts will re-check everything manually and the disclosure earns nothing.

**Exceptions**
Safety-critical escalation always overrides minimalism — an excursion or a recall MAY fill the screen.

**Verification Checklist**
- [ ] Is the default the minimum needed to act now?
- [ ] Does disclosure auto-escalate as consequence rises?
- [ ] Does expanding detail preserve task context?
- [ ] Are simultaneous choices bounded?

### DP-4 · Offload Memory, Protect Attention

**Statement**
The product carries every fact the pharmacist currently keeps in his head — shelf locations, promises, the payment calendar, burning fuses, refill rhythms, "where I stopped" — so his working memory is freed for judgement.

**Problem it solves**
The whole shop lives "behind his eyes." Memory fails silently, is the single largest operational risk, and is the shop's single point of failure.

**Evidence from research**
"The rolling payment-due calendar of four distributors lives in his head" **[Ch07 SWF-5]**; the Stock Map "chains the shop to his body" and is "inherited by no one" **[Ch11]**; "where he stopped mapping after each interruption" is held only in memory **[Ch07 MEM]**.

**Derived Philosophy**
PB-10 (remember so he can think), PB-5 (hold the place), PB-21 (make the shop inheritable).

**Rules**
- R1 — Any fact the human must currently remember to operate MUST be capturable and recallable by the product (locations, promises, due dates, short-dated lots, refill timing, resumption point).
- R2 — Recalled memory MUST be reconciled to physical reality (DP-6, PB-4), never asserted as truth without a path to verify.
- R3 — A remembered fact MUST be surfaced at the moment it becomes actionable, not left for the human to query (couples to DP-11, PB-18).
- R4 — Memory MUST be durable across sessions, devices, and staff — never tied to one person or one screen.

**Anti-patterns**
Leaving the payment calendar in the human's head; a single free-text "notes" field as the only memory; memory that evaporates on logout or lives on one terminal.

**Good Examples**
The product holding "Kulkarni's 11 a.m. strip is set aside" **[Ch07 DEC-3]**; surfacing "four payments fall due this week"; resuming invoice mapping at the exact last line.

**Bad Examples**
Requiring the human to remember which invoices carry unresolved exceptions **[Ch07 MEM]**; a promise recorded only in the pharmacist's head.

**Trade-offs**
A remembered fact that is wrong is worse than none — the product must reconcile, not merely store (couples to DP-10).

**Exceptions**
Genuinely personal instinct (a relationship read) MAY stay tacit; the product records its *outcome*, not the instinct (PB-21).

**Verification Checklist**
- [ ] Is every currently-memorised operating fact capturable by the product?
- [ ] Is recalled memory reconciled, not merely asserted?
- [ ] Is each fact surfaced when it becomes actionable?
- [ ] Does the memory survive logout, device change, and staff change?

### DP-5 · Expert Speed, Novice Safety — One Interface

**Statement**
The same interface must let a fast expert fly through the mechanical steps and force a novice — or a tired expert — through the safety-bearing ones, without a separate "simple mode" that strips safety away.

**Problem it solves**
"Customers believe a faster version of him exists — it's just the un-careful version" **[Ch12]**. A separate express mode inevitably becomes the unsafe mode. Meanwhile the shop must remain operable by a relief hand or a successor.

**Evidence from research**
The ten-second customer and the deliberate register step coexist **[Ch12, Ch13]**; "transferring all counter instincts into a boy's hands and hoping they survive" **[Ch18 WF-4]**; the Stock Map "inherited by no one" **[Ch11]**.

**Derived Philosophy**
PB-12 (deliberation where safety lives; speed where it doesn't), PB-21 (inheritable), PB-2 (the last checkpoint).

**Rules**
- R1 — Accelerators (keyboard, scan, recall-last) MUST be available for mechanical steps and MUST NOT bypass any safety or compliance step.
- R2 — There MUST NOT be a mode that removes safety, verification, or register steps for speed; speed comes only from removing mechanical friction.
- R3 — Safety-bearing steps MUST be enforced identically for expert and novice; the interface MUST NOT rely on the operator's expertise to be safe.
- R4 — The interface MUST be operable by a competent newcomer following the on-screen path; safe operation MUST NOT depend on knowledge held only in one person's head.

**Anti-patterns**
An "express checkout" that skips the scheduled register; power-user shortcuts that also skip verification; an interface only its owner can run.

**Good Examples**
Scan-and-go acceleration for OTC, with the same engine forcing register capture on a scheduled item; a relief pharmacist completing a dispense by following the surface alone.

**Bad Examples**
A "trusted user" toggle that suppresses duplication warnings; a workflow whose safe use depends on undocumented tribal knowledge.

**Trade-offs**
Refusing a safety-stripping fast-mode will frustrate operators who want raw, unguarded speed at the counter.

**Exceptions**
None for safety steps. Purely mechanical accelerators MAY be as fast as desired.

**Verification Checklist**
- [ ] Do accelerators cover only mechanical steps?
- [ ] Is there any mode that strips a safety or compliance step?
- [ ] Are safety steps identical for novice and expert?
- [ ] Can a competent newcomer operate the flow from the screen alone?

---

## Group B — Interaction Principles
*How the human touches the product across the interrupted, physical day.*

### DP-6 · Preserve Context Relentlessly

**Statement**
The system never loses the human's place, partial input, or the physical reality behind a record; context survives interruption, navigation, connectivity loss, and shift change.

**Problem it solves**
The pharmacist "is the only part of the shop with no backup, undo, or saved draft" **[Ch05]**. Context loss is precisely where errors enter.

**Evidence from research**
"Where he stopped mapping after each interruption" is held only in memory **[Ch07 MEM]**; the portal's "auto-logout after a customer pause" destroys the entry **[Ch07 INT-2]**; unentered cartons make the record wrong "from minute one" **[Ch02, Ch03]**.

**Derived Philosophy**
PB-5 (hold the place), PB-4 (truth is reconciliation), PB-6 (shelf over screen), Law VIII.

**Rules**
- R1 — Partial input MUST be preserved continuously; no interruption, navigation, timeout, or disconnect may discard in-progress work.
- R2 — The system MUST record where the human stopped and restore it on return ("what did I verify?").
- R3 — Context MUST include the link to physical reality (which shelf, which batch, which count) so a resumed task can be reconciled, not guessed.
- R4 — There MUST be no state in which the human must re-derive context the system already had.

**Anti-patterns**
Auto-logout that discards a half-entered invoice; a form that clears on a validation error; a session that forgets the task on a network drop.

**Good Examples**
Resuming a half-verified shipment at the last checked line (WF-13); a set-aside sale that survives serving another customer first **[Ch07 DEC-3]**.

**Bad Examples**
Losing thirty minutes of invoice mapping to a portal timeout **[Ch07 INT-2]**; a crash that forgets which batch was being counted.

**Trade-offs**
Preserving rich context requires durable local state and careful conflict handling on reconnect.

**Exceptions**
A security logout on an unattended till MAY clear the *screen* — but it MUST persist (not discard) the in-progress task for restoration.

**Verification Checklist**
- [ ] Does partial input survive interruption, timeout, and disconnect?
- [ ] Is "where I stopped" restored on return?
- [ ] Is the physical-reality link retained for reconciliation?
- [ ] Is context ever forcibly re-derived by the human?

### DP-7 · Assume Interruption

**Statement**
Every task is designed to be interrupted at any point without corruption or loss; the interrupted state is always a first-class, valid, safe state.

**Problem it solves**
Work "arrives four-at-once then leaves gaps too short to use" **[Ch05]**. A design that assumes an unbroken sequence will corrupt on the interruption that is guaranteed to come.

**Evidence from research**
Receiving interrupted by the lunch rush **[Ch10 INT-1]**; mapping interrupted by a painkiller customer and a baby-formula query **[Ch07 INT-3]**; every workflow carries an implicit bookmark **[Workflow Library front matter; Ch1, Ch5, Ch6]**.

**Derived Philosophy**
PB-5 (hold the place), Law VIII; the Workflow Library's "Interruption & resumption".

**Rules**
- R1 — A task MUST be interruptible at any step, leaving a consistent, non-corrupt, resumable state.
- R2 — No operation may require atomic, uninterrupted completion to avoid corruption; long operations MUST checkpoint.
- R3 — An interrupted safety step MUST remain visibly incomplete and MUST block any downstream "done" until resolved (couples to DP-15).
- R4 — The system MUST tolerate multiple concurrent interrupted tasks (several half-done shipments, sales, mappings) without cross-contamination.

**Anti-patterns**
A wizard that must finish or lose everything; a batch verification that corrupts if the phone rings; a single global "current task" that is overwritten on switch.

**Good Examples**
Setting a sale aside mid-way to serve Kulkarni, then resuming both **[Ch07 DEC-3]**; parking a half-verified crate and returning to it.

**Bad Examples**
A dispense that, interrupted before the register step, silently finalises the sale without it; losing a partial goods-receipt on a task switch.

**Trade-offs**
Interruptible design needs more state modelling and checkpointing than a linear flow.

**Exceptions**
A genuinely atomic financial commit (settling a payment) MAY be non-interruptible for its final instant — but its *setup* MUST be interruptible.

**Verification Checklist**
- [ ] Can every step be interrupted without corruption?
- [ ] Do long operations checkpoint?
- [ ] Do interrupted safety steps block downstream completion?
- [ ] Can multiple interrupted tasks coexist without cross-contamination?

### DP-8 · Guarantee Resumability

**Statement**
Any interrupted or parked task can be resumed exactly where it left off — with full context and a clear "here is what you had verified" — by the same or another authorised person.

**Problem it solves**
Interruptibility (DP-7) is worthless if resumption is guesswork. Today the human rebuilds context from fragile memory, re-doing or silently skipping steps.

**Evidence from research**
"Re-establishes it ('what did I verify?') before continuing" **[Workflow Library front matter]**; "which invoices carry unresolved exceptions" is memory-held **[Ch07 MEM]**; the set-aside-and-resume pattern **[Ch07 DEC-3]**.

**Derived Philosophy**
PB-5 (hold the place), PB-10 (memory), PB-21 (inheritable — another hand can resume).

**Rules**
- R1 — A parked task MUST be resumable to the exact step and sub-state it left, with all partial input intact.
- R2 — On resume, the system MUST show what was already done/verified and what remains, so nothing is silently re-done or skipped.
- R3 — Resumption MUST be possible by another authorised operator (shift handover), carrying attribution of who did which part (couples to DP-17).
- R4 — Parked tasks MUST be discoverable in a visible list of in-progress work; they MUST NOT be lost because no one remembers them.

**Anti-patterns**
A "resume" that restarts from step 1; resumption that hides which steps were verified; parked work visible only to the person who parked it.

**Good Examples**
A "shipments in progress" list showing three half-verified receipts, each resumable at its line with a checked/unchecked map.

**Bad Examples**
A recovered draft with no indication of what was validated; a handover that forces the next shift to re-verify everything from scratch.

**Trade-offs**
Per-step state capture and multi-operator attribution add modelling and storage cost.

**Exceptions**
A task abandoned past a safety-relevant staleness (e.g., a physical count now hours old) MAY require re-verification of the stale portion — and MUST state why.

**Verification Checklist**
- [ ] Does resume land on the exact step and sub-state?
- [ ] Is done-versus-remaining shown on resume?
- [ ] Can another authorised operator resume, with attribution preserved?
- [ ] Are parked tasks discoverable in one visible place?

### DP-9 · Discoverable Without Clutter

**Statement**
What can be done — and what needs doing now — is discoverable in the pharmacist's terms, without burying the primary path under everything the system is capable of.

**Problem it solves**
A dense system hides the action the human needs; a sparse one hides capability. Both cost the expert time and lock out the novice.

**Evidence from research**
Four suppliers "unified only by him", each a different method **[Ch07 SWF-2]**; the delivery boy must be briefed on "which flat, which cautions, collect payment" **[Ch18 RT-4]** — capability that must be legible to a novice.

**Derived Philosophy**
PB-18 (surface / hide), PB-21 (inheritable), PB-12 (speed).

**Rules**
- R1 — The next needed action on any task MUST be visible and reachable without search; the primary path MUST be obvious.
- R2 — Available actions MUST be labelled in domain language (WF verbs, ubiquitous-language nouns), never in system jargon.
- R3 — Rarely-used or advanced capability MUST be reachable but MUST NOT crowd the primary path (couples to DP-3).
- R4 — "What needs doing now" (open tasks, due items, flags) MUST be discoverable in one predictable place, not scattered across the product.

**Anti-patterns**
Critical actions hidden in right-click menus; primary and rare actions given equal prominence; a vocabulary unlike the pharmacist's.

**Good Examples**
A predictable "today needs" surface (opening checks, due payments, short-dated lots, pending register entries); actions labelled in domain terms.

**Bad Examples**
Burying "record a return" three menus deep; naming a dispense "transaction type 4".

**Trade-offs**
Balancing discoverability against minimalism requires ongoing curation as capability grows.

**Exceptions**
Destructive or rare administrative actions MAY be intentionally less discoverable to prevent accidental use (couples to DP-10).

**Verification Checklist**
- [ ] Is the next action visible without search?
- [ ] Are actions labelled in the pharmacist's language?
- [ ] Are rare actions reachable but not crowding the primary path?
- [ ] Is "what needs doing now" in one predictable place?

### DP-10 · Prevent the Error at the Source

**Statement**
The product prevents a wrong entry from being made, rather than reporting it after it has corrupted the record; it never faithfully stores a confident wrong value.

**Problem it solves**
The system today "faithfully stores a wrong mapping as a confident, wrong number" **[Ch07 SWF-4]** — the record becomes a lie the human later trusts. A scan "can succeed wrongly" **[Ch10 DEC-4]**.

**Evidence from research**
Map "500 not 250 … avoid poisoning records" **[Ch07 DEC-1]**; "verify every beep against the strip … scan can succeed wrongly" on near-twin codes **[Ch10 DEC-4, SWF-3]**; MRP mingling makes overpricing "easy" **[Ch10 CMP]**.

**Derived Philosophy**
PB-4 (reconciliation), PB-6 (shelf over screen), PB-3 (leave a receipt), Law V (never fabricate).

**Rules**
- R1 — Consequential inputs (batch, expiry, quantity, schedule, price-vs-MRP, identity mapping) MUST be validated against a source of truth (physical, master, invoice) before commit, not after.
- R2 — The system MUST NOT record a value it cannot reconcile as if it were confident; unreconciled data MUST be marked provisional/exception, never silently trusted (couples to PB-15).
- R3 — Ambiguity (near-twin codes, unmatched lines) MUST force a disambiguation step, never an arbitrary auto-pick.
- R4 — The correct entry MUST be the path of least resistance; the dangerous entry (a price above printed MRP) MUST be blocked or require a deliberate, recorded confirmation.

**Anti-patterns**
Accepting a scan beep as truth without strip confirmation; auto-mapping an unmatched invoice line to the nearest guess; silently storing a mismatched count.

**Good Examples**
Blocking a sale priced above the batch's printed MRP; forcing "500 vs 250" disambiguation on an unmatched line; flagging a scanned near-twin for visual confirmation.

**Bad Examples**
Storing a wrong mapping as a confident number **[Ch07 SWF-4]**; letting an expired batch pass goods-in unflagged.

**Trade-offs**
Source-of-truth validation adds friction and requires the truth to be available; over-strict validation can block legitimate edge cases — mitigated via marked exceptions, never silent acceptance.

**Exceptions**
Where truth is genuinely unavailable (a blind phone order), the entry MUST be marked provisional and carry its uncertainty forward (couples to DP-11), not be blocked outright.

**Verification Checklist**
- [ ] Are consequential inputs validated against a source of truth pre-commit?
- [ ] Is unreconciled data marked provisional, never silently trusted?
- [ ] Does ambiguity force disambiguation rather than an auto-pick?
- [ ] Is the safe entry the path of least resistance?

### DP-11 · Support the Decision, Never Replace It

**Statement**
For any judgement touching safety, trust, a life, money, or the pharmacist's name, the product informs, recommends, and records — but the human decides and can always override.

**Problem it solves**
Automation that *decides* takes the action but not the accountability. The pharmacist's name is the stake **[Ch23]**, and only he can carry the clinical and trust judgement.

**Evidence from research**
FEFO dispense-order overridable by trust judgement (POL-2) **[Ch08]**; udhar extended on a read of the person, not a score (POL-4) **[Ch17]**; "err toward the doctor/hospital on a night emergency — can't assess blind" **[Ch18 DEC-3]**.

**Derived Philosophy**
PB-2 (last checkpoint), PB-19 (propose, don't dispose), PB-16 (the name), Law II.

**Rules**
- R1 — Any safety/trust/money/identity decision MUST be presented as a recommendation with its reasons, and MUST be overridable by the authorised human.
- R2 — The system MUST NOT auto-execute such a decision silently; where it acts, it acts on an explicit, recorded human confirmation (couples to DP-13, DP-17).
- R3 — A recommendation MUST expose the evidence behind it (why this batch, why this credit caution) so the human can judge, not merely obey.
- R4 — An override MUST be permitted and recorded (optionally with a reason); it MUST never be blocked, and never left un-logged.

**Anti-patterns**
Auto-refusing credit by a hidden score; auto-dispensing the recommended batch; a recommendation with no visible reasoning ("computer says no").

**Good Examples**
Suggesting the first-expiry batch but honouring the reach-behind **[Ch08]**; proposing a reorder list the human edits **[Ch20]**; flagging a duplication for the human to weigh **[Ch04]**.

**Bad Examples**
Blocking an udhar sale on an algorithmic score with no override; silently substituting one batch for another.

**Trade-offs**
Overridable, explained automation is less "efficient" and more to build than autonomous automation — deliberately so.

**Exceptions**
Purely mechanical, no-safety, no-trust steps (arithmetic, formatting, tax computation) MAY execute autonomously (couples to DP-12).

**Verification Checklist**
- [ ] Is every safety/trust decision presented as an overridable recommendation?
- [ ] Is the override permitted and logged?
- [ ] Is the reasoning behind the recommendation exposed?
- [ ] Is anything consequential auto-executed silently?

---

## Group C — Operational Principles
*How the product must behave in the real, physical, imperfectly-connected shop.*

### DP-12 · Draw the Automation Boundary at Safety, Trust, and Judgement

**Statement**
The product automates the invisible, mechanical, memory-bound labour completely, and automates nothing that carries safety, trust, clinical, or accountability weight beyond a recorded recommendation.

**Problem it solves**
Automating the wrong thing (the dispense decision) helps the human do harm faster; automating too little leaves the crushing mechanical load on a fragile memory.

**Evidence from research**
Reconciliation and the "promises inventory" happen "in his head" **[Ch02]**; invoice-to-goods matching is done by hand **[Ch09]**; the payment calendar lives in his head **[Ch07 SWF-5]** — all mechanical, all safe to automate. The register and dispense judgement are not **[Ch13]**.

**Derived Philosophy**
PB-17 (automate invisible labour first), PB-19 (propose, don't dispose), PB-12, Law II.

**Rules**
- R1 — Mechanical, deterministic, no-judgement work (matching, tallying, reconciliation arithmetic, reminders, calendars, tax computation) MUST be automated end-to-end.
- R2 — Safety/trust/clinical/identity decisions MUST NOT be automated beyond a recorded recommendation (couples to DP-11).
- R3 — The boundary MUST be explicit and inspectable: for any automated step, the system can state why it was safe to automate.
- R4 — A "mechanical-looking" step that actually carries safety (a scan that can succeed wrongly) MUST be treated as a judgement step, not automated away.

**Anti-patterns**
Auto-dispensing; auto-confirming an order without a shelf-walk; leaving payment reminders to human memory.

**Good Examples**
Auto-reconciling invoice against goods-receipt and surfacing only the discrepancy **[Ch09]**; auto-computing the payment calendar and surfacing due dates **[Ch07]**.

**Bad Examples**
Automating the credit decision; treating a barcode beep as automatic truth **[Ch10 DEC-4]**.

**Trade-offs**
The valuable automations are dull (reconciliation, calendars); the glamorous ones (auto-dispense) are exactly the forbidden ones. The roadmap must resist the glamour.

**Exceptions**
In a defined emergency, a normally-human step MAY be *deferred* (never automated) with a tracked record debt (Domain CON-3), not silently skipped.

**Verification Checklist**
- [ ] Is all mechanical, no-judgement labour automated end-to-end?
- [ ] Is every safety decision at most a recorded recommendation?
- [ ] Can the system justify why each automated step was safe to automate?
- [ ] Are safety-bearing "mechanical" steps excluded from automation?

### DP-13 · Offline-First, Always Operational

**Statement**
Core floor operations — sell, dispense, receive, record, reconcile — MUST work fully without connectivity. The network is an enhancement, never a dependency for the shop to run.

**Problem it solves**
The environment has unreliable connectivity; a cloud-dependent till stops the shop the moment the signal drops — unacceptable for an integrity layer that must always be operational.

**Evidence from research**
"Weak signal stalling the download" **[Ch07 INT-1]**; "portal logs him out mid-task; weak signal stalls" **[Ch07 SWF-3]**; the phone "held up for signal" **[Ch07 PHY]**.
*Derivation note:* the corpus evidences connectivity **fragility**, not an offline architecture; this principle derives the offline-first requirement from that fragility together with PB-1's always-operational mandate. It is a reasoned derivation, disclosed as such.

**Derived Philosophy**
PB-1 (the integrity layer must always run), PB-5 (never lose work), PB-6 (physical reality is primary).

**Rules**
- R1 — Every core floor operation MUST complete offline with full correctness (including register capture, batch, and tax) using local data.
- R2 — No safety or compliance step may be gated on connectivity; a scheduled dispense MUST be recordable offline.
- R3 — Local writes MUST be durable and MUST reconcile/sync deterministically on reconnect, with conflict handling that never silently drops or fabricates data (couples to DP-10, PB-15).
- R4 — Connectivity state MUST be visible but MUST NOT block work; degraded features MUST fail soft, not hard.

**Anti-patterns**
A POS that will not bill without internet; a dispense blocked because the server is unreachable; sync that overwrites local truth silently.

**Good Examples**
Billing, dispensing, and register capture continuing through an outage and syncing later; a visible "offline — will sync" state.

**Bad Examples**
Losing a sale because the cloud timed out; a portal-style logout that strands a task **[Ch07 INT-2]**.

**Trade-offs**
Offline-first demands local-first data design, sync/conflict engineering, and on-device capability — significantly more complex than a thin cloud client.

**Exceptions**
Genuinely online-only functions (downloading a supplier invoice, a regulatory submission) MAY require connectivity — but MUST degrade gracefully and queue, never block the floor.

**Verification Checklist**
- [ ] Does every core floor operation work fully offline?
- [ ] Is any safety/compliance step gated on the network?
- [ ] Do local writes sync deterministically without silent loss or fabrication?
- [ ] Does connectivity failure fail soft rather than hard?

### DP-14 · Hardware Is Part of the Product

**Statement**
Scanners, label printers, cold-chain sensors, and cash drawers are first-class, fallible parts of the product — designed for their failure modes, never assumed to be reliable peripherals.

**Problem it solves**
Hardware fails publicly and mid-task (a jamming printer, a curled-strip scan failure, a label roll running out), and its silent *success* can be wrong (a near-twin beep). The product must design for both.

**Evidence from research**
"Label roll running out mid-batch" **[Ch10 INT-3]**; the "jamming label printer" **[Ch10 PHY/EMO]**; "scan fails on curled strips / succeeds on near-twin codes" **[Ch10 SWF-3]**; on cold items "labels won't stick" **[Ch10 OBJ]**; "verify every beep against the strip" **[Ch10 DEC-4]**.

**Derived Philosophy**
PB-6 (never trust the scan/screen over the shelf), PB-9 (cold-chain sensing), PB-4 (reconciliation), PB-3 (receipt).

**Rules**
- R1 — Every hardware input MUST have a manual fallback path (hand-key a code, bill an unscannable item) so a device failure never halts the floor (couples to DP-13).
- R2 — Hardware success MUST NOT be trusted as correctness; a scan or beep MUST be verifiable against physical reality where consequence is high (couples to DP-10).
- R3 — Hardware failure modes (roll out, jam, sensor loss, miscount) MUST be surfaced clearly and MUST NOT corrupt or silently drop the task in progress.
- R4 — Cold-chain sensing, where present, MUST feed the excursion/dispensability state (INV-8), not be decorative telemetry.

**Anti-patterns**
A workflow that cannot proceed without a working scanner; trusting a beep as the right item; treating a temperature sensor as a chart with no consequence.

**Good Examples**
A hand-key fallback for a failed or curled-strip scan before the queue **[Ch10 DEC-3]**; a "label roll low" warning before it runs out; a sensor excursion driving stock to non-dispensable **[WF-36]**.

**Bad Examples**
Blocking a sale because the scanner is down; a printer jam that loses the labelling batch; a beep accepted on a near-twin code.

**Trade-offs**
Designing for every peripheral failure mode and a manual fallback is far more work than assuming reliable hardware.

**Exceptions**
Cosmetic or convenience peripherals (a customer-facing display) MAY fail hard without a fallback, as they carry no safety or record duty.

**Verification Checklist**
- [ ] Does every hardware input have a manual fallback?
- [ ] Is hardware success reconciled, not trusted, where consequence is high?
- [ ] Are failure modes surfaced without corrupting the task?
- [ ] Does cold-chain sensing drive dispensability, not just display?

## Group D — Compliance Principles
*How the product must behave toward the law, the inspector, and the record as testimony.*

### DP-15 · Compliant by Default, Not by Discipline

**Statement**
The lawful path is the default, lowest-friction path. Compliance must not depend on the pharmacist remembering, choosing, or being disciplined under pressure.

**Problem it solves**
Under a watching queue, "impatience is the greatest pressure toward skipping the scheduled register" **[Ch12]**. A design that relies on human discipline will be defeated by rush and fatigue.

**Evidence from research**
"Selling above the printed MRP is an offence", and old/new mingling "makes it easy" **[Ch10 CMP]**; the register entry is "made now, never later" **[Ch13]**; "no dispensing prescription-only to a phone voice unseen … distance doesn't soften the law" **[Ch18 CMP]**.

**Derived Philosophy**
PB-14 (build for "can this be questioned?"), PB-1 (integrity), PB-12, Law III.

**Rules**
- R1 — The compliant action MUST be the default and require no extra effort; the non-compliant action MUST require a deliberate, recorded exception.
- R2 — A legally-required step (scheduled register, prescription verification, MRP ceiling, batch record) MUST be enforced inline and MUST NOT be skippable for speed (couples to DP-5).
- R3 — The system MUST make compliance the path of least resistance — e.g., block a price above printed MRP by default rather than warn after the fact.
- R4 — Compliance enforcement MUST work offline and under interruption (couples to DP-7, DP-13); rush must never be a way around it.

**Anti-patterns**
A register step that can be postponed "for later" **[Ch13]**; a dismissible MRP warning; letting a scheduled item bill as a general item to save time **[Ch16]**.

**Good Examples**
A scheduled dispense that cannot finalise without its register fields; a price field that will not exceed the batch's printed MRP.

**Bad Examples**
A "skip for now" on the register; a fast-mode that omits prescription verification.

**Trade-offs**
Enforced compliance is slower at the exact moment a customer is impatient, and the product must hold that line (couples to PB-12).

**Exceptions**
A defined emergency dispense MAY incur a tracked compliance *debt* (Domain CON-3) that MUST be visibly repaid — deferral, never silent omission, and never fabrication (PB-15).

**Verification Checklist**
- [ ] Is the compliant path the default and lowest-friction?
- [ ] Are legally-required steps inline and unskippable?
- [ ] Is non-compliance only ever a deliberate, recorded exception?
- [ ] Does enforcement survive rush, interruption, and offline?

### DP-16 · Traceability Is Unbreakable by Construction

**Statement**
The batch thread — origin → custody → the hand that received it — is preserved by the data model itself, so it cannot be silently severed by any normal operation.

**Problem it solves**
A silent break in batch traceability is invisible until a recall, when it becomes catastrophic. Loose or cut units carry no batch and must be handled explicitly, not pretended away.

**Evidence from research**
"The batch number is the thread that ties a strip back to its origin and forward to the person who bought it" **[Ch08]**; "loose/unlabelled items break traceability" **[Ch10 CMP, SWF-4]**; recall withdraw-and-trace (INV-20); batch identity retained through depletion (E03).

**Derived Philosophy**
PB-7 (the batch is the thread), PB-3 (receipt), Law VI.

**Rules**
- R1 — Every unit of saleable stock MUST carry its BatchLot identity from goods-in to dispense by construction; a dispense of an intact pack MUST bind to a batch.
- R2 — The model MUST NOT allow a normal operation to drop batch linkage silently; where the domain sanctions a break (loose/cut sale, INV-7), it MUST be recorded as an explicit identity-severed event, never hidden.
- R3 — Batch identity, expiry, MRP-at-batch, and source-invoice link MUST remain traceable for as long as any record references them (E03), including after depletion (retention).
- R4 — Recall MUST be able to answer "do I hold it / did I sell it / to whom" from the preserved thread (INV-20).

**Anti-patterns**
Dispensing without a batch link "to save time"; recording a loose sale as if batch-traceable; discarding batch data on depletion.

**Good Examples**
Binding every intact-pack dispense to its BatchLot; flagging a loose sale as identity-severed (Domain OQ-9); retaining batch records for recall after the lot is gone.

**Bad Examples**
A sale that finalises with an unknown batch; a wrong batch shelved silently **[Ch09]**.

**Trade-offs**
Enforced traceability adds friction to the loose/cut sales the domain permits; the product must record the exception honestly rather than fake traceability.

**Exceptions**
Only the domain-sanctioned loose/cut unit (INV-7) may break the thread — and only as an explicit, recorded severance.

**Verification Checklist**
- [ ] Does every intact-pack dispense bind to a batch?
- [ ] Can any normal operation drop batch linkage silently?
- [ ] Is a sanctioned break recorded as an explicit identity-severed event?
- [ ] Can recall trace hold / sold / to-whom from the model?

### DP-17 · Defensible by Construction (Auditability)

**Statement**
Every consequential act produces a complete, contemporaneous, attributable, tamper-evident record built to survive a hostile question later. Auditability is a property of how data is written — not a report generated afterward.

**Problem it solves**
"The fear isn't of doing wrong; it's of a right thing that can't be proven later" **[Ch23]**. An unprovable right act is treated as a wrong one.

**Evidence from research**
The register "is the shop's testimony when the shop can't speak" **[Ch23]**; "paper invoices filed and producible on demand" **[Ch07 CMP, DEC-4]**; an inspection "tests the paper trail, not the memory" **[Ch23]**; E27 Inspection; invoice retention (INV-22).

**Derived Philosophy**
PB-3 (carefulness leaves a receipt), PB-14 (can this be questioned?), PB-15 (no false record), Laws III and V.

**Rules**
- R1 — Every consequential act (dispense, receipt, adjustment, return, credit, disposal, override) MUST write a record at the moment it happens (contemporaneous), attributed to the actor.
- R2 — Records MUST be append-only / tamper-evident: a correction MUST be a new, linked entry, never a silent overwrite of history.
- R3 — The system MUST NOT fabricate or auto-fill a record to look complete; an honest gap MUST be marked "unknown", never filled with a plausible fiction (couples to PB-15, Law V).
- R4 — Records MUST be reconstructable into the individual act on demand (producible for inspection), not only as aggregates.

**Anti-patterns**
A record editable after the fact with no trace; a nightly rollup that loses the individual dispense; auto-filling a missing patient name.

**Good Examples**
A scheduled-sale entry capturing prescriber, patient, batch, and time at the moment of dispense; a correction posted as a linked reversing entry (E10/E11).

**Bad Examples**
Overwriting a prior value silently; a summary that cannot reproduce the act; a fabricated address to complete a sale **[Ch15]**.

**Trade-offs**
Append-only, attributed, contemporaneous records cost storage and write-time friction, and forbid convenient edits.

**Exceptions**
Purely informal, non-legal notes MAY be freely editable — but MUST be clearly distinguished from the defensible record.

**Verification Checklist**
- [ ] Is every consequential act recorded contemporaneously and attributed?
- [ ] Is history append-only / tamper-evident (corrections are linked entries)?
- [ ] Are gaps marked "unknown", never fabricated?
- [ ] Can any single act be reconstructed for inspection?

---

## Group E — Engineering Principles
*How the system must be built so the philosophy survives growth and new technology.*

### DP-18 · Scale Without Changing the Model

**Statement**
Growth — more volume, more staff, more counters, more shops — MUST be absorbed by the same domain model and principles. Scaling changes capacity, never the meaning of a dispense, a batch, or a record.

**Problem it solves**
A model that only works for one solo pharmacist behind one counter cannot survive the shop growing a second hand or a second branch — the very fragility PB-21 warns against.

**Evidence from research**
The shop today runs on one memory — the Stock Map is "inherited by no one; if he's ill, the shop is blind" **[Ch11]**; a briefed delivery boy is already a second, novice operator **[Ch18 RT-4, WF-4]**; four suppliers already exceed one person's reconciliation **[Ch07 SWF-2]**.

**Derived Philosophy**
PB-21 (make the shop inheritable), PB-20 (optimise for the decade), PB-10 (durable memory).

**Rules**
- R1 — Core domain concepts (Product, BatchLot, Dispense, Patient/Customer, Register, Record) MUST be defined independently of volume, operator count, or location count.
- R2 — Multi-operator and multi-location MUST be expressible without redefining the entities — actor attribution (DP-17) and location (Inventory Holding) are already first-class.
- R3 — The system MUST NOT hard-code single-user, single-counter, or single-store assumptions into safety, traceability, or record logic.
- R4 — Capacity limits MUST degrade gracefully (queueing, pagination), never by dropping a safety or record duty.

**Anti-patterns**
A schema assuming one operator; a Stock Map only one device holds; concurrency that corrupts a shared shipment.

**Good Examples**
Two counters dispensing concurrently against one reconciled inventory with per-actor attribution; a second branch modelled as another location under the same entities.

**Bad Examples**
Needing a data-model rewrite to add a second pharmacist; per-store forks of the record rules.

**Trade-offs**
Designing volume/operator/location independence up front costs more than a single-user build — but a single-user build must later be rewritten, forfeiting the frozen guarantees.

**Exceptions**
Genuinely single-shop optimisations (a local cache) are fine provided they do not encode single-shop assumptions into the domain model.

**Verification Checklist**
- [ ] Are core concepts volume/operator/location-independent?
- [ ] Can multi-operator and multi-location be expressed without redefining entities?
- [ ] Are there single-user assumptions in safety or record logic?
- [ ] Does capacity degrade without dropping duties?

### DP-19 · AI Proposes on the Record, Never Acts in Silence

**Statement**
AI/ML is a decision-support and labour-reduction layer that reads context, drafts, recommends, and flags — always as an inspectable, overridable, attributed proposal — and never as a silent or unaccountable actor over safety, trust, or the record.

**Problem it solves**
Blind orders and unmatched lines invite automation, but an AI that *decides* clinical, trust, or identity matters takes the pharmacist's accountable act without carrying his name.

**Evidence from research**
A blind "voice/photo order, no paper to verify against" invites AI parsing and vision **[Ch18 SWF-1]** — yet the human must "double-verify … repeat name, confirm strength, ask for photo" **[Ch18 DEC-1]**; unmatched invoice lines are "corruptible identity decisions" **[Ch07 SWF-1]** a model could draft but not own.

**Derived Philosophy**
PB-19 (propose, don't dispose), PB-2 (last checkpoint), PB-16 (the name), PB-15 (no fabrication), Laws II and V.

**Rules**
- R1 — AI outputs affecting safety, trust, identity, money, or the record MUST be presented as proposals with visible reasoning and MUST be human-confirmable and overridable (couples to DP-11).
- R2 — AI MUST NOT fabricate values to fill gaps; low-confidence output MUST be surfaced as uncertain, never asserted as fact (couples to PB-15, Law V).
- R3 — Every AI-originated entry MUST be attributed as AI-proposed and, once accepted, attributed to the confirming human (couples to DP-17).
- R4 — AI MUST degrade safely: when unavailable or low-confidence, it reduces to the manual path (couples to DP-13, DP-14); it never blocks and never silently guesses.

**Anti-patterns**
An AI that auto-maps invoice lines and commits them; a model that silently fills a missing prescription field; an unexplainable "AI declined this credit".

**Good Examples**
AI drafting the likely product for an unmatched line for the human to confirm **[Ch07]**; vision reading a photographed box or prescription as a *suggestion* the pharmacist verifies **[Ch18 DEC-1]**.

**Bad Examples**
Auto-committing an AI batch or identity guess; AI auto-approving a scheduled dispense from a photo.

**Trade-offs**
Keeping AI advisory and attributed forgoes flashy full-automation and adds review friction — deliberately, to preserve accountability.

**Exceptions**
AI over purely mechanical, no-safety, no-record tasks (ranking a work list, OCR of a non-legal convenience field) MAY act without per-item confirmation — still without fabricating.

**Verification Checklist**
- [ ] Are safety-relevant AI outputs overridable proposals with visible reasons?
- [ ] Does AI ever fabricate, or assert low-confidence output as fact?
- [ ] Is AI-versus-human attribution recorded?
- [ ] Does AI degrade to the manual path when unavailable?

## Group F — Future Evolution Principles
*How the product must change over the decade without eroding its core.*

### DP-20 · Extensible Without Rewrites; Stable at the Core

**Statement**
New products, schedules, schemes, channels, integrations, and geographies MUST be addable as configuration or extension around a stable core. The meaning of safety, traceability, and the record never forks to accommodate a new feature.

**Problem it solves**
A domain this varied — evolving schedules, new distributor schemes, new channels such as delivery — will keep changing at the edges. If every edge change touches the core, the core rots and the Immutable Laws erode.

**Evidence from research**
Schedule taxonomy is explicitly open and extensible (Domain OQ-1); temperature ranges are per-product specifications, not hard-coded (OQ-3); schemes vary by distributor **[Ch21]**; delivery is "the counter turned inside out" — a new channel over the same duties **[Ch18 cross-cut]**.

**Derived Philosophy**
PB-20 (optimise for the decade), PB-21 (inheritable), PB-1 (the integrity core is fixed).

**Rules**
- R1 — Variable domain facts (schedule classes, temperature ranges, scheme types, tax slabs, channels) MUST be modelled as configuration/data, not hard-coded branches.
- R2 — New capability MUST attach via extension points around the core; adding it MUST NOT require changing safety, traceability, or record semantics.
- R3 — The core (the 10 Immutable Laws and the domain entities' meaning) MUST remain stable across extensions; an extension MUST NOT weaken a law to function.
- R4 — Extensions MUST inherit the principles by default (compliance, traceability, auditability apply to a new channel automatically), not opt in.

**Anti-patterns**
Hard-coding the schedule list; a new channel (delivery) that reimplements dispensing with weaker rules; a scheme type that bypasses batch or tax duties (contra CON-11).

**Good Examples**
Adding a new schedule class as configuration; home delivery reusing the same dispense/register/batch duties at a distance **[Ch18]**; a new scheme honouring CON-11 automatically.

**Bad Examples**
A code change to the core for every new distributor scheme; a delivery module with its own weaker compliance path.

**Trade-offs**
Designing stable extension points and configuration-driven variability up front is more effort than hard-coding today's known cases.

**Exceptions**
A genuine change in law or domain meaning (a new statutory duty) MAY require a core change — but it MUST be made once, at the core, for all extensions, never forked per feature.

**Verification Checklist**
- [ ] Are variable domain facts configuration, not code branches?
- [ ] Do new capabilities attach without changing core semantics?
- [ ] Do the Immutable Laws remain intact under every extension?
- [ ] Do extensions inherit the principles by default?

---

## Non-negotiable Rules

*These are the hard gate. The Design Principles above may be violated only with an explicit, recorded justification. **These Non-negotiable Rules may not be violated at all.** They restate, in build-time terms, the 10 Immutable Laws of the Product Philosophy plus the few operational rules without which those laws cannot hold. **If any future phase — any screen, service, device, model, integration, or release — violates one of these, that phase must be rejected, not justified.***

- **NN-1 — Integrity outranks speed and revenue.** No surface, flow, or optimisation may sacrifice a safety, traceability, or record duty for transaction speed or margin. *(Law I; DP-1, DP-2)*
- **NN-2 — The human decides where safety, trust, or a life is at stake.** No safety-, clinical-, trust-, or identity-bearing decision may be auto-executed without a recorded human confirmation and an override path. *(Law II; DP-11, DP-12, DP-19)*
- **NN-3 — Every consequential act leaves a defensible record.** Contemporaneous, attributed, append-only, reconstructable for inspection. No silent overwrite of history. *(Law III; DP-17)*
- **NN-4 — The shelf outranks the screen.** No record may be asserted as truth over physical reality; unreconciled data must be marked provisional, never trusted silently. *(Law IV; DP-6, DP-10)*
- **NN-5 — Never fabricate.** The system must never invent or auto-fill a value — human or AI — to complete a record. A gap is "unknown", never a plausible fiction. *(Law V; DP-10, DP-17, DP-19)*
- **NN-6 — Never break the batch or expiry border silently.** No normal operation may sever batch traceability or dispense/shelve an expired lot silently; a sanctioned break is explicit and recorded. *(Law VI; DP-16)*
- **NN-7 — A broken cold chain is non-dispensable.** Any excursion renders affected stock non-dispensable regardless of appearance (INV-8); sensing must drive that state. *(Law VII; DP-14)*
- **NN-8 — Hold the place through every interruption.** No interruption, timeout, disconnect, or crash may lose in-progress work; every task is resumable to its exact step. *(Law VIII; DP-6, DP-7, DP-8)*
- **NN-9 — The patient is not the customer.** Clinical relevance and consent attach to the Patient, never assumed from the Customer (CON-1). *(Law IX; DP-1)*
- **NN-10 — Protect the name and the dignity behind it.** No default may expose the pharmacist to a violation for convenience, nor force a vulnerable person to expose weakness to transact. *(Law X; DP-11, DP-15)*
- **NN-11 — The compliant path is the default and is unskippable.** A legally-required step may never be skippable for speed; non-compliance is only ever a deliberate, recorded exception (with, at most, a tracked and repaid emergency debt per CON-3). *(DP-15)*
- **NN-12 — The core runs offline.** No core floor operation, and no safety or compliance step within it, may be gated on connectivity. *(DP-13)*
- **NN-13 — Hardware is never blindly trusted, nor blindly required.** No hardware success may be trusted as correctness without reconciliation where consequence is high, and no device failure may halt the floor. *(DP-14)*
- **NN-14 — The core stays stable.** No extension, channel, feature, or integration may weaken an Immutable Law, fork the record/traceability semantics, or bypass compliance to function. *(DP-20)*
- **NN-15 — The justify-or-reject gate.** Every future decision must either comply with these Design Principles or carry an explicit, recorded justification for the deviation. A decision that violates any Non-negotiable Rule (NN-1…NN-14) or any Immutable Law must be **rejected outright** — justification is not available for these.

---

## Closing Note

These twenty principles convert the frozen Product Philosophy into rules an engineer, designer, or reviewer can apply and check. They prescribe no screen, framework, or language; each is written to remain valid as those change. Every principle names the belief it descends from, and every rule is testable through its Verification Checklist.

**Provenance and honesty.** This Design Principles artifact did not exist before now; it is derived here from the frozen Philosophy and the research. A *Problem Catalogue* referenced elsewhere in the project remains **absent** from the workspace and was not used. Where the frozen artifacts did not cover an area this document had to address — **offline behaviour** (DP-13), **hardware** (DP-14), and **AI** (DP-19) — grounding was taken directly from the chapters (Ch07, Ch10, Ch18) and any inferential leap is disclosed in that principle's *Evidence*. Nothing was invented merely because it sounded good.

**How to use this document.** Judge every proposal against the principles first, and against the Non-negotiable Rules absolutely. If a proposal violates a Design Principle, it must carry a written justification that survives review. If it violates a Non-negotiable Rule or an Immutable Law, it is wrong — reject it and change the proposal, not the rule. Where two principles pull against each other (speed vs. compliance, disclosure vs. completeness, automation vs. judgement), the principle that owns the safety boundary wins, and the Product Philosophy's stated belief relationships resolve the rest.

*End of the RxPharma Design Principles.*
