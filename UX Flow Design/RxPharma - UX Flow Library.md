# RxPharma — UX Flow Library

**Status:** Canonical. This is the **interaction model** between the pharmacist and RxPharma — the smallest, most natural sequence of interactions required to complete every pharmacy task. It converts the **frozen Information Architecture** into flows. Its ambition is to **disappear**: the pharmacist should feel they are simply doing their work.
**Discipline:** Interactions **only**. This document describes *intentions, decisions, what the system does, and what it reveals* — never screens, mockups, wireframes, colours, icons, typography, components, layouts, or any implementation (no frontend, APIs, databases, or technical architecture). Where a UX designer later renders these flows, they add form; they must not add or remove *behaviour*.
**Sources of truth (only):** the frozen **Information Architecture** (workspaces W1–W11, capabilities U1–U3, objects O1–O13, Parts 1–10), **Product Philosophy** (PB‑1…22, Laws I–X), **Design Principles** (DP‑1…20, NN‑1…15), **Problem Catalogue** (PRB‑001…110), **Domain Design** (entities, INV/CON/POL), **Workflow Library** (WF‑01…37), **Entity State Machine Library** (E01…E27), and the research (Ch1–23).

> **Provenance note.** No UX Flow Library existed before this document; it is authored now from the frozen artifacts, which it **conforms to and never contradicts**. Every flow derives from a Workflow Library entry (WF‑xx) and is expressed through the Information Architecture's workspaces, objects, and laws. No workflow is invented. Where the IA left documentation-only clarifications (WF‑18 realised as capability U1; the general item as a lightweight sale line), this library follows the IA exactly.

---

## Part 0 · How to read this library

### 0.1 The unit of design is the *interaction*, not the screen
A flow begins the moment the pharmacist forms an **intention** — *"receive this delivery," "find Dolo 650," "pay Gayathri," "where did this strip come from"* — and ends when the task is complete and has left its receipt. Between those points is a sequence of **interactions**, each of which is a small exchange: the pharmacist intends or acts, and the system **surfaces, proposes, prevents, or records**. This library specifies that exchange and nothing about how it is drawn.

### 0.2 The interaction grammar (eight primitives every flow is built from)
So the flows stay tight and consistent, they are assembled from eight named primitives, defined once here and referenced throughout (formalised in Closing §3).

| Primitive | Meaning | Roots |
|---|---|---|
| **Intent-start** | A flow begins from a stated intention, never from "opening a module." The pharmacist names the *task*; the system assembles the workspace. | IA §1.1, DP‑1 |
| **Surface-in-place** | Information the task needs **appears in context**; it is never fetched by navigating away. Drill-downs and pivots overlay and return. | IA Part 5, DP‑6 |
| **Propose → confirm** | For anything mechanical the system may **do**; for anything safety-, clinical-, trust-, or money-bearing it **proposes with reasons** and the human confirms or overrides. | PB‑19, DP‑11, NN‑2 |
| **Prevent-before-confirm** | The wrong action is **made impossible or blocked at the source**, not warned about after. Confirmation is for judgement, not for catching errors. | DP‑10, NN‑4/5 |
| **Park → resume** | Any flow parks at any instant with its place and partial state, and resumes losslessly — by the same or another hand. | PB‑5, DP‑7/8, NN‑8 |
| **Receipt-by-doing** | The defensible record is a **by-product** of completing the task, produced without a separate chore or a later search. | PB‑3, DP‑17, NN‑3 |
| **Consequence-first reveal** | What surfaces first is ranked by consequence-if-missed: safety > compliance > money > convenience. | DP‑2, NN‑1 |
| **Silent success** | When nothing is wrong, nothing interrupts. Alerts earn their intrusion. | PB‑18, DP‑3 |

### 0.3 The per-workflow template
Every workflow below is specified with the same twelve headings, answering exactly what the brief requires:

**Intent · Trigger · Preconditions · Initial context** — *why the flow starts and from where.*
**Interaction Flow** — the numbered primary path; each step names its **goal**, what is **visible**, the **decision** (if any), what is **revealed** after, and — inline where it matters — **system assistance, automation, human judgement, error-prevention,** and **audit**.
**Decision Points** — each decision tagged with its **automation boundary**: `[AUTO]` the system does it · `[RECOMMEND]` it proposes, human confirms · `[ASK]` it must ask · `[HUMAN-ONLY]` never automated.
**System Responsibilities · Human Responsibilities** — the division of labour (clinical judgement and legal responsibility are **always** human).
**Context Preservation** — the breadcrumb of intent and what remains to be done.
**Exception Handling** — alternate, interrupted, and exceptional paths, plus the relevant edge conditions.
**Recovery** — recovery path, partial completion, cancel, undo, correction.
**Completion** — completion criteria **and** the next most likely task.
**Audit Trail** — who · why · when · what changed · what evidence.
**IA linkage** — the workspace, objects, hierarchy tier, and the problems (PRB) and principles (PB/DP) the flow honours.

> **The automation line that never moves.** Across all 37 flows, the software may **decide** only the mechanical and deterministic (arithmetic, matching, reconciliation, calendars, formatting). It may **recommend** the rest with reasons. It must **ask** where identity, consent, or money is at stake. And it must **never** automate **clinical judgement or legal responsibility** — those are `[HUMAN-ONLY]`, always (PB‑2, PB‑19, DP‑11/12, Law II).

### 0.4 Organisation
Flows are grouped by the IA's eleven workspaces (the pharmacist's natural jobs), in the order a day tends to move through them. The universal capability **U1 · Find-Anything** (realising WF‑18) is specified once, at the end of the Counter group, because it is invoked from inside every flow.

---

## Group A · Opening & the Daily Rhythm
*The bookends of the day — waking the shop, closing it honestly, and standing back — mapped to workspaces W1, W10, W11.*

### WF‑01 · Store Opening → *"Is the shop safe to open — did the night hold?"*

**Trigger · Preconditions · Initial context.** Arrival, shutter rising. Prior day closed (WF‑02); premises licensed and secured. The overnight state is unknown; a customer may already wait at the shutter.

**Interaction Flow.**
1. The pharmacist's only intent is *open*. Unasked, the system reveals **the one consequential fact first** — cold-chain integrity, *intact* or *excursion*, with the overnight trace behind it (or an honest *"no overnight record"*). *Goal:* know the night held. *Visible:* the integrity result **and** the exact cold stock it governs. *System:* computes integrity from the trace — no hunting. *Prevents:* any cold item reaching sale before this is resolved.
2. *If intact* → the system confirms silently and moves on (**silent success**). *If excursion* → it opens the disposition inline (→ WF‑36) and marks affected stock **non-dispensable**; the open **cannot complete** over an unresolved excursion.
3. **The float.** The system shows expected; the pharmacist counts; the system computes variance. *Reveals:* variance and its likely source.
4. **Today, preloaded.** Promises due today, money due (in/out), lots dying this month, duties carried from yesterday — surfaced quietly as the Standing Awareness, consequence-ranked, each **one hop** to its workspace. Nothing is forced.
5. *If a customer waits at the shutter* → the cold-chain check is **never** deferred, but the remaining open **parks** (U3) while the customer's need enters WF‑25; the open resumes after.

**Decision Points.** Excursion disposition `[ASK · HUMAN-ONLY]` · float count `[HUMAN]` with variance `[AUTO]` · when to open to the waiting customer `[HUMAN]`.

**System Responsibilities.** Compute cold-chain integrity; preload the day's dues and promises; compute float variance; hold the open resumable.
**Human Responsibilities.** Judge the disposition of excursed stock; count the float; decide when to open.

**Context Preservation.** The open is one continuous readiness act; parking for a customer preserves exactly what is checked-vs-remaining.
**Exception Handling.** Overnight power failure/excursion → WF‑36; no overnight record → honest *"unknown,"* never a fabricated all-clear (NN‑5); customer at the shutter → park-and-resume.
**Recovery.** An interrupted open resumes at the last checked item; a mis-count is corrected by re-count (a correction, never a silent overwrite).
**Completion.** Cold chain confirmed/dispositioned **+** float recorded **+** duties loaded = *"open and verifiably safe."* Leaves a dated readiness receipt. **Next most likely:** WF‑25 (serve the waiting customer), or WF‑10 if the van is due.
**Audit Trail.** Who opened · when · cold-chain result + trace · float counted · any excursion disposition — all by-product.
**IA linkage.** W1 · O13 Cold Store, E25 · Primary = cold-chain · dissolves PRB‑048/050/051/066/107 · PB‑9/10, DP‑2/4/14, NN‑7.

### WF‑02 · Store Closing → *"Bring the shop to an honest, safe resting state."*

**Trigger · Preconditions · Initial context.** End of trading. The day's sales and receipts are recorded. Fatigue is high; several cash streams remain to reconcile.

**Interaction Flow.**
1. Intent *close*. The system reveals the **safe-to-leave** state first: cold chain holding · expired segregated · register current · secured — each green or flagged.
2. Any **red** (an open register entry, unsegregated expired, an unresolved excursion) is surfaced with a **one-hop resolve**; the close **cannot complete** over a safety/compliance red.
3. Reconciliation is handed to WF‑03 inline.
4. Unfinished threads (parked tasks, promises) are swept and either closed now or **parked forward explicitly** to tomorrow's open.

**Decision Points.** Resolve-or-park each open duty `[HUMAN]` · accept safe-to-leave `[HUMAN]`.
**System Responsibilities.** Compute safe-to-leave; sweep open duties and parked threads; carry them to WF‑01.
**Human Responsibilities.** Resolve or consciously park each red; confirm safe to leave.
**Context Preservation.** Parked threads carry to tomorrow *with their state*; nothing relies on overnight memory.
**Exception Handling.** An unresolved excursion blocks a clean close (dispositioned first, WF‑36); interrupted close resumes.
**Recovery.** Partial close resumes; a duty that cannot close tonight is parked, not lost.
**Completion.** Safe-to-leave green **+** reconciliation done **+** threads carried = closed. **Next:** WF‑01 tomorrow.
**Audit Trail.** Who closed · when · safe-to-leave state · carried-forward duties.
**IA linkage.** W10 · E03/E20/E25 · PB‑14/5, DP‑17, NN‑3/7 · dissolves PRB‑107.

### WF‑03 · Cash Reconciliation → *"Does the drawer tell the truth?"*

**Trigger · Preconditions · Initial context.** At close (or a mid-day check). Opening float is known; the day's payments are recorded across cash, UPI, udhar, and delivery.

**Interaction Flow.**
1. The system reveals **expected vs counted** across all streams, variance computed. *System:* computes expected; *human:* counts physical cash.
2. *If it reconciles* → **silent success**. *If a variance* → the system offers a **drill into the streams** to locate it (surface-in-place), never a bare demand to "find it."
3. An **irreconcilable** variance is **carried as a flagged defect** — never forced to zero, never fabricated (INV‑16 reconciliation duty, NN‑5).

**Decision Points.** Accept reconciliation or flag a variance `[HUMAN]` · investigate `[HUMAN · system-assisted]`.
**System Responsibilities.** Compute expected and variance across streams; assist the drill.
**Human Responsibilities.** Count physical cash; judge or flag a variance.
**Context Preservation.** The variance drill overlays and returns to the reconciliation.
**Exception Handling.** A loose-cash sale still owing an entry is surfaced; interrupted reconciliation resumes.
**Recovery.** A wrong count is re-counted (correction).
**Completion.** Drawer agrees **or** variance flagged and investigated = done. **Next:** WF‑02 close.
**Audit Trail.** Reconciliation record — expected · counted · variance · flag — by-product.
**IA linkage.** W10 · E25/E18/E19 · INV‑16, CON‑3 · PB‑3/14, DP‑17 · dissolves PRB‑057/060/067.

### WF‑04 · Daily Review → *"What is today telling me that I should act on?"*

**Trigger · Preconditions · Initial context.** A quiet moment or end of day. The day's activity is recorded.

**Interaction Flow.**
1. The system surfaces the day's **actionable reads** proactively (silent otherwise), consequence-ranked: what ran out · refills now due · short-dated lots to push · CN chases pending · adherence lapses noticed.
2. Each read is a **one-hop seed** into the workspace that owns the action — carrying its reason.

**Decision Points.** Which reads to act on `[HUMAN-ONLY · strategic]`.
**System Responsibilities.** Compute the reads; carry each as a seed with context.
**Human Responsibilities.** Decide what to act on.
**Context Preservation.** A read handed to another workspace travels **as the reason** he is there.
**Exception Handling.** A read that is a data-drift artifact is caveated — *don't act on a lie* (PB‑4).
**Recovery.** None needed — a read layer performs no destructive action.
**Completion.** Reads understood, seeds handed off. **Next:** WF‑07 (order) or WF‑28 (refill outreach).
**Audit Trail.** None (read layer).
**IA linkage.** W11 · patterns over E14/E15 · PB‑11/18, DP‑4 · dissolves PRB‑077/108.

### WF‑05 · Weekly Planning → *"What is the shop telling me over weeks?"*

**Trigger · Preconditions · Initial context.** A weekly cadence; recent weeks recorded. (Realised in the IA as a W11 "standing-back" flow that seeds, but never auto-decides.)

**Interaction Flow.**
1. The system surfaces **patterns** — demand rhythm & seasonal shift · dead-stock & expiry-loss · capital stuck (udhar / dead stock) · lapsing chronic patients — each a **read with a drill**, never a raw dump.
2. Each pattern **seeds a decision** in its owning workspace: a reorder-policy adjustment (→ WF‑07), stop-buying a repeat loser (→ WF‑07/20), gentle outreach (→ WF‑28).

**Decision Points.** The strategic reads `[HUMAN-ONLY]`.
**System Responsibilities.** Compute patterns; seed decisions with context.
**Human Responsibilities.** The planning judgement.
**Context Preservation.** Patterns carry to the deciding workspace as the reason.
**Exception Handling.** A pattern born of drift is caveated (PB‑4).
**Recovery.** None (read/plan layer).
**Completion.** Patterns read, plans seeded. **Next:** WF‑07 ordering.
**Audit Trail.** None (read layer).
**IA linkage.** W11 · POL‑3/6 · PB‑11/18/20/21, DP‑4/18 · dissolves PRB‑038/043/044/087.

---

## Group B · The Counter
*One continuous workspace (W2) that morphs by what the person needs. The safety-bearing flows are given fuller depth; the universal **Find-Anything** capability (WF‑18) closes the group.*

### WF‑25 · Sell Medicines (Counter Sale) → *"Serve this person — the right medicine, correctly, now."*

**Trigger · Preconditions · Initial context.** A person at the counter with a request — spoken, a worn strip, a paper/phone prescription, an OTC ask. Shop open (WF‑01); stock entered. The person is a **Customer** who is frequently **not** the Patient; a queue waits; the Standing Awareness sits alongside.

**Interaction Flow** *(the counter spine: identify → clear → select batch → counsel → record → settle; each step reveals the next).*
1. **Identify.** The pharmacist names, scans, or shows the request; the system resolves it (Find-Anything overlay) to the exact product and reveals, as **one indivisible answer**, *availability (physical-truth-aware) · lawful price (this batch's MRP) · schedule flag.* *Error-prevention:* identify, never guess — a worn strip yields a **proposed match to confirm**; a near-twin scan is **flagged for a visual check**; a false zero prompts a **physical check**, not a flat "not available."
2. **Situation surfaces.** If the person is known, their **whole situation** (regimen, adherence, duplication risk, udhar) appears **without opening anything**.
3. **Clear for safety.** Duplication/interaction flags and the schedule duty surface; the pharmacist judges. A **scheduled** item routes to WF‑27 (register inline); a **prescription-required** item routes to WF‑26 (verify). *Decision:* safe to dispense? `[RECOMMEND flags · HUMAN-ONLY clinical judgement]`.
4. **Select batch.** The system **proposes the first-expiry lot** with its expiry; the pharmacist accepts or **reaches behind** (the sanctioned trust exception, POL‑2). The chosen batch **binds** to the sale. `[RECOMMEND · human override honoured and recorded]`.
5. **Counsel.** The counsel points for this medicine surface; the pharmacist gives them (BF/AF, drowsiness, finish the course).
6. **Record + settle.** The system computes the bill (**price ≤ MRP**, blocked at source if exceeded), ties the **four knots** (stock · cash · tax · traceability), and captures the settlement — cash / UPI / udhar (→ WF‑32 if credit). *Prevent:* a scheduled sale **cannot finalise without its register entry**; a scheduled item **cannot be billed as general**.

**Decision Points.** Identity-for-clinical `[HUMAN]` · safe-to-dispense `[HUMAN-ONLY]` · batch selection `[RECOMMEND]` · substitution `[ASK · HUMAN]` · settlement method `[HUMAN]` · bill computation & knot-tying `[AUTO once decided]`.
**System Responsibilities.** Resolve identity; surface availability/price/schedule/situation; propose the batch; compute the bill; tie the four knots; **prevent** over-MRP and register-skip; produce the receipt.
**Human Responsibilities.** Identify without guessing; the clinical clearance; the batch judgement; counsel; refusal. Clinical judgement and legal responsibility are **never** automated.
**Context Preservation.** An interruption **parks the half-rung sale untouched**; a pivot (patient history, a substitution, provenance) overlays and **returns**. Multiple concurrent sales coexist **without cross-contamination**.
**Exception Handling.** Customer interruption → park (U3). Concurrent customers → several parked sales (WF‑31). Phone/photo order → blind, **doubled** verification (WF‑34). False stockout → physical-check prompt (WF‑29). Refusal (no Rx, duplication, forgery) → **recorded, dignified refusal**. Refuses a name for a scheduled sale → honest *"unknown,"* **never fabricated**. Scanner/printer failure → **hand-key fallback; the floor never stops**.
**Recovery.** A partial sale resumes; a cancel voids cleanly (nothing half-committed); a wrong line is **corrected before finalise** (prevented, not patched); a **completed** sale is reversed only via WF‑33, never a silent edit.
**Completion.** Four knots tied **+** counsel given **+** register made if scheduled **+** batch bound = *served and recorded* — the bill **is** the receipt. A recorded refusal also completes. **Next most likely:** the next person (WF‑25), or settle udhar (WF‑32).
**Audit Trail.** Who dispensed · to/for whom (Patient ≠ Customer) · which batch · when · price ≤ MRP · counsel · register if scheduled · any refusal — by-product.
**IA linkage.** W2 · O1/O2/O3/O8 · Primary = safety facts · dissolves PRB‑029/030/033/041/058/060/061/063/068 · PB‑1/2/3/12/13, Laws I/II/III/V/IX, DP‑1/2/10/11/15 · INV‑1/2/3/6/11, CON‑1/7/8, POL‑1/2/7.

### WF‑26 · Prescription Intake & Verification → *"Is this real, current, and for whom — can I dispense against it?"*

**Trigger · Preconditions · Initial context.** A prescription is presented (paper, photo, or phone). At the counter. It may be illegible, forged, reused, or stale.

**Interaction Flow.**
1. **Capture.** The pharmacist presents the paper/photo; the system captures and **retains** it and, where able, **proposes a reading** of items/strengths from the clinical pattern — a suggestion to confirm, **never an auto-fill**. A genuinely two-way reading **escalates to call the prescriber**. `[AI proposes · HUMAN-ONLY confirms]`.
2. **Verify genuineness & currency.** The system surfaces what it can (is this reused/stale?); the pharmacist judges. `[RECOMMEND currency flag · HUMAN-ONLY genuineness]`.
3. **Identify prescriber & patient** by identity; ambiguity → consult the prescriber `[HUMAN]`.
4. On clear → hand to dispensing (WF‑25 for items, WF‑27 for scheduled ones) with the **authorisation bound**. On suspect → **gentle, recorded refusal**.

**Decision Points.** Reading resolution `[RECOMMEND / HUMAN]` · genuineness & currency `[HUMAN-ONLY]` · refuse `[HUMAN]`.
**System Responsibilities.** Capture and retain the prescription; propose a reading; flag currency/reuse; bind authorisation to the dispense; keep it producible.
**Human Responsibilities.** Resolve ambiguity (call if needed); judge genuineness; refuse a forgery gently.
**Context Preservation.** The prescription stays bound through the dispense; a call to the prescriber parks and returns.
**Exception Handling.** Illegible → call the prescriber. Forged/reused → refuse, record. Phone/voice → **no scheduled dispense on voice alone**. Partial dispense against a valid script → record what's dispensed, keep the balance open.
**Recovery.** A mis-read is corrected **before** dispense (prevented); a refused script does not recover — a corrected genuine one is a new intake.
**Completion.** Authorisation verified and bound, **or** refused and recorded. **Next:** WF‑25 / WF‑27.
**Audit Trail.** Prescription retained and producible; prescriber · patient · items · validity; any refusal reason (INV‑21).
**IA linkage.** W2 · O5 Prescription · dissolves PRB‑069/071/073 · PB‑2/19, DP‑11/19 · INV‑1/15/21, CON‑7.

### WF‑27 · Dispense Scheduled Medicines → *"Dispense this lawfully — with the register made now, not later."*

**Trigger · Preconditions · Initial context.** A scheduled item to dispense (from WF‑25/26). A valid, current prescription verified (WF‑26). A watching queue exerts the single greatest pressure to skip the register.

**Interaction Flow.**
1. The scheduled nature is **already flagged** (from identify). The system opens the **register capture inline and unskippable** — patient · drug · quantity · prescriber · date — **pre-filled** from the verified prescription where known, the human confirming. *Prevent:* the sale **cannot finalise** without the register entry; the item **cannot** be reclassified as general.
2. Batch selection and counsel proceed as WF‑25, with the **retained-prescription link** bound.
3. **Settle.** The register entry, the retained prescription, and the sale are **one bound act**.

**Decision Points.** Confirm register fields `[HUMAN confirms pre-fill]` · batch `[RECOMMEND]` · dispensing clearance `[HUMAN-ONLY]`.
**System Responsibilities.** Enforce the inline register; pre-fill from the prescription; bind register + prescription + sale; block skip and mis-classification; keep the record producible.
**Human Responsibilities.** Confirm the register's accuracy; the dispensing judgement; counsel.
**Context Preservation.** An interruption mid-register leaves it **visibly incomplete** and **blocks finalise** until resolved — never a silent finalise.
**Exception Handling.** Customer refuses a name → honest *"unknown,"* never fabricated (NN‑5, CON‑2), with the compliance implication surfaced (the law may require refusal). No valid prescription → refuse. Rush/queue pressure → **the register is held**; speed is given only to the mechanical.
**Recovery.** An interrupted register resumes exactly; a wrong field is corrected **before** finalise.
**Completion.** Register made **+** prescription retained **+** batch bound **+** settled = lawfully dispensed. **Next:** the next person (WF‑25).
**Audit Trail.** The **register entry itself** (the statutory record) · prescription retention · batch · who · when — the defensible core (INV‑2).
**IA linkage.** W2 · O5/O8, E20 register · Primary = schedule duty · dissolves PRB‑062/072/081 · PB‑3/14, DP‑15, NN‑11 · INV‑2, CON‑2.

---

### WF‑28 · Chronic Patient Refill & Adherence Check → *"Refill safely, and catch what the numbers are telling me."*

**Trigger · Preconditions · Initial context.** A chronic patient at the counter for a repeat. The patient is known; the regimen is on record. The queue presses while the insulin ritual must stay unhurried.

**Interaction Flow.**
1. On identify, the patient's **whole situation** surfaces — regimen · refill rhythm & adherence signal · cold-chain needs · notebook change-signal.
2. *"Same as always"* is treated as **history, not authorisation** — the system surfaces the current authorisation and any regimen **drift**; the pharmacist judges. `[RECOMMEND drift · HUMAN-ONLY]`.
3. **Adherence.** A late/stretched refill is surfaced; the pharmacist decides on a gentle nudge or referral. `[RECOMMEND · HUMAN]`.
4. **Change-signal** (rising readings) → a gentle referral this week `[HUMAN]`. **Affordability** → an honest cheaper equivalent surfaced `[RECOMMEND]`.
5. Cold-chain handover if insulin (conditioned pack + *"refrigerate at once"*), then dispense proceeds as WF‑25/27.

**Decision Points.** Authorisation currency `[HUMAN-ONLY]` · adherence action `[HUMAN]` · referral `[HUMAN]` · affordability substitution `[ASK]`.
**System Responsibilities.** Surface the whole situation, the adherence signal, drift, and affordability options; carry the refill rhythm forward for the next nudge.
**Human Responsibilities.** Judge authorisation, adherence, and referral; counsel.
**Context Preservation.** The situation persists; a pivot to history returns.
**Exception Handling.** A lapsed patient (long gap) is surfaced **sensitively** — never "win back the dead"; a deceased patient is closed gently; queue pressure is held.
**Recovery.** As WF‑25.
**Completion.** Refilled safely **+** adherence noted **+** rhythm updated. **Next:** WF‑25, or seed outreach (WF‑04).
**Audit Trail.** Dispense **+** register if scheduled **+** counsel **+** any referral note.
**IA linkage.** W2 · O3 · dissolves PRB‑076/077/078/079/080 · PB‑11/13/22, DP‑4/11 · POL‑3, INV‑15.

### WF‑29 · Handle Stockout at Counter → *"It's not on the shelf — save the need and the trust."*

**Trigger · Preconditions · Initial context.** A requested item shows unavailable. At the counter. Urgency varies; false stockouts are common.

**Interaction Flow.**
1. First, distinguish a **false stockout** — if the record says zero but drift is possible, the system prompts a **physical check** before "not available." *Prevent:* losing a sale on stock he actually holds.
2. If truly out → the system offers, ranked by the request's **urgency**: an **honest substitution** (same molecule/strength/form), a **peer borrow** (→ WF‑30), or **"by morning" + a tracked callback**. `[RECOMMEND · HUMAN chooses]`.
3. The chosen path executes; a callback promise is **captured, not remembered**; a *"ran out today"* note seeds reorder (WF‑04/07).

**Decision Points.** Real-or-false stockout `[HUMAN checks]` · which recovery `[HUMAN]` · substitution `[ASK]`.
**System Responsibilities.** Flag a likely false stockout; propose substitution/borrow/callback; capture the callback; seed reorder.
**Human Responsibilities.** Confirm the stockout; choose the recovery; the substitution judgement.
**Context Preservation.** Stockout handling stays in the sale context; the callback lives in the Standing Awareness.
**Exception Handling.** Market-wide shortage → foresight surfaced; a scheduled item borrowed must stay traceable (→ WF‑30).
**Recovery.** An un-kept callback is resurfaced; a substitution is reversed via WF‑33.
**Completion.** Need met, or converted to "by morning" with a tracked callback **+** reorder seeded. **Next:** WF‑30 or WF‑07.
**Audit Trail.** Substitution recorded; borrow traceable; callback tracked.
**IA linkage.** W2 · O1 · dissolves PRB‑041/042/044 · PB‑6/20, DP‑10 · POL‑8, INV‑17.

### WF‑30 · Inter-Pharmacy Borrowing / Lending → *"Get this urgent strip from (or to) a peer — traceably."*

**Trigger · Preconditions · Initial context.** An urgent stockout (WF‑29) or a peer's request. A peer relationship exists. Trust-based and systemless today.

**Interaction Flow.**
1. The pharmacist records a borrow/lend against the peer; the system captures the item, the **batch** (essential for scheduled items), and the **reciprocal tally**. *Prevent:* an untraceable scheduled movement.
2. The movement stays **traceable across both books**; the return/settlement of the borrow is tracked.

**Decision Points.** Borrow/lend with whom `[HUMAN]` · which item `[HUMAN]`.
**System Responsibilities.** Record the movement with batch traceability; track the reciprocal tally; keep it inspection-safe.
**Human Responsibilities.** The trust decision.
**Context Preservation.** Returns to the stockout/sale it served.
**Exception Handling.** Scheduled stock must stay traceable on **both** sides; a borrow not returned is surfaced.
**Recovery.** Reconcile the tally.
**Completion.** Movement recorded and traceable, need met. **Next:** WF‑25 to complete the sale.
**Audit Trail.** The borrow/lend with batch, both sides.
**IA linkage.** W2 · dissolves PRB‑042 · PB‑7, DP‑16 · POL‑8, INV‑6/20.

### WF‑31 · Manage Counter Queue & Impatient Customers → *"Serve everyone fairly and safely without losing anyone."*

*Not a destination — the **concurrency behaviour** of the Counter. The UX makes switching between people free so the human reserve is spent on people, not on remembering places.*

**Trigger · Preconditions · Initial context.** Multiple concurrent customers / a queue building. At the counter. Emotional labour is high; the un-careful "faster version" tempts.

**Interaction Flow.**
1. Each waiting person is a **parked context** (a half-rung sale, a set-aside promise); the pharmacist switches freely and the system holds each **intact**.
2. The system hands a **burst of speed to the mechanical** (instant identify/price/print) and **holds the safety pause** for the deliberate steps (register, verification) — the version that skips safety is designed out.
3. Fairness and dignity: a queue-jumper is folded in **without shaming**; a shy customer's privacy is honoured. The emotional labour stays human; only the **switching cost is removed**.

**Decision Points.** Arbitration order — by **consequence, not volume** `[HUMAN]` · speed-vs-pause (the system **enforces** the pause on safety steps).
**System Responsibilities.** Hold every parked context; accelerate the mechanical; **enforce** the safety pause; never let a half-served sale be lost.
**Human Responsibilities.** The risk-ranked arbitration; the emotional labour; dignity.
**Context Preservation.** *The* central guarantee — no one's half-served sale is lost; switching costs **zero**.
**Exception Handling.** A customer leaves mid-sale → the parked sale is held or cancelled cleanly; a phone call mid-queue → tracked (WF‑34/callback).
**Recovery.** Any abandoned context resumes or cancels cleanly.
**Completion.** Everyone served or explicitly held; **nothing lost**. **Next:** WF‑25.
**Audit Trail.** None inherent; the underlying sales carry their own audit.
**IA linkage.** W2 · Part 7 · dissolves PRB‑101/102/105/106 · PB‑5/12/22, DP‑5/7/8, NN‑8.

### WF‑33 · Customer Returns → *"Take this back correctly — protect the stock and the record."*

**Trigger · Preconditions · Initial context.** A customer brings dispensed medicine back (changed mind or prescription). The original Sale usually exists; the condition varies.

**Interaction Flow.**
1. The system brings forward the **original Sale** (via the bill or the patient) in context; the reason for return is captured. *(Surface-in-place — no jump to a "returns module.")*
2. **Guarded re-verification**: batch identity and physical condition are re-verified **before any re-entry**. *Prevent:* boxless/unconfirmable stock re-entering saleable holdings (CON‑10). Confirmable good stock may re-enter; else it is segregated/disposed.
3. The Sale is reversed (partial or full); settlement/credit adjusted; stock restored or routed to segregation.

**Decision Points.** Accept the return `[HUMAN]` · re-entry vs segregate `[RECOMMEND on identity/condition · HUMAN confirms]`.
**System Responsibilities.** Retrieve the original Sale; guide re-verification; **prevent** unsafe re-entry; reverse the Sale; adjust stock and money.
**Human Responsibilities.** Judge condition; the re-entry decision.
**Context Preservation.** The return happens **at the counter, in the original Sale's context**.
**Exception Handling.** No original Sale → a guarded, recorded exception. A scheduled item returned → register implications surfaced. Boxless/loose → **cannot re-enter**; segregate or dispose.
**Recovery.** A return made in error is corrected by a **new linked entry**, never a silent edit; a partial return keeps the rest.
**Completion.** Reversed **+** stock correctly routed **+** money adjusted. **Next:** WF‑25.
**Audit Trail.** The reversal linked to the original Sale · the re-verification result · the disposition — by-product.
**IA linkage.** W2 · O11 · CON‑10, INV‑5 · PB‑4/7, DP‑16/17.

### WF‑18 · Find-Anything *(universal capability U1)* → *"find Dolo 650 / this worn strip / Mrs. Mehta — without leaving what I'm doing."*

*Realises the frozen WF‑18 (Locate Medicines) as the IA's universal capability **U1**. It is invoked from **inside** any flow above and below, never as a destination.*

**Trigger · Preconditions · Initial context.** Any lookup, from within any flow. No preconditions. The pharmacist is mid-task.

**Interaction Flow.**
1. He names, scans, or speaks a fragment; the system resolves it (a name, a scanned strip, a spoken fragment) to the object and answers in **one breath**: *do I have it · where · from which batch and how fresh · at what lawful price · for whom last · from which distributor.*
2. It **overlays** the current task and **returns** him to it — never a navigation away. From the result he can pivot (U2 provenance, a W4 order seed) still carrying his original thread.

**Decision Points.** None inherent (a lookup); acting on the result belongs to the calling flow.
**System Responsibilities.** Resolve identity from partial input; answer the whole first question at once; preserve the calling context.
**Human Responsibilities.** Interpret and act.
**Context Preservation.** *The* point — the lookup **never costs the current task**.
**Exception Handling.** An ambiguous match → **disambiguation**, never an arbitrary auto-pick; a false zero → a physical-check prompt.
**Recovery.** Dismiss returns exactly to the task.
**Completion.** The question answered; he returns to his thread. **Next:** whatever the calling flow needed.
**Audit Trail.** None (a read); acting on the result carries its own audit.
**IA linkage.** U1 (realises WF‑18) · O1/O2/O3 · DP‑9, PB‑10 · dissolves PRB‑018/035/040/041/069.

---

## Group C · Receiving & Putting Away Stock
*The one gate where a shipment's honesty is decided (W3). The seven flows chain into one continuous act; each hands to the next without a context switch.*

### WF‑10 · Receiving Shipment → *"The van's here — take custody without signing away liability blind."*

**Trigger · Preconditions · Initial context.** A shipment arrives; an order was placed (WF‑07). The delivery boy wants an immediate signature; the horn presses; the counter never pauses.

**Interaction Flow.**
1. On arrival, the system brings forward the **order placed**, so *what should be here* sits beside the crate.
2. The pharmacist takes custody; the system opens an **accept-with-exceptions** receipt — verification (WF‑13) and invoice (WF‑11/12) fold in — so the **signature accepts liability only for what is verified or marked**. *Prevent:* blind acceptance of unaccountable (esp. scheduled/cold) stock.
3. Exceptions are marked **before** signature (→ WF‑14).

**Decision Points.** Accept / reject / accept-with-exceptions `[HUMAN]` · sign `[HUMAN]`.
**System Responsibilities.** Bring the order forward; open the receipt; capture exceptions before signature; hold it resumable.
**Human Responsibilities.** The acceptance judgement; verify before signing.
**Context Preservation.** The receipt is one resumable act; an interruption parks at the last line.
**Exception Handling.** Signature pressure → accept-with-exceptions. Partial delivery → record what came, keep the remainder open. Whole consignment refused → signature withheld.
**Recovery.** Interrupted receiving resumes at the last verified line.
**Completion.** Custody taken, exceptions marked, accepted or rejected → hands to WF‑13/11. **Next:** WF‑13.
**Audit Trail.** The Goods Receipt with acceptance + exceptions.
**IA linkage.** W3 · O7, E09 · dissolves PRB‑014/017/018 · PB‑14, DP‑15/17 · INV‑12.

### WF‑11 · Import Purchase Invoice → *"Get this invoice in without hunting or re-keying."*

**Trigger · Preconditions · Initial context.** An invoice to enter after receipt; buried in WhatsApp/portals; connectivity is weak.

**Interaction Flow.**
1. The system **ingests** the invoice from its channel into one place — no archaeology.
2. Unmatched lines are surfaced for **identity mapping** — the system proposes the exact product (*500, not 250*) with confidence; the human confirms; ambiguity **forces disambiguation**. *Prevent:* storing a confident wrong number (NN‑5). `[RECOMMEND · HUMAN confirms]`.
3. The paper-equivalent record **produces itself** (no manual filing chore).

**Decision Points.** Line mapping `[RECOMMEND / HUMAN]` · disambiguation `[HUMAN]`.
**System Responsibilities.** Ingest; propose mappings; force disambiguation; **never** store an unreconciled value as confident; produce the filed record.
**Human Responsibilities.** Confirm mappings; disambiguate.
**Context Preservation.** A portal logout or weak signal **does not lose progress** (offline-first, resumable).
**Exception Handling.** Unmatched line → disambiguate. Weak signal/logout → resume. A wrong map → prevented at source.
**Recovery.** Resumable import; a mis-map corrected before commit.
**Completion.** Invoice imported, lines mapped, filed and producible → hands to WF‑12. **Next:** WF‑12.
**Audit Trail.** The invoice record, producible (INV‑22).
**IA linkage.** W3 · O7, E08 · dissolves PRB‑019/020/021/022/023 · PB‑4/15, DP‑10/13/17, NN‑5 · INV‑22.

### WF‑12 · Verify Purchase Invoice → *"Do the invoice, the order, and the goods agree?"*

**Trigger · Preconditions · Initial context.** An imported invoice (WF‑11) and received goods (WF‑13) are both present.

**Interaction Flow.**
1. The system performs the **three-way match** (invoice ↔ order ↔ physical) and surfaces **only the discrepancies**; clean lines pass silently (consequence-first).
2. Rates, tax, and scheme values reconcile for later settlement; a mismatch → WF‑14.

**Decision Points.** Accept the reconciliation or raise a discrepancy `[HUMAN]`.
**System Responsibilities.** Auto-reconcile; surface only exceptions; capture rates/tax/scheme for W5.
**Human Responsibilities.** Judge the exceptions.
**Context Preservation.** The match sits with the receipt; a discrepancy opens WF‑14 inline.
**Exception Handling.** Rate/scheme mismatch → WF‑14; self-concealing shorts are caught by the match.
**Recovery.** A mis-reconciliation corrected.
**Completion.** Reconciled, or discrepancies raised → hands to WF‑14 or closes the PO. **Next:** WF‑14 or WF‑15.
**Audit Trail.** The reconciliation + any discrepancy.
**IA linkage.** W3 · O7, E08/E10 · dissolves PRB‑024 · DP‑12 · INV‑22.

### WF‑13 · Verify Physical Shipment → *"Count and check every line before it enters shelf and record."*

**Trigger · Preconditions · Initial context.** Goods received (WF‑10), custody taken. Squatting at floor level; interruptions arrive.

**Interaction Flow.**
1. The system guides a **line-by-line** verification: **count** (never trust "ten"), **capture batch + expiry** (scan/vision, not eyes under a flickering tube), and **flag short-dated** and **cold-arrival** issues. *Prevent:* a wrong batch shelved silently (NN‑6).
2. Each line is checked or flagged; the crate is a **resumable** act — an interruption parks at the last certain line.

**Decision Points.** Accept a line / flag a discrepancy `[HUMAN]` · cold-arrival disposition `[ASK → WF‑36]`.
**System Responsibilities.** Guide the check; capture batch/expiry; flag short-dated/warm; hold resumable; **block** wrong-batch shelving.
**Human Responsibilities.** Count; judge condition; disposition a warm cold-item.
**Context Preservation.** Resume at the last verified line; done-vs-remaining shown.
**Exception Handling.** Wrong batch → block silent shelving, reconcile identity. Borderline-warm cold item → WF‑36, non-dispensable pending judgement. Interruption → park.
**Recovery.** Resumable; a mis-count re-counted.
**Completion.** All lines verified/flagged, batches captured → hands to WF‑15/16. **Next:** WF‑14 (if discrepancy) or WF‑15.
**Audit Trail.** The verified receipt with batches, short-dated, cold-arrival.
**IA linkage.** W3 · O2, E03/E09 · dissolves PRB‑015/016/026/046/051/052 · PB‑6/7, DP‑14/16, NN‑6 · INV‑8/12.

### WF‑14 · Resolve Shipment Discrepancies → *"Turn a short/wrong line into a chased claim, not an eaten loss."*

**Trigger · Preconditions · Initial context.** A discrepancy (WF‑12/13), turned into a defensible re-counted claim. The distributor will resist; the error self-conceals.

**Interaction Flow.**
1. The system captures the discrepancy (short / wrong-batch / substitute / missing-scheme / breakage) with **evidence**; the pharmacist raises it. *Prevent:* a silent, eaten loss.
2. The **credit-note chase** is tracked **promise → money** (no margin-note memory); it **seeds the payable adjustment** in W5.

**Decision Points.** Raise the claim `[HUMAN]` · accept/dispute a CN `[HUMAN]`.
**System Responsibilities.** Capture the discrepancy + evidence; track the CN to settlement; seed W5.
**Human Responsibilities.** Raise and hold the claim; judge a disputed CN.
**Context Preservation.** The discrepancy carries to W5, where the CN nets the payable.
**Exception Handling.** A disputed CN → carried and chased. A CN that never lands → resurfaced **before** payment.
**Recovery.** A wrongly-raised discrepancy is withdrawn by a linked entry.
**Completion.** Discrepancy raised + CN tracked → seeds W5. **Next:** WF‑17.
**Audit Trail.** The discrepancy + CN lifecycle.
**IA linkage.** W3 → W5 · O11, E10/E11 · dissolves PRB‑024/025 · DP‑4/17 · INV‑22.

### WF‑15 · Generate / Apply Barcodes → *"Make this stock scannable and correctly priced to its batch."*

**Trigger · Preconditions · Initial context.** Verified goods to shelve; batches captured (WF‑13). Factory codes are unknown; one product carries several MRPs; labels/printers fail.

**Interaction Flow.**
1. The system resolves each product's identity/code (proposing known matches, teaching only true unknowns) and **binds price to the batch MRP** — one product, several lawful ceilings handled. *Prevent:* over-MRP from mingled prices.
2. Labelling proceeds; a roll-low or printer-jam is **forewarned and never blocks** (fallback path).

**Decision Points.** Confirm a new code mapping `[HUMAN]`.
**System Responsibilities.** Resolve codes; bind per-batch MRP; forewarn consumables; provide the fallback.
**Human Responsibilities.** Confirm unknown-code mappings.
**Context Preservation.** Flows straight into shelving (WF‑16).
**Exception Handling.** Cold item (labels won't stick) → alternate identification. Price revision → per-batch handled, no re-label hunt. Printer jam → fallback.
**Recovery.** A mis-label corrected before shelving.
**Completion.** Scannable + priced-to-batch → hands to WF‑16. **Next:** WF‑16.
**Audit Trail.** The code/price binding.
**IA linkage.** W3 · O1/O2, E01/E03 · dissolves PRB‑027/028/031/032/033 · DP‑14/16 · INV‑14.

### WF‑16 · Shelf Medicines → *"Put each item where it belongs — findable, rotated, safely separated."*

**Trigger · Preconditions · Initial context.** Labelled goods, scannable and priced (WF‑15). The space war; look-alike separations; the abandoned heap.

**Interaction Flow.**
1. The system **proposes placement** (fast-mover reach, FEFO-forward, look-alike separation) and **records the location** — externalising the Stock Map so retrieval is guided and shareable. *Prevent:* a dangerous look-alike shelved together.
2. FEFO rotation (old forward) is guided; an unplaced **heap** is an explicit *"to-be-shelved"* state, **not memory**.

**Decision Points.** Accept/override placement `[RECOMMEND / HUMAN]` · look-alike separation `[HUMAN confirms]`.
**System Responsibilities.** Propose placement; record location; guide FEFO; hold the "to-be-shelved" state.
**Human Responsibilities.** The placement and separation judgement.
**Context Preservation.** An interruption parks the shelving; the heap is **findable by anyone**, not just the owner.
**Exception Handling.** No space → demote a slow-mover (guided). Interruption → heap state held. A misplaced strip → re-locate.
**Recovery.** Resumable shelving; a misplacement corrected.
**Completion.** Placed + located + rotated + separated → stock live and findable. **Next:** WF‑25 (now sellable) / WF‑19 (expiry watch begins).
**Audit Trail.** The location + placement record.
**IA linkage.** W3 · O2, E04 · dissolves PRB‑035/036/037/040/052 · PB‑10/21, DP‑4/18 · INV‑9, CON‑4.

---

## Group D · Ordering, Schemes & Money
*The tired-end-of-day thinking (W4) and the settlement it later demands (W5), plus community credit (W7).*

### WF‑07 · Order Medicines → *"Buy what I need, from the best supplier, without guessing blind."*

**Trigger · Preconditions · Initial context.** Reorder cadence, a stockout seed, or a cutoff pressing. Stock reconciled enough to trust. Aching legs, a corrupted list, four channels.

**Interaction Flow.**
1. The system presents a **reorder proposal reconciled to physical reality** (not the corrupted list), carrying the pharmacist's shelf-overlay and per-item **demand signal** (rhythm, upcoming refills, replacement speed, shelf life). `[RECOMMEND depth · HUMAN adjusts]`.
2. Per-item **supplier** proposed across the five variables; **threshold allocation** optimised to fill each van cheaply. `[RECOMMEND · HUMAN chooses]`.
3. Scheme valuation folds in (→ WF‑08); a new brand is hedged small (→ WF‑09).
4. The plan is expressed **per channel** (app/phone/paper) with **read-back** for voice; an offline draft survives a logout.

**Decision Points.** Depth `[RECOMMEND / HUMAN]` · supplier `[RECOMMEND / HUMAN]` · scheme quantity `[HUMAN-ONLY]` · new-brand hedge `[HUMAN]`.
**System Responsibilities.** Reconcile availability; propose depth and supplier; optimise thresholds; value schemes; express per channel; hold the offline draft.
**Human Responsibilities.** The judgement on depth, supplier, scheme, and the new brand.
**Context Preservation.** An app logout does not lose the order; a stockout seed pre-fills a line.
**Exception Handling.** False-stockout over-order → physical reconcile first. Logout → offline draft. Market shortage → foresight surfaced.
**Recovery.** Resumable order; a wrong line edited before placing.
**Completion.** Planned + allocated + placed → seeds WF‑10. **Next:** WF‑10 (on arrival).
**Audit Trail.** The placed Purchase Orders.
**IA linkage.** W4 · O1/O6, E07 · dissolves PRB‑001/002/003/004/005/006/043/108 · PB‑10/17/19/20, DP‑4/11/12/13 · POL‑5/6.

### WF‑08 · Evaluate Distributor Scheme → *"Is this deal real, or a short-dated trap?"*

**Trigger · Preconditions · Initial context.** A scheme offer (from a rep or at ordering). An honest demand estimate is needed. Schemes are engineered to make him lose while feeling he won.

**Interaction Flow.**
1. The system computes **landed cost per sellable strip** — discounting the free quantity by the probability of selling before expiry — and compares competing schemes.
2. It **flags a too-sweet scheme as possible short-dated bait**; promised free-goods are noted to **verify on arrival** (→ WF‑13, CON‑11).

**Decision Points.** Take the scheme at what quantity `[HUMAN-ONLY]` · refuse the over-buy tier `[HUMAN]`.
**System Responsibilities.** Compute landed cost; flag bait; carry free-goods to receiving.
**Human Responsibilities.** The buy judgement; resisting over-buying.
**Context Preservation.** The scheme decision folds into the order (WF‑07); free-goods carry to WF‑13.
**Exception Handling.** Short-dated bait → flagged. Over-generous tier → the discipline is held.
**Recovery.** A scheme reconsidered before the order places.
**Completion.** Scheme valued and decided → folds into WF‑07. **Next:** WF‑07 / WF‑13.
**Audit Trail.** The scheme record + free-goods to verify.
**IA linkage.** W4 · O10, E02 · dissolves PRB‑009/010/011/012/013 · PB‑8/20, DP‑2 · CON‑5/11.

### WF‑09 · Medical Representative Visit → *"Hear the rep, discount the hype, decide the small bet."*

**Trigger · Preconditions · Initial context.** An MR visits mid-shop — an interruption. His claims ("the doctors are writing it") must be discounted.

**Interaction Flow.**
1. The visit is a **parkable interruption** — the counter is not abandoned; the rep's scheme/new-brand is **captured for later evaluation** (→ WF‑08/07), not decided on the spot.
2. A new brand is hedged with a **small first order**; the rep's uptake claim is recorded to discount.

**Decision Points.** Stock the new brand (small hedge)? `[HUMAN]`.
**System Responsibilities.** Capture the offer/claim for later; park the counter cleanly.
**Human Responsibilities.** Discount the claim; the small-bet judgement.
**Context Preservation.** The visit parks and resumes the counter; the offer seeds WF‑08/07.
**Exception Handling.** An insistent rep → the offer is captured, the decision deferred.
**Recovery.** None (a capture).
**Completion.** Offer captured, hedge decided → seeds WF‑07/08. **Next:** WF‑07.
**Audit Trail.** The captured offer.
**IA linkage.** W4 · E01/E02 · dissolves PRB‑007/012 · PB‑19, DP‑11.

### WF‑06 · Monthly Settlement → *"Square each distributor's month at the true net."*

**Trigger · Preconditions · Initial context.** Monthly cadence; invoices, CNs, returns, and schemes captured. Today's AP memory is a paper margin note.

**Interaction Flow.**
1. The system reconciles each distributor's **net** across *invoices − pending CNs − disputed returns + scheme adjustments* — one view, no archaeology.
2. Settlement proceeds per due date (→ WF‑17).

**Decision Points.** Settle how much `[HUMAN]` · chase which CN first `[HUMAN]`.
**System Responsibilities.** Reconcile the net across all sources; surface pending recoveries.
**Human Responsibilities.** The settlement judgement.
**Context Preservation.** Each distributor's month is one view; a return/CN pivots to its origin and returns.
**Exception Handling.** A CN pending → chased before settling. A non-returnable write-off → visible.
**Recovery.** A mis-settlement corrected by a linked entry.
**Completion.** Each distributor squared at true net. **Next:** WF‑17.
**Audit Trail.** The settlement reconciliation.
**IA linkage.** W5 · O6, E08/E11 · dissolves PRB‑110 · DP‑17 · INV‑22, CON‑6.

### WF‑17 · Distributor Payments → *"Pay Gayathri — the true net, on time, nothing pending forgotten."*

**Trigger · Preconditions · Initial context.** A due date from the payables calendar; the net computed. The rolling AP calendar once lived only in his head.

**Interaction Flow.**
1. The system surfaces the **due date + true net** with **all six components on one surface** — outstanding invoices, pending CNs, returns, schemes, recent orders, payment history *(the IA's context-preservation exemplar)*.
2. Pending CNs are surfaced to **chase before paying**; payment is recorded; the payable closes.

**Decision Points.** Chase-or-pay `[HUMAN]` · amount `[HUMAN]`.
**System Responsibilities.** Compute due/net; surface the six components; apply CNs; record payment.
**Human Responsibilities.** The chase-and-pay judgement.
**Context Preservation.** The six-in-one view; a component pivots to its origin (invoice → W3, return → W6) and **returns**.
**Exception Handling.** A CN that never landed → chase first. A disputed return → pay **net** of it, not in full.
**Recovery.** A wrong payment corrected by a linked entry, never silent.
**Completion.** Paid at true net, CNs applied, disputes carried **visibly**. **Next:** the next due date; W10 reconciliation.
**Audit Trail.** The payment + reconciled payable.
**IA linkage.** W5 · O6, E06/E08/E11/E19 · dissolves PRB‑025/056/083/109/110 · PB‑10/20, DP‑4/17 · CON‑6, INV‑22.

### WF‑32 · Customer Credit (Udhar) → *"Extend, track, and recover credit — with dignity, and as a proper record."*

**Trigger · Preconditions · Initial context.** A credit sale at the counter, or a reminder/settlement. Rush-credit evaporates; asking to be paid carries shame.

**Interaction Flow.**
1. At the counter, a credit is **one-tap captured as a proper billed Sale** (never a separate book), with the person's **balance and history** surfaced to inform the extend decision. *Prevent:* rush-credit lost; a scheduled item on credit **still needs its register**.
2. In the receivables view, balances and ageing are visible; a reminder is a **dignity-preserving, private** nudge; a write-off is recorded **forgiveness**.

**Decision Points.** Extend credit `[HUMAN-ONLY · judged on the person, never a score]` · remind `[HUMAN]` · forgive `[HUMAN]`.
**System Responsibilities.** Capture credit as a billed Sale; compute balances/ageing; time a private reminder; **never** expose one debt to bystanders; **never** auto-refuse by score.
**Human Responsibilities.** The extend / remind / forgive judgements.
**Context Preservation.** Credit lives inside the counter; the balance surfaces **with the person**.
**Exception Handling.** A stranger asking credit → history surfaced, judgement human. Scheduled-on-credit → register enforced. A debt to forgive → private, recorded.
**Recovery.** A mis-entered credit corrected by a linked entry.
**Completion.** Captured / tracked / reminded / forgiven. **Next:** WF‑25, and W10 reconciliation (the udhar stream).
**Audit Trail.** Credit Entries ↔ their Sales.
**IA linkage.** W7 · O9, E23/E24 · dissolves PRB‑082/083/084/085/086/087 · PB‑13/19/20/22, Law X, DP‑4/11/17 · INV‑19, CON‑1/2, POL‑4.

---

## Group E · Expiry, Returns & Delivery
*Guarding the goods-out expiry border and recovering value (W6), and the counter turned inside out (W8).*

### WF‑19 · Expiry Monitoring → *"Catch what's dying before the window closes."*

**Trigger · Preconditions · Initial context.** Continuous / monthly; batches captured with expiry. Strips sink to the back; the recorded list is only as true as its entries.

**Interaction Flow.**
1. The system **proactively surfaces** lots dying soon (this month), each with its **return window** and **per-company returnability** — not hunted.
2. Where a recorded date is uncertain, it **prompts a physical check** — never asserts.
3. Each dying lot routes to the three-fate sort (→ WF‑20).

**Decision Points.** The fate of each lot `[HUMAN]`.
**System Responsibilities.** Surface the burning fuses proactively; carry windows/returnability; prompt a physical check on uncertainty.
**Human Responsibilities.** The fate judgement.
**Context Preservation.** Dying lots carry their window into WF‑20.
**Exception Handling.** A mis-keyed date → physical check. A lot sunk to the back → surfaced anyway.
**Recovery.** None (a monitoring surface).
**Completion.** Dying lots surfaced and routed. **Next:** WF‑20.
**Audit Trail.** None inherent (feeds the return/disposal records).
**IA linkage.** W6 · O2, E03 · dissolves PRB‑045/054 · PB‑8/18, DP‑2 · INV‑4/13.

### WF‑20 · Expiry Return Processing → *"Sort each dying lot into its fate and build the return."*

**Trigger · Preconditions · Initial context.** Dying lots (WF‑19); windows known. The melancholy monthly hour, done last and alone.

**Interaction Flow.**
1. The system helps sort each strip into **return / sell-in-last-days / destroy**; the return-fate lots build a **consignment** (by distributor, with purchase references and expected credit).
2. Non-returnable stock is surfaced as a **write-off**; expired routes to disposal (→ WF‑37).

**Decision Points.** The three-fate sort `[HUMAN]` · within-window `[system checks · HUMAN confirms]`.
**System Responsibilities.** Check windows; build the consignment; surface non-returnable; compute expected credit.
**Human Responsibilities.** The fate sort; the reach-behind for a last-days sale.
**Context Preservation.** The consignment carries to dispatch (WF‑21); expired to disposal (WF‑37).
**Exception Handling.** Window closed → visible loss. Non-returnable → write-off. Disputed on arrival → WF‑21.
**Recovery.** A mis-sorted strip re-sorted before dispatch.
**Completion.** Sorted + consignment built → WF‑21; expired → WF‑37. **Next:** WF‑21.
**Audit Trail.** The Return Consignment.
**IA linkage.** W6 · O11, E12/E03 · dissolves PRB‑055/056 · PB‑8, DP‑16/17 · INV‑5/13, CON‑9.

### WF‑21 · Distributor Return Dispatch & Credit Recovery → *"Send the return and chase it to money."*

**Trigger · Preconditions · Initial context.** A built consignment (WF‑20), within window. A return is a disputed negotiation, not money yet.

**Interaction Flow.**
1. The consignment is dispatched; the **CN chase** is tracked **promise → money**; a distributor dispute over count/condition is **carried, not conceded**.
2. The CN **nets the payable** in W5.

**Decision Points.** Accept/dispute the CN `[HUMAN]`.
**System Responsibilities.** Track dispatch → CN → settlement; seed W5; surface a CN that never lands.
**Human Responsibilities.** Judge a disputed CN.
**Context Preservation.** The CN carries to W5 payments.
**Exception Handling.** Disputed count/condition → chased. CN never lands → resurfaced before payment.
**Recovery.** A wrongly-dispatched return reconciled.
**Completion.** Dispatched + CN tracked → seeds W5. **Next:** WF‑17 (the CN nets the payable).
**Audit Trail.** Consignment + CN lifecycle.
**IA linkage.** W6 → W5 · O11, E12/E11 · dissolves PRB‑025/056 · DP‑17 · INV‑13/22.

### WF‑37 · Expired-Stock Disposal → *"Destroy the truly expired — provably, kept separate."*

**Trigger · Preconditions · Initial context.** Expired stock (WF‑19/20), segregated. Mishandling is a clear inspection finding.

**Interaction Flow.**
1. The system tracks expired stock as **provably segregated**, then **disposed**, recording the destruction. *Prevent:* expired among saleable stock; expired returning to the shelf.

**Decision Points.** Confirm disposal `[HUMAN]`.
**System Responsibilities.** Enforce segregation; record disposal; keep it producible.
**Human Responsibilities.** Confirm disposal.
**Context Preservation.** Closes the lot; feeds W9 readiness.
**Exception Handling.** Expired mistakenly saleable → blocked. A disposal record is producible for inspection.
**Recovery.** None (terminal, recorded).
**Completion.** Expired provably disposed → the lot is closed. **Next:** W9 readiness stays green.
**Audit Trail.** The disposal record (INV‑5, CON‑9).
**IA linkage.** W6/W9 · O2, E03 · dissolves PRB‑056 · PB‑8, DP‑17, NN‑6 · INV‑4/5, CON‑9.

### WF‑34 · Home Delivery → *"Right medicine, right hands, blind, and get paid."*

**Trigger · Preconditions · Initial context.** A phone/photo order or a delivery request. The cold chain is surrendered at the door; the medicine passes through a proxy's hands; there is no paper.

**Interaction Flow.**
1. The blind order is **captured and doubly verified** (repeat name, confirm strength, box photo) **before commit**; a scheduled item on voice alone is **refused**. *Prevent:* dispensing on an unseen basis — AI parses the voice/photo as a **proposal** the human verifies.
2. The **cold-chain requirement**, the **recipient rule** (the patient's own hand), and the **expected settlement** are set; a **proxy briefing** (which flat, which cautions, collect what) and the **counsel travel with the bag**, not in the boy's memory.
3. Scheduled items keep register + retained prescription **at distance**; cold items get conditioned packing + journey tracking + **handover confirmation**; doorstep cash/credit reconciles **to the delivery**.

**Decision Points.** Verify the blind order `[HUMAN-ONLY]` · recipient identity `[HUMAN]` · night-emergency triage `[HUMAN]`.
**System Responsibilities.** Capture and verify the order; carry cold-chain, recipient rule, counsel, and settlement **with** the delivery; reconcile the doorstep cash.
**Human Responsibilities.** The blind verification; the recipient and triage judgement.
**Context Preservation.** Delivery is its **own resumable queue** beside the counter; nothing lives in the boy's head.
**Exception Handling.** Night emergency → triage toward the doctor/hospital. Scheduled by voice → refused. Proxy cannot reach the patient → **do not leave it with a neighbour**. Deliveries stacking → a separate queue.
**Recovery.** Un-reconciled doorstep cash is resurfaced; a mis-delivery is a guarded, recorded exception.
**Completion.** Verified + delivered to the right hand + counselled + settled. **Next:** W10 reconciliation.
**Audit Trail.** Delivery + register + handover + settlement.
**IA linkage.** W8 · O12, E22/E13/E17/E19 · dissolves PRB‑074/088/089/090/091/092/093/106 · PB‑9/11/13, Law IX, DP‑11/13/14 · INV‑1/2/8, CON‑1/8.

---

## Group F · Compliance & Readiness
*The standing state every other flow keeps green (W9) — reconciliation, recall, inspection, and the cold chain.*

### WF‑22 · Stock Adjustment → *"Correct the record to match the shelf — honestly, not silently."*

**Trigger · Preconditions · Initial context.** A drift found (an audit, a mismatch); a physical count in hand. Recorded ≠ physical.

**Interaction Flow.**
1. The adjustment is a **correction transition** on the holding — a **new linked entry with its reason**, never a silent overwrite. *Prevent:* a confidently-false record (NN‑5).
2. The **shelf is the arbiter**; the drift and its likely source are surfaced.

**Decision Points.** Adjust to physical `[HUMAN confirms]` · the reason `[HUMAN]`.
**System Responsibilities.** Propose the adjustment to match physical; record the reason; keep it a linked correction.
**Human Responsibilities.** Confirm the count; state the reason.
**Context Preservation.** Within W9 audit; feeds readiness.
**Exception Handling.** A drift with no clear source → recorded as investigated, not hidden.
**Recovery.** An over-correction re-corrected by a linked entry.
**Completion.** Record matches shelf, reason recorded → readiness green. **Next:** WF‑23 / WF‑25.
**Audit Trail.** The adjustment with its reason (INV‑10 reconciliation duty).
**IA linkage.** W9 · O2, E04 · dissolves PRB‑096 · PB‑4, DP‑10/17, NN‑4/5 · INV‑10.

### WF‑23 · Inventory Audit → *"Where does physical differ from record — find it before the inspector does."*

**Trigger · Preconditions · Initial context.** Periodic or triggered; stock recorded. Drift is the finding waiting to happen.

**Interaction Flow.**
1. The system guides a **physical-vs-record reconciliation**, surfacing drifts; each routes to an adjustment (→ WF‑22).
2. **Batch accuracy** is checked — recall readiness depends on it.

**Decision Points.** Investigate each drift `[HUMAN]` · adjust `[HUMAN via WF‑22]`.
**System Responsibilities.** Guide the count; surface drifts; route to adjustment; keep readiness current.
**Human Responsibilities.** The count; the investigation.
**Context Preservation.** Within W9; drifts carry to WF‑22.
**Exception Handling.** A large unexplained drift → investigated and flagged. Interruption → resumable.
**Recovery.** Resumable audit.
**Completion.** Reconciled, adjustments made → readiness green. **Next:** WF‑35 readiness / WF‑22.
**Audit Trail.** The audit + adjustments.
**IA linkage.** W9 · O2, E04 · dissolves PRB‑096/102 · PB‑4/14, DP‑10/17, NN‑4 · INV‑10.

### WF‑24 · Recall Handling → *"A batch is recalled — do I hold it, did I sell it, to whom?"*

**Trigger · Preconditions · Initial context.** A recall notice (from a manufacturer or the authority); batch traceability held. The cold moment that tests every careful hour.

**Interaction Flow.**
1. On the named batch, the system **instantly answers hold / sold / to-whom** from the preserved thread — the recall edge, **one hop, complete**. The trace **comes to him**; nothing is reconstructed by hand.
2. On-hand units are **withdrawn** from saleable and routed to return/dispose (→ WF‑21/37); sold-to buyers are identifiable for notification.

**Decision Points.** Withdraw & disposition `[HUMAN confirms]` · notify buyers `[HUMAN]`.
**System Responsibilities.** Trace hold/sold/to-whom; withdraw from saleable; route to return/dispose; keep the trace producible.
**Human Responsibilities.** Confirm the withdrawal/disposition; the notification judgement.
**Context Preservation.** The recall trace assembles itself; routes to W6.
**Exception Handling.** A batch whose thread was broken → surfaced honestly as a **gap, not faked**. Loose/severed units → the known, recorded exception.
**Recovery.** None (a withdrawal, recorded).
**Completion.** Held units withdrawn + sold units traced + routed → the recall is answered. **Next:** WF‑21/37.
**Audit Trail.** The recall trace + withdrawal (INV‑20).
**IA linkage.** W9 · O2, E05/E03 · dissolves PRB‑026/047/094 · PB‑7, DP‑16, NN‑6 · INV‑20.

### WF‑35 · Drug Inspector Visit → *"Answer the officer from the system, without a scramble."*

**Trigger · Preconditions · Initial context.** An inspector arrives, unannounced; readiness is continuous. The convergent surface — licence, registers, invoices, prescriptions, cold chain, expiry, stock-vs-record — is all askable at once; the name is at stake.

**Interaction Flow.**
1. The system presents the **readiness state** and makes every asked artifact **produce itself** from where it was made. The *receipt-by-doing* discipline pays off — nothing is reconstructed.
2. A gap, if any, is shown **honestly** (never fabricated) with what is being done about it.

**Decision Points.** What to produce `[HUMAN · guided]` · how to explain a gap `[HUMAN]`.
**System Responsibilities.** Produce every artifact on demand; present readiness; **never** fabricate a gap-filler.
**Human Responsibilities.** Face the officer; explain honestly.
**Context Preservation.** Everything traces to where it was made; no hunting.
**Exception Handling.** An honest gap → surfaced, not papered over (NN‑5). A licence question → surfaced.
**Recovery.** None (a production/answer).
**Completion.** Questions answered from the system → the inspection is met. **Next:** close any surfaced gap (WF‑22, etc.).
**Audit Trail.** The inspection record + what was produced (E27).
**IA linkage.** W9 · O5/O7, E26/E27 · dissolves PRB‑023/095/096/097/098/099/100 · PB‑3/14/16, Laws III/X, DP‑17, NN‑3/5.

### WF‑36 · Cold-Chain Integrity Verification & Excursion Disposition → *"Is this cold stock still good — and if not, keep it out of a patient's hand?"*

**Trigger · Preconditions · Initial context.** Opening (WF‑01), a warm arrival (WF‑13), a power event, or a delivery. Cold stock is present; the damage is invisible and appearance lies.

**Interaction Flow.**
1. The system verifies integrity from the temperature record; an **excursion renders affected stock non-dispensable regardless of appearance**. *Prevent:* dispensing invisibly-dead medicine (Law VII).
2. The disposition (hold non-dispensable / dispose) is the **human's**, recorded, and defensible for inspection.

**Decision Points.** Disposition of excursed stock `[HUMAN-ONLY]`.
**System Responsibilities.** Verify integrity; mark excursed stock non-dispensable; record the disposition; keep it defensible.
**Human Responsibilities.** The disposition judgement.
**Context Preservation.** Reached from opening/receiving/delivery; feeds readiness (W9).
**Exception Handling.** No temperature record → honest *"unknown,"* cautious disposition. A borderline case → the human judges, recorded.
**Recovery.** None (a safety disposition, recorded).
**Completion.** Integrity verified, **or** stock dispositioned non-dispensable → safe. **Next:** back to the calling flow (WF‑01/13/34).
**Audit Trail.** The excursion + disposition (INV‑8).
**IA linkage.** W9 · O13, E04 · dissolves PRB‑048/049/050/051 · PB‑9, Law VII, DP‑14, NN‑7 · INV‑8.

---

# Closing · The Cross-Cutting Model

## 1. UX Principles derived from the frozen Information Architecture

These eleven interaction principles fall directly out of the IA and govern every flow above. They are the interaction-layer expression of the frozen philosophy and design principles.

| # | Principle | Statement | Root |
|---|---|---|---|
| **UX-1** | **Start from intent** | A flow begins when the pharmacist names a task; the system assembles the workspace around it. Never "open a module." | IA §1.1, DP‑1 |
| **UX-2** | **Bring information to the task** | Needed information appears in context; the task is never sent away to find it. | IA Part 5, DP‑6 |
| **UX-3** | **Reveal by consequence, disclose progressively** | Safety first, then compliance, money, convenience; depth is pulled, not pushed. | DP‑2/3 |
| **UX-4** | **Propose the mechanical; the human decides** | The system may do the deterministic; it proposes the rest; safety/trust/money/clinical stays human. | PB‑19, DP‑11 |
| **UX-5** | **Prevent at the source** | The wrong action is blocked before it happens; confirmation is for judgement, not for catching errors. | DP‑10, NN‑4/5 |
| **UX-6** | **Record by doing** | The defensible record is a by-product of the task, produced without a chore or a search. | PB‑3, DP‑17 |
| **UX-7** | **Park and resume losslessly** | Any flow, at any step, parks and resumes with nothing lost. | PB‑5, DP‑7/8 |
| **UX-8** | **Silence is a feature** | When nothing is wrong, nothing interrupts; alerts earn their intrusion. | PB‑18, DP‑3 |
| **UX-9** | **One surface, expert and novice** | Speed on the mechanical, the pause on safety; no "fast mode" that strips safety. | DP‑5/12 |
| **UX-10** | **The shelf outranks the screen** | Surface uncertainty against physical reality; never assert false certainty. | PB‑6, DP‑10, NN‑4 |
| **UX-11** | **Dignity in every flow** | Never force a person to expose weakness to transact; never announce a debt; never fabricate a name. | PB‑22, Law X, NN‑5 |

## 2. Cross-workflow interaction patterns

Eight patterns recur across the 37 flows; a UI designer will render each **once** and reuse it everywhere.

- **P1 · Seed-and-carry.** One flow seeds a decision in another, **carrying its reason** (a stockout seeds an order; a discrepancy seeds a payment; a weekly pattern seeds a plan). The receiving flow opens pre-filled, with the *why* attached.
- **P2 · Verify-in-place.** A pivot (provenance, patient history, the original sale) **overlays and returns**; the pharmacist never loses the flow he was in.
- **P3 · Propose → confirm → bind.** The system proposes (a batch, a line mapping, a prescription reading); the human confirms; the confirmed choice **binds** to the record.
- **P4 · Prevent → then ask.** Block the wrong action first (over-MRP, register-skip, wrong-batch shelving); ask **only** the judgement that remains.
- **P5 · Park → switch → resume.** Concurrency across people, crates, and orders **without cross-contamination** — the counter's queue and the delivery queue are instances of this.
- **P6 · Chase-to-money.** A claim (a receiving discrepancy, an expiry return) is tracked **promise → credit note → settlement** across W3/W6 into W5, never lost to a margin note.
- **P7 · Surface-when-actionable.** The Standing Awareness stays quiet and **surfaces on consequence** — a promise due, a fuse burning, an excursion, a due payment.
- **P8 · Disposition → then record.** A safety call (an excursion, a return re-entry, a recall withdrawal) is **the human's**, then recorded defensibly — judgement first, receipt second.

## 3. Universal interaction conventions

The eight primitives of §0.2 are governed by these binding conventions. They hold in **every** flow; a rendered interaction that breaks one is wrong.

- **Confirmation convention.** Confirmation is reserved for **judgement**. The system never asks the human to confirm something merely to catch the system's own error — that error is prevented instead (UX‑5).
- **Override convention.** Every `[RECOMMEND]` is **overridable**; the override is easy and **recorded** (optionally with a reason); it is never blocked and never un-logged (PB‑19, DP‑11).
- **Correction convention.** History is **append-only**; a correction is a **new linked entry**, never a silent overwrite. A **completed** act (a finalised sale, a payment) is reversed only through its proper reversal flow (customer return, credit note), never edited in place (DP‑17, NN‑3).
- **Cancel/undo convention.** An **in-progress** task cancels **cleanly** — nothing half-committed. A **committed** act is not "undone" but corrected or reversed. There is no destructive undo of a safety or money record.
- **Identity convention.** Identity may be **partial**; *"unknown"* is honest and permitted; a **fabricated** identity is never accepted to complete a field (NN‑5, CON‑2).
- **Audit convention.** *Who · why · when · what changed · what evidence* is captured as a **by-product**; there is no separate audit step, and the record is producible without a search (DP‑17, NN‑3).
- **Offline convention.** Core floor flows **complete offline** and reconcile on reconnect; connectivity failure **fails soft**; no safety or compliance step is network-gated (DP‑13, NN‑12).
- **Interruption convention.** Every flow is **interruptible at any step** into a valid, resumable state; a safety step interrupted mid-way stays **visibly incomplete** and blocks downstream completion (DP‑7, NN‑8/11).
- **Consequence convention.** What surfaces first is **consequence-ranked**: safety > compliance > money > convenience (DP‑2).
- **Automation-boundary convention.** Exactly four tags govern who acts — `[AUTO]` (deterministic only) · `[RECOMMEND]` (propose, human confirms) · `[ASK]` (must ask) · `[HUMAN-ONLY]`. **Clinical judgement and legal responsibility are always `[HUMAN-ONLY]`** (PB‑2, DP‑11/12, Law II).

## 4. Interruptibility & resumability model

The pharmacist has no backup, no undo, and no saved draft, and his work arrives four-at-once. This model makes a half-done interaction **indestructible**.

**The mechanism.**
- Every flow carries an **implicit park-point at every step**. Parking captures the **place**, the **partial state**, and the **"what I had verified"** bookmark. There is no "save" to remember — nothing is ever *not* saved.
- **Resume** shows **done-vs-remaining**; nothing is silently re-done or skipped.
- **N parked contexts** coexist **without cross-contamination** (several half-rung sales, two half-checked crates, an interrupted order draft).
- **Cross-hand resumption:** another authorised person resumes a parked task **with attribution** — the relief pharmacist or successor continues where the owner stopped (inheritability).

**How the nine named interruptions are handled.**

| Interruption | Handling | Guarantee |
|---|---|---|
| Phone call | Captured as a tracked callback/delivery thread; current flow parks | The second stream is not lost |
| Walk-in customer | Current flow parks; the walk-in enters WF‑25 | The prior task resumes untouched |
| WhatsApp order | Captured & blind-verified (WF‑34); parks the counter | No unverified dispense; nothing lost |
| Power interruption | Cold-chain excursion check (WF‑36); flows continue **offline** | Non-dispensable enforced; floor runs (DP‑13) |
| Distributor visit | Parkable interruption (WF‑09); offer captured for later | Counter not abandoned |
| Concurrent customers | Multiple parked contexts (WF‑31) | No half-served sale lost |
| FDA inspection | Readiness produced from where records were made (WF‑35) | No scramble; honest gaps not faked |
| Owner intervention | Cross-hand resume with attribution | Continuity + accountability preserved |
| Medicine search mid-task | Find-Anything overlays and returns (WF‑18) | The lookup never costs the current task |

**The guarantees.** No undo is needed because **nothing is lost**; **no safety step silently finalises**; work **survives offline**; and the once-untracked phone stream becomes **tracked**.

## 5. Validation checklist for future UI designers

A rendered screen or interaction is **valid** only if it can answer *yes* to every applicable check below. These verify that form has been added **without** adding or removing behaviour.

**Task-start & discoverability**
- [ ] Does the interaction begin from a pharmacist **intention**, not a module/menu?
- [ ] Is the **next logical action** obvious without the pharmacist asking "what now?"

**Context & disclosure**
- [ ] Does everything the task needs appear **in context** (no navigating away)?
- [ ] Does a drill-down/pivot **overlay and return**, preserving where he came from, why, and what remains?
- [ ] Is only the **consequence-first** minimum shown, with depth on demand — no overload, no buried safety fact?

**Decision & automation boundary**
- [ ] Is every decision tagged `[AUTO]/[RECOMMEND]/[ASK]/[HUMAN-ONLY]`, and is clinical/legal judgement **HUMAN-ONLY**?
- [ ] Is every `[RECOMMEND]` **overridable and logged**?

**Error prevention & safety**
- [ ] Is the **wrong action prevented at the source** (over-MRP, register-skip, wrong batch, expired dispense, fabricated identity), not merely warned?
- [ ] Does the **shelf outrank the screen** — is uncertainty surfaced rather than false certainty asserted?
- [ ] Is a broken cold chain treated as **non-dispensable regardless of appearance**?

**Interruption & recovery**
- [ ] Can the interaction be **interrupted at any step** into a valid, resumable state?
- [ ] Does an interrupted **safety step stay visibly incomplete** and block completion?
- [ ] Does it **survive offline** and reconcile on reconnect?

**Traceability**
- [ ] Is *who · why · when · what changed · what evidence* captured as a **by-product**, producible without a search?
- [ ] Is a completed act **reversed/corrected via a linked entry**, never a silent edit?

**Dignity**
- [ ] Does the interaction preserve dignity — never announcing a debt, never forcing exposure, never coercing a name?

---

## Closing Note

This UX Flow Library converts the frozen Information Architecture into the **interaction model** — the smallest, most natural sequence of interactions for all **37 workflows**, grouped by the IA's workspaces, each specified with intent, flow, decision points with automation boundaries, system and human responsibilities, context preservation, exception handling, recovery, completion, audit, and IA linkage — followed by the UX principles, cross-workflow patterns, universal conventions, the interruptibility model, and a validation checklist.

**It draws no screens.** It names no colour, component, layout, or technology; it specifies **behaviour** — what the pharmacist intends, what the system does, what it reveals, what it prevents, and what it records. A UX designer can now design **every screen without inventing new behaviour**, and a software engineer can implement **every interaction without redefining business logic** — both simply render and wire what is specified here.

**Provenance and honesty.** No UX Flow Library existed before this document; it is derived from the frozen artifacts, which it conforms to and never contradicts. Every flow traces to a Workflow Library entry, is expressed through the Information Architecture, and honours the Philosophy, Design Principles, Domain rules, and the Problem Catalogue it dissolves. It also closes the IA review's one open mapping by realising **WF‑18** explicitly as the universal **Find-Anything** capability, and it treats the general item exactly as the IA scoped it. Nothing was invented.

**The quality bar, restated.** When the pharmacist uses what these flows describe, the software should **disappear** — he should feel he is simply doing his work: *receiving the delivery, finding Dolo 650, paying Gayathri, dispensing safely, closing the day honestly* — never once wondering *"where do I go now?"*

*End of the RxPharma UX Flow Library.*
