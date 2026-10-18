# RxPharma — Information Architecture

**Status:** Canonical. This is the **cognitive architecture** of the pharmacy — how information is *organised and revealed* so the software thinks like an experienced pharmacist. It is designed around **tasks and the pharmacist's own thoughts**, never around entities, modules, tables, or departments. If the pharmacist ever has to think *"where do I go now?"*, this architecture has failed.
**Discipline:** Information organisation and revelation **only**. This document draws **no UI** — no screens, layouts, colours, buttons, menus, or navigation chrome — and **no implementation** — no frontend, backend, APIs, or databases. It specifies *what information must be present, what stays hidden, what appears together, what reveals progressively, and how context is preserved.* How that is rendered is UX's job; how it is stored is engineering's job.
**Sources of truth (only):** the frozen **Product Philosophy** (PB‑1…22, Laws I–X), **Design Principles** (DP‑1…20, NN‑1…15), **Problem Catalogue** (PRB‑001…110, CAP‑A…L), **Domain Design** (entities, INV/CON/POL, Contexts A–I), **Workflow Library** (WF‑01…37), **Entity State Machine Library** (E01…E27); and the research (*Living as Pharmacist* Ch1–23, *Ethnographic Extraction* Ch1–23).

> **Provenance note.** No Information Architecture existed before this document; it is authored now from the research and the frozen artifacts, which the architectural approval review found consistent and ready. This IA **reconciles to** those artifacts and never modifies them. Where the approved review left minor clarifications (non-transitioning "standing-back" workflows WF‑05/WF‑31; the general‑item scope note), this IA resolves them *in information-architecture terms only* — as review workspaces and as a peripheral, medicine-first counter concern — without changing any frozen definition.

---

## How this architecture was derived, and how to read it

The pharmacist does not experience his shop as *Medicine*, *Batch*, *Distributor*, *Invoice*. He experiences it as **things he is trying to do** — *"find Dolo 650," "pay Gayathri," "where did this strip come from," "is this insulin still good," "who owes me and can they pay."* Every workflow (WF‑01…37) was re-read as a **thought the pharmacist is holding**, and the information he needs to complete that thought — without turning away from it — was assembled into one place. That place is a **workspace**. The 37 workflows collapse into **11 workspaces**, three **universal capabilities** that live inside all of them, and one **standing awareness** layer that never sleeps.

The architecture has two lenses and three continuous layers:

- **The Task lens — Workspaces (Part 3).** Everything one job needs, gathered so the pharmacist never navigates away to finish it.
- **The Object lens — Information Objects (Part 4).** Every noun the pharmacist can land on (*a strip, a patient, a distributor, a bill*) reveals itself in the same four depths, always answering his *next* question.
- **The Standing Awareness (Part 6)** — the assistant's peripheral vision: the handful of facts that must be true and visible no matter what task is open (cold chain, today's promises, due money, burning fuses, unfinished duties).
- **The Context Web (Part 5)** and **Interruption model (Part 7)** — how one thing links to the next *without losing the thread*, and how a half-done thought survives being interrupted four times.
- **The Exception architecture (Part 8)**, governed by a **Cognitive-Load Budget (Part 9)** and **Information-Hierarchy rules (Part 10)**.

Every workspace and object below is specified with the same discipline: **what is immediately required, what is already visible, what stays hidden, what appears progressively, what is always needed together, and what must never require another search or another page.**

> **The one test.** For every element this document places, ask: *does it answer the pharmacist's next question before he asks it?* If it does not, it does not belong on that surface.

---

## Part 1 · The Cognitive Model (what the architecture must mirror)

The IA is a faithful map of how an experienced pharmacist actually thinks. Six properties of that mind govern everything downstream.

### 1.1 He thinks in tasks and objects, never in modules
A module (*Inventory*, *Billing*, *Purchase*) is a filing cabinet; the pharmacist never thinks in filing cabinets. He thinks *"I need to pay Gayathri"* (a task) and, mid-thought, *"wait — did that short-supply credit note ever land?"* (an object he pivots to). The architecture therefore offers **workspaces** (the task) and **objects** (the pivot), and makes the pivot happen **inside** the task, carrying the reason for the pivot with it. *(PB‑1, DP‑1; dissolves PRB‑001…110's recurring "mental jump between modules".)*

### 1.2 He carries a standing awareness that never sleeps
Behind whatever he is doing, part of his mind is always holding: *is the fridge cold; whose 11 a.m. tablet is set aside; which four payments fall due; which three lots die this month; is today's scheduled register entry still open; what did I leave half-done.* This is the single most fragile and valuable thing in the shop, and today it lives only in his memory. The architecture externalises it into a **Standing Awareness** layer that is present in every workspace and demands attention **only when a fact turns actionable**. *(PB‑10, PB‑18, DP‑4; dissolves PRB‑035, PRB‑048, PRB‑077, PRB‑104, PRB‑109.)*

### 1.3 He continuously reconciles five truths that always drift
Physical stock, recorded stock, the regulatory record, the money, and the clinical picture are never automatically in agreement; the pharmacist re-aligns them by hand, all day (Domain §2, "five truths"). The architecture therefore **never presents a single number as truth** where drift is possible: it shows the record *and its confidence against physical reality*, and it treats the shelf as the arbiter. *(PB‑4, PB‑6, DP‑6, DP‑10, NN‑4; dissolves PRB‑014, PRB‑022, PRB‑041, PRB‑096.)*

### 1.4 His work is interrupted four-at-once, with no undo and no saved draft
Demands arrive simultaneously then leave gaps too short to use; he is the only part of the shop with no backup. The architecture assumes **every task is interruptible at any instant**, holds the place, and lets any parked thought be resumed exactly where it stopped — by him or by another hand. *(PB‑5, DP‑7, DP‑8, NN‑8; dissolves PRB‑101, PRB‑102, PRB‑018.)*

### 1.5 He is the last checkpoint; the software is the second reader
The pharmacist decides; the system informs, proposes, and remembers, but never disposes of a safety, clinical, trust, or money judgement on his behalf. The architecture therefore **surfaces the whole situation and its reasons**, and leaves the decision — and the override — to him. *(PB‑2, PB‑19, DP‑11, NN‑2.)*

### 1.6 Everything consequential must leave a receipt
His most valuable work — a refusal, a catch, a counsel, a cold-chain call — is invisible and, at inspection, unprovable. The architecture makes the **defensible record a by-product of doing the task**, never a separate chore, and keeps it producible without a search. *(PB‑3, PB‑14, DP‑17, NN‑3; dissolves PRB‑104, PRB‑095, PRB‑098.)*

> These six are the acceptance criteria for the whole document. A workspace that violates any of them is re-designed, not shipped.

---

## Part 2 · The Workspace Map

### 2.1 The eleven workspaces
Each workspace is a **job with a natural boundary** — everything that job needs is inside it; nothing that job needs is elsewhere. The 37 workflows map exhaustively onto eleven workspaces plus the standing layer.

| # | Workspace | The pharmacist's thought | Holds workflows |
|---|---|---|---|
| **W1** | **Opening the Shop** | *"Is the shop safe to open — did the night hold?"* | WF‑01 |
| **W2** | **The Counter** (serve, dispense, refuse, return) | *"Serve this person safely and correctly, now."* | WF‑25, 26, 27, 28, 29, 30, 31, 33 |
| **W3** | **Receiving & Putting Away Stock** | *"What came in — is it right, and where does it go?"* | WF‑10, 11, 12, 13, 14, 15, 16 |
| **W4** | **Ordering & Schemes** | *"What do I need to buy, from whom, and is this deal real?"* | WF‑07, 08, 09 |
| **W5** | **Paying the Distributors** | *"Who do I owe, how much really, and what's pending?"* | WF‑06, 17 |
| **W6** | **Expiry & Returns** | *"What is dying, what can I still recover, what must be destroyed?"* | WF‑19, 20, 21, 37 |
| **W7** | **Customer Credit (Udhar)** | *"Who owes me, can they pay, and how do I ask with dignity?"* | WF‑32 |
| **W8** | **Home Delivery** | *"Get the right medicine to the right hands, blind, and get paid."* | WF‑34 |
| **W9** | **Compliance & Readiness** (incl. recall, cold-chain, audit) | *"Can this be questioned — and could I prove it today?"* | WF‑22, 23, 24, 35, 36 |
| **W10** | **Closing & Reconciling the Day** | *"Bring the shop to an honest, safe resting state."* | WF‑02, 03 |
| **W11** | **Standing Back** (review & planning) | *"What is the shop telling me over days and weeks?"* | WF‑04, 05 |

> **Note on WF‑05 and WF‑31.** The approved review flagged these as driving no entity transition. In IA terms they are not defects but **standing-back / field-condition** work: WF‑05 lives in **W11**, and WF‑31 (managing the queue) is not a destination at all — it is the **concurrency behaviour of W2** (Part 7). This is the correct home for each; no frozen artifact changes.

### 2.2 Three universal capabilities (inside every workspace, never a destination)
These are not workspaces — they are **invocations** the pharmacist can make from *inside* any task without leaving it. They are the reason he never has to "go to a module."

- **U1 · Find‑Anything** — *"find Dolo 650 / this worn strip / Mrs. Mehta."* From anywhere, a single act resolves a **name, a scanned strip, or a spoken fragment** into the object and answers, in one breath: *do I have it, where is it, from which batch and how fresh, at what lawful price, for whom last, from which distributor.* It never navigates away; it **overlays** the current task and returns him to it. *(DP‑9, PB‑10; dissolves PRB‑018, PRB‑035, PRB‑040, PRB‑041, PRB‑069.)*
- **U2 · Where‑Did‑This‑Come‑From** — the traceability pivot on any strip/lot: *origin invoice → distributor → scheme → who it was sold to → recall exposure.* Always available, always carrying the reason for the pivot. *(PB‑7, DP‑16; dissolves PRB‑047, PRB‑094; Part 5.)*
- **U3 · Park‑and‑Resume** — from anywhere, set the current thought aside safely and pick up any parked one exactly where it stopped, showing *what was already verified*. *(PB‑5, DP‑8; Part 7.)*

### 2.3 The Standing Awareness (the twelfth, ever-present layer)
Not a workspace and never "opened," this is the assistant's peripheral vision, thin and quiet in every workspace, loud only when a fact becomes actionable. Its full contents and escalation rules are Part 6. In brief it always holds, ready: **cold-chain integrity · today's promises & set-asides · money due (in and out) · lots burning this month · unfinished statutory duties (open register entries, pending discrepancies/credit-note chases) · parked tasks · missed calls & delivery threads.** *(PB‑10, PB‑18, DP‑4.)*

### 2.4 How a day moves through the map (orientation, not a menu)
A typical day flows **W1 → (W3 when the van comes) → W2 all day, with W7/W8 folded in → W4 at the tired end → W6 monthly, W5 on due dates → W9 whenever the "can this be questioned?" pressure rises or an inspector/recall arrives → W10 at close → W11 when he stands back.** The pharmacist is never *sent* between these; each surfaces what the next needs (Part 5), so movement feels like a continuing thought, not a change of room.

---

## Part 3 · Workspace Specifications

Every workspace below is specified with the same eleven-part frame. It answers, in order, the exact questions the brief demands — *current intent, context, goal; immediate decisions; what is immediately required, already visible, supporting, related, progressive, hidden, future; what must never require another search or page; and what completes the task* — and closes with its information hierarchy, always-together clusters, drill-down, cross-links, exception behaviour, a cognitive-load evaluation, and traceability to the frozen artifacts.

> **Reading the frame.** *Immediately required* = the pharmacist cannot decide without it (Level 0). *Already visible* = carried in from context or the Standing Awareness; he never fetched it. *Progressive* = appears only as the task deepens. *Hidden* = present but silent until an exception needs it. *Never‑another‑search / never‑another‑page* = the context-preservation guarantees this workspace must uphold.

---

### W1 · Opening the Shop

**Thought:** *"Is the shop safe to open — did the night hold?"*
**Intent · Context · Goal.** Intent: bring a dark, breath-held box to a **living, safe, inspection-ready** shop. Context: arrival; the overnight state of the fridge, power, and premises is unknown; a customer may already be at the shutter. Goal: a **verified-safe open** — cold chain confirmed, float set, duties and promises loaded — reached in fixed, unhurried order despite the waiting face.

**Immediate decisions.** Is the cold chain intact — is cold stock **dispensable or not**? Did anything overnight (power, security) compromise stock? Is the opening float right? May I begin serving the waiting customer yet?

**Immediately required (Level 0).** The **cold-chain integrity result** — the single most consequential fact of the day — expressed as *intact / excursion*, with the overnight temperature history behind it or an honest *"no overnight record"*; the **opening float** expected-vs-counted; and **today preloaded**: promises & set-asides due today, money due today (in/out), lots dying this month, and any duty carried unfinished from yesterday's close.

**Already visible (carried in).** Yesterday's closing state (WF‑02): what was segregated, what was parked, which promises were set aside — the open *resumes* the shop, it does not rediscover it.

**Supporting information.** The fridge's overnight trace; the set-asides waiting to be reunited with the customers they were promised to.

**Related information.** Licence/renewal status (only surfaced if near expiry); the day's expected van (feeds W3 readiness).

**Progressive disclosure.** If an **excursion** is detected, the cold-chain disposition (WF‑36, W9) opens **inline** and marks affected stock **non-dispensable before it can ever reach the counter** — the open cannot complete over an unresolved excursion.

**Hidden until relevant.** Tamper/security concern (only if flagged overnight); inverter/battery-health trend (expert, Part 10).

**Future information.** The open **seeds W2**: set-asides become ready promises; short-dated lots preload the counter's quiet "push or return" awareness; the readiness result feeds W9.

**Never another search / page.** He must never *go and check* the fridge history or *look up* today's dues — those **are** the opening. Nothing about opening sends him into another workspace except a genuine excursion, which comes *to* him.

**Completion.** *"Open and verifiably safe"* — cold chain confirmed or dispositioned, float recorded, readiness green. The open leaves a **dated readiness receipt** (temperature + float + duties), producible later without a search (feeds W9, NN‑3).

**Information hierarchy.** Primary: cold-chain integrity + affected-stock dispensability. Secondary: float; today's dues & promises. Supporting: overnight trace; set-asides. Historical: prior excursions/power events. Audit: the readiness/temperature record. Expert: inverter-health trend.

**Always together (side-by-side).** Cold-chain result **with** the exact stock it renders dispensable/non-dispensable; float expected **with** counted **with** variance.

**Drill-down — the Cold Store.** L0 *intact / excursion*. L1 current temperature + overnight min/max + duration out of range. L2 the trace itself + the specific lots affected. L3 the excursion/power-event history (feeds inspection).

**Cross-links (with the reason carried).** Excursion → W9 cold-chain disposition; a set-aside → W2 as a ready promise; a dying lot → W6.

**Exception paths.** *Overnight power failure / excursion* → non-dispensable disposition before opening completes. *Customer already at the shutter* → the cold-chain check is never deferred, but the rest of the open **parks** while the customer's need enters W2, and resumes after (U3).

**Cognitive-load evaluation.** Decisions ≈ 2–3 (dispensability; open-to-customer). Memory recalls → **0** (everything preloaded). Context switches → **0** (excursion comes to him). Searches → **0**. *Target met: the vigil becomes a glance.*

**Traceability.** Workflows WF‑01 (+WF‑36 on excursion). Dissolves PRB‑048, PRB‑049, PRB‑050, PRB‑051, PRB‑066, PRB‑107. Honors PB‑9, PB‑1, PB‑10; DP‑2, DP‑4, DP‑13, DP‑14; NN‑7. Entities E04 (Cold Store / Inventory Holding), E25 (opening float). Research Ch2, Ch3.

---

### W2 · The Counter

*The heart of the day. One continuous workspace that **morphs by what the person needs** — an over-the-counter ask, a prescription, a scheduled drug, a chronic refill, a stockout, a return, a request for credit — so the pharmacist never "switches to the Returns module" or "opens Billing." Everything the person in front of him could require is here, in context.*

**Thought:** *"Serve this person safely and correctly — now."*
**Intent · Context · Goal.** Intent: safe, correct, lawful, **dignified** service of the person in front of him, at the speed the mechanical parts allow and the care the safety parts demand. Context: a **person** (a Customer, who is frequently *not* the Patient), a **request** (spoken, a worn strip, a paper or phone prescription), a **queue** behind, and the Standing Awareness alongside. Goal: the right medicine, correctly identified, safely cleared, dispensed from the right batch, counselled, and recorded (the four knots) — the person leaving served and safe.

**The counter's spine (each step reveals the next).** *Identify → clear for safety → select the right batch → counsel → record → settle.* The pharmacist is never asked "what next"; completing one step surfaces the next, and the request-type decides how deep each step goes.

**Immediate decisions.** Who is this *for* (Customer vs Patient)? What exactly do they need (identify — never guess)? Is it safe (duplication / interaction / schedule / valid prescription)? Which **batch** (first-expiry by default; the trust "reach-behind" as the sanctioned exception)? What must be **counselled**? How is it **recorded** (does this need the scheduled register)? How is it **settled** (cash / UPI / udhar)?

**Immediately required (Level 0).** The **identified product** with its **physical-truth-aware availability** (never a bare screen number), its **lawful price (MRP of the specific batch)**, and its **schedule flag** (is this a prescription/register matter?). And — the moment the person is known — **their whole situation**: current regimen, refill/adherence signal, duplication risk, and udhar balance, *already on the surface*. He does not "open the patient"; the patient arrives with the person.

**Already visible (carried in).** The Standing Awareness relevant to this person: **their set-aside/promise**, **their udhar**, and the **queue state**. If a scheduled item is likely, the register duty is pre-armed, not summoned.

**Supporting information.** The **exact batch and its expiry**; **substitution equivalents** (same molecule/strength/form) ready if a stockout or affordability question arises; the **counsel points** this medicine needs (before/after food, drowsiness, finish the course).

**Related information (a pivot, not a page).** The **authorising prescription** (verified inline for scheduled items); the **patient's regimen** and history; the **udhar account** — each a contextual pivot that carries its reason and returns him to the sale.

**Progressive disclosure (the surface deepens by request-type).**
- *Scheduled drug* → the **register capture** appears inline and **unskippable** (patient, drug, qty, prescriber, date), and the retained-prescription link (WF‑27, INV‑2).
- *Chronic refill* → **refill-rhythm & adherence** and the notebook **change-signal** (rising readings → gentle referral), affordability equivalents (WF‑28).
- *Stockout* → **substitution → peer-borrow → "by morning" callback**, each a proposal (WF‑29/30).
- *Return* → the **original Sale** and a guarded **re-verification** of batch/condition before any re-entry (WF‑33, CON‑10).
- *Blind phone/photo order* → **doubled verification** (repeat name, confirm strength, request a box photo) before anything is committed (WF‑34 handoff, W8).

**Hidden until relevant.** Batch internals, tax breakdown, full dispense history, interaction depth — **never on the fast path**; revealed only on a deliberate pivot or an exception. A ₹2 anonymous sale never summons a patient record.

**Future information (what this task seeds).** The sale preloads **settlement** (W7 if udhar; W10 at close), the **register/readiness** record (W9), the **recall thread** (batch bound to buyer where known), and the **next refill nudge** (W2/W11).

**Never another search / page.** He must **never leave the counter** to check availability, price, the patient's history, the prescription, or the udhar balance — each comes *to* the counter. He must **never lose a half-rung sale** to serve a more urgent person — the sale **parks** and resumes untouched (U3, Part 7). A scanner or printer failure must **never block** the sale — a hand-key path is always present (DP‑14).

**Completion.** *"Served, safely, and recorded."* The four knots are tied (stock reduced, money captured, tax captured, **batch traceability preserved**); counsel is given; the **register entry is made if scheduled**; the batch is bound. The bill *is* the receipt, and it is producible without a search. A refusal (no prescription, a forgery, a duplication risk) completes the task too — as a **recorded, dignified refusal**, never a silent non-event (PB‑3, PRB‑104).

**Information hierarchy.** Primary: safety facts — schedule duty, duplication/interaction, batch identity, cold-chain (if applicable) — and the person's **clinical** identity. Secondary: price, quantity, settlement. Supporting: counsel, substitution, availability detail. Historical: this patient's past dispenses & refills. Audit: the dispense/register/bill record. Expert: interaction reasoning, adherence math, batch-selection logic — offered to a confident hand, **never forced on a novice or a rush** (DP‑5).

**Always together (side-by-side).** Product **+** availability **+** lawful price **+** schedule flag (a single indivisible answer to "can I sell this, and how?"). Person **+** regimen **+** udhar. Scheduled item **+** register capture. Return **+** its original Sale. Cold item **+** its cold-chain status.

**Drill-down — the strip / the dispense.** L0 what it is, its price, is it fresh? L1 which **batch**, which shelf, what **schedule duty**. L2 the **authorising prescription** + the **counsel** + the **duplication check** that cleared it. L3 **provenance** (invoice → distributor) and **who-else-received-this-batch** (recall exposure).

**Cross-links (context preserved).** Strip → **U2** provenance/recall; person → patient situation / udhar; scheduled item → register (and back); stockout → **W4 order** as a pre-filled seed; return → original Sale → settlement/credit. Every pivot answers *"why am I looking at this?"* by carrying the counter thought with it.

**Exception paths (the counter must stay coherent through all of them).** *Customer interruption* → park-and-resume, nothing lost. *Multiple concurrent customers* → several parked sales, **no cross-contamination** (Part 7). *Phone/photo order* → blind, doubled verification. *Forged / exhausted prescription* → gentle, **recorded** refusal. *Customer refuses to give a name for a scheduled sale* → honest **"unknown," never a fabricated name** (NN‑5, CON‑2). *False stockout* → a **physical-check prompt** before "not available." *Queue-jumper / impatience* → queue behaviour (WF‑31, Part 7) — speed given to the mechanical, the safety pause held. *Scanner/printer failure* → hand-key fallback; the floor never stops.

**Cognitive-load evaluation.** The design target is that **the counter feels like the assistant already knows the person and the medicine.** Memory recalls → **near 0** (the whole situation is preloaded when the person is known). Searches → **0** (Find-Anything overlays; availability comes to him). Context switches → **0** (returns, credit, scheduled register, chronic care all happen *in* the counter). Decisions → held to the **irreducible safety ones**; speed handed to the mechanical (identify, price, print) and *withheld* from the safety-bearing steps (register, verification) — the un-careful "faster version" is designed out (PB‑12, DP‑5, DP‑12).

**Traceability.** Workflows WF‑25, 26, 27, 28, 29, 30, 31, 33. Dissolves PRB‑029, 030, 033, 041, 042, 044, 057, 058, 060, 061, 062, 063, 065, 068, 069, 070, 071, 072, 073, 074, 075, 076, 077, 078, 079, 080, 081. Honors PB‑1, 2, 3, 11, 12, 13, 22 and Laws I, II, III, V, IX, X; DP‑1, 2, 3, 5, 10, 11, 15. Entities E13, E14, E15, E16, E17, E18, E19, E20, E21. Rules INV‑1, 2, 3, 6, 8, 11, 17; CON‑1, 3, 7, 8; POL‑1, 2, 7. Research Ch1, 4, 12, 13, 14, 15, 16, 19.

---

### W3 · Receiving & Putting Away Stock

*The one gate where a shipment's whole honesty is decided — by one tired person, on his knees, before he signs his name. Everything that gate needs is here; the counter never has to be abandoned to find it.*

**Thought:** *"What came in — is it right, and where does it go?"*
**Intent · Context · Goal.** Intent: protect **value, traceability, and truth** at goods-in, and turn factory cartons into **shelved, priced, traceable, findable** stock. Context: a van arrives mid-counter; the delivery boy wants an immediate signature; the invoice must be dug out of WhatsApp or a portal; the counter does not pause. Goal: verified acceptance (or exceptions recorded **before** signature), batches captured, stock **entered** so the record stops lying, placed by first-expiry and safety separation, and priced to each batch's MRP.

**Immediate decisions.** Sign or withhold (accept liability)? Which lines are short / wrong-batch / substitute / missing-scheme / broken? Which are **short-dated**? Did any **cold item arrive warm**? Where does each item go (placement; which look-alikes to separate)?

**Immediately required (Level 0).** The **three-way match** surfaced with **only the discrepancies foregrounded** — invoice ↔ order ↔ physical; the **batch + expiry per line**, captured rather than hand-read under bad light; the **short-dated flags**; and the **cold-arrival check**.

**Already visible (carried in).** The **order that was placed** (from W4), so *what should be here* sits beside *what is here*; and the honest **"received-but-unentered"** state itself, so availability answers stay truthful until entry completes.

**Supporting information.** The invoice's **rates, tax, and scheme values** (captured for W5, not the focus now); the **free-goods promised** by the scheme, listed to verify in the crate (CON‑11).

**Related information.** The **distributor** (terms; its history of short-supply); the **scheme** the free-goods belong to.

**Progressive disclosure.** A **discrepancy** opens the resolve/credit-note chase inline (WF‑14), tracking promise→money; **barcode/label** (WF‑15) and then **placement** (WF‑16) follow as the natural tail of the same act.

**Hidden until relevant.** Full tax detail (belongs to W5); the paper-filing chore — the producible record is a **by-product**, not a manual parallel file (dissolves PRB‑023).

**Future information (what this seeds).** Entered stock **immediately corrects availability** (W2 / U1); captured batches **seed recall traceability** (U2); the payable and any pending CN **seed W5**; scheme fulfilment **closes back in W4**.

**Never another search / page.** He must never **re-key** the invoice by hand, never **hunt** the order to compare, and never **lose his place** in a half-checked crate — verification resumes at the last certain line (U3). The inspector-facing paper record **produces itself**.

**Completion.** *"Received, reconciled, entered, placed, priced."* Goods accepted-with-exceptions or rejected; batches captured; stock **live**; placed with separations; each line priced to its **batch MRP**; discrepancies raised and tracked. Leaves the Goods Receipt + Purchase Invoice record, producible.

**Information hierarchy.** Primary: discrepancies + batch/expiry + cold-arrival + short-dated. Secondary: placement, price-to-MRP. Supporting: rates/tax/scheme for later. Historical: this distributor's short-supply pattern. Audit: Goods Receipt + Invoice. Expert: landed-cost reconciliation.

**Always together (side-by-side).** Invoice line **+** ordered line **+** physical count (the three-way answer as one). Batch **+** expiry **+** MRP. Cold item **+** its arrival temperature.

**Drill-down — the Goods Receipt / line.** L0 matches vs exceptions count. L1 per-line match + batch + expiry. L2 the discrepancy evidence + credit-note status. L3 provenance to distributor + scheme.

**Cross-links (context preserved).** Discrepancy → **W5** CN chase; free-goods → **W4** scheme; batch → **U2** provenance; distributor → **W5**.

**Exception paths.** *Signature under pressure* → **accept-with-exceptions**, never blind acceptance. *Partial delivery* → record what came, keep the remainder open. *Wrong batch* → **silent shelving blocked** — identity must reconcile (NN‑6). *Portal logout / weak signal* → offline-first, resumable (DP‑13). *Customer interrupts mid-crate* → park at the last verified line, resume exactly there.

**Cognitive-load evaluation.** Memory recalls → **0** (order sits beside goods; "unentered" is shown, not remembered). Searches → **0** (invoice ingested, not hunted). Context switches → **0** (discrepancy, label, placement flow within the one act). Decisions → the real ones (accept, discrepancy, placement). *Target: the crate checks itself except where judgement is genuinely needed.*

**Traceability.** Workflows WF‑10, 11, 12, 13, 14, 15, 16. Dissolves PRB‑014, 015, 016, 017, 018, 019, 020, 021, 022, 023, 024, 026, 027, 028, 031, 046, 051, 052. Honors PB‑4, 6, 7, 17; DP‑6, 10, 12, 13, 16, 17; NN‑4, 6. Entities E03, E04, E08, E09, E10, E11. Rules INV‑6, 8, 12, 14, 22; CON‑10, 11. Research Ch6, 7, 9, 10.

---

### W4 · Ordering & Schemes

**Thought:** *"What do I need to buy, from whom, and is this deal real?"*
**Intent · Context · Goal.** Intent: make **the most consequential thinking of the day** — committing borrowed capital to bets that cannot all be right — less lonely and less error-prone. Context: the tired end of day, cutoffs pressing, a corrupted reorder list, four distributors on different channels, a rep's new-brand pitch left hanging. Goal: a per-item plan (thin/deep) allocated to the right supplier, clearing thresholds at least landed cost, expressed to each channel, with every scheme valued honestly.

**Immediate decisions.** What to reorder and **how deep**? From **which supplier** (weighing rate, speed, scheme, payable, reliability, threshold)? Take the scheme at **what quantity** — and is it short-dated bait? Hedge the **new brand** by how much?

**Immediately required (Level 0).** A **reorder proposal trustworthy because it is reconciled to physical reality** (not the corrupted list), carrying the pharmacist's shelf-knowledge overlay; the **per-item demand signal** (selling rhythm, upcoming patient refills, replacement speed, shelf life); and the **supplier comparison** across the five variables.

**Already visible (carried in).** Standing Awareness: **what ran out today** (auto-raised for reorder), **short-dated overstock** to avoid re-buying, and **payables due** that should bias supplier choice; plus **stockout seeds** carried from W2.

**Supporting information.** **Scheme landed-cost per sellable strip**; free-goods **expiry risk**; **threshold gaps** to fill cheaply.

**Related information.** The **distributor's payable standing** (W5); the **scheme's** later fulfilment (W3); the **MR's** claims (to discount).

**Progressive disclosure.** Choosing a scheme opens its **landed-cost + expiry-risk valuation** (WF‑08); a new brand opens the **small hedged first order**; placing opens the **per-channel expression** (app / phone / paper) with **read-back** for voice orders.

**Hidden until relevant.** Full supplier history (expert); tax (W5).

**Future information (what this seeds).** The order **seeds W3** (what should arrive); the scheme **seeds free-goods verification** (W3); the payable **seeds W5**.

**Never another search / page.** He must never **walk the shelves** to audit the list (the reconciled truth, with his overlay, is in front of him), never **compute landed cost by hand**, and never **re-key one plan into four channels**.

**Completion.** *"Planned, allocated, placed."* Per-item depth set, supplier chosen, thresholds cleared, schemes valued, orders expressed and confirmed. Leaves the Purchase Orders (seed W3).

**Information hierarchy.** Primary: what-to-buy + how-deep + reconciled availability. Secondary: supplier choice + scheme value. Supporting: thresholds, cutoffs. Historical: selling rhythm, past dead stock/stockouts. Audit: the placed orders. Expert: the five-variable supplier optimisation and scheme game-theory.

**Always together (side-by-side).** Item **+** demand signal **+** current (reconciled) stock **+** shelf life. Scheme **+** landed-cost-per-sellable-strip **+** expiry risk. Supplier **+** payable **+** threshold.

**Drill-down — the order line.** L0 suggested quantity + supplier. L1 the demand/rhythm basis + shelf life. L2 scheme value + threshold math. L3 selling history + this item's dead-stock / stockout past.

**Cross-links (context preserved).** Item → **U1** availability; supplier → **W5** payables; scheme → **W3** fulfilment; a W2 stockout → a **pre-filled** order line.

**Exception paths.** *False-stockout-driven over-order* → physical reconciliation first. *App logout mid-order* → offline draft, resumable (PRB‑006, DP‑13). *A too-sweet scheme* → short-dated-bait flag. *Market-wide shortage* → foresight surfaced.

**Cognitive-load evaluation.** Memory recalls → **near 0** (rhythm, refills, payables preloaded). Searches → **0**. Context switches → **0** (scheme valuation, supplier choice, channel expression all in-flow). Decisions → the judgement ones (depth, supplier, scheme), the arithmetic offloaded. *Target: the loneliest hour gets a companion.*

**Traceability.** Workflows WF‑07, 08, 09. Dissolves PRB‑001, 002, 003, 004, 005, 006, 007, 008, 009, 010, 011, 012, 013, 043, 044, 108. Honors PB‑10, 17, 19, 20; DP‑4, 11, 12, 13, 19. Entities E01, E02, E06, E07. Rules POL‑5, 6; CON‑5, 11; INV‑9. Research Ch5, 19, 20, 21.

---

### W5 · Paying the Distributors

*The brief's exemplar of context preservation: while viewing a distributor payment, the pharmacist must immediately understand outstanding invoices, credit terms, returned stock, pending schemes, recent orders, and payment history — without opening five pages.*

**Thought:** *"Who do I owe, how much **really**, and what's pending?"*
**Intent · Context · Goal.** Intent: settle with each distributor at the **true net** — after credit notes, disputed returns, and scheme adjustments — without paper archaeology, and never miss a due date. Context: a rolling accounts-payable calendar carried in his head; margin notes as the only AP memory; four suppliers; credit notes promised but unchased. Goal: each distributor's **accurate net position, paid on time, with every pending recovery accounted**.

**Immediate decisions.** Who is **due now**? What is the **true net** (outstanding invoices − pending/received CNs − disputed returns + scheme adjustments)? Which pending CNs to **chase before paying**? Pay **how much**?

**Immediately required (Level 0).** The **payables calendar** (who's due when, and how much); and, per distributor, the **net position decomposed on one surface** into outstanding invoices, pending/received credit notes, in-flight returns, and scheme adjustments — the five-pages-in-one the brief demands.

**Already visible (carried in).** Standing Awareness: **due-date proximity**; **CN chases** still outstanding from W3/W6.

**Supporting information.** **Recent orders and receipts** (to sanity-check the invoices); **payment history**.

**Related information.** The **invoices** (→ their goods receipts, W3); the **returns** (→ their consignments, W6); the **schemes** (→ W4).

**Progressive disclosure.** A **disputed CN** opens its evidence + chase status; a **return** opens its dispatch/credit state (WF‑21).

**Hidden until relevant.** Full tax; individual line detail (a pivot away).

**Future information (what this seeds).** Payment closes the payable; settling seeds the day's **reconciliation** (W10) and the **readiness** record (W9).

**Never another search / page.** Viewing the payment, he sees **all six** — invoices, terms, returned stock, pending schemes, recent orders, payment history — at once, and never chases a CN's status across margin notes.

**Completion.** *"Settled at true net, on time, nothing pending forgotten."* Paid, CNs applied, disputes carried forward **visibly**. Leaves the Payment + reconciled payable record.

**Information hierarchy.** Primary: due date + true net. Secondary: the net's components. Supporting: recent orders/receipts. Historical: payment history. Audit: the payment record. Expert: terms optimisation, early-settlement trade-offs.

**Always together (side-by-side).** Distributor **+** due date **+** true net **+** its components (one indivisible view). Return **+** its CN. Invoice **+** its Goods Receipt.

**Drill-down — the distributor account.** L0 net owed + next due. L1 the component breakdown. L2 each disputed CN's evidence/status. L3 full order / receipt / payment history.

**Cross-links (context preserved).** Invoice → **W3** Goods Receipt; return → **W6** consignment; scheme → **W4**; CN → its originating discrepancy/return.

**Exception paths.** *A CN that never landed* → chase surfaced **before** payment. *A disputed return* → carried as a known reduction, never silently paid in full (PRB‑025, 056). *A non-returnable-company write-off* → made visible, not buried.

**Cognitive-load evaluation.** Memory recalls → **0** (calendar + net computed). Searches → **0** (five pages become one). Context switches → **0**. Decisions → the real ones (chase, pay). *Target: the shadow AP ledger becomes a single honest view.*

**Traceability.** Workflows WF‑06, 17. Dissolves PRB‑025, 056, 083, 084, 109, 110. Honors PB‑10, 20; DP‑4, 17. Entities E06, E08, E11, E12. Rules CON‑6; INV‑22. Research Ch7, 9, 22.

---

### W6 · Expiry & Returns

**Thought:** *"What is dying, what can I still recover, what must be destroyed?"*
**Intent · Context · Goal.** Intent: guard the expiry border on the **goods-out** side, recover what value the clock still allows, and keep expired stock **provably** separate and disposed. Context: the melancholy monthly hour, done last and alone; per-company return windows carried in memory; an untrustworthy expiry list; strips sunk to the dark backs of shelves; disputed credit notes. Goal: dying stock caught **before the window closes**, sorted into three fates, returns dispatched and chased to money, expired provably destroyed.

**Immediate decisions.** Which lots are **dying** (soon)? For each, which **fate** — return / sell in its last days / destroy? Within which company's **window**? Which short-dated lot to place forward vs hold for a trusting customer (the reach-behind)? Which non-returnable stock must simply be **eaten**? Dispose which, how?

**Immediately required (Level 0).** The **burning-fuses list** — lots dying this month/soon, **proactively surfaced, not hunted** — each with its **return window** and **per-company returnability**, and the **three-fate sort** surface.

**Already visible (carried in).** Standing Awareness: short-dated lots already flagged since receiving and opening; the distributor's returnability terms and windows.

**Supporting information.** The **purchase reference** per lot (for the claim); the **expected credit**; the **reach-behind history** (which trusting customer received a longer-dated strip).

**Related information.** The **distributor** (W5, where a CN nets the payable); the **batch provenance** (U2).

**Progressive disclosure.** Preparing a return opens the **consignment build** (sort by distributor + references + expected credit, WF‑20) → **dispatch + CN chase** (WF‑21); disposal opens the **segregation + destruction record** (WF‑37).

**Hidden until relevant.** Full batch internals; tax.

**Future information (what this seeds).** Returns **seed W5** (a CN nets the payable); disposal closes the lot; the loss pattern **seeds W4/W11** (don't re-buy what dies).

**Never another search / page.** He must never **hunt the dark backs of shelves** — the list is proactive and reconciled; where a recorded date is uncertain it **prompts a physical check**, never asserts. He never tracks windows in memory or chases a CN across notes.

**Completion.** *"Caught, sorted, returned / sold / destroyed, credited."* Nothing recoverable lost to a forgotten window; expired **provably** separated and disposed; returns chased to money. Leaves the Return Consignment + disposal + Credit Note records.

**Information hierarchy.** Primary: dying lots + window + fate. Secondary: expected credit. Supporting: purchase references. Historical: this product's expiry-loss pattern. Audit: consignment + disposal + CN. Expert: return-vs-sell-vs-write-off economics.

**Always together (side-by-side).** Lot **+** expiry **+** window **+** returnability **+** fate. Return **+** purchase reference **+** expected credit. Expired **+** segregation **+** disposal record.

**Drill-down — the dying lot.** L0 dying-when + fate. L1 window + returnability + expected credit. L2 purchase reference + provenance. L3 the lot's full life (receipt → sales → return/disposal).

**Cross-links (context preserved).** Lot → **U2** provenance; return → **W5** distributor CN; a repeated loser → **W4** "stop re-buying".

**Exception paths.** *Window already closed* → the loss is made **visible**, not silent. *Non-returnable company* → the write-off is surfaced. *Disputed count/condition on return* → carried and chased, not conceded. *Mis-keyed expiry* → physical check prompted (record flagged uncertain).

**Cognitive-load evaluation.** Memory recalls → **0** (windows/returnability surfaced). Searches → **0** (proactive list; no shelf-hunt except at flagged uncertainty). Context switches → **0**. Decisions → the fate judgement. *Target: the truest, saddest accounting becomes visible and recoverable.*

**Traceability.** Workflows WF‑19, 20, 21, 37. Dissolves PRB‑010, 045, 046, 052, 053, 054, 055, 056. Honors PB‑8, 20; DP‑2, 16, 17, 19. Entities E03, E04, E11, E12. Rules INV‑4, 5, 9, 13; CON‑9; POL‑2. Research Ch8, 22.

---

### W7 · Customer Credit (Udhar)

*Folded into the Counter (W2) at the moment of a credit sale, and standing alone as the receivable view. It turns a legally-void shadow notebook into a proper, reconciled receivable — without stripping the humanity that makes udhar work.*

**Thought:** *"Who owes me, can they pay, and how do I ask — with dignity?"*
**Intent · Context · Goal.** Intent: extend, track, and recover community credit **with dignity**. Context: rush-credit written nowhere and evaporating; the notebook diverging from real records; creditworthiness held only in memory; the shame of asking; capital walking the neighbourhood on promises. Goal: every credit captured **at the moment as a proper billed sale**, running balances and ageing visible, gentle reminders that preserve face, forgiveness a conscious choice.

**Immediate decisions.** Extend credit to this person (a judgement on face, history, need — **never a score**)? How much is outstanding, and how old? Remind whom, when, how gently? Forgive which broken debt?

**Immediately required (Level 0).** *At the counter:* this person's **udhar balance + history** and a **one-tap capture** of a new credit **as a proper Sale**. *In the workspace:* the **receivables view** — who owes what, ageing, and movement.

**Already visible (carried in).** Standing Awareness: money-in due; this person's balance surfaces the instant they are at the counter.

**Supporting information.** Each family's **history and honesty** (to **inform**, never to decide — PB‑19); the **festival settling season** context.

**Related information.** The **underlying Sales** (every credit ties to a proper billed Sale); a scheduled-on-credit item **still needs its register** (compliance never yields to credit).

**Progressive disclosure.** A reminder opens the **dignity-preserving nudge** (timed, private); a settlement **applies against the balance**; a write-off records **forgiveness**.

**Hidden until relevant.** Full transaction detail; **another customer's balance** — a debt is never announced to the queue (privacy is structural here).

**Future information (what this seeds).** Capture **seeds W10** reconciliation (udhar is one of the day's cash streams); settlement **seeds cash truth**.

**Never another search / page.** He never **re-writes** a rush-credit into a separate book (it *is* the same billed sale), never **computes a balance by hand**, and never **exposes one customer's debt** to bystanders.

**Completion.** *"Captured, tracked, reminded with dignity, or forgiven."* No credit unrecorded; balances honest; reminders sent without shame. Leaves the Credit Account + Entries, reconciled to Sales.

**Information hierarchy.** Primary: this person's balance + creditworthiness context (for the *extend* decision). Secondary: ageing, movement. Supporting: family history. Historical: settlement pattern. Audit: Credit Entries ↔ Sales. Expert: exposure analytics, the "thinning-kindness" signal.

**Always together (side-by-side).** Person **+** balance **+** history **+** the underlying Sale. Reminder **+** dignity framing **+** timing.

**Drill-down — the credit account.** L0 balance + last movement. L1 the entries (each a Sale). L2 the reminder/settlement history. L3 the full relationship across years.

**Cross-links (context preserved).** Person → **W2** situation; entry → its **Sale**; settlement → **W10** cash.

**Exception paths.** *Rush-credit at a crowded counter* → one-tap capture, never lost (PRB‑082). *A stranger asking credit* → history absent, so the **judgement is surfaced, never auto-refused** (PB‑19, DP‑11). *A scheduled item on credit* → the **register is still enforced** (PRB‑086, NN‑11). *A debt to forgive* → recorded, private.

**Cognitive-load evaluation.** Memory recalls → **0** (balances/history surfaced). Searches → **0**. Context switches → **0** (credit lives inside the counter). Decisions → the human judgements (extend, remind, forgive). *Target: the shadow ledger becomes a real, dignified receivable.*

**Traceability.** Workflow WF‑32. Dissolves PRB‑065, 082, 083, 084, 085, 086, 087. Honors PB‑13, 19, 20, 22 and Law X; DP‑4, 11, 17. Entities E18, E23, E24. Rules INV‑19; CON‑1, 2; POL‑4. Research Ch17.

---

### W8 · Home Delivery

**Thought:** *"Get the right medicine to the right hands, blind, and get paid."*
**Intent · Context · Goal.** Intent: perform the counter's duties **at a distance, through other hands, blind** — preserving verification, cold chain, identity, counsel, and settlement. Context: the counter turned inside out; a phone/photo order with no paper; a delivery boy as proxy; the cold chain surrendered when the bag leaves; doorstep cash on a scrap; deliveries running alongside a counter that never pauses. Goal: the right medicine, verified blind, cold-chain protected in transit, placed **into the correct patient's own hand** with counsel, and its settlement reconciled.

**Immediate decisions.** Is this blind order **doubly verified**? Is it **scheduled** (the register still applies)? Is the **cold chain** packed and trackable? **Who must receive it** (the patient, not a neighbour)? What **counsel** travels? What **cash/credit** returns?

**Immediately required (Level 0).** The order **captured and doubly verified** (repeat the name, confirm strength, request a box photo); the delivery's **cold-chain requirement**; the **recipient rule** (patient's own hand); the **expected settlement**.

**Already visible (carried in).** The patient's situation (regimen, cold-chain needs) when known; Standing Awareness (open delivery threads, cash-to-return).

**Supporting information.** The **counsel** to travel with the bag; the **proxy briefing** (which flat, which cautions, collect what).

**Related information.** The **patient** (W2 situation); the **udhar** (W7, for doorstep credit); the **cold chain** (W9).

**Progressive disclosure.** A **scheduled item** opens register + retained-prescription (**still enforced at distance**); a **cold item** opens conditioned packing + journey tracking + handover confirmation; **settlement** opens doorstep cash/credit reconciled to the delivery.

**Hidden until relevant.** Full patient history; batch internals.

**Future information (what this seeds).** Delivery closes the **Dispense**; settlement **seeds W10**; the cold-chain handover **seeds W9** defensibility.

**Never another search / page.** He never **re-verifies from memory**, never **loses which cash returns from which delivery**; the **counsel and recipient rules travel with the bag**, not in the boy's head.

**Completion.** *"Verified, delivered to the right hand, counselled, settled."* Duties preserved at distance; handover recorded; cash reconciled. Leaves the Delivery + Dispense + settlement records.

**Information hierarchy.** Primary: verification + recipient identity + cold-chain. Secondary: counsel, settlement. Supporting: proxy briefing. Historical: this patient's delivery pattern. Audit: Delivery + register + handover. Expert: blind night-emergency triage.

**Always together (side-by-side).** Order **+** doubled verification. Delivery **+** cold-chain **+** handover. Delivery **+** expected settlement.

**Drill-down — the delivery.** L0 what / where / who-must-receive. L1 verification + cold-chain + counsel. L2 handover + settlement. L3 the patient's delivery history.

**Cross-links (context preserved).** Delivery → patient situation (W2); cold item → **W9**; doorstep credit → **W7**; settlement → **W10**.

**Exception paths.** *Night-emergency call* → blind triage errs toward the doctor/hospital (Ch18). *Scheduled item requested by voice* → **refused** — the law does not soften at distance. *Cold item to a home fridge* → the "refrigerate at once" instruction travels. *Proxy cannot reach the patient* → **do not leave it with a neighbour**. *Deliveries stacking on the counter* → a **separate resumable queue** coexisting with W2 (Part 7).

**Cognitive-load evaluation.** Memory recalls → **0** (verification, cash, counsel externalised). Searches → **0**. Context switches → **minimal** (delivery is its own queue beside the counter). Decisions → the safety ones (verify, recipient, triage). *Target: control surrendered at the doorstep is regained as recorded assurance.*

**Traceability.** Workflow WF‑34. Dissolves PRB‑074, 088, 089, 090, 091, 092, 093, 106. Honors PB‑9, 11, 13 and Law IX; DP‑11, 13, 14. Entities E13, E15, E17, E19, E22, E24. Rules INV‑1, 2, 8; CON‑1, 8. Research Ch18.

---

### W9 · Compliance & Readiness

*Not a place he "goes" so much as a standing state every other workspace keeps green by leaving its receipt. It answers the two moments that can end a shop — the recall and the inspection — and holds cold-chain integrity as a defensible, tracked fact.*

**Thought:** *"Can this be questioned — and could I prove it today?"*
**Intent · Context · Goal.** Intent: keep the shop **continuously inspection-ready** and answer, on demand, the recall and the inspection, holding cold-chain integrity as provable. Context: the chronic "can this be questioned?" beneath every act; the **convergent surface** — licence, registers, invoices, prescriptions, cold chain, expiry, stock-vs-record — **all askable at once** by the one officer empowered over all of them; the pharmacist's **name** on the licence; a recall testing every careful hour in one cold moment. Goal: a **live readiness state** where every asked artifact is instantly producible, recalls are answerable (hold / sold / to-whom), excursions are dispositioned, stock is reconciled, and the name is protected.

**Immediate decisions (largely latent, triggered).** Is everything **producible today**? On a recall — do I **hold** it, did I **sell** it, **to whom**? On an excursion — is this stock **dispensable**? On an audit — where does **physical differ from record**? On an inspector visit — what is asked, and can I produce it **now**?

**Immediately required (Level 0).** The **readiness state** — one honest view of the convergent surface (registers current · invoices filed & producible · retained prescriptions · cold chain proven · expired segregated · stock reconciled · licence valid). On a recall: the **trace** (batch → holdings + sales + buyers). On an excursion: the **disposition**.

**Already visible (carried in).** Standing Awareness: open duties (unfinished register entries, unreconciled drift, a licence near expiry). Crucially, **every workspace already deposits its receipt here** — readiness is a **by-product of doing the work**, never a separate build.

**Supporting information.** Cold-chain history; audit/adjustment records; inspection history.

**Related information.** Any workspace's records (each producible by cross-link); the **batch** (U2); the **distributor/manufacturer** (recall source).

**Progressive disclosure.** A **recall** opens withdraw + trace + return/dispose (WF‑24 → W6). An **inspector visit** opens the producible-artifact walk (WF‑35). An **audit** opens the physical-vs-record reconciliation + adjustment (WF‑23/22). An **excursion** opens the non-dispensable disposition (WF‑36).

**Hidden until relevant.** Deep audit detail; expert compliance nuance.

**Future information (what this seeds).** Readiness is continuously maintained; each act's receipt keeps it green; a recall or inspection leaves **its own** record for next time.

**Never another search / page.** On inspection he **never scrambles** — every artifact is produced from where it was made, without a hunt. On a recall he **never reconstructs by hand** — the trace assembles itself.

**Completion.** *"Provably ready."* The readiness state is green, or its gaps are **explicit and being closed** (never hidden, never fabricated — NN‑5). A recall is fully traced and withdrawn; an inspection's questions are answered from the system.

**Information hierarchy.** Primary: readiness state + any active recall/excursion. Secondary: the convergent artifacts. Supporting: cold-chain history, audit records. Historical: past inspections/recalls/excursions. Audit: *everything* — this workspace **is** the audit lens. Expert: the compliance-risk model, gap-reading.

**Always together (side-by-side).** Readiness state **+** the specific gaps. Recall **+** affected holdings **+** affected sales. Excursion **+** affected stock **+** disposition.

**Drill-down — readiness / a recall.** L0 ready? / recall named. L1 which duties or gaps; which holdings. L2 the producible artifacts / the sales trace. L3 the full history.

**Cross-links (context preserved).** Recall → **W6** withdraw/dispose; excursion → the affected **stock**; any artifact → the **workspace that made it**; batch → **U2**.

**Exception paths.** *Recall* → the cold-moment trace (hold/sold/to-whom). *Inspection* → the producible-artifact walk. *Power failure* → cold-chain excursion → **non-dispensable**. *Stock mismatch* → audit + adjustment, **honest not silent** (INV‑10 reconciliation duty). *A gap found* → surfaced honestly, **never papered over**.

**Cognitive-load evaluation.** Memory recalls → **0** (readiness computed from every act's receipt). Searches → **0** (artifacts produce themselves). Context switches → **0** (the trace comes to him). Decisions → disposition / close-the-gap. *Target: the chronic dread becomes a glanceable, provable state.*

**Traceability.** Workflows WF‑22, 23, 24, 35, 36. Dissolves PRB‑023, 026, 047, 048, 049, 050, 051, 094, 095, 096, 097, 098, 099, 100. Honors PB‑3, 9, 14, 16 and Laws III, VI, VII, X; DP‑13, 14, 16, 17; NN‑3, 4, 6, 7. Entities E03, E04, E05, E20, E26, E27. Rules INV‑4, 5, 6, 8, 10, 20, 21, 22; CON‑9. Research Ch2, 8, 23.

---

### W10 · Closing & Reconciling the Day

**Thought:** *"Bring the shop to an honest, safe resting state."*
**Intent · Context · Goal.** Intent: close to a **verifiably honest, inspection-ready, safe** resting state — books reconciled, expired segregated, register current, cold chain holding, promises carried forward. Context: the nightly reckoning — a reconciling drawer versus a "sick little mystery"; loose-cash sales owed entries; udhar and delivery cash streams; the day's fatigue. Goal: cash reconciled across **all** streams, duties closed, unfinished threads parked forward, the shop safe overnight.

**Immediate decisions.** Does the drawer **reconcile** (float + takings across cash / UPI / udhar / delivery)? What is still **unentered or owed**? What **parks forward** to tomorrow? Is the shop **safe to leave** (cold chain, segregation, security)?

**Immediately required (Level 0).** The **reconciliation** — expected vs counted across all cash streams, with **variance and its likely sources**; the **open-duties sweep** (unfinished register entries, unentered loose-cash, pending discrepancies); the **safe-to-leave** checklist (cold chain, expired segregation, security).

**Already visible (carried in).** Standing Awareness: the day's accumulated streams; parked tasks. Everything the day produced flows here.

**Supporting information.** The day's sales/payments detail (to locate a variance); the promises to carry forward.

**Related information.** Udhar (W7 stream); deliveries (W8 stream); readiness (W9).

**Progressive disclosure.** A **variance** opens a drill into the streams to locate it; an **unfinished duty** opens "close now or park explicitly".

**Hidden until relevant.** Full transaction detail (only when hunting a variance).

**Future information (what this seeds).** The close **seeds tomorrow's open (W1)** — parked tasks, promises, segregation, and readiness carry across the night.

**Never another search / page.** He never **reconstructs the drawer from scraps**, and never wonders **"what did I leave open"** — it is swept for him. The mystery becomes a **located variance** or a clean close.

**Completion.** *"Reconciled, closed, safe, carried forward."* Drawer agrees or the variance is investigated; duties closed or explicitly parked; shop safe; tomorrow's open pre-loaded. Leaves the Daily Cash Reconciliation record.

**Information hierarchy.** Primary: reconciliation variance + safe-to-leave. Secondary: open duties, parked threads. Supporting: stream detail. Historical: reconciliation history. Audit: the Daily Cash Reconciliation. Expert: variance-pattern analysis.

**Always together (side-by-side).** Expected **+** counted **+** variance **+** likely source. Each stream **+** its contribution. The safe-to-leave items as one checklist.

**Drill-down — the daily reconciliation.** L0 balances? variance. L1 per-stream contribution. L2 the transactions behind a variance. L3 reconciliation history.

**Cross-links (context preserved).** Stream → its workspace (W7 udhar, W8 delivery, W2 counter); variance → the transactions behind it; parked thread → **W1** tomorrow.

**Exception paths.** *An irreconcilable variance* → carried as a **flagged defect**, never forced to zero and never fabricated (INV‑16 reconciliation duty). *Interrupted close* → resumable. *A duty that cannot close tonight* → **parked explicitly** and surfaced at open.

**Cognitive-load evaluation.** Memory recalls → **0** (streams accumulated all day). Searches → **0** (variance drill is in-place). Context switches → **0**. Decisions → close-or-park; investigate-variance. *Target: the sick-little-mystery becomes a located number or a clean, honest close.*

**Traceability.** Workflows WF‑02, 03. Dissolves PRB‑057, 060, 066, 067, 090, 101, 102, 107. Honors PB‑3, 5, 14; DP‑6, 8, 17. Entities E18, E19, E25. Rules INV‑11, 16; CON‑3. Research Ch3, 16.

---

### W11 · Standing Back (Review & Planning)

*The home of the two "standing-back" workflows the approved review flagged as non-transitioning. They are not defects — they are the reflection the fractured day never allows, and they belong together here.*

**Thought:** *"What is the shop telling me over days and weeks?"*
**Intent · Context · Goal.** Intent: step out of the stream to read the **patterns the day hides** — what sells in waves, what dies, who is drifting, what to plan. Context: rare uninterrupted moments; a fracture that prevents reflection; patterns invisible transaction-by-transaction. Goal: patterns surfaced (demand rhythms, dead-stock, adherence lapses, expiry losses, credit exposure) to **inform** ordering (W4), care (W2), and returns (W6) — never as auto-decisions, always as a **read**.

**Immediate decisions.** What is demand telling me (seasonal shifts)? What dies **repeatedly** (stop buying)? Which chronic patients are **lapsing** (reach out gently)? Where is **capital stuck** (udhar / dead stock)? What to plan this week?

**Immediately required (Level 0).** The **pattern surfaces** — demand rhythm & shifts · dead-stock & expiry-loss · adherence lapses (patients overdue to refill) · credit/capital exposure — each **proactively surfaced**, each a **read that informs a decision owned elsewhere**.

**Already visible (carried in).** Everything the day accumulated (this is the aggregation lens); the Standing Awareness feeds it.

**Supporting information.** The detail behind each pattern (a drill to the transactions/patients).

**Related information.** Ordering (W4, where a plan lands); the counter (W2, where care lands); returns (W6).

**Progressive disclosure.** A **demand shift** opens a reorder-policy adjustment (seeds W4); a **lapsing-patient** list opens gentle outreach (seeds W2/W8); an **expiry-loss pattern** opens "stop buying" (seeds W4/W6).

**Hidden until relevant.** Raw data dumps — **never**; always a pattern with a drill, never a spreadsheet to parse.

**Future information (what this seeds).** Planning **seeds W4**; outreach **seeds W2/W8**; the read makes the coming weeks calmer.

**Never another search / page.** He never **assembles the pattern by hand from memory**; the shop tells him, and he decides.

**Completion.** *"Read, planned, seeded."* Patterns understood; plans set; outreach queued; each decision **handed to the workspace that owns it**, carrying its context. Leaves the plan (seeds W4) and the outreach (seeds W2/W8).

**Information hierarchy.** Primary: the actionable patterns. Secondary: their drill-down basis. Supporting: raw detail. Historical: the trend over time. Audit: n/a (a read layer). Expert: forecasting models, cohort analysis.

**Always together (side-by-side).** Pattern **+** its basis **+** the decision it informs.

**Drill-down — a pattern.** L0 the signal. L1 what drives it. L2 the underlying items/patients. L3 the trend history.

**Cross-links (context preserved).** Pattern → the deciding workspace (W4 order, W2 care, W6 returns), carrying the read as the reason.

**Exception paths.** *A pattern that is actually a data-drift artifact* → a reconciliation caveat is surfaced (**don't act on a lie** — PB‑4). *Outreach that must respect dignity/privacy* → never a mass-blast; individual and gentle (PB‑22).

**Cognitive-load evaluation.** Memory recalls → **0** (patterns computed). Searches → **0**. Context switches → **0** (decisions seed other workspaces, carrying context). Decisions → the strategic reads. *Target: the reflection the fractured day forbids becomes possible.*

**Traceability.** Workflows WF‑04, 05. Dissolves PRB‑038, 043, 044, 077, 079, 080, 087, 108. Honors PB‑11, 18, 20, 21; DP‑4, 18. Entities E14, E15 (patterns over entity history). Rules POL‑3, 6. Research Ch14, 19, 20.

---

## Part 4 · Information Objects & the Drill-Down Model

Workspaces are the **task lens**. This is the **object lens**: every noun the pharmacist can land on (*a strip, a patient, a distributor, a bill*), wherever he lands on it, reveals itself in the **same four depths**, each answering his **next** question and no more.

### 4.1 The universal drill-down law

| Level | Name | Answers | Rule |
|---|---|---|---|
| **L0** | Immediate overview | *"What is this, and can I act?"* — identity **+** the single most consequential fact | Always consequence-first (DP‑2); one glance; never a wall of data. |
| **L1** | Operational detail | *"What do I need to act **now**?"* — the facts the current task consumes | Exactly the task's needs; nothing the task doesn't use. |
| **L2** | Supporting evidence | *"Why — can I prove it?"* — authorisation, provenance, reconciliation | Pulled, never pushed; where expert facts live. |
| **L3** | Historical traceability | *"The whole life"* — recall, inspection, relationship | The audit depth; producible without a search (NN‑3). |

Three laws bind every drill-down: **(a)** deeper levels are **pulled, never pushed**; **(b)** drilling **never leaves the current task** (the object opens *over* the workspace and returns him to it); **(c)** **expert** facts sit at L2/L3 and are **never forced upward** onto a novice or a rush (DP‑5).

### 4.2 The objects

**O1 · The Medicine (Product)** — *"find Dolo 650"*
- **L0** name/strength/form · **available?** (physical-truth-aware) · **lawful price** · **schedule flag**.
- **L1** which batches on hand · freshness (first-expiry) · shelf location · substitution equivalents.
- **L2** molecule/duplication anchor · schedule duty · who supplies it · active scheme.
- **L3** selling rhythm · stockout & dead-stock history · price-revision history.
- **Links** → its batches (U2) → invoice → distributor; → the patients who take it; → an order line (W4).

**O2 · The Strip / BatchLot** — *"where did this come from?"*
- **L0** which product · batch · expiry (**fresh / short / expired**) · lawful MRP.
- **L1** on-hand quantity · location · **saleability** (recalled? excursed? segregated?).
- **L2** origin invoice line · distributor · scheme · **who it was sold to** (the recall thread).
- **L3** the lot's full life: received → placed → dispensed → returned/disposed (the recall/inspection spine).
- **Links** the U2 pivot itself; → invoice → distributor → payment; → recall (W9); → return/disposal (W6).

**O3 · The Patient** — *"Mrs. Mehta's whole situation"*
- **L0** who · regimen at a glance · **the one signal that matters now** (adherence lapse? rising readings? cold-chain dependent?).
- **L1** current medicines/strengths/instructions · refill rhythm · duplication picture.
- **L2** authorising prescriptions (current & retained) · counsel history · affordability context.
- **L3** the years — the continuous story, every dispense, the arc of care (**inheritable**, PB‑21).
- **Links** → prescriptions; → dispenses; → deliveries. **Never** silently to a Customer's udhar (patient ≠ customer, CON‑1).

**O4 · The Customer** — the transacting party, distinct from the Patient
- **L0** who (often partial/anonymous) · udhar balance if any · **patient or proxy?**
- **L1** recent purchases · credit standing · set-asides/promises.
- **L2** the underlying sales · the patient(s) they buy for (proxy link, frequently partial — CON‑1).
- **L3** the relationship — decades or a single moment.
- **Links** → udhar (W7); → sales; → the patient they proxy for.

**O5 · The Prescription**
- **L0** for whom · by whom · what · **valid & current?**
- **L1** prescribed items · validity · retention duty · what's been dispensed against it.
- **L2** the prescriber (consultable on ambiguity) · genuineness/currency · register link.
- **L3** the retained, producible record · this patient's prescription history.
- **Links** → patient; → dispense/register; → prescriber.

**O6 · The Distributor** — *"pay Gayathri"*
- **L0** who · **true net owed** · next due date.
- **L1** outstanding invoices · pending CNs · in-flight returns · scheme adjustments (the one view).
- **L2** recent orders/receipts · terms · short-supply & dispute history.
- **L3** the full order/receipt/payment/return ledger — the relationship.
- **Links** → invoices (W3); → returns (W6); → schemes (W4); → payment (W5).

**O7 · The Purchase Invoice**
- **L0** from whom · total · due date · **filed & producible?**
- **L1** its lines (product/batch/qty/rate/tax/scheme) · reconciliation status.
- **L2** the goods receipt (what actually arrived) · discrepancies · CNs.
- **L3** retained producible record · recall reach (which lines → which lots).
- **Links** → goods receipt (W3); → distributor (W5); → batches (U2); → CN.

**O8 · The Sale (Bill)**
- **L0** for/by whom · what · total · **settled how** (the four knots at a glance).
- **L1** its lines (product/batch/qty/price ≤ MRP) · payment · scheduled-register link.
- **L2** the dispense (verification/counsel) · prescription authorisation · udhar entry if credit.
- **L3** the recall/inspection trace (this batch → this buyer) · reconciliation.
- **Links** → batch (U2) → invoice → distributor → scheme → payment (**the canonical chain**, §5); → patient; → return.

**O9 · The Credit Account (Udhar)**
- **L0** whose · balance · last movement.
- **L1** the entries (each a proper Sale) · ageing.
- **L2** reminder/settlement history · creditworthiness context (informs, never decides).
- **L3** the years of relationship.
- **Links** → customer; → each entry's Sale; → settlement (W10).

**O10 · The Scheme**
- **L0** the offer · **true landed value per sellable strip** · expiry risk.
- **L1** buy/free terms · validity · which product · threshold effect.
- **L2** the free-goods fulfilment (verified in W3) · tax/record duty (CON‑11).
- **L3** this scheme's *realised* value — did the free goods sell in time?
- **Links** → product (W4); → free-goods batches (W3); → distributor.

**O11 · The Return & Credit Note** (Customer Return **and** Expiry Return Consignment)
- **L0** what came/went back · condition · expected vs actual value.
- **L1** which batch · reason · re-verification (customer) / window (expiry).
- **L2** the original Sale (customer) / purchase reference (expiry) · CN status.
- **L3** the disposition trail — re-shelved / segregated / disposed / credited.
- **Links** → original Sale (W2) or distributor (W5/W6); → CN → payable; → disposal (W6).

**O12 · The Delivery**
- **L0** what/where/**who-must-receive** · verified? · cold-chain?
- **L1** the order · verification · counsel · expected settlement.
- **L2** the dispense/register (duties at distance) · handover confirmation.
- **L3** this patient's delivery history.
- **Links** → patient; → dispense; → settlement (W10); → cold chain (W9).

**O13 · The Cold Store / Cold-Chain**
- **L0** **intact / excursion** — the day's most consequential fact.
- **L1** current temperature · overnight min/max · which lots depend on it.
- **L2** the temperature trace · affected-stock disposition.
- **L3** excursion/power-event history (inspection defensibility).
- **Links** → affected stock; → disposition (W9/WF‑36); → delivery cold-chain (W8).

> **Actors as thin objects.** Prescriber, Manufacturer, Medical Representative, and Peer Pharmacy (Domain Appendix R) resolve only to **L0/L1** — who they are and the one fact the task needs (a prescriber to call, an MR's claim to discount, a peer to borrow from). They carry no deep lifecycle, matching the frozen model.

---

## Part 5 · The Context Web (Cross-Linking)

The pharmacist's mind moves along **questions**, not foreign keys: *from a bill to "which batch," from a batch to "where did it come from," from there to "who do I owe," to "was there a scheme," to "did I pay."* The architecture wires exactly those question-edges, and every hop **carries its reason** so he never wonders *"why am I looking at this?"*

### 5.1 The canonical trace (the brief's exemplar)

```mermaid
flowchart LR
    SALE["A Sale / Bill<br/>(O8) — 'what did I dispense?'"]
    BATCH["The Batch / Strip<br/>(O2) — 'which lot?'"]
    INV["Purchase Invoice<br/>(O7) — 'where did it come from?'"]
    DIST["Distributor<br/>(O6) — 'who do I owe?'"]
    SCHEME["Scheme<br/>(O10) — 'was there a deal?'"]
    PAY["Payment<br/>(O6→W5) — 'did I settle?'"]
    SALE -->|dispensed from| BATCH
    BATCH -->|supplied by| INV
    INV -->|billed by| DIST
    INV -->|under offer| SCHEME
    DIST -->|settled via| PAY
    BATCH -->|recall: who else got this lot?| SALE
```

Every arrow is a **real pharmacist question**, and the return path is always open: he can walk *Sale → Batch → Invoice → Distributor → Scheme → Payment* and come **straight back to the sale he started from**, task intact.

### 5.2 The wider web (question-edges across all objects)

```mermaid
flowchart TD
    PT["Patient (O3)"] --> RX["Prescription (O5)"]
    RX --> DISP["Dispense → Sale (O8)"]
    PT --> DISP
    CUST["Customer (O4)"] --> DISP
    CUST --> UDHAR["Udhar (O9)"]
    DISP --> UDHAR
    DISP --> BATCH2["Batch (O2)"]
    BATCH2 --> PROD["Medicine (O1)"]
    BATCH2 --> INV2["Invoice (O7)"]
    INV2 --> DIST2["Distributor (O6)"]
    INV2 --> GR["Goods Receipt (W3)"]
    DIST2 --> ORD["Order (W4)"]
    ORD --> SCH["Scheme (O10)"]
    SCH --> BATCH2
    DIST2 --> PAY2["Payment (W5)"]
    BATCH2 --> RET["Return / CN (O11)"]
    RET --> DIST2
    BATCH2 --> RECALL["Recall (W9)"]
    RECALL --> DISP
    BATCH2 --> COLD["Cold-Chain (O13)"]
    DISP --> DEL["Delivery (O12)"]
    DEL --> PT
```

### 5.3 The three laws of context-preserving navigation

1. **Every link carries its reason (the intent breadcrumb).** When the pharmacist pivots from a strip to its invoice, the strip — and *why he pivoted* (recall? price? provenance?) — travels with him. He is never dropped into a bare record with no thread back to his thought. *(DP‑6, PB‑5.)*
2. **Every pivot is a round trip.** A drill-down or cross-link **overlays** the current task and returns him to it exactly as he left it. Following the canonical trace six hops deep and coming back costs **zero** lost context. *(DP‑6, NN‑8.)*
3. **Links follow questions, not schema.** The web wires *"where did this come from," "who else got this lot," "who do I owe," "did the free goods sell"* — never *"join these tables."* If a link does not answer a question the pharmacist actually asks, it does not exist. *(PB‑1, DP‑1, DP‑9.)*

> **The recall edge is special.** From any batch, *"who else received this lot?"* must always be one hop away and instantly complete — because the day it matters, it is the only question in the world (W9, PB‑7, NN‑6).

---

## Part 6 · The Standing Awareness (the ever-present layer)

This is the externalised version of the part of the pharmacist's mind that never sleeps — the single most valuable and most fragile thing in the shop, which today lives only in his memory and dies if he is ill. It is present in **every** workspace, quiet by default, and it is the architecture's largest cognitive gift. *(PB‑10, PB‑18, DP‑4; dissolves the whole of CAP‑K and PRB‑035, 048, 077, 104, 109.)*

### 6.1 What it always holds, ready

| # | Standing fact | Why it must always be held | Source |
|---|---|---|---|
| 1 | **Cold-chain integrity** (intact / excursion) | The day's most consequential fact; invisible damage | O13, W1, W9 |
| 2 | **Today's promises & set-asides** | "Kulkarni's 11 a.m. tablet" — kept in the head today | O4, W1, W2 |
| 3 | **Money due — in & out** | Udhar owed to him; distributor payments due today | O6, O9, W5, W7 |
| 4 | **Burning fuses** | Lots dying this month — push or return | O2, W6 |
| 5 | **Unfinished statutory duties** | Open register entries, pending discrepancies, CN chases | W3, W9 |
| 6 | **Parked tasks** | Every half-done thought, resumable | Part 7 |
| 7 | **Missed calls & delivery threads** | The second, once-untracked stream of demand | W8, PRB‑106 |
| 8 | **Reconciliation drift** | Where physical / recorded / cash honestly disagree | INV‑10/16, W10 |

### 6.2 How it behaves (surface / hide rules)

- **Silent by default.** It is peripheral vision, not a demand. It never recreates the overload it exists to cure — **no wall of forty warnings** (PB‑18, DP‑3).
- **Loud only when a fact turns actionable *and* time-critical** — a cold-chain excursion, a promise due now, a payment due today, a return window about to close, a scheduled register entry still open at closing time.
- **Ranked by consequence** whenever it does surface: **safety > compliance > money > convenience** (DP‑2). A cold-chain excursion outranks a due payment, which outranks a promise, which outranks a convenience nudge.
- **Safety-critical facts may always interrupt.** An excursion or a recall is never held back by the quiet-by-default rule (DP‑18 exception).
- **Every item is one hop to the workspace that resolves it**, carrying its context — the pharmacist never has to *find* where to act on it.
- **It is memory, and memory must be reconciled, not asserted.** Each fact carries its confidence against physical reality; a promise or a balance is shown *and* its drift, never a false certainty (PB‑4, DP‑10, NN‑4).

> **The test for the Standing Awareness:** the pharmacist should be able to walk away for an hour, return, and have the shop tell him *exactly* what changed and what now needs him — without opening anything. If he must reconstruct it from memory, the layer has failed.

---

## Part 7 · Context Preservation & the Interruption Model

The pharmacist is the only part of the shop with no backup, no undo, and no saved draft, and his work arrives four-at-once. The architecture's job is to make a half-done thought **indestructible**. *(PB‑5, DP‑7, DP‑8, NN‑8; dissolves PRB‑101, 102, 018, 103, 106.)*

### 7.1 The five mechanisms

1. **Park-and-Resume (U3).** Any task, at any instant, parks safely with its **partial state** and a **"what I had verified"** bookmark, and resumes exactly there. There is no "save" to remember — nothing is ever *not* saved. On resume, **done-vs-remaining** is shown, so nothing is silently re-done or skipped.
2. **Concurrency without cross-contamination.** Multiple parked contexts coexist — several half-rung sales, two half-checked crates, an interrupted invoice mapping — and **never bleed into one another**. Switching between them costs zero context.
3. **Interruption is first-class, never an error.** Every workspace treats an interruption at any step as a **valid, non-corrupt** state. No task requires an unbroken run to stay consistent; long tasks checkpoint (W3 line-by-line, W4 order draft, W10 reconciliation).
4. **The queue is the counter's concurrency model (WF‑31).** Managing several concurrent customers is not a separate job — it is *how* W2 behaves under load. Each waiting person is a **parked context**; the pharmacist arbitrates by **consequence, not volume** (the frightened parent before the ten-second UPI man), hands the mechanical a burst of speed, **holds the safety pause** for the scheduled dispense, and folds in the queue-jumper without shaming. The IA holds each person's context so the switching is free and no one's half-served sale is lost.
5. **Cross-hand resumption (inheritability).** A parked task can be picked up by **another authorised person** with attribution preserved — the relief pharmacist or the successor continues where the owner stopped (PB‑21, DP‑18).

### 7.2 What this guarantees

- A sale interrupted before its scheduled register entry **cannot silently finalise** — it stays visibly incomplete and blocks completion until resolved (DP‑7, NN‑11).
- Thirty minutes of invoice mapping **survives a portal logout or a weak signal** (offline-first, DP‑13).
- A crate abandoned for an urgent patient **resumes at the last certain line**, never re-counted from the top and never guessed forward.
- The phone/WhatsApp stream **stops being a lost stream** — a missed call becomes a tracked callback or delivery thread in the Standing Awareness.

> **The single promise of Part 7:** the pharmacist may be interrupted any number of times, in any order, and **lose nothing** — not a count, not a place, not a promise, not a person waiting.

---

## Part 8 · Exception Information Architecture

The coherence guarantee: **an exception never creates a new destination.** The architecture never sends the pharmacist to a "Returns module," a "Recall screen," or a "Corrections page." Instead, the exception **reshapes the workspace he is already in** — bringing forward exactly the information the exception needs, adding the duty the exception demands, and leaving everything else quiet. *(DP‑1, DP‑3, PB‑1.)*

| Exception | Where it happens (no new destination) | What comes forward / is added | What stays true |
|---|---|---|---|
| **Customer return** | W2 (the counter) | The **original Sale** comes forward; a guarded **re-verification** of batch & condition is added before any re-entry | Boxless/unconfirmable stock **cannot** re-enter saleable stock (CON‑10); the reversal is recorded, not silent |
| **Expiry return** | W6 | The lot's **window, returnability, purchase reference, expected credit**; the consignment build | Expired stock stays **provably segregated**; the CN is chased to money |
| **Corrections** (mis-map, wrong batch, wrong price) | In place — W3 / W9 | The correction as a **new, linked entry** with its reason | **Never a silent overwrite** of history; the confident-wrong number is *prevented*, not patched (DP‑17, NN‑3, NN‑5) |
| **Partial delivery** | W3 | What actually arrived; the **remainder kept open** as still-expected | Availability reflects the partial **honestly** from minute one (NN‑4) |
| **Inventory mismatch** | W9 audit → adjustment | The **drift** (physical vs recorded) and its likely source | Drift is a **reconciliation duty**, surfaced honestly; the **shelf is the arbiter** (INV‑10, NN‑4) |
| **Drug recall** | W9 (the trace comes to him) | **Hold / sold / to-whom** for the named batch; withdraw → return/dispose | The recall edge is **one hop, instantly complete** (PB‑7, NN‑6); withdrawn stock routes to W6 |
| **Inspection** | W9 readiness | The **convergent artifacts**, each producible from where it was made | **No scramble** — nothing is reconstructed by hand (PB‑14, NN‑3) |
| **Power failure** | W1/W9 (cold chain) **and** every workspace (offline) | Cold-chain **excursion → non-dispensable**; the floor keeps running offline | Core operations complete **offline** and sync later; connectivity failure **fails soft**, never blocks (DP‑13, NN‑12); an excursion is non-dispensable regardless of appearance (NN‑7) |
| **Interrupted workflow** | Wherever it was (Part 7) | The **park bookmark** and done-vs-remaining | **Nothing lost**; resumable by him or another hand (NN‑8) |
| **Customer interruption** | W2 | The urgent person served; the prior sale **parked untouched** | No cross-contamination; both resume cleanly |
| **Phone call / photo order** | W8 / W2 | A **tracked** callback or blind-verified order thread | The second stream is **captured, not lost**; scheduled items never dispensed on voice alone |
| **Multiple concurrent customers** | W2 (queue concurrency) | Each person as a **parked context**; risk-ranked arbitration | No one's half-served sale is lost; safety pauses held, speed given to the mechanical |

> **The exception test:** during any exception above, the pharmacist should still be able to answer *"where am I, and what does this need of me?"* from the surface in front of him — without navigating away, and without losing the thread he was on. If an exception forces a context switch, the architecture is re-designed until it does not.

---

## Part 9 · The Cognitive-Load Budget

The architecture is not optimised for **fewer clicks**; it is optimised for **less thinking**. A longer, fully-guided path that requires no memory and no context switch beats a two-tap path that forces the pharmacist to recall a due date or open another page. The unit of design here is the **thought**, not the click.

### 9.1 The four metrics that matter (and the two that don't)

We evaluate every workspace on **decisions, memory recalls, context switches, and searches**. We deliberately do **not** primarily optimise **clicks** or **scrolling** — reducing those at the cost of a memory recall or a hidden safety fact is a net loss. The design targets are constant across all eleven workspaces:

| Workspace | Decisions (target) | Memory recalls | Searches | Context switches |
|---|---|---:|---:|---:|
| W1 Opening | dispensability; open-to-customer | **0** | **0** | **0** |
| W2 The Counter | the irreducible safety ones | **≈0** | **0** | **0** |
| W3 Receiving | accept; discrepancy; placement | **0** | **0** | **0** |
| W4 Ordering | depth; supplier; scheme | **≈0** | **0** | **0** |
| W5 Distributor Payments | chase; pay | **0** | **0** | **0** |
| W6 Expiry & Returns | the fate of each lot | **0** | **0*** | **0** |
| W7 Udhar | extend; remind; forgive | **0** | **0** | **0** |
| W8 Delivery | verify; recipient; triage | **0** | **0** | **≈0** |
| W9 Compliance | disposition; close-the-gap | **0** | **0** | **0** |
| W10 Closing | close-or-park; investigate variance | **0** | **0** | **0** |
| W11 Standing Back | the strategic reads | **0** | **0** | **0** |

*\*W6's only sanctioned search is a **physical** check where a recorded date is flagged uncertain — the shelf as arbiter, never a data hunt.*

### 9.2 The five cognitive-load laws

1. **Zero memory recalls.** Anything the pharmacist would otherwise hold in his head — a due date, a promise, a balance, a batch, "where I stopped" — is held by the Standing Awareness and surfaced when actionable. The system remembers so he can **think** (PB‑10, DP‑4).
2. **Zero searches on the task path.** What a task needs **comes to the task**. Find-Anything (U1) exists for the genuinely new lookup and **overlays** rather than navigates. He never leaves a job to fetch what the job requires (DP‑9).
3. **Zero context switches within a job.** The workspace holds everything the job needs; **exceptions reshape it in place** (Part 8). "Switch to the Returns module" is designed out of existence (DP‑1).
4. **Decisions reduced to the irreducible.** The mechanical (arithmetic, matching, calendars, reconciliation) is offloaded; only the **safety, trust, clinical, and money judgements** are left to the human — and those are given room, not rushed (PB‑17, DP‑12, PB‑12).
5. **A small, consequence-ranked surface.** Progressive disclosure keeps what is shown minimal (DP‑3); consequence-ranking keeps attention on what matters most (DP‑2). The surface is never a wall.

> **The one number.** If a single metric summarises this architecture's success, it is **context switches per job = 0**. When the pharmacist never has to think *"where do I go now?"*, the cognitive architecture has done its work.

---

## Part 10 · Information-Hierarchy Rules

Every fact on every surface belongs to exactly one of six tiers, and the tier decides **when and how prominently** it appears. The tiers are global; each workspace and object above simply assigns its facts to them.

| Tier | What it is | When / how it surfaces |
|---|---|---|
| **Primary** | The **safety- and consequence-first** facts the decision cannot be made without | Always at **L0**, always most prominent; ordered **safety > compliance > money > convenience** |
| **Secondary** | The operational facts the task **consumes** (price, quantity, settlement, due date) | L0/L1, beside Primary but never above a safety fact |
| **Supporting** | The **"why / how"** (counsel, substitution, provenance, components) | Pulled at L1/L2, never pushed |
| **Historical** | The **relationship and past** (this patient's years, this distributor's ledger) | L2/L3, pulled |
| **Audit** | The **defensible record** (register, invoice, dispense, reconciliation) | A **by-product** of doing the task; producible without a search (L3, NN‑3) |
| **Expert** | **Reasoning and analytics** (interaction depth, adherence math, scheme game-theory, forecasting, variance patterns) | Lives at L2/L3; **offered** to a confident hand, **never forced** on a novice or a rush |

### 10.1 The two governing laws

- **Consequence-ranking (DP‑2, NN‑1).** Prominence follows **consequence-if-missed**, never data availability or visual convenience. A cold-chain excursion, a schedule duty, or a batch identity is **never** visually subordinate to a price or a margin on a decision surface. The same fact holds the same rank across every workspace.
- **Expert-in-depth, one surface for all (DP‑5).** Expert facts sit deep so the **same surface serves the fast expert and the careful novice** — there is **no "simple mode" that strips safety**. Speed comes from removing mechanical friction, never from hiding a safety-bearing step. A relief pharmacist can operate any workspace from what it shows; the shop is **inheritable** (PB‑21, DP‑18).

### 10.2 Scope note — the "general item"

A non-medicine general item (the billing category the research names in Ch16) appears in the architecture **only** as a lightweight **Sale line**: its **Primary** tier is simply *price + record*, and the medicine-safety tiers (schedule, batch, clinical, cold-chain, counsel) are **empty and absent**, not hidden. This resolves the approved review's scope note **in information-architecture terms** — a general item is an information-poor sale line, never a clinical object — **without inventing a business concept and without modifying any frozen artifact**. Where the Domain later scopes CON‑3, this IA follows.

---

## Closing Note

This Information Architecture organises **how the pharmacy's information is held and revealed** so the software thinks like an experienced pharmacist sitting beside the counter — **eleven workspaces** built around his real thoughts, **three universal capabilities** that live inside all of them, **thirteen information objects** each revealing in four disciplined depths, one **Standing Awareness** that never sleeps, a **context web** that follows his questions, an **interruption model** that loses nothing, and an **exception architecture** that never sends him anywhere new. It draws no screen, names no button, and prescribes no technology; it specifies only the information and its revelation.

**It meets its quality bar by construction.** A **pharmacist** reading it should recognise his own mind — *find Dolo 650, pay Gayathri, where did this strip come from, is this insulin still good, who owes me and can they pay.* A **software engineer** should read off exactly *what information must always be available, together, and producible.* A **UX designer** should know *how every surface must be organised* — what is Primary, what reveals progressively, what stays hidden, and what must never require another page.

**Provenance and honesty.** No Information Architecture existed before this document; it is authored now from the research and the **approved** frozen foundation (Product Philosophy, Design Principles, Problem Catalogue, Domain Design, Workflow Library, Entity State Machine Library), which it **reconciles to and never modifies**. The architectural review's minor clarifications are resolved here **in IA terms only**: the two non-transitioning workflows are homed (WF‑05 in W11, WF‑31 as the counter's concurrency model), the general item is scoped as a lightweight sale line (§10.2), and the bounded-context name *Inventory & Cold-Chain Integrity* is used consistently. Nothing was invented; every workspace, object, and rule traces to a workflow, a problem, and a principle in the frozen set.

**How to use this document.** It is the permanent Information Architecture Specification for RxPharma. Every downstream artifact — UX surface, service boundary, data view, AI assistant behaviour — must trace to a **workspace** (the task it serves), the **objects** it reveals, the **hierarchy tier** of every fact it shows, and the **context-preservation and cognitive-load laws** above. Anything that cannot trace back — anything that would make the pharmacist think *"where do I go now?"* — is, by this document's standard, wrong, and is redesigned until the thought disappears.

*End of the RxPharma Information Architecture.*
