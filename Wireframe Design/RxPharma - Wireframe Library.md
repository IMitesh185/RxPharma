# RxPharma — Wireframe Library

**Status:** Canonical (design layer). This is the **visualisation** of the frozen **UX Flow Library** — the high-fidelity wireframes for every screen the 37 workflows require. It adds **form** to behaviour that is already decided; it adds and removes **nothing** about behaviour.
**Discipline:** Wireframes **only**. This document draws **layout, hierarchy, placement, and visual language** — panels, cards, lists, tables, drawers, status marks, action zones. It names **no** technology, no framework, no colour values, no component library, no code (no React, HTML, or CSS). Where an engineer later builds these, they wire what is drawn; they must not add or remove behaviour.
**Sources of truth (only, all frozen):** **Product Philosophy** (PB‑1…22, Laws I–X), **Design Principles** (DP‑1…20, NN‑1…15), **Problem Catalogue** (PRB‑001…110), **Domain Design** (entities, INV/CON/POL), **Workflow Library** (WF‑01…37), **Entity State Machine Library** (E01…E27), **Information Architecture** (workspaces W1–W11, capabilities U1–U3, objects O1–O13, Standing Awareness, Parts 1–10), and the **UX Flow Library** (UX‑1…11, patterns P1–P8, the eight interaction primitives).

> **Provenance note.** No wireframe library existed before this document. Every screen below renders a workspace (W1–W11), a universal capability (U1–U3), or the Standing Awareness — never an invented surface. Every state variant renders a UX‑Flow interaction step, never an invented behaviour. The visual language (left nav rail, top identity bar, consequence-ranked cards, in-context drawers, a quiet Standing Awareness) is taken from the approved reference frame and applied consistently. Nothing here contradicts a frozen artifact; where the flows said *"the system proposes,"* the wireframe shows a proposal with an override; where they said *"prevent at source,"* the wireframe shows a block, not a warning.

---

## Part 0 · How to read this library

### 0.1 The unit of design is the *screen-in-context*, not the page
The UX Flow Library made the **interaction** the unit. This library keeps that discipline: a "screen" here is **the workspace assembled around an intention**, plus the **overlays and drawers** that surface in place without leaving it. There are far fewer destinations than workflows, because one workspace **morphs by request-type** (the Counter is one screen with nine faces) and because pivots **overlay and return** rather than navigate away.

### 0.2 The three layers every wireframe inherits
Every screen is drawn on top of three persistent layers, specified once in **Part 3** and never redrawn in full:
1. **The App Shell** — the left **nav rail** (the pharmacist's jobs, in day-order) and the top **identity bar** (store, user, readiness shield, Find).
2. **The Standing Awareness** — the assistant's peripheral vision: thin and quiet, loud only when a fact turns actionable. It rides in the nav rail (consequence dots) and, on the Dashboard, as a ranked ribbon.
3. **The three universal capabilities** — **Find‑Anything (U1)**, **Where‑did‑this‑come‑from (U2)**, **Park‑and‑Resume (U3)** — invoked from *inside* any screen, always overlaying and returning.

### 0.3 The drawing legend (used in every ASCII wireframe)
```
● consequence dot — actionable now      ○ quiet / idle
✓ done / green / safe                    ◐ in progress / parked
⚠ warning (judgement needed)             ⛔ blocked / prevented at source
› drill / reveal next                    ⇄ pivot — overlays and returns
⧉ park this context                      ⌕ Find-Anything
«pill»  a status chip                    [ Primary ]  ‹ Secondary ›  action zones
▸ collapsed section   ▾ expanded         ┈ progressive / hidden-until-relevant
₹ money (lawful, batch-bound)            ⌂ nav home for a job
```
Marks are **wireframe shorthand**, not final iconography; a visual designer chooses the actual glyphs. Placement, ranking, and grouping **are** normative.

### 0.4 What each screen specifies
Every screen below answers, in order: **Purpose · Primary user goal · Information hierarchy · Sections · Cards · Lists · Tables · Filters · Search · Timeline · Context drawer · Status indicators · Quick actions · Warnings · Audit trail · Persistent elements · Navigation rules · Relationships** — then draws it: **Desktop layout (ASCII) · Responsive behaviour · Interaction notes · State variants.** Fields that a given screen genuinely does not use are marked *— none (why)* rather than padded.

### 0.5 The nine laws of the layout (how form honours the frozen behaviour)
| # | Layout law | Renders |
|---|---|---|
| **L‑1** | The most consequential fact occupies the **top-left of first read**; safety outranks compliance outranks money outranks convenience. | DP‑2, UX‑3 |
| **L‑2** | Information the task needs sits **on the same canvas**; depth opens as a **drawer over** it, never a new page. | DP‑6, UX‑2, P2 |
| **L‑3** | A proposal is drawn as a **filled default with a visible override**; nothing safety/money/clinical is pre-committed. | DP‑11, UX‑4, P3 |
| **L‑4** | A prevented action is drawn **disabled with its reason inline**, not as a dismissible warning after the fact. | DP‑10, UX‑5, P4 |
| **L‑5** | Every workspace shows a **⧉ park** affordance and a **resume tray**; nothing needs a "save." | DP‑7/8, UX‑7, P5 |
| **L‑6** | The record-producing control is the **same control that completes the task**; there is no separate "file it" screen. | DP‑17, UX‑6 |
| **L‑7** | When nothing is wrong, the surface is **calm** — no red, no count badges, no modal. Alerts earn their pixels. | DP‑3, UX‑8 |
| **L‑8** | One surface serves expert and novice: the **mechanical is fast** (big, reachable), the **safety step holds a deliberate pause** (its own zone, never auto-advanced). | DP‑5/12, UX‑9 |
| **L‑9** | Uncertainty is drawn **honestly** — *"unknown / physical check"* — never a fabricated number or a false green. | NN‑5, UX‑10 |

---

## Part 1 · Application Sitemap

The sitemap is **the pharmacist's day as navigation**, not a module tree. The left **nav rail** names jobs in the order a day moves through them; the **Dashboard** launches the day-rhythm acts (open, close, stand back); the **readiness shield** in the top bar opens the compliance state that every other job keeps green; the **three capabilities** float over everything.

```
RxPharma — PHARMACY OS
│
├─ ⌂ DASHBOARD ................................. Standing Awareness home (SCR-01)
│     ├─ ▸ Open the shop  ....................... W1  · WF-01            (SCR-02)
│     ├─ ▸ Close the day   ...................... W10 · WF-02, 03        (SCR-03, 04)
│     └─ ▸ Stand back / Review .................. W11 · WF-04, 05        (SCR-05, 06)
│
├─ ⌂ BILLING  (The Counter) .................... W2 — one morphing workspace
│     ├─ Serve / sell ........................... WF-25                  (SCR-07)
│     ├─ Prescription intake & verify ........... WF-26                  (SCR-08)
│     ├─ Scheduled register (inline) ............ WF-27                  (SCR-09)
│     ├─ Chronic refill & adherence ............. WF-28                  (SCR-10)
│     ├─ Stockout recovery ...................... WF-29                  (SCR-11)
│     ├─ Peer borrow / lend ..................... WF-30                  (SCR-12)
│     ├─ Queue (parked contexts) ................ WF-31                  (SCR-13)
│     └─ Returns ................................ WF-33                  (SCR-14)
│
├─ BUY & STOCK
│  ├─ ⌂ ORDERS ................................. W4  · WF-07, 08, 09     (SCR-15,16,17)
│  ├─ ⌂ RECEIVING ............................. W3  · WF-10,11,12,13,14,15,16
│  │     └─ receive ▸ import ▸ verify ▸ count ▸ discrepancy ▸ label ▸ shelve
│  │                                            (SCR-18…24)
│  ├─ ⌂ STOCK ................................. W3 map + W9 audit
│  │     ├─ Stock map / inventory ............... WF-16 (live)           (SCR-25)
│  │     └─ Audit & adjust ...................... WF-22, 23              (SCR-26)
│  └─ ⌂ EXPIRY ................................ W6  · WF-19,20,21,37     (SCR-27…30)
│
├─ PEOPLE & MONEY
│  ├─ ⌂ CUSTOMERS  (Udhar & records) .......... W7  · WF-32             (SCR-31, 32)
│  ├─ ⌂ DELIVERIES ............................ W8  · WF-34             (SCR-33, 34)
│  └─ ⌂ PAYMENTS  (Distributors) .............. W5  · WF-06, 17         (SCR-35,36,37)
│
├─ 🛡 READINESS  (top-bar shield — a state, not a page) . W9 · WF-22,23,24,35,36
│     ├─ Readiness overview ..................... WF-35 idle            (SCR-38)
│     ├─ Recall handling ........................ WF-24                 (SCR-39)
│     ├─ Cold-chain & excursion ................. WF-36                 (SCR-40)
│     └─ Inspector visit mode ................... WF-35 active          (SCR-41)
│
├─ ⌕ FIND-ANYTHING (U1) ........................ overlay, from anywhere  (G1)
├─ ⇄ WHERE-DID-THIS-COME-FROM (U2) ............. provenance drawer       (G2)
├─ ⧉ PARK & RESUME (U3) ........................ resume tray             (G3)
│
└─ ⚙ SETTINGS  (licence · store · hardware · people) ...                (SCR-42)
```

**Reading the sitemap.**
- **Nav is jobs, not modules** (DP‑1). *Billing*, *Receiving*, *Payments* are named the way the pharmacist speaks, not *"Sales module,"* *"GRN,"* *"AP ledger."*
- **Day-rhythm acts are launched, not parked** in a permanent menu: *Open the shop*, *Close the day*, *Stand back* live on the Dashboard because they are moments, not destinations (W1/W10/W11).
- **Readiness is a shield, not a room** (W9 is *"not a place he goes"*). It rides the top bar, green by default, and opens only when questioned (recall, inspector) or when it must disposition (excursion).
- **The three capabilities are never destinations** — they overlay the current screen and return.

---

## Part 2 · Workspace Map (nav → workspace → workflows → screens)

| Nav rail item | IA workspace | Pharmacist's thought | Workflows | Screens |
|---|---|---|---|---|
| **Dashboard** | Standing Awareness + W1/W10/W11 launch | *"What needs me right now?"* | WF‑01, 02, 03, 04, 05 | SCR‑01…06 |
| **Billing** | **W2 · The Counter** | *"Serve this person safely and correctly, now."* | WF‑25, 26, 27, 28, 29, 30, 31, 33 | SCR‑07…14 |
| **Orders** | **W4 · Ordering & Schemes** | *"What to buy, from whom — is this deal real?"* | WF‑07, 08, 09 | SCR‑15…17 |
| **Receiving** | **W3 · Receiving & Putting Away** | *"What came in — is it right, and where does it go?"* | WF‑10, 11, 12, 13, 14, 15, 16 | SCR‑18…24 |
| **Stock** | W3 (live map) + W9 (audit) | *"What do I hold, where, and does the record match the shelf?"* | WF‑16, 22, 23 | SCR‑25, 26 |
| **Expiry** | **W6 · Expiry & Returns** | *"What's dying, what can I recover, what must be destroyed?"* | WF‑19, 20, 21, 37 | SCR‑27…30 |
| **Customers** | **W7 · Customer Credit (Udhar)** | *"Who owes me, can they pay, how do I ask with dignity?"* | WF‑32 | SCR‑31, 32 |
| **Deliveries** | **W8 · Home Delivery** | *"Right medicine, right hands, blind, and get paid."* | WF‑34 | SCR‑33, 34 |
| **Payments** | **W5 · Paying the Distributors** | *"Who do I owe, how much really, what's pending?"* | WF‑06, 17 | SCR‑35…37 |
| **Readiness** (shield) | **W9 · Compliance & Readiness** | *"Can this be questioned — could I prove it today?"* | WF‑22, 23, 24, 35, 36 | SCR‑38…41 |
| **Settings** | — (config) | *"Set up the shop, hardware, and people."* | — | SCR‑42 |

> **Two homes, on purpose.** *Audit & Adjust* (WF‑22/23) is reachable from **Stock** (the physical act, where the shelf is the arbiter) **and** from **Readiness** (the compliance lens it feeds). It is **one screen, two doors** — the drift correction is the same act whichever door he came through, and it deposits its receipt in W9 either way (P8, DP‑17).

---

## Part 3 · The Global Frame (three persistent layers)

Everything in Part 5 is drawn **inside** this frame. It is specified once here.

### 3.1 The App Shell — nav rail + identity bar

**Sections.** (a) Left **nav rail**: brand → Dashboard → Billing → *Buy & Stock* group → *People & Money* group → Settings, each carrying a **consequence dot** (● when its job has something actionable, ○ when quiet). (b) Top **identity bar**: store name + logged-in hand (right), the **readiness shield** 🛡, and the **⌕ Find** field (centre-right).
**Persistent elements.** Nav rail, identity bar, readiness shield, Find field, and a **⧉ Parked (n)** chip — present on **every** screen.
**Status indicators.** Nav dots (● / ○); shield colour (✓ green / ⚠ amber / ⛔ red); Parked count.
**Navigation rules.** A nav click **switches jobs but never discards a parked one**; the current task parks itself first (L‑5). The shield and Find **overlay** the current job; they never replace it.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ RxPharma          │  Sunrise Medical & General Stores        🛡 Ready   ● Priya (owner)│
│ PHARMACY OS       │  ⌕  Find a medicine, person, bill, batch…            ⧉ Parked (2) │
│                   ├──────────────────────────────────────────────────────────────────┤
│ ● ⌂ Dashboard     │                                                                  │
│ ○   Billing       │                                                                  │
│                   │                                                                  │
│ BUY & STOCK       │                                                                  │
│ ●   Orders        │                    ( the active workspace                        │
│ ○   Receiving     │                      is assembled here )                         │
│ ○   Stock         │                                                                  │
│ ●   Expiry        │                                                                  │
│                   │                                                                  │
│ PEOPLE & MONEY    │                                                                  │
│ ○   Customers     │                                                                  │
│ ●   Deliveries    │                                                                  │
│ ●   Payments      │                                                                  │
│                   │                                                                  │
│ ○   Settings      │                                                                  │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
   ● = this job needs attention   ○ = quiet    🛡 green = provably ready
```

**Responsive behaviour.** ≥1200px: rail fixed open (labels + dots). 768–1199px: rail collapses to a **glyph rail** (dots persist so consequence never hides); labels on hover. <768px (counter tablet held in hand): rail becomes a **bottom job-bar** of the five most-used jobs (Dashboard, Billing, Receiving, Payments, Find), the rest under a "More" sheet; the identity bar compresses to store initial + shield + Find.
**Interaction notes.** The **dot is the whole point** — the pharmacist reads his day from the rail without opening anything (DP‑4, UX‑8). Dots are computed from the Standing Awareness; they never blink or nag, they simply **are lit or not**.
**State variants.** *All-quiet* (every dot ○, shield ✓) — a calm shop. *Excursion* (shield ⛔ red, Dashboard ●) — the only state that can pull focus at open. *Offline* — a thin *"working offline — will reconcile"* strip under the identity bar; **no job is disabled** (DP‑13).

### 3.2 The Standing Awareness — peripheral, consequence-ranked

**Purpose.** Externalise the pharmacist's never-sleeping vigil so he need not hold it in memory (DP‑4, PB‑10/18).
**Information hierarchy.** Ranked strictly by consequence-if-missed: **safety → compliance → money → convenience** (DP‑2). Cold-chain and excursions sit above due-money, which sits above promises, which sits above parked threads.
**Where it lives.** As **dots on the nav rail** always; as a **ranked ribbon on the Dashboard**; and as a **one-line context strip** inside a workspace only when a fact turns actionable *for that task*.
**Warnings.** It is silent until actionable (L‑7); when it speaks, each line is **one hop** to the workspace that resolves it, carrying its reason (P1, P7).

```
STANDING AWARENESS  (Dashboard ribbon — quiet unless a line is lit)
┌──────────────────────────────────────────────────────────────────────────────┐
│ ⛔ Cold chain — fridge excursion 02:10–04:40, 6 lots non-dispensable   Resolve ›│  ← safety
│ ● Register — 1 scheduled entry left open on today's counter           Finish  ›│  ← compliance
│ ● Payments — Ajanta ₹42,000 due in 2 days · 1 credit note unchased     Open    ›│  ← money
│ ● Promises — 4 set-asides to hand over today                          See     ›│  ← convenience
│ ○ Parked — 2 threads (a half-rung sale, a half-checked crate)         Resume  ›│
└──────────────────────────────────────────────────────────────────────────────┘
   Only lit rows show. A clean shop shows an empty, calm ribbon: "All clear."
```

**Responsive behaviour.** On the tablet the ribbon becomes a **stacked priority list**; only the top-ranked lit item is expanded, the rest collapsed to one line each.
**Interaction notes.** A row **never auto-navigates**; tapping it parks the current view and opens the owning workspace with the reason attached. Resolving it **relights the dot off** — feedback by disappearance (UX‑8).
**State variants.** *All clear* (calm line, no rows). *One safety item* (only the red row shows, everything else suppressed until it's handled — safety monopolises attention by design).

### 3.3 U1 · Find-Anything (overlay, from anywhere)

**Purpose.** Resolve a name / a scanned strip / a spoken fragment into the object and answer the whole first question **in one breath**, without leaving the task (WF‑18, DP‑9).
**Search.** One field, three inputs (type · scan · speak). **Filters** are *implicit* (it disambiguates, it does not ask him to pre-filter).
**Information hierarchy.** L0 answer first: *have it? · where · which batch & how fresh · lawful price · for whom last · which distributor.*
**Warnings.** An **ambiguous** match disambiguates (never auto-picks); a **false zero** prompts a physical check (never asserts "not available") — L‑9.

```
        ┌─ ⌕ Find ────────────────────────────────────────────────────────────┐
        │  dolo 6▊                                        [type] [⌑ scan] [🎙]  │
        ├─────────────────────────────────────────────────────────────────────┤
        │  Dolo 650  Paracetamol 650mg · tablet                               │
        │  ✓ In stock 42 strips   · shelf B-3   · «not scheduled»             │
        │  Freshest batch  DL650-2411  exp 03/2026   ₹30.50 (MRP, this batch) │
        │  Last for  Sharma ji (14 Jul)     · from  Ajanta Distributors       │
        │  ─────────────────────────────────────────────────────────────────  │
        │  ⚠ 2 similar names — confirm:  Dolo 650  ·  Dol 6.5 drops           │
        │  › Where did this come from (U2)     › Add to order (W4)            │
        └─────────────────────────────────────────────────────────────────────┘
     overlays the current task · Esc returns exactly where he was, nothing lost
```

**Responsive behaviour.** Full-width sheet on tablet, invoked by the persistent ⌕; scan is the default input on small screens (the scanner is the fast path).
**Interaction notes.** It **overlays and returns** (L‑2); acting on a result (order, provenance) carries the current thread with it (P2). It never becomes a "search page."
**State variants.** *Exact hit* (one result, L0 answer). *Ambiguous* (a short disambiguation list). *False zero* ("record says 0 — physical check?" with a *Checked: found N* correction path). *Unknown strip* ("teach this code?" only for a true unknown, WF‑15).

### 3.4 U2 · Where-did-this-come-from (provenance drawer)

**Purpose.** The traceability pivot on any strip/lot — *origin invoice → distributor → scheme → who it was sold to → recall exposure* — always carrying the reason for the pivot (PB‑7, DP‑16).
**Timeline.** The lot's life is drawn as a **vertical timeline** (received → placed → dispensed → returned/disposed).
**Context drawer.** It is a **right-side drawer over** the calling screen; closing returns to the exact spot.

```
 calling screen  ░░░░░░░░░░░░░░░░░░░░░│ ⇄ Where did this come from ───────────── ✕ │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  Strip: Dolo 650 · batch DL650-2411       │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  exp 03/2026 · MRP ₹30.50                 │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  ───────────── lot timeline ───────────── │
 ░░░ (parked, dimmed, still there) ░░░│  ● Received 12 Jul · Inv AJ-5567 · Ajanta │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  ● Placed   12 Jul · shelf B-3            │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  ● Sold     22 units · 9 customers ▾      │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  ○ On hand  20 units · saleable ✓         │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  › Invoice  › Distributor  › Recall check │
 ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│  «recall exposure: none»                  │
```

**Responsive behaviour.** Drawer becomes a full sheet on tablet; the timeline stays vertical.
**Interaction notes.** From a recall (WF‑24) the same drawer opens **pre-scoped to hold/sold/to-whom** — one hop, complete. A broken thread is shown as an **honest gap**, never reconstructed (NN‑6, L‑9).
**State variants.** *Clean lot* · *recalled lot* (red banner, withdraw action) · *excursed lot* (non-dispensable banner) · *severed thread* (gap shown honestly).

### 3.5 U3 · Park-and-Resume (resume tray)

**Purpose.** Set any thought aside safely and pick up any parked one exactly where it stopped, showing *what was already verified* (PB‑5, DP‑8). Nothing is ever "un-saved."
**List.** Parked contexts as cards: what · whose · where-it-stopped · what's-verified · idle-time.
**Quick actions.** *Resume* · *Hand to another* (cross-hand, with attribution) · *Discard* (only for an in-progress task, with confirm; a committed record is never here).

```
   ⧉ Parked (2)  ▾
   ┌───────────────────────────────────────────────────────────────────────┐
   │ ◐ Sale · Anjali Gupta          stopped at: batch select · 2 lines done │
   │   verified: identity ✓, price ✓   · idle 3 min          [ Resume ] ‹✕› │
   │ ◐ Crate · Ajanta Inv AJ-5567   stopped at: line 9 of 14 · counted 8    │
   │   verified: batches 1–8 ✓         · idle 25 min         [ Resume ] ‹✕› │
   └───────────────────────────────────────────────────────────────────────┘
     Resume shows done-vs-remaining · another hand can resume with attribution
```

**Responsive behaviour.** Tray is a dropdown from the persistent **⧉ Parked (n)** chip; on tablet it is a bottom sheet.
**Interaction notes.** A **safety step parked mid-way stays visibly incomplete** and blocks the downstream finalise (a half-made register cannot silently finalise) — L‑4, UX‑7. Discard is impossible for anything committed (correction/reversal flows handle those).
**State variants.** *Empty* (chip reads ⧉ 0, calm). *Cross-hand* (a card shows the owner's initials; resuming stamps the new hand). *Stale* (idle > threshold gets a gentle amber time, never a red nag).

---

## Part 4 · Screen Inventory

Forty-two screens + four global surfaces render all 37 workflows. "Type" tells the designer the layout family to reuse (P-patterns from the UX Flow Library).

| ID | Screen | Nav / Workspace | Workflows | Type |
|---|---|---|---|---|
| **G0** | App Shell (rail + identity bar) | global | all | Frame |
| **G1** | Find-Anything | global · U1 | WF‑18 | Overlay |
| **G2** | Provenance drawer | global · U2 | (pivot) | Drawer |
| **G3** | Park & Resume tray | global · U3 | (all) | Tray |
| **SCR‑01** | Dashboard / Home | Dashboard | (Standing Awareness) | Landing |
| **SCR‑02** | Open the shop | Dashboard · W1 | WF‑01 (+36) | Guided checklist |
| **SCR‑03** | Close the day | Dashboard · W10 | WF‑02 | Guided checklist |
| **SCR‑04** | Cash reconciliation | Dashboard · W10 | WF‑03 | Reconcile table |
| **SCR‑05** | Daily review | Dashboard · W11 | WF‑04 | Read + seed |
| **SCR‑06** | Stand back / weekly | Dashboard · W11 | WF‑05 | Read + seed |
| **SCR‑07** | Counter — serve/sell | Billing · W2 | WF‑25 | Task spine |
| **SCR‑08** | Prescription intake & verify | Billing · W2 | WF‑26 | Overlay-in-spine |
| **SCR‑09** | Scheduled register (inline) | Billing · W2 | WF‑27 | Blocking capture |
| **SCR‑10** | Chronic refill & adherence | Billing · W2 | WF‑28 | Situation panel |
| **SCR‑11** | Stockout recovery | Billing · W2 | WF‑29 | Ranked options |
| **SCR‑12** | Peer borrow / lend | Billing · W2 | WF‑30 | Quick capture |
| **SCR‑13** | Counter queue (parked) | Billing · W2 | WF‑31 | Concurrency rail |
| **SCR‑14** | Customer returns | Billing · W2 | WF‑33 | Reverse-in-context |
| **SCR‑15** | Orders workspace | Orders · W4 | WF‑07 | Plan table |
| **SCR‑16** | Scheme evaluation | Orders · W4 | WF‑08 | Compare drawer |
| **SCR‑17** | MR visit capture | Orders · W4 | WF‑09 | Quick capture |
| **SCR‑18** | Receiving — accept-with-exceptions | Receiving · W3 | WF‑10 | Custody header |
| **SCR‑19** | Invoice import | Receiving · W3 | WF‑11 | Ingest + map |
| **SCR‑20** | Invoice verify (3-way match) | Receiving · W3 | WF‑12 | Reconcile table |
| **SCR‑21** | Physical verify (count) | Receiving · W3 | WF‑13 | Line-by-line |
| **SCR‑22** | Discrepancy & CN chase | Receiving · W3 | WF‑14 | Claim tracker |
| **SCR‑23** | Barcode / label | Receiving · W3 | WF‑15 | Bind-to-batch |
| **SCR‑24** | Shelve / placement | Receiving · W3 | WF‑16 | Placement map |
| **SCR‑25** | Stock map / inventory | Stock · W3/W9 | WF‑16 (live) | Map + list |
| **SCR‑26** | Audit & adjust | Stock · W9 | WF‑22, 23 | Reconcile table |
| **SCR‑27** | Expiry monitoring | Expiry · W6 | WF‑19 | Burning-fuses list |
| **SCR‑28** | Expiry return processing | Expiry · W6 | WF‑20 | Three-fate sort |
| **SCR‑29** | Return dispatch & CN recovery | Expiry · W6 | WF‑21 | Claim tracker |
| **SCR‑30** | Expired disposal | Expiry · W6 | WF‑37 | Segregate + record |
| **SCR‑31** | Customers / receivables | Customers · W7 | WF‑32 | Ledger list |
| **SCR‑32** | Customer / credit account | Customers · W7 | WF‑32 | Account + timeline |
| **SCR‑33** | Deliveries workspace | Deliveries · W8 | WF‑34 | Delivery queue |
| **SCR‑34** | Delivery detail & handover | Deliveries · W8 | WF‑34 | Verify + handover |
| **SCR‑35** | Payments / payables calendar | Payments · W5 | WF‑17 | Calendar list |
| **SCR‑36** | Distributor account (six-in-one) | Payments · W5 | WF‑17 | Context exemplar |
| **SCR‑37** | Monthly settlement | Payments · W5 | WF‑06 | Reconcile net |
| **SCR‑38** | Compliance & readiness | Readiness · W9 | WF‑35 idle | Status board |
| **SCR‑39** | Recall handling | Readiness · W9 | WF‑24 | Trace + withdraw |
| **SCR‑40** | Cold-chain & excursion | Readiness · W9 | WF‑36 | Disposition |
| **SCR‑41** | Inspector visit mode | Readiness · W9 | WF‑35 active | Produce-on-demand |
| **SCR‑42** | Settings | Settings | — | Config |

---

## Part 5 · Detailed Wireframes

Screens are grouped by nav rail item, in the order a day moves through them. Each is drawn **inside the Global Frame (Part 3)**; the rail and identity bar are shown on the primary screen of each group and abbreviated (`… shell …`) on its sub-screens, overlays, and drawers to keep the drawing legible — the shell is **always present** regardless.

---

### Group A · Dashboard & the Daily Rhythm  (W1, W10, W11)

#### SCR‑01 · Dashboard / Home  — *"What needs me right now?"*

**Purpose.** The one place the pharmacist lands: his **Standing Awareness** made visible, consequence-ranked, each item one hop to its job. It is a *glance*, not a report.
**Primary user goal.** Read the shop's state in three seconds and step into whatever needs him — or, if all is calm, feel free to just work.
**Information hierarchy.** Primary: any **safety** line (excursion) + the day's **money-in/out** headline cards. Secondary: today's **deliveries out** and **stock coming in**. Supporting: the greeting/date, quiet awareness rows. Historical/Audit/Expert: *— none here* (this is a launch surface; depth lives in each job).
**Sections.** (1) Greeting + date. (2) KPI card row. (3) Two working panels — *Deliveries today*, *Coming in*. (4) The Standing Awareness ribbon surfaces **above** the KPI row only when a line is lit.
**Cards.** *Sales today* · *To pay this week* · *Running out soon* — each a headline number with a quiet glyph; each a one-hop into Payments / Orders.
**Lists.** *Deliveries today* (person · items · by-time · short-flag); *Coming in* (distributor · items · ETA).
**Tables.** *— none* (the dashboard never tabulates; tables live in the jobs).
**Filters / Search.** Search is the persistent ⌕; the dashboard itself has no filters (it is pre-ranked).
**Timeline.** *— none.*
**Context drawer.** A list row opens the relevant job (Deliveries, Receiving) with context carried, not a modal.
**Status indicators.** Nav dots; card glyphs; the ⚠ *"2 short"* on a delivery; the shield.
**Quick actions.** `[+ New delivery]`, and the day-rhythm launchers `▸ Open the shop` / `▸ Close the day` / `▸ Stand back` (time-aware: *Open* pre-dawn, *Close* at evening).
**Warnings.** Only the safety/compliance ribbon rows; nothing else shouts (L‑7).
**Audit trail.** *— none created here* (a read/launch surface).
**Persistent elements.** Full Global Frame.
**Navigation rules.** Every tile is a **seed-and-carry** hop (P1): it opens the owning job pre-scoped. Nothing here is a dead end.
**Relationships.** Launches W1 (SCR‑02), W10 (SCR‑03/04), W11 (SCR‑05/06); tiles jump to Payments (SCR‑35), Orders (SCR‑15), Deliveries (SCR‑33), Receiving (SCR‑18).

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ RxPharma          │  Sunrise Medical & General Stores        🛡 Ready   ● Priya (owner)│
│ PHARMACY OS       │  ⌕  Find a medicine, person, bill, batch…            ⧉ Parked (2) │
│                   ├──────────────────────────────────────────────────────────────────┤
│ ● ⌂ Dashboard     │  Good afternoon, Priya.                        Monday, 20 Jul 2026 │
│ ○   Billing       │                                    ▸ Open the shop  ▸ Close the day│
│                   │  ┌───────────────┐ ┌───────────────┐ ┌────────────────────────┐   │
│ BUY & STOCK       │  │ SALES TODAY  ▤│ │ TO PAY / WEEK ₹│ │ RUNNING OUT SOON     ⚠ │   │
│ ●   Orders        │  │  ₹18,240      │ │  ₹42,000       │ │  8 medicines           │   │
│ ○   Receiving     │  └───────────────┘ └───────────────┘ └────────────────────────┘   │
│ ○   Stock         │  ┌─ Deliveries today ─────────4─ [+New]┐ ┌─ Coming in ────────2─┐ │
│ ●   Expiry        │  │ to hand over today                  │ │ orders on the way    │ │
│                   │  │ 👤 Sharma ji   3 items · by 6:00 PM ›│ │ 🚚 Ajanta Distrib.  ›│ │
│ PEOPLE & MONEY    │  │ 👤 Verma ji    2 items · by 7:30 PM ›│ │ 14 items · exp today │ │
│ ○   Customers     │  │ 👤 Anjali Gupta 5 items · ⚠ 2 short ›│ │ 🚚 Kynoch Agencies  ›│ │
│ ●   Deliveries    │  │ 👤 Iqbal Khan  1 item · by 8:00 PM  ›│ │ 9 items · exp Tue    │ │
│ ●   Payments      │  └─────────────────────────────────────┘ └──────────────────────┘ │
│                   │  Wireframe · consequence-ranked · sample data — placement, not     │
│ ○   Settings      │  final numbers.                                                    │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**State variant — excursion at dawn (the only state that pulls focus):**
```
│ ⛔ ⌂ Dashboard    │  ┌── STANDING AWARENESS ─────────────────────────────────────────┐│
│                   │  │ ⛔ Cold chain — excursion 02:10–04:40 · 6 lots NON-DISPENSABLE ││
│                   │  │    Resolve before opening ›                                    ││
│                   │  └────────────────────────────────────────────────────────────────┘│
│                   │  Good morning, Priya.   The night did NOT fully hold. Start here. │
```
Every other card dims behind the safety line until it is dispositioned (SCR‑40).

**Responsive behaviour.** Tablet: KPI cards stack 1-up then 2-up; the two panels stack; the ribbon (if lit) pins to top. The `▸ Open/Close` launchers move into the greeting block.
**Interaction notes.** *Time-aware launchers*: before trading, `▸ Open` is primary; at evening, `▸ Close`. `⚠ 2 short` on a delivery is not a nag — it is a **one-hop** to the short-resolution (substitute / borrow / call). Numbers are quiet until they cross a threshold (₹ due within the week lights the card glyph).
**State variants.** *All-clear* (no ribbon, calm) · *excursion* (above) · *post-close* (a "shop is resting — safe to leave ✓" confirmation replaces the panels).

---

#### SCR‑02 · Open the shop  — *"Is the shop safe to open — did the night hold?"*  (W1 · WF‑01)

**Purpose.** Bring a breath-held box to a **verifiably-safe** open in fixed, unhurried order — cold chain first, float, then the day preloaded — even with a face at the shutter.
**Primary user goal.** Reach *"open and verifiably safe"* without hunting anything.
**Information hierarchy.** Primary: **cold-chain integrity** + the exact stock it governs (the single most consequential fact of the day). Secondary: **float** expected-vs-counted-vs-variance. Supporting: **today preloaded** (promises, money in/out, lots dying, carried duties). Historical: prior excursions (L2 drill). Audit: the dated readiness receipt.
**Sections.** A **guided vertical checklist** — three fixed steps: ① Cold chain ② Float ③ Today. It reads top-down; step ① cannot be skipped.
**Cards.** Cold-chain result card (intact/excursion + affected stock); float card (expected | counted | variance).
**Lists.** *Today preloaded*: promises due, money due (in/out), lots dying this month, carried duties — each one hop.
**Tables.** Float streams (opening cash) as a small count table.
**Filters / Search / Timeline.** Search persistent; the overnight temperature **trace** is a mini-timeline behind the cold-chain card. No filters.
**Context drawer.** Cold-chain L1/L2 (current temp · overnight min/max · duration out · the trace · affected lots) opens as a drawer; excursion opens SCR‑40 inline.
**Status indicators.** ✓ intact / ⛔ excursion; float ✓ matched / ⚠ variance; a "no overnight record" honest state.
**Quick actions.** `[Confirm float]`, `[Open the shop]` (disabled until ① resolved), `⧉ Park` (to serve a shutter customer).
**Warnings.** An unresolved excursion **blocks** completion (⛔, L‑4). "No overnight record" shows an honest *unknown*, never a fabricated all-clear (L‑9).
**Audit trail.** Who opened · when · cold-chain result + trace · float counted · any excursion disposition — produced as the by-product of finishing.
**Persistent elements.** Global Frame; the Standing Awareness begins populating as *Today* loads.
**Navigation rules.** Excursion → SCR‑40 inline and back. A shutter customer → `⧉ Park` → Billing (SCR‑07) → resume here. `[Open]` only completes when ① is green.
**Relationships.** Follows yesterday's SCR‑03 (carries its parked threads); seeds Billing (set-asides become ready), Receiving (if a van is due), Readiness (the receipt).

```
… shell (nav: ⌂ Dashboard ▸ Open) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Open the shop                                              Monday, 20 Jul · 8:58 AM   │
│  A fixed, unhurried order. Step ① cannot be skipped.                                   │
│                                                                                        │
│  ①  COLD CHAIN                                                              ✓ intact   │
│  ┌────────────────────────────────────────────────────────────────────────────────┐  │
│  │ Fridge held overnight.  2°–8°C maintained · min 3.1° max 6.4° · 0 min out       │  │
│  │ Governs: Insulin (12) · Vaccines (4) · Eye drops (7)      all DISPENSABLE ✓     │  │
│  │ › see overnight trace                                                            │  │
│  └────────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                        │
│  ②  OPENING FLOAT                                                        [ Count ▸ ]   │
│  ┌───────────────┬───────────────┬───────────────────────────────────────────────┐   │
│  │ expected ₹2,000│ counted ▊     │ variance —                                    │   │
│  └───────────────┴───────────────┴───────────────────────────────────────────────┘   │
│                                                                                        │
│  ③  TODAY, PRELOADED   (quiet — nothing forced)                                        │
│   ● 4 promises to hand over        ● ₹42,000 to pay this week      ● 8 running out ›   │
│   ○ 3 lots dying this month ›      ○ 1 duty carried from last night ›                  │
│                                                                                        │
│                                              ⧉ Park (serve shutter)   [ Open the shop ]│
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**State variant — excursion (open cannot complete):**
```
│  ①  COLD CHAIN                                                        ⛔ EXCURSION     │
│  ┌────────────────────────────────────────────────────────────────────────────────┐  │
│  │ Out of range 02:10–04:40 (power event) · peak 14.2°C · 2h30 out                  │  │
│  │ 6 lots rendered NON-DISPENSABLE regardless of appearance (Law VII)               │  │
│  │                                                    [ Disposition now → SCR-40 ]  │  │
│  └────────────────────────────────────────────────────────────────────────────────┘  │
│  [ Open the shop ]  ⛔ blocked — resolve the excursion first                           │
```

**Responsive behaviour.** Tablet: the three steps become an accordion; ① is expanded and pinned; ②/③ collapse until ① is green. The trace opens as a full sheet.
**Interaction notes.** The **cold-chain check is never deferred**, but everything after it can `⧉ Park` for a shutter customer and resume at the exact step (UX‑7). Float is *counted by the human*, variance *computed by the system* (no silent overwrite). *Today* is **quiet** — it informs, it does not gate the open.
**State variants.** *Intact* (above) · *excursion* (blocks) · *no overnight record* ("unknown — cautious disposition," honest) · *interrupted* (resumes at last step, done-vs-remaining shown).

---

#### SCR‑03 · Close the day  — *"Bring the shop to an honest, safe resting state."*  (W10 · WF‑02)

**Purpose.** Reach a verifiably honest, inspection-ready, safe overnight state — reds resolved or consciously parked forward.
**Primary user goal.** *"Reconciled, closed, safe, carried forward."*
**Information hierarchy.** Primary: **safe-to-leave** checklist (cold chain · expired segregated · register current · secured). Secondary: **open-duties sweep**. Supporting: threads to carry forward. Audit: the close receipt.
**Sections.** ① Safe-to-leave (each item green or a one-hop resolve). ② Reconciliation handoff (→ SCR‑04). ③ Sweep & carry-forward.
**Cards.** Safe-to-leave status card (four checks). 
**Lists.** Open duties (open register entry · unentered loose-cash · pending discrepancy) each with *Resolve now* / *Park forward*.
**Tables.** *— none* (reconciliation table lives in SCR‑04).
**Status indicators.** ✓ / ⚠ / ⛔ per safe-to-leave item.
**Quick actions.** `[Reconcile the drawer ▸]`, `[Close the shop]` (disabled over a safety/compliance red), per-duty `Resolve` / `Park forward`.
**Warnings.** A safety/compliance **red blocks** the clean close (⛔). An unresolved excursion routes to SCR‑40 first.
**Audit trail.** Who closed · when · safe-to-leave state · carried-forward duties.
**Persistent elements.** Global Frame.
**Navigation rules.** ② hands to SCR‑04 inline and returns. Parked-forward threads appear at tomorrow's SCR‑02.
**Relationships.** Consumes the day's streams (W2/W7/W8); hands to SCR‑04; seeds tomorrow's SCR‑02.

```
… shell (⌂ Dashboard ▸ Close) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Close the day                                              Monday, 20 Jul · 9:40 PM   │
│                                                                                        │
│  ①  SAFE TO LEAVE                                                                       │
│   ✓ Cold chain holding (2°–8°C)      ✓ Expired segregated (3 lots in bin)             │
│   ⚠ Register — 1 scheduled entry open      Resolve now ›                                │
│   ✓ Premises securing checklist                                                        │
│                                                                                        │
│  ②  RECONCILE THE DRAWER                                          [ Reconcile ▸ SCR-04]│
│      cash · UPI · udhar · delivery — expected vs counted                                │
│                                                                                        │
│  ③  SWEEP — carry forward or close                                                      │
│   ◐ Half-checked crate (Ajanta AJ-5567, line 9/14)     Resolve ·  Park forward ›       │
│   ● 1 promise not handed (Iqbal Khan)                  Close ·   Park forward ›        │
│                                                                                        │
│                                                      [ Close the shop ]  ⚠ 1 red open  │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: three stacked cards; `[Close]` pinned to a bottom action bar showing the blocking red count.
**Interaction notes.** *Park forward* is a **conscious, recorded** choice (not a silent drop) — it reappears at open with its state (UX‑7). The close **cannot** finalise over a safety/compliance red (L‑4).
**State variants.** *All green* (clean close, one tap) · *red open* (blocked) · *interrupted* (resumes).

---

#### SCR‑04 · Cash reconciliation  — *"Does the drawer tell the truth?"*  (W10 · WF‑03)

**Purpose.** Reconcile expected-vs-counted across **all** streams; locate a variance in place; carry an irreconcilable one as a flagged defect — never force it to zero.
**Primary user goal.** Drawer agrees, or the variance is honestly flagged and investigated.
**Information hierarchy.** Primary: **variance** (expected − counted) + likely source. Secondary: per-stream contribution. Supporting: the transactions behind a variance. Audit: the Daily Cash Reconciliation record.
**Sections.** ① Stream table (expected | counted | variance). ② Variance drill (opens in place). 
**Tables.** The reconcile table is the spine: rows = cash / UPI / udhar / delivery; columns = expected · counted · Δ.
**Lists.** Variance drill = the transactions in the offending stream.
**Status indicators.** ✓ reconciled per row; ⚠ variance; a flagged-defect chip.
**Quick actions.** `[Enter counted]` per row, `[Investigate ▸]` on a variance, `[Flag & carry]` for an irreconcilable, `[Accept reconciliation]`.
**Warnings.** Loose-cash sale still owing an entry is surfaced; an irreconcilable Δ is **flagged, never fabricated** (L‑9).
**Audit trail.** Expected · counted · variance · flag — by-product.
**Navigation rules.** Handed here from SCR‑03; returns to it when done. The variance drill **overlays and returns**.
**Relationships.** Streams pivot to W2 (cash), W7 (udhar), W8 (delivery); feeds SCR‑03 completion.

```
… shell · (in Close ▸ Reconcile) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Cash reconciliation                                                    ✕ back to Close│
│  ┌───────────────┬────────────┬────────────┬───────────────────────────────────────┐  │
│  │ Stream        │  Expected  │  Counted   │  Variance                             │  │
│  ├───────────────┼────────────┼────────────┼───────────────────────────────────────┤  │
│  │ Cash drawer   │  ₹14,300   │  ₹14,120   │  −₹180  ⚠   [ Investigate ▸ ]         │  │
│  │ UPI           │  ₹9,540    │  ₹9,540    │   ✓ 0                                 │  │
│  │ Udhar (given) │  ₹2,100    │  ₹2,100    │   ✓ 0                                 │  │
│  │ Delivery cash │  ₹3,600    │  ₹3,600    │   ✓ 0                                 │  │
│  └───────────────┴────────────┴────────────┴───────────────────────────────────────┘  │
│  ▾ Investigating Cash −₹180                                                            │
│    ○ 3:15 PM  loose-cash sale (Dolo x2) — no entry captured   [ Add entry ]           │
│    ○ likely source: this line. Add it, or…      [ Flag −₹180 & carry ]                 │
│                                                             [ Accept reconciliation ]  │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the table becomes stacked stream cards; the variance drill is a bottom sheet listing suspect transactions.
**Interaction notes.** The system **computes** expected/variance; the human **counts** physical cash. Investigation is **surface-in-place** — never a bare "go find it." A wrong count is re-counted (a correction, not an overwrite).
**State variants.** *Reconciled* (all ✓, silent success) · *variance found* (drill) · *irreconcilable* (flagged defect carried).

---

#### SCR‑05 · Daily review  — *"What is today telling me I should act on?"*  (W11 · WF‑04)

**Purpose.** Surface the day's **actionable reads**, consequence-ranked, each a one-hop seed carrying its reason. A read layer — it decides nothing.
**Primary user goal.** Understand today's signals and hand each to the job that owns the action.
**Information hierarchy.** Primary: the reads (what ran out · refills now due · short-dated to push · CN chases pending · adherence lapses). Secondary: the drill behind each. Audit: *— none* (read layer).
**Sections.** A single ranked list of reads; each expands to its basis; each has a *seed* action.
**Lists.** The reads, ranked by consequence.
**Filters.** A light *today / this week* toggle.
**Warnings.** A read born of data-drift is **caveated** — *"reconcile first, don't act on a lie"* (PB‑4).
**Quick actions.** Per read: `Seed order ›` / `Seed outreach ›` / `Dismiss`.
**Audit trail.** *— none* (no destructive action).
**Navigation rules.** Each seed opens W4 (SCR‑15) or W2/W8 pre-filled with the read as the reason (P1).
**Relationships.** Seeds Orders (SCR‑15) and outreach (SCR‑10/33).

```
… shell (⌂ Dashboard ▸ Stand back · Today) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Daily review — today's reads                              [ Today ] ‹ This week ›     │
│                                                                                        │
│  ● Ran out today (3)   Dolo 650, Pan-D, Azithral 500     → seed reorder    Seed ›      │
│  ● Refills now due (5) chronic patients overdue this week → gentle nudge   Seed ›      │
│  ● Short-dated to push (4 lots) sell in last days         → counter push   See  ›      │
│  ● CN chases pending (2) Ajanta ₹1,150 · Kynoch ₹640      → chase          Open ›      │
│  ○ Adherence lapses (2) Mr. Rao stretched insulin refill  → refer/nudge    Seed ›      │
│  ⚠ "Cetirizine spike" may be a count-drift — reconcile stock first, then act           │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: reads stack; each expands inline to its basis.
**Interaction notes.** Nothing here **acts**; every row **seeds** elsewhere carrying its *why* (P1). Silent when there's nothing to say (UX‑8).
**State variants.** *Quiet day* (a short list or "nothing needs you") · *drift caveat present* (amber line).

---

#### SCR‑06 · Stand back / weekly  — *"What is the shop telling me over weeks?"*  (W11 · WF‑05)

**Purpose.** Read the **patterns the fractured day hides** — demand rhythm & seasonal shift, dead-stock & expiry-loss, capital stuck, lapsing chronic patients — each a read with a drill, each seeding a decision owned elsewhere. Never a raw dump.
**Primary user goal.** *"Read, planned, seeded."*
**Information hierarchy.** Primary: the patterns. Secondary: their drill basis. Supporting: raw detail (pulled). Historical: the trend. Audit: *— none.*
**Sections.** Four pattern cards, each *signal → basis → the decision it informs*.
**Cards.** Demand rhythm · Dead-stock & expiry loss · Capital stuck (udhar / dead stock) · Lapsing chronic patients.
**Timeline.** Each card carries a small trend sparkline (L3 drill to the trend history).
**Warnings.** A pattern that is a drift artifact carries a reconciliation caveat (PB‑4). Outreach patterns note *"individual & gentle — never a mass blast"* (PB‑22).
**Quick actions.** Per card: `Adjust reorder policy ›` / `Stop buying ›` / `Queue outreach ›`.
**Audit trail.** *— none* (read/plan layer).
**Navigation rules.** Each seed lands in W4 (SCR‑15), W2/W8, or W6 (SCR‑27), carrying the read.
**Relationships.** Seeds Orders, Counter care, Expiry.

```
… shell (⌂ Dashboard ▸ Stand back · This week) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Stand back — the shop over weeks                                                      │
│  ┌────────────────────────────────┐ ┌───────────────────────────────────────────────┐ │
│  │ DEMAND RHYTHM                  │ │ DEAD-STOCK & EXPIRY LOSS                       │ │
│  │ Antipyretics ↑ 38% (season) ▁▃▅│ │ ₹6,400 lost / 90 days · 11 repeat losers      │ │
│  │ → deepen reorder      Adjust › │ │ → stop buying 4 of them        Stop buying ›  │ │
│  └────────────────────────────────┘ └───────────────────────────────────────────────┘ │
│  ┌────────────────────────────────┐ ┌───────────────────────────────────────────────┐ │
│  │ CAPITAL STUCK                  │ │ LAPSING CHRONIC PATIENTS                       │ │
│  │ ₹31,000 in udhar + dead stock  │ │ 6 overdue > 2 refill cycles                    │ │
│  │ → review exposure     Review › │ │ → gentle, individual outreach  Queue outreach ›│ │
│  └────────────────────────────────┘ └───────────────────────────────────────────────┘ │
│  Patterns only — every decision is handed to the workspace that owns it.               │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: 1-up cards; sparkline stays inline; drill opens a full sheet.
**Interaction notes.** **Always a pattern with a drill, never a spreadsheet** (W11 rule). Seeds carry context; nothing auto-decides.
**State variants.** *Signals present* (above) · *drift caveat* · *quiet weeks* (fewer cards).

---

### Group B · The Counter  (W2 — one morphing workspace, eight faces)

*Billing is **one** screen that morphs by what the person needs. The spine — **identify → clear → select batch → counsel → record → settle** — is always the same left-to-right/top-down rhythm; the request-type decides how deep each step goes. He never "switches to the Returns module" or "opens Billing"; everything the person could need is here, in context. The right column is the **person's whole situation**, carried in the moment they are known.*

#### SCR‑07 · Counter — serve / sell  — *"Serve this person, the right medicine, correctly, now."*  (W2 · WF‑25)

**Purpose.** Safe, correct, lawful, dignified service at the speed the mechanical allows and the care the safety parts demand.
**Primary user goal.** The four knots tied (stock · cash · tax · traceability) + counsel given + register if scheduled + batch bound — the person leaving *served and safe*.
**Information hierarchy.** Primary (L0, top-left): the **identified product** with **physical-truth-aware availability + lawful batch MRP + schedule flag** as one indivisible answer; and, once the person is known, **their whole situation** (regimen · adherence · duplication risk · udhar). Secondary: price, quantity, settlement. Supporting: exact batch & expiry, substitution equivalents, counsel points. Hidden until relevant: batch internals, tax breakdown, full history (never on the fast path). Audit: the bill = the receipt.
**Sections.** (Left) the **sale spine** — a growing line list with the active step highlighted. (Right) the **person panel** — situation carried in. (Bottom) the **action zone** — settle.
**Cards.** The active-line card (product · availability · price · schedule); the settlement card.
**Lists.** The sale lines; substitution equivalents (on demand).
**Tables.** *— none on the fast path* (a bill is a line list, not a grid).
**Filters.** *— none* (Find resolves, it doesn't filter).
**Search.** Identify uses the persistent ⌕ (type / scan / speak) inline at the top of the spine.
**Timeline.** *— none here* (patient history is a pivot, SCR‑10 / O3 drawer).
**Context drawer.** Patient situation, provenance (U2), the authorising prescription, the udhar account — each a **pivot that overlays and returns** (P2).
**Status indicators.** «not scheduled» / «Rx required» / «Schedule H»; freshness (fresh / short / expired); availability truth (✓ / ⚠ physical-check).
**Quick actions.** `[Add line]`, `[Counsel ✓]`, settlement `[Cash] [UPI] [Udhar]`, `⧉ Park`.
**Warnings.** Duplication/interaction flags (⚠, judgement stays human); **over-MRP is impossible** (the price field cannot exceed batch MRP — ⛔ at source); a scheduled item **cannot be billed as general** and **cannot finalise without its register** (SCR‑09).
**Audit trail.** Who dispensed · to/for whom (Patient ≠ Customer) · which batch · when · price ≤ MRP · counsel · register if scheduled · any refusal — all by-product.
**Persistent elements.** Global Frame; the queue rail (SCR‑13) sits as a thin left-of-spine strip when >1 person waits.
**Navigation rules.** A scheduled item routes to SCR‑09 inline; an Rx routes to SCR‑08; a stockout to SCR‑11; a return to SCR‑14 — all **without leaving the counter**. An interruption `⧉ Park`s the half-rung sale untouched.
**Relationships.** The hub of the day. Pivots to O3 patient, U2 provenance, W7 udhar; seeds W10 (settlement), W9 (register/readiness), W2/W11 (next refill nudge).

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Billing · The Counter                    🛡 Ready   ● Priya       │
│ ● ⌂ Dashboard     │  ⌕ identify — type · ⌑ scan · 🎙 speak                 ⧉ Park     │
│ ● Billing         ├───────────────────────────────────────────┬──────────────────────┤
│  BUY & STOCK      │  SALE · Anjali Gupta (customer)           │ THE PERSON            │
│  Orders           │  ┌─────────────────────────────────────┐  │ Anjali Gupta          │
│  Receiving        │  │ ① IDENTIFY  ▸ scanned                │  │ buys for: Ravi (father)│
│  Stock            │  │   Dolo 650 · tablet   «not scheduled│  │ ─────────────────────│
│  Expiry           │  │   ✓ 42 in stock · shelf B-3          │  │ Regimen (Ravi)        │
│  PEOPLE & MONEY   │  │   batch DL650-2411 exp 03/26  ₹30.50 │  │  Metformin 500 BD     │
│  Customers        │  ├─────────────────────────────────────┤  │  Amlodipine 5 OD      │
│  Deliveries       │  │ ② CLEAR    ✓ no duplication/interact │  │ ⚠ duplication: none   │
│  Payments         │  │ ③ BATCH    ● first-expiry proposed   │  │ ─────────────────────│
│  Settings         │  │            DL650-2411 · ‹reach behind›│  │ Udhar   ₹1,240 (2 wk) │
│                   │  │ ④ COUNSEL  after food · finish course│  │ ▸ history   ▸ provenance│
│                   │  │ ⑤ RECORD   2 × ₹30.50 = ₹61.00       │  │                       │
│                   │  └─────────────────────────────────────┘  │ Set-aside: 1 promise ›│
│                   │  [ + Add line ]                            │                       │
│                   │  ─────────────────────────────────────────┴──────────────────────┤
│                   │  SETTLE   Total ₹61.00 (≤ MRP ✓)     [ Cash ] [ UPI ] [ Udhar › ] │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
   the bill IS the receipt · four knots tie on settle · price field cannot exceed MRP
```

**State variant — over-MRP prevented at source (not warned after):**
```
│  │ ⑤ RECORD   price ▊ 34.00                                                        │
│  │            ⛔ cannot exceed batch MRP ₹30.50 — field capped, not billable above │
```

**State variant — anonymous ₹2 sale (no situation summoned):**
```
│  SALE · walk-in (anonymous)                │ THE PERSON            │
│  ① Vicks · «not scheduled» · ₹5.00         │ (no record — a ₹2     │
│  ⑤ RECORD ₹5.00           [ Cash ]         │  sale summons nothing)│
```

**Responsive behaviour.** Tablet (the counter's native device): the **person panel** collapses to a top summary chip (name · udhar · 1 flag) and expands as a right sheet on tap; the spine takes full width; settlement pins to a bottom bar. Scan is the default identify input.
**Interaction notes.** **Speed to the mechanical, pause on safety** (L‑8): identify/price/print are instant; step ② CLEAR and step ⑤ RECORD-if-scheduled hold a deliberate pause and are never auto-advanced. Availability is **physical-truth-aware** — a suspected false zero shows a *physical-check* prompt, not a flat "not available" (L‑9). Every `[RECOMMEND]` (the first-expiry batch) has a visible **‹reach behind›** override, logged (L‑3). An interruption parks the exact half-rung state; multiple sales coexist without cross-contamination (SCR‑13).
**State variants.** *OTC* (above) · *anonymous* · *over-MRP blocked* · *scheduled* (→ SCR‑09) · *Rx* (→ SCR‑08) · *stockout* (→ SCR‑11) · *return* (→ SCR‑14) · *refusal* (a recorded, dignified refusal completes the task too) · *scanner/printer down* (hand-key fallback path visible; the floor never stops).

---

#### SCR‑08 · Prescription intake & verify  — *"Is this real, current, and for whom?"*  (W2 · WF‑26)

**Purpose.** Capture and retain the prescription, propose a reading to confirm (never auto-fill), judge genuineness & currency, bind the authorisation to the dispense — or refuse gently and recorded.
**Primary user goal.** Authorisation verified and **bound** to the sale, or a recorded refusal.
**Information hierarchy.** Primary: **is this valid & current, and for whom** + the retained image. Secondary: the proposed reading (items/strengths) to confirm. Supporting: prescriber (consultable), currency/reuse flags. Audit: the retained, producible prescription + any refusal reason.
**Sections.** (Left) the captured image with a *retained* stamp. (Right) the **proposed reading** as confirm-rows. (Bottom) genuineness/currency judgement + bind.
**Cards.** Capture card (image + retained ✓); prescriber/patient identity card.
**Lists.** Proposed items — each a *confirm / correct* row (AI proposes, human confirms).
**Search.** Prescriber/patient resolved via Find.
**Context drawer.** *Call prescriber* parks and returns; patient O3 pivot.
**Status indicators.** «valid» / «stale» / «reused» / «illegible»; a two-way-reading escalation chip.
**Quick actions.** `[Confirm reading]`, `[Call prescriber ⧉]`, `[Bind → dispense]`, `[Refuse — record]`.
**Warnings.** A genuinely two-way reading **escalates to call** (not a guess); **no scheduled dispense on voice alone**; a forgery/reuse → gentle recorded refusal.
**Audit trail.** Prescription retained & producible; prescriber · patient · items · validity; refusal reason (INV‑21).
**Navigation rules.** Overlays the counter spine; on *bind*, returns items to SCR‑07 and scheduled ones to SCR‑09 with authorisation attached.
**Relationships.** Feeds SCR‑07 / SCR‑09; pivots to O3 (patient), O5 (prescription history).

```
… shell · Billing (overlay over the sale spine) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Prescription intake                                                    ⧉ Park   ✕     │
│  ┌───────────────────────────────┐   PROPOSED READING  (confirm — never auto-filled)  │
│  │  [ captured photo of Rx ]     │   ● Amoxicillin 500  1-1-1 × 5d     ‹correct› ✓     │
│  │  retained ✓ · producible      │   ● Pan-D 40         0-0-1 × 5d     ‹correct› ✓     │
│  │  Dr. S. Rao · Reg 4471        │   ⚠ line 3 unreadable → [ Call prescriber ⧉ ]      │
│  │  patient: Ravi Gupta          │   ─────────────────────────────────────────────    │
│  └───────────────────────────────┘   Genuineness  ✓ judged real   Currency ✓ 2 days   │
│  «Schedule H present → register will be required on dispense»                          │
│                              [ Refuse — record reason ]      [ Bind → dispense › ]     │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: image on top, reading rows below; pinch-zoom the image; *Bind* pins to bottom.
**Interaction notes.** The reading is a **proposal to confirm**, one row at a time; ambiguity forces resolution or a call (which **parks and returns**). Genuineness is `[HUMAN-ONLY]`. Refusal is dignified and **recorded** — never a silent non-event.
**State variants.** *Clear* (bind) · *illegible line* (call) · *forged/reused* (refuse, record) · *phone/voice* (no scheduled dispense) · *partial dispense* (record dispensed, keep balance open).

---

#### SCR‑09 · Scheduled register (inline)  — *"Dispense lawfully — the register made now, not later."*  (W2 · WF‑27)

**Purpose.** Open the statutory register **inline and unskippable**, pre-filled from the verified prescription, the human confirming; bind register + prescription + sale as one act; block skip and mis-classification.
**Primary user goal.** Register made + prescription retained + batch bound + settled = lawfully dispensed.
**Information hierarchy.** Primary: the **register fields** (patient · drug · qty · prescriber · date) with a **finalise gate**. Secondary: batch & counsel (as SCR‑07). Audit: the register entry itself (the defensible core, INV‑2).
**Sections.** The register capture panel sits **in the sale spine at step ⑤**, ahead of settle; settle is disabled until it's complete.
**Tables.** The register row (pre-filled columns, each confirmable).
**Status indicators.** «register: incomplete» (blocks) / «register: made ✓»; a pre-filled-from-Rx chip per field.
**Quick actions.** `[Confirm entry]`, then settlement unlocks.
**Warnings.** The sale **cannot finalise without the entry** (⛔); the item **cannot be reclassified as general** (⛔); a refused name shows honest *"unknown"* with the compliance implication surfaced (the law may require refusal) — never a fabricated name (L‑9).
**Audit trail.** The register entry (statutory) · prescription retention · batch · who · when.
**Navigation rules.** Entered from SCR‑07/08 when a scheduled item is identified; on confirm, returns to settle in SCR‑07.
**Relationships.** Binds O5 (prescription), the Sale, the register (E20); feeds W9 readiness.

```
… shell · Billing (step ⑤ of the sale spine, for a Schedule-H item) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  ⑤ RECORD — SCHEDULED REGISTER (required, cannot skip)          «register: incomplete» │
│  ┌──────────────────────────────────────────────────────────────────────────────────┐ │
│  │ Patient   Ravi Gupta            (from Rx ✓)     Drug   Amoxicillin 500  (from Rx ✓)│ │
│  │ Quantity  15 caps  ▊            Prescriber Dr S. Rao Reg 4471 (from Rx ✓)          │ │
│  │ Date      20 Jul 2026           Rx link  📎 retained · producible                  │ │
│  └──────────────────────────────────────────────────────────────────────────────────┘ │
│  ⛔ Settlement is locked until the register entry is confirmed.                         │
│                                                     [ Confirm entry ]  → unlocks settle │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: register becomes a compact stacked form; the ⛔ settle-lock message pins to the bottom bar.
**Interaction notes.** Pre-filled ≠ auto-committed — each field is **confirmable**; rush/queue pressure gives speed to the mechanical but **holds this pause** (L‑8). An interruption mid-register leaves it **visibly incomplete** and blocks finalise (L‑4).
**State variants.** *Pre-filled from Rx* (above) · *name refused* (honest unknown + compliance note) · *interrupted* (blocks settle) · *no valid Rx* (refuse).

---

#### SCR‑10 · Chronic refill & adherence  — *"Refill safely, and catch what the numbers are telling me."*  (W2 · WF‑28)

**Purpose.** Surface the patient's **whole situation** on identify; treat *"same as always"* as history not authorisation; catch drift, adherence lapses, change-signals, affordability — the pharmacist judging each.
**Primary user goal.** Refilled safely + adherence noted + refill rhythm updated for the next nudge.
**Information hierarchy.** Primary: current **authorisation** + regimen **drift**; the **one signal that matters now** (adherence lapse? rising readings? cold-chain dependent?). Secondary: refill rhythm, affordability equivalents. Supporting: cold-chain handover (insulin). Historical: the years of care (L3, inheritable).
**Sections.** The **person panel** (SCR‑07 right column) expands into a situation surface; the spine proceeds as WF‑25/27.
**Timeline.** Refill rhythm as a small cadence strip; readings trend (change-signal) on drill.
**Context drawer.** O3 patient history (L3) overlays and returns.
**Status indicators.** «authorised ✓» / «drift ⚠» / «late refill»; a change-signal chip; a cold-chain chip.
**Quick actions.** `[Gentle nudge]`, `[Refer this week]`, `[Cheaper equivalent ›]`, then dispense as SCR‑07/09.
**Warnings.** *"Same as always"* surfaces current authorisation + drift; a lapsed/deceased patient is handled **sensitively** (never "win back the dead"). Queue pressure is held on the insulin ritual.
**Audit trail.** Dispense + register if scheduled + counsel + any referral note.
**Navigation rules.** Lives in the counter; pivots to O3; seeds outreach (SCR‑05).
**Relationships.** Feeds SCR‑07/09; seeds W11/W2 next nudge.

```
… shell · Billing · person known = chronic patient …
┌──────────────────────────────────────────┬───────────────────────────────────────────┐
│  SALE · Mr. Rao (patient = customer)      │ THE PERSON — Mr. Rao, 62                   │
│  ① IDENTIFY  "same as always"             │ ● SIGNAL NOW: insulin refill 6 days late  │
│    → history, not authorisation           │   ▸ gentle nudge   ▸ refer this week       │
│  ② CLEAR   ✓ authorised · ⚠ dose drift?   │ Regimen                                    │
│    Metformin unchanged · Insulin ↑ freq   │  Metformin 1000 BD                          │
│  ③ BATCH   ● first-expiry (cold) proposed │  Insulin glargine — COLD ❄                  │
│  ④ COUNSEL "refrigerate at once"          │ Adherence  ▁▁▃▁ stretched                   │
│  ⑤ RECORD  register (scheduled) ✓         │ Affordability  ‹cheaper equivalent ₹/pen›  │
│  ─────────────────────────────────────────│ ▸ 4 years of care (history)                │
│  ❄ COLD HANDOVER  conditioned pack ✓      │                                            │
└──────────────────────────────────────────┴───────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the signal-now line pins to the top of the person sheet; cold-handover shows as a bottom reminder chip.
**Interaction notes.** The situation is **already on the surface** (he never "opens the patient"). Drift, adherence, referral are `[RECOMMEND]` → human judges. Cold items always carry *"refrigerate at once."*
**State variants.** *On track* · *drift* · *late refill* (nudge) · *change-signal* (refer) · *affordability* (equivalent) · *lapsed* (sensitive) · *deceased* (closed gently).

---

#### SCR‑11 · Stockout recovery  — *"It's not on the shelf — save the need and the trust."*  (W2 · WF‑29)

**Purpose.** First rule out a **false stockout** (physical check before "not available"); then offer, ranked by urgency, an honest substitution → peer borrow → "by morning" + tracked callback.
**Primary user goal.** Need met, or converted to "by morning" with a tracked callback + reorder seeded.
**Information hierarchy.** Primary: real-or-false stockout; then the **ranked recovery options**. Secondary: substitution equivalents (same molecule/strength/form). Supporting: the callback capture. Audit: substitution recorded, borrow traceable, callback tracked.
**Sections.** A slim panel replacing the batch step when availability is zero: ① physical-check prompt ② ranked options.
**Lists.** Substitution equivalents; peer options (→ SCR‑12).
**Status indicators.** «record says 0 — check?»; urgency chip (now / today / can wait).
**Quick actions.** `[Checked — found N]`, `[Substitute ›]`, `[Borrow ›]`, `[By morning + callback]`.
**Warnings.** Never lose a sale on stock he holds (false zero); a scheduled item borrowed must stay traceable (→ SCR‑12).
**Audit trail.** Substitution / borrow / callback records; a "ran out today" note seeds reorder.
**Navigation rules.** In the counter; borrow → SCR‑12; callback → Standing Awareness; reorder seed → SCR‑15 (P1).
**Relationships.** Seeds W4 (order), W2 borrow; the callback lives in the awareness layer.

```
… shell · Billing · availability = 0 …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  ③ BATCH — Azithral 500 shows 0 in stock                                               │
│  ① ⚠ record says 0 — could be drift.        [ Checked shelf — found 3 ]  [ Truly out ]│
│  ② If truly out — ranked by urgency «now»:                                             │
│     ● Substitute  Azee 500 (same molecule/strength) ✓ 8 in stock     [ Substitute › ] │
│     ● Peer borrow  Sharma Medicals 200m away · has it        [ Borrow › → SCR-12 ]    │
│     ○ By morning   order + call the customer back             [ Promise + callback ]  │
│  A "ran out today" note will seed reorder.                                             │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: options stack as full-width tappable rows; urgency chip sets the default-highlighted option.
**Interaction notes.** The **physical-check prompt precedes** "not available" always (L‑9). Options are **ranked by the request's urgency**, human chooses. A callback is **captured, not remembered**.
**State variants.** *False zero* (found) · *substitute* · *borrow* · *by-morning* · *market-wide shortage* (foresight surfaced).

---

#### SCR‑12 · Peer borrow / lend  — *"Get this urgent strip from (or to) a peer — traceably."*  (W2 · WF‑30)

**Purpose.** Record a borrow/lend against a peer with **batch traceability** (essential for scheduled items) and a reciprocal tally; keep the movement inspection-safe on both books.
**Primary user goal.** Movement recorded and traceable, need met.
**Information hierarchy.** Primary: item + **batch** + peer + direction (borrow/lend). Secondary: reciprocal tally. Audit: the borrow/lend with batch, both sides.
**Sections.** A compact capture card; a running peer-tally list.
**Lists.** Outstanding borrows/lends per peer.
**Status indicators.** «scheduled → batch required»; «unreturned» flag.
**Quick actions.** `[Record borrow]` / `[Record lend]`, `[Settle tally]`.
**Warnings.** A scheduled movement **without a batch is blocked** (⛔); an unreturned borrow is surfaced.
**Audit trail.** The movement with batch, both sides.
**Navigation rules.** Reached from SCR‑11; returns to SCR‑07 to complete the sale.
**Relationships.** Serves the counter sale; keeps a peer ledger.

```
… shell · Billing (borrow, from stockout) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Peer borrow — Azithral 500                                                            │
│  Peer  Sharma Medicals ▾     Direction  ( • Borrow  ○ Lend )     Qty  2 strips         │
│  Batch  AZ500-2410 ▊   ⛔ scheduled item requires a batch to be traceable both sides   │
│  ┌── Peer tally · Sharma Medicals ───────────────────────────────────────────────────┐ │
│  │  you owe 2 strips Azithral (today)   ·   they owe 1 strip Pan-D (last week) ⚠      │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│                                   [ Record borrow ]   → back to sale (SCR-07)          │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: capture form stacks; tally is a collapsible list under it.
**Interaction notes.** Batch is **mandatory for scheduled** items (traceability both ways). The tally is a reciprocal memory the pharmacist no longer keeps in his head.
**State variants.** *Borrow* · *lend* · *scheduled (batch enforced)* · *unreturned (surfaced)*.

---

#### SCR‑13 · Counter queue (parked contexts)  — *"Serve everyone fairly and safely without losing anyone."*  (W2 · WF‑31)

**Purpose.** Not a destination — the **concurrency behaviour** of the counter. Make switching between people **free** so the human reserve is spent on people, not on remembering places.
**Primary user goal.** Everyone served or explicitly held; **nothing lost**.
**Information hierarchy.** Primary: each waiting person as a **parked context** (what · where-it-stopped · what's-verified). Secondary: arbitration by **consequence, not volume**.
**Sections.** A thin **queue rail** left of the sale spine; each entry a card; the active sale expanded.
**Lists.** Parked sales / set-asides / a phone thread — as switchable cards.
**Status indicators.** ◐ parked · ● needs safety step · idle time; a *safety-incomplete* mark that blocks that sale's finalise.
**Quick actions.** `[Switch]` per card; `[Fold in]` a queue-jumper without shaming.
**Warnings.** A half-served sale is **never lost**; the "faster version that skips safety" is designed out (the safety pause is enforced per sale).
**Audit trail.** *— none inherent* (each underlying sale carries its own).
**Navigation rules.** Switching costs **zero**; each resume shows done-vs-remaining. Uses U3 under the hood.
**Relationships.** Wraps every W2 face; mirrors the delivery queue (SCR‑33) as an instance of the same park-switch-resume pattern (P5).

```
┌───────────┬──────────────────────────────────────────────────────────────────────────┐
│ QUEUE  ▾  │  SALE · Anjali Gupta (active)                              ⧉ Park          │
│ ◐ Anjali  │  ① IDENTIFY … ② CLEAR … ③ BATCH ▊  (in progress)                          │
│   active  │  ─────────────────────────────────────────────────────────────────────── │
│ ● Rao     │  Switching is free — each person is held intact, nothing cross-contaminates│
│   ⚠ reg   │                                                                            │
│   open    │  ● Mr. Rao — parked at register (safety-incomplete → his sale can't finalise│
│ ◐ phone   │    until the register is confirmed)                        [ Switch ]      │
│   order   │  ◐ Phone order (WhatsApp) — captured, awaiting blind verify [ Switch ]     │
│ + walk-in │                                                                            │
└───────────┴──────────────────────────────────────────────────────────────────────────┘
   arbitrate by consequence, not volume · a shy customer's privacy honoured · no shaming
```

**Responsive behaviour.** Tablet: the queue rail becomes a horizontal **person-chip strip** above the spine; tap a chip to switch; the active person's safety-incomplete state shows on its chip.
**Interaction notes.** The **only** thing removed is switching cost; the emotional labour and arbitration stay human. A leaving customer's sale is held or cancelled cleanly; a mid-queue phone call becomes a tracked thread (SCR‑34).
**State variants.** *Single customer* (no rail) · *several parked* (rail) · *queue-jumper folded in* · *customer left mid-sale* (held/cancelled cleanly).

---

#### SCR‑14 · Customer returns  — *"Take this back correctly — protect the stock and the record."*  (W2 · WF‑33)

**Purpose.** Bring the **original Sale** forward in context, re-verify batch identity & condition **before any re-entry**, reverse the sale, and route stock to saleable / segregation / disposal.
**Primary user goal.** Reversed + stock correctly routed + money adjusted.
**Information hierarchy.** Primary: the **original Sale** + the return reason + the **guarded re-verification** gate. Secondary: settlement/credit adjustment. Audit: the reversal linked to the original Sale + re-verification result + disposition.
**Sections.** ① Retrieve original Sale (via bill or patient). ② Re-verify (batch + condition). ③ Reverse + route.
**Tables.** The original sale's lines, each selectable for full/partial return.
**Status indicators.** «boxless — cannot re-enter»; «confirmable good → may re-enter»; «scheduled → register implication».
**Quick actions.** `[Find original bill]`, `[Re-verify ✓]`, `[Re-enter]` / `[Segregate]` / `[Dispose]`, `[Adjust settlement]`.
**Warnings.** Boxless/unconfirmable stock **cannot re-enter** saleable holdings (⛔, CON‑10); a scheduled return surfaces register implications; no original sale → a guarded, recorded exception.
**Audit trail.** Reversal ↔ original Sale · re-verification · disposition — by-product.
**Navigation rules.** Happens **at the counter, in the original Sale's context** (surface-in-place — no "returns module"). A return made in error is corrected by a **new linked entry**, never a silent edit.
**Relationships.** Pivots to the original Sale (O11), stock routing to W6 (segregate/dispose).

```
… shell · Billing · return …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Return                                        [ Find original bill ]  or  by patient ▾│
│  ┌── Original Sale  #S-20714 · 18 Jul · Anjali Gupta ───────────────────────────────┐ │
│  │  ☑ Dolo 650   × 2   batch DL650-2411   ₹61.00     reason ▾ changed mind          │ │
│  │  ☐ Pan-D 40   × 1   batch PD40-2409    ₹42.00                                    │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  RE-VERIFY BEFORE RE-ENTRY                                                             │
│   batch identity ✓ matches · condition ✓ sealed, boxed → may re-enter                  │
│   ⛔ if boxless/unconfirmable → cannot re-enter; segregate or dispose                   │
│  REVERSE   refund ₹61.00 (cash)   stock +2 → saleable         [ Reverse & route ]     │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: original-sale lines stack with checkboxes; the re-verify gate is a required step before the reverse button enables.
**Interaction notes.** Re-verification **gates** re-entry (prevention, not cleanup). Partial returns keep the rest of the sale intact. A completed sale is **reversed here**, never edited in place.
**State variants.** *Confirmable good* (re-enter) · *boxless* (segregate/dispose) · *scheduled* (register implication) · *no original sale* (guarded exception) · *partial*.

---

### Group C · Ordering & Schemes  (W4)

#### SCR‑15 · Orders workspace  — *"Buy what I need, from the best supplier, without guessing blind."*  (W4 · WF‑07)

**Purpose.** Turn the loneliest hour into a companioned one: a reorder proposal **reconciled to physical reality** (not the corrupted list), per-item demand signal, supplier proposed across five variables, thresholds optimised, schemes valued, expressed per channel.
**Primary user goal.** *"Planned, allocated, placed."*
**Information hierarchy.** Primary: **what-to-buy + how-deep + reconciled availability**. Secondary: supplier choice + scheme value. Supporting: thresholds, cutoffs. Historical: selling rhythm, past dead-stock/stockouts (L2/L3). Audit: the placed Purchase Orders.
**Sections.** ① The plan table (item · reconciled stock · demand signal · suggested depth · supplier). ② Threshold/cutoff sidebar per supplier. ③ Per-channel placement.
**Tables.** The order plan is a table; each row drills to its demand basis (L1) and history (L3).
**Cards.** Per-supplier threshold card (gap to free-freight / next slab).
**Lists.** Stockout seeds carried from W2 (pre-filled lines).
**Filters.** *by supplier · by "ran out today" · by short-dated-overstock (avoid re-buying)*.
**Search.** Add an item via Find.
**Status indicators.** «reconciled ✓» vs «unreconciled — check» per line; a scheme chip; a new-brand hedge chip; a short-dated-overstock ⚠ (don't re-buy).
**Quick actions.** `[Adjust depth]`, `[Choose supplier ▾]`, `[Value scheme ›]` (→ SCR‑16), `[Place per channel ▾]` (app / phone / paper with read-back).
**Warnings.** A **false-stockout-driven over-order** → physical reconcile first; a too-sweet scheme flagged as short-dated bait (SCR‑16).
**Audit trail.** The placed Purchase Orders (seed W3).
**Persistent elements.** Global Frame; the offline-draft indicator (survives a logout).
**Navigation rules.** Scheme opens SCR‑16 in a drawer; placement expresses per channel; an app logout **does not lose the draft**. Seeds SCR‑18 on arrival (P1).
**Relationships.** Consumes W2 stockout seeds & W11 patterns; seeds W3 (receiving), W5 (payable), W3 free-goods verification.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Orders · Ordering & Schemes            offline draft saved ✓      │
│  BUY & STOCK      │  filter ▾ ran out today · short-dated overstock · by supplier      │
│ ● Orders          ├──────────────────────────────────────────────────────────────────┤
│   Receiving       │  ┌ Item ───────────┬ stock ┬ demand ┬ depth ┬ supplier ───────────┐│
│   Stock           │  │ Dolo 650        │ 4 ✓   │ ▃▅▇ ↑ │  10 ▊ │ Ajanta ▾  ₹ · fast   ││
│ ● Expiry          │  │ Pan-D 40        │ 0 ●   │ ▅▅▅   │  8    │ Kynoch ▾  scheme »   ││
│                   │  │ Azithral 500    │ 0 ●(seed from counter) │ 6 │ Ajanta ▾         ││
│                   │  │ Cetirizine      │ 30 ⚠ short-dated overstock — don't re-buy    ││
│                   │  └─────────────────┴───────┴────────┴───────┴──────────────────────┘│
│                   │  ┌ Ajanta threshold ──────────┐  Scheme on Pan-D:  [ Value › ]     │
│                   │  │ ₹8,300 / ₹10,000 free frt  │  New brand "Zoxil": hedge small ▾  │
│                   │  │ add ₹1,700 to clear slab   │                                    │
│                   │  └────────────────────────────┘  Place via ▾ [App] [Phone·readback]│
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the plan becomes stacked item cards (stock · demand · depth · supplier); threshold + placement move to a bottom action sheet.
**Interaction notes.** Depth & supplier are **proposed, human adjusts** (L‑3). The list is **reconciled to physical**, carrying his shelf-overlay — he never walks the shelves to audit it. Placement never re-keys one plan into four channels; voice orders get **read-back**.
**State variants.** *Normal* · *stockout seed pre-filled* · *scheme line* (→ SCR‑16) · *new-brand hedge* · *offline draft* · *short-dated overstock warning*.

---

#### SCR‑16 · Scheme evaluation  — *"Is this deal real, or a short-dated trap?"*  (W4 · WF‑08)

**Purpose.** Compute **landed cost per sellable strip** (discounting free quantity by the probability of selling before expiry), compare competing schemes, flag too-sweet as short-dated bait, carry promised free-goods to receiving.
**Primary user goal.** Scheme valued and decided — folded into the order.
**Information hierarchy.** Primary: **landed cost per sellable strip** + a bait flag. Secondary: competing schemes side by side; free-goods expiry risk. Audit: the scheme record + free-goods to verify.
**Sections.** A compare drawer: the offered scheme vs alternatives, with the honest per-sellable-strip math.
**Tables.** Scheme compare table (buy · free · gross cost · **sellable-adjusted** cost · expiry risk).
**Status indicators.** «real value ✓» / «⚠ short-dated bait» / «over-buy tier — resist».
**Quick actions.** `[Take at qty ▊]`, `[Refuse over-buy tier]`, `[Carry free-goods to receiving]`.
**Warnings.** A too-sweet scheme is flagged as possible **short-dated bait**; promised free-goods are noted to **verify on arrival** (CON‑11).
**Audit trail.** Scheme record + free-goods-to-verify list.
**Navigation rules.** Opens as a drawer over SCR‑15; on decide, folds the quantity into the order line; free-goods seed SCR‑21.
**Relationships.** Folds into WF‑07; seeds W3 free-goods verification.

```
… shell · Orders (drawer over the plan) …
┌─────────────────────────────────────────────── ⇄ Value this scheme ─────────── ✕ ─────┐
│  Pan-D 40 · Kynoch offer:  Buy 10 + 2 free                                             │
│  ┌ scheme ─────────┬ buy ┬ free ┬ gross/strip ┬ SELLABLE-ADJUSTED ┬ expiry risk ─────┐ │
│  │ Kynoch 10+2      │ 10  │  2   │  ₹28.00     │  ₹31.10 ⚠         │ free lot exp 4mo  │ │
│  │ Ajanta 10+1      │ 10  │  1   │  ₹29.50     │  ₹30.20 ✓         │ 11 mo             │ │
│  └──────────────────┴─────┴──────┴─────────────┴───────────────────┴───────────────────┘ │
│  ⚠ Kynoch's "sweeter" deal is short-dated bait — you likely won't sell the free 2.     │
│  Recommendation: Ajanta 10+1.   Free-goods to VERIFY on arrival →                      │
│                        [ Take Ajanta at 10 ]   [ Refuse over-buy tier ]                │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: compare table becomes stacked scheme cards with the sellable-adjusted number emphasised.
**Interaction notes.** The **quantity is `[HUMAN-ONLY]`** — the system computes, never buys. The honest number is *per sellable strip*, not per strip.
**State variants.** *Real value* · *short-dated bait* · *over-buy tier (resist)*.

---

#### SCR‑17 · MR visit capture  — *"Hear the rep, discount the hype, decide the small bet."*  (W4 · WF‑09)

**Purpose.** A **parkable interruption** — the counter is not abandoned; capture the rep's scheme/new-brand for later evaluation, hedge a new brand small, record the uptake claim to discount.
**Primary user goal.** Offer captured, hedge decided — seeds WF‑08/07.
**Information hierarchy.** Primary: the captured offer/claim. Secondary: the small-hedge decision. Audit: the captured offer.
**Sections.** A quick-capture card invoked from anywhere (the counter parks behind it).
**Status indicators.** «captured — decide later»; a claim-to-discount chip.
**Quick actions.** `[Capture offer]`, `[Hedge small ▾]`, `[Send to scheme eval ›]`.
**Warnings.** An insistent rep → the offer is **captured, the decision deferred** (never decided on the spot).
**Audit trail.** The captured offer.
**Navigation rules.** Parks the counter (P5); seeds SCR‑16/15.
**Relationships.** Feeds Orders.

```
… shell · quick-capture (counter parked behind) …
┌─────────────────────── MR visit — capture, decide later ─────────────────────── ✕ ────┐
│  Rep / company  Zoxil (Zydus) ▾     Offer  new brand + intro scheme 5+1               │
│  Claim  "doctors are writing it a lot"   → recorded to discount                        │
│  New-brand hedge  ( • small first order 1 box  ○ none )                                │
│                         [ Capture ]   [ Send to scheme eval › ]   ⧉ counter parked     │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: a bottom sheet; the counter stays parked and one tap resumes it.
**Interaction notes.** Nothing is decided live; the claim is **captured to discount** later. The counter is never abandoned.
**State variants.** *Capture only* · *hedge small* · *insistent rep (defer)*.

---

### Group D · Receiving & Putting Away  (W3 — seven flows, one continuous act)

*The one gate where a shipment's honesty is decided. The seven flows chain — receive → import → verify → count → discrepancy → label → shelve — each handing to the next **without a context switch**. The order that was placed sits beside the crate; the counter never has to be abandoned.*

#### SCR‑18 · Receiving — accept-with-exceptions  — *"Take custody without signing away liability blind."*  (W3 · WF‑10)

**Purpose.** Bring the **order placed** beside the crate; open an **accept-with-exceptions** receipt so the signature accepts liability **only for what is verified or marked**; capture exceptions **before** signature.
**Primary user goal.** Custody taken, exceptions marked, accepted/rejected → hands to count/import.
**Information hierarchy.** Primary: **accept / reject / accept-with-exceptions** + the order to compare. Secondary: the verification and invoice fold-ins. Supporting: the "received-but-unentered" honest state. Audit: the Goods Receipt with acceptance + exceptions.
**Sections.** A custody header (distributor · order ref · driver-waiting cue) atop the receiving chain tabs.
**Tables.** Ordered-vs-arrived summary (counts), pre-count.
**Status indicators.** «unentered — availability stays truthful»; exception chips per line.
**Quick actions.** `[Accept with exceptions]`, `[Reject consignment]`, `[Mark exception]`, `[Sign]` (only for verified/marked), `⧉ Park`.
**Warnings.** **Blind acceptance blocked** for unaccountable (esp. scheduled/cold) stock (⛔); signature pressure → accept-with-exceptions, never blind.
**Audit trail.** The Goods Receipt with acceptance + exceptions.
**Persistent elements.** Global Frame; the receiving chain breadcrumb: **receive ▸ import ▸ verify ▸ count ▸ discrepancy ▸ label ▸ shelve**.
**Navigation rules.** Hands to SCR‑21 (count) / SCR‑19 (import); an interruption parks at the last line.
**Relationships.** Consumes W4 order; feeds SCR‑19/20/21.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Receiving · Ajanta AJ-5567    🚚 driver waiting — sign only what's│
│  BUY & STOCK      │  verified                                            ⧉ Park       │
│   Orders          │  receive ▸ import ▸ verify ▸ count ▸ discrepancy ▸ label ▸ shelve  │
│ ● Receiving       ├──────────────────────────────────────────────────────────────────┤
│   Stock           │  Order placed  PO-2231 (18 Jul) sits beside this crate.           │
│   Expiry          │  ┌ summary ────────────────────────────────────────────────────┐ │
│                   │  │ ordered 14 lines · arrived 14 · scheduled 2 ❗ · cold 1 ❄     │ │
│                   │  └──────────────────────────────────────────────────────────────┘ │
│                   │  CUSTODY                                                           │
│                   │   ( ○ Accept all   • Accept WITH exceptions   ○ Reject )          │
│                   │   ⛔ scheduled & cold lines cannot be accepted blind — verify first │
│                   │                                    [ Mark exceptions ]  [ Sign ›  ]│
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the chain breadcrumb becomes a top step-strip; custody radio + sign pin to a bottom bar; the "driver waiting" cue stays visible.
**Interaction notes.** The signature is scoped to **verified/marked** lines only; scheduled/cold cannot be blind-accepted (L‑4). Partial delivery records what came, keeps the remainder open. Fully offline & resumable.
**State variants.** *Accept-with-exceptions* · *partial delivery* · *whole consignment refused (signature withheld)* · *interrupted (resume at last line)*.

---

#### SCR‑19 · Invoice import  — *"Get this invoice in without hunting or re-keying."*  (W3 · WF‑11)

**Purpose.** Ingest the invoice from its channel (WhatsApp/portal) into one place; surface unmatched lines for identity mapping (propose the exact product — *500, not 250* — human confirms); never store an unreconciled value as confident; produce the filed record.
**Primary user goal.** Invoice imported, lines mapped, filed & producible → hands to verify.
**Information hierarchy.** Primary: **unmatched lines needing mapping**. Secondary: matched lines (pass quietly). Supporting: rates/tax/scheme (captured for W5). Audit: the invoice record, producible (INV‑22).
**Sections.** ① Ingest source. ② Mapping list (only unmatched foregrounded).
**Lists.** Unmatched lines, each a *propose → confirm* row with confidence.
**Status indicators.** «mapped ✓» / «⚠ ambiguous — disambiguate» / «weak signal — draft saved».
**Quick actions.** `[Ingest from…]`, per-line `[Confirm mapping]` / `[Disambiguate ▾]`.
**Warnings.** Ambiguity **forces disambiguation** (never stores a confident wrong number, L‑9); a portal logout/weak signal **does not lose progress**.
**Audit trail.** The invoice record.
**Navigation rules.** In the receiving chain; hands to SCR‑20; offline-resumable.
**Relationships.** Feeds SCR‑20 (verify); seeds W5 (rates/tax).

```
… shell · Receiving ▸ import …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Import invoice — Ajanta AJ-5567         ingest from ▾ [WhatsApp] [Portal] [Photo]     │
│  12 of 14 lines matched automatically · 2 need you:                                    │
│  ┌ unmatched ─────────────────────────────────────────────────────────────────────┐  │
│  │ "PARA 500 TAB"   → propose  Dolo 650? ⚠  ·  Paracetamol 500 ✓ (92%)  [Confirm]  │  │
│  │ "AMOX-CAP"       → propose  Amoxicillin 500 (88%)                     [Confirm]  │  │
│  └─────────────────────────────────────────────────────────────────────────────────┘  │
│  ⚠ won't store a confident guess — ambiguous lines must be disambiguated.              │
│  weak signal? draft saved ✓ — resume anytime.            [ Done → verify (SCR-20) ]   │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: matched lines collapse to a count; unmatched rows stack full-width with big confirm targets.
**Interaction notes.** **No archaeology** (ingested, not hunted); **no re-keying**. The map is **propose → confirm → bind** (P3); a mis-map is prevented before commit.
**State variants.** *All matched* (pass silently) · *ambiguous* (disambiguate) · *weak signal* (draft) · *mis-map corrected before commit*.

---

#### SCR‑20 · Invoice verify — three-way match  — *"Do the invoice, the order, and the goods agree?"*  (W3 · WF‑12)

**Purpose.** Perform the **three-way match** (invoice ↔ order ↔ physical); surface **only discrepancies**; clean lines pass silently; reconcile rates/tax/scheme for later settlement.
**Primary user goal.** Reconciled, or discrepancies raised → hands to discrepancy or closes the PO.
**Information hierarchy.** Primary: **discrepancies only** (consequence-first). Secondary: rates/tax/scheme for W5. Supporting: clean lines (collapsed). Audit: the reconciliation + any discrepancy.
**Sections.** The match table — but **clean lines are collapsed**, discrepancies expanded.
**Tables.** Three-way match (line · ordered · invoiced · physical · Δ).
**Status indicators.** «match ✓» (collapsed) / «⚠ short / wrong-batch / rate mismatch / missing scheme».
**Quick actions.** `[Raise discrepancy ›]` (→ SCR‑22), `[Accept & close PO]`.
**Warnings.** Self-concealing shorts are caught by the match; rate/scheme mismatch → SCR‑22.
**Audit trail.** The reconciliation + discrepancy.
**Navigation rules.** In the chain; a discrepancy opens SCR‑22 inline; else hands to SCR‑23 (label).
**Relationships.** Consumes SCR‑19 + SCR‑21; feeds SCR‑22 / SCR‑23; seeds W5.

```
… shell · Receiving ▸ verify …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Three-way match — AJ-5567                          ✓ 11 lines match (collapsed) ▸     │
│  Only what needs you:                                                                  │
│  ┌ line ───────────┬ ordered ┬ invoiced ┬ physical ┬ Δ ───────────────────────────┐  │
│  │ Pan-D 40        │  10     │  10      │   8      │ −2 short ⚠   [ Raise › SCR-22 ]│  │
│  │ Azithral 500    │  6      │  6 @₹92  │   6 @?   │ rate ↑ ₹4 ⚠  [ Raise › ]      │  │
│  │ (scheme) Pan-D  │  +1 free│  0 free  │   0      │ missing scheme ⚠  [ Raise › ]  │  │
│  └─────────────────┴─────────┴──────────┴──────────┴─────────────────────────────────┘  │
│  Rates · tax · scheme reconciled for settlement (W5).      [ Accept clean & close PO ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: clean count chip on top; discrepancy rows stack with the Δ emphasised and a big *Raise* target.
**Interaction notes.** **Only discrepancies foregrounded** (DP‑2); clean lines are one tap to expand if he wants. The match **catches the self-concealing short** he'd otherwise eat.
**State variants.** *All clean* (close PO) · *short* · *wrong-batch* · *rate mismatch* · *missing scheme*.

---

#### SCR‑21 · Physical verify (count)  — *"Count and check every line before it enters shelf and record."*  (W3 · WF‑13)

**Purpose.** Guide a **line-by-line** verification: count (never trust "ten"), capture batch + expiry (scan/vision, not eyes under a flickering tube), flag short-dated & cold-arrival; block wrong-batch shelving.
**Primary user goal.** All lines verified/flagged, batches captured → hands to label/discrepancy.
**Information hierarchy.** Primary: the **current line** — count + batch + expiry capture. Secondary: short-dated / cold-arrival flags. Supporting: done-vs-remaining. Audit: the verified receipt with batches.
**Sections.** A line-by-line stepper; a progress rail (done-vs-remaining); a scan target.
**Lists.** The crate's lines, current one active.
**Status indicators.** ✓ counted · «short-dated» · «❄ arrived warm» · «⛔ wrong batch — blocked».
**Quick actions.** `[Scan batch]`, `[Confirm count]`, `[Flag discrepancy ›]`, `[Cold arrival → disposition]` (→ SCR‑40), `⧉ Park`.
**Warnings.** A **wrong batch cannot be shelved silently** (⛔, NN‑6); a borderline-warm cold item → SCR‑40, **non-dispensable pending judgement**.
**Audit trail.** Verified receipt with batches, short-dated, cold-arrival.
**Navigation rules.** In the chain; discrepancy → SCR‑22; cold → SCR‑40; resumes at the last certain line.
**Relationships.** Consumes SCR‑18; feeds SCR‑20/22/23; seeds recall traceability (U2).

```
… shell · Receiving ▸ count · line 9 of 14 …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Verify physical — line 9 / 14              progress ▐▐▐▐▐▐▐▐░░░░░  8 done  ⧉ Park     │
│  ┌─ Dolo 650 · tablet ──────────────────────────────────────────────────────────────┐ │
│  │  Count  ▊ 10   (system won't trust "ten" — count it)                              │ │
│  │  Batch  ⌑ scan → DL650-2411     Expiry  03/2026    ✓ fresh                        │ │
│  │  short-dated? no   ·   cold item? no                                              │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  ⛔ If the scanned batch ≠ the labelled product, shelving is blocked until reconciled. │
│                            [ Flag discrepancy › ]        [ Confirm line → next ]      │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: one line fills the screen (squatting at floor level, one-handed); scan is primary; progress rail is a top bar; *next* is a big thumb target.
**Interaction notes.** Batch/expiry are **captured, not hand-read** under bad light (DP‑14). The crate is **resumable** — park at the last certain line, resume exactly there. Wrong-batch shelving is **prevented**, not warned.
**State variants.** *Fresh line* · *short-dated (flag)* · *cold arrived warm (→ SCR‑40)* · *wrong batch (blocked)* · *interrupted (resume)*.

---

#### SCR‑22 · Discrepancy & CN chase  — *"Turn a short/wrong line into a chased claim, not an eaten loss."*  (W3 · WF‑14)

**Purpose.** Capture the discrepancy (short / wrong-batch / substitute / missing-scheme / breakage) **with evidence**; track the credit-note chase **promise → money**; seed the payable adjustment in W5.
**Primary user goal.** Discrepancy raised + CN tracked → seeds W5.
**Information hierarchy.** Primary: the discrepancy + **evidence**. Secondary: the CN chase state (promise → issued → received → applied). Audit: the discrepancy + CN lifecycle.
**Sections.** A claim card + a **chase tracker** (a horizontal state strip).
**Timeline.** The CN lifecycle as a promise→money strip.
**Status indicators.** «raised» → «CN promised» → «CN issued» → «applied in W5»; a «never landed — chase» flag.
**Quick actions.** `[Attach evidence]`, `[Raise claim]`, `[Accept/dispute CN]`.
**Warnings.** A silent, eaten loss is prevented; a CN that never lands is **resurfaced before payment** (P6).
**Audit trail.** The discrepancy + CN lifecycle.
**Navigation rules.** From SCR‑20/21; the claim **carries to W5** (SCR‑36) where the CN nets the payable.
**Relationships.** Feeds W5; the chase pattern P6 mirrors SCR‑29 (expiry returns).

```
… shell · Receiving ▸ discrepancy …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Discrepancy — Pan-D 40 · −2 short (AJ-5567)                                           │
│  Type ▾ short  ·  evidence  📷 crate photo ✓ · counted 8 vs 10 invoiced               │
│  ┌ chase: promise → money ────────────────────────────────────────────────────────┐  │
│  │  ● raised 20 Jul → ○ CN promised → ○ CN issued → ○ applied to Ajanta payable (W5)│  │
│  └──────────────────────────────────────────────────────────────────────────────────┘ │
│  ⚠ a CN that never lands will resurface BEFORE you pay Ajanta.                          │
│                       [ Raise claim ]        seeds Payments (SCR-36) ›                 │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: evidence capture (camera) is primary; the chase strip wraps to two rows.
**Interaction notes.** The claim is **held to money**, never lost to a margin note (P6). A wrongly-raised discrepancy is withdrawn by a **linked entry**.
**State variants.** *Short* · *wrong-batch* · *substitute* · *missing scheme* · *breakage* · *disputed CN* · *CN never lands (resurfaced)*.

---

#### SCR‑23 · Barcode / label  — *"Make this stock scannable and correctly priced to its batch."*  (W3 · WF‑15)

**Purpose.** Resolve each product's identity/code (propose known, teach only true unknowns) and **bind price to the batch MRP** — one product, several lawful ceilings handled; forewarn consumables; never block on a printer jam.
**Primary user goal.** Scannable + priced-to-batch → hands to shelve.
**Information hierarchy.** Primary: **code resolved + per-batch MRP bound**. Secondary: label run / printer state. Audit: the code/price binding.
**Sections.** A per-line bind row; a consumables/hardware status strip.
**Tables.** Lines to label (product · batch · MRP · code).
**Status indicators.** «code known ✓» / «teach new code» / «⚠ multiple MRPs — bound per batch»; «roll low» / «printer jam — fallback».
**Quick actions.** `[Confirm code]`, `[Print labels]`, `[Hand-write fallback]`.
**Warnings.** **Over-MRP from mingled prices is prevented** (price binds to the batch); a printer jam is **forewarned and never blocks** (fallback path).
**Audit trail.** The code/price binding.
**Navigation rules.** In the chain; flows straight into SCR‑24 (shelve).
**Relationships.** Consumes SCR‑21; feeds SCR‑24; underpins the counter's MRP ceiling (SCR‑07).

```
… shell · Receiving ▸ label …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Barcodes & pricing                                   printer ✓ · roll ⚠ low (fallback)│
│  ┌ product ────────┬ batch ───────┬ MRP (this batch) ┬ code ────────────────────────┐ │
│  │ Dolo 650        │ DL650-2411   │ ₹30.50           │ known ✓                       │ │
│  │ Dolo 650        │ DL650-2312   │ ₹28.00 (older)   │ known ✓  ⚠ 2 MRPs → per-batch │ │
│  │ Zoxil 250 (new) │ ZX250-2406   │ ₹54.00           │ teach code ▊                  │ │
│  └─────────────────┴──────────────┴──────────────────┴───────────────────────────────┘ │
│  price binds to the batch — mingled-MRP over-charging is impossible.                   │
│                     [ Print labels ]   [ Hand-write fallback ]  → shelve (SCR-24)      │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: label rows stack; the printer/roll status is a persistent chip; fallback is always one tap.
**Interaction notes.** **One product, several lawful ceilings** handled by binding to the batch — no re-label hunt on a price revision. A cold item that won't hold a label gets alternate identification.
**State variants.** *Known code* · *teach new* · *multiple MRPs* · *cold (alt ID)* · *printer jam (fallback)*.

---

#### SCR‑24 · Shelve / placement  — *"Put each item where it belongs — findable, rotated, safely separated."*  (W3 · WF‑16)

**Purpose.** Propose placement (fast-mover reach · FEFO-forward · look-alike separation), record the location (externalise the Stock Map), guide rotation, hold an unplaced heap as an explicit *"to-be-shelved"* state — not memory.
**Primary user goal.** Placed + located + rotated + separated → stock live and findable.
**Information hierarchy.** Primary: **proposed placement + look-alike separation**. Secondary: FEFO rotation guidance. Supporting: the "to-be-shelved" heap state. Audit: the location + placement record.
**Sections.** A placement suggestion per item; a shelf mini-map; the heap tray.
**Status indicators.** «FEFO: old forward» · «⚠ look-alike — separate» · «heap: to-be-shelved (findable by anyone)».
**Quick actions.** `[Accept placement]` / `[Override ▾]`, `[Confirm rotation]`, `[Park to heap]`.
**Warnings.** A dangerous **look-alike shelved together is prevented** (separation confirmed); an unplaced heap is **explicit state**, not memory.
**Audit trail.** The location + placement record.
**Navigation rules.** Closes the receiving chain; stock becomes live (SCR‑07 sellable, SCR‑27 expiry watch begins).
**Relationships.** Consumes SCR‑23; makes stock live for W2; feeds Stock map (SCR‑25) & Expiry (SCR‑27).

```
… shell · Receiving ▸ shelve …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Shelve — 14 items                                    heap: 0 unplaced (all findable)  │
│  ┌ item ───────────┬ proposed location ┬ note ─────────────────────────────────────┐ │
│  │ Dolo 650        │ B-3 (fast reach)  │ FEFO: place behind older DL650-2312       │ │
│  │ Azithral 500    │ C-1               │ ⚠ separate from "Azee 500" (look-alike)   │ │
│  │ Insulin ❄       │ Fridge shelf 2    │ cold — label alt ID                       │ │
│  └─────────────────┴───────────────────┴───────────────────────────────────────────┘ │
│  old stock rotated forward · look-alikes separated (confirm) · locations recorded.     │
│           [ Accept all placements ]   [ Override ▾ ]   [ Park remaining to heap ]     │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: one item at a time with the proposed shelf highlighted on a simple map; override is a shelf picker.
**Interaction notes.** Placement is **proposed, human overrides** (L‑3); the **Stock Map is externalised** so retrieval is guided and *shareable* — the heap is findable by anyone, not just its owner.
**State variants.** *Accept proposals* · *override* · *no space (demote a slow-mover)* · *interrupted (heap held)*.

---

### Group E · Stock  (W3 live map + W9 audit)

#### SCR‑25 · Stock map / inventory  — *"What do I hold, where, and is it fresh?"*  (W3 live · WF‑16)

**Purpose.** The live, externalised Stock Map: what's on hand, where, how fresh, saleable or not — the shared shop memory the pharmacist no longer carries alone.
**Primary user goal.** Find, confirm, and act on any holding without walking the shelves.
**Information hierarchy.** Primary (per O2): product · batch · expiry (fresh/short/expired) · lawful MRP. Secondary: on-hand qty · location · **saleability** (recalled? excursed? segregated?). Supporting: substitution equivalents. Historical: the lot's life (U2). 
**Sections.** A searchable/filterable holdings list; a shelf-zone facet; a per-lot drill (O2).
**Tables.** Holdings table (product · batch · exp · qty · location · saleable).
**Filters.** *short-dated · out/low · cold · non-dispensable · by shelf zone*.
**Search.** Find scoped to stock.
**Context drawer.** O2 strip/lot drill + U2 provenance.
**Status indicators.** fresh ✓ / short ⚠ / expired ⛔ · saleable ✓ / non-dispensable ⛔ (excursed/recalled/segregated).
**Quick actions.** `[Where did this come from ⇄]`, `[Add to order ›]`, `[Adjust ›]` (→ SCR‑26).
**Warnings.** Non-dispensable lots are visibly marked and cannot be sold (mirrors SCR‑07/40).
**Audit trail.** *— read surface* (adjustments are made in SCR‑26).
**Navigation rules.** Pivots to U2, seeds W4 order, opens SCR‑26 to adjust.
**Relationships.** Fed by SCR‑24; feeds W2 availability, W4, W6, W9.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Stock · map & inventory      filter ▾ short-dated · low · cold    │
│  BUY & STOCK      │  ⌕ find in stock…                                    [ Audit › ]  │
│   Orders          ├──────────────────────────────────────────────────────────────────┤
│   Receiving       │  ┌ product ──────┬ batch ─────┬ exp ────┬ qty ┬ shelf ┬ status ──┐│
│ ● Stock           │  │ Dolo 650      │ DL650-2411 │ 03/26 ✓ │ 42  │ B-3   │ saleable ✓││
│   Expiry          │  │ Insulin glarg │ INS-2409 ❄ │ 08/26 ✓ │ 12  │ Frdg2 │ ⛔ excursed││
│                   │  │ Pan-D 40      │ PD40-2409  │ 09/25 ⚠ │ 6   │ A-1   │ short-dated││
│                   │  │ Azithral 500  │ —          │ —       │ 0 ● │ C-1   │ out       ││
│                   │  └───────────────┴────────────┴─────────┴─────┴───────┴───────────┘│
│                   │  select a lot → ⇄ provenance · › add to order · › adjust           │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: table becomes stacked lot cards; filters as chips; status is a coloured pill on each card.
**Interaction notes.** The map is **shared truth** — anyone can find a lot; uncertainty (a suspected drift) is shown honestly with a physical-check path, never asserted (L‑9).
**State variants.** *All saleable* · *short-dated present* · *non-dispensable present* · *out/low*.

---

#### SCR‑26 · Audit & adjust  — *"Where does physical differ from record — and correct it honestly."*  (W9/W3 · WF‑22, 23)

**Purpose.** Guide a physical-vs-record reconciliation, surface drifts, and make each correction a **new linked entry with its reason** — never a silent overwrite. The shelf is the arbiter. Batch accuracy checked (recall readiness depends on it).
**Primary user goal.** Record matches shelf, reason recorded → readiness green.
**Information hierarchy.** Primary: **drifts** (record vs physical) + the correction gate. Secondary: batch accuracy. Audit: the adjustment with its reason (INV‑10).
**Sections.** ① Count guide (by zone/product). ② Drift list → each opens an adjustment. 
**Tables.** Reconcile table (product · batch · recorded · counted · Δ · reason).
**Status indicators.** «drift ⚠» · «adjusted ✓ (linked, reason attached)» · «large unexplained → flagged».
**Quick actions.** `[Count]`, `[Adjust to physical]` (requires reason), `[Flag & investigate]`.
**Warnings.** A **confidently-false record is prevented** — every adjustment is a linked correction with a reason (NN‑5); a large unexplained drift is **investigated, not hidden**.
**Audit trail.** The adjustment with its reason.
**Navigation rules.** Two doors (Stock, Readiness); on adjust, feeds W9 readiness (P8).
**Relationships.** From SCR‑25 or SCR‑38; deposits its receipt in W9.

```
… shell · Stock ▸ Audit (or Readiness ▸ Audit) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Audit & adjust — zone A                                the shelf is the arbiter       │
│  ┌ product ─────┬ batch ─────┬ recorded ┬ counted ┬ Δ ──┬ reason (required) ────────┐ │
│  │ Pan-D 40     │ PD40-2409  │  8       │  6 ▊    │ −2  │ ▾ found broken strips     │ │
│  │ Dolo 650     │ DL650-2411 │  42      │  42     │  0 ✓│                           │ │
│  │ Vicks        │ —          │  15      │  19 ▊   │ +4  │ ▾ mis-key at receiving    │ │
│  └──────────────┴────────────┴──────────┴─────────┴─────┴───────────────────────────┘ │
│  every change is a linked correction with a reason — never a silent overwrite.         │
│                           [ Adjust to physical ]   [ Flag & investigate ]             │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: count one product at a time; the reason picker is required before the adjust commits.
**Interaction notes.** **Physical outranks the screen.** The reason is mandatory; history is append-only. An over-correction is re-corrected by another linked entry.
**State variants.** *No drift* (green) · *drift (adjust)* · *large unexplained (flag/investigate)* · *batch-accuracy fix (recall readiness)*.

---

### Group F · Expiry & Returns  (W6)

#### SCR‑27 · Expiry monitoring  — *"Catch what's dying before the window closes."*  (W6 · WF‑19)

**Purpose.** Proactively surface lots dying soon, each with its **return window** and **per-company returnability** — not hunted; prompt a physical check where a recorded date is uncertain (never assert); route each to the three-fate sort.
**Primary user goal.** Dying lots surfaced and routed.
**Information hierarchy.** Primary: the **burning-fuses list** (dying this month) + window + returnability. Secondary: expected credit. Supporting: purchase reference. Historical: this product's expiry-loss pattern.
**Sections.** The burning-fuses list, ranked by window-closing-soonest.
**Lists.** Dying lots (product · batch · exp · window-left · returnable? · fate).
**Filters.** *window closing · returnable / non-returnable · by distributor*.
**Timeline.** A per-lot window countdown.
**Status indicators.** «window: 8 days» · «returnable ✓ / non-returnable ✗» · «⚠ date uncertain — physical check».
**Quick actions.** `[Physical check]`, `[Sort → return processing ›]` (→ SCR‑28).
**Warnings.** A mis-keyed date → **physical check prompted** (record flagged uncertain, never asserted); a lot sunk to the back is surfaced anyway.
**Audit trail.** *— feeds* the return/disposal records.
**Navigation rules.** Routes to SCR‑28; carries windows forward.
**Relationships.** Fed by SCR‑24 (expiry watch begins) & Standing Awareness; feeds SCR‑28.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Expiry · burning fuses      filter ▾ window-closing · returnable  │
│  BUY & STOCK      ├──────────────────────────────────────────────────────────────────┤
│   Orders          │  Dying this month (proactive — not hunted):                        │
│   Receiving       │  ┌ lot ───────────┬ exp ───┬ window left ┬ returnable ┬ credit ──┐ │
│   Stock           │  │ Pan-D 40 PD-2409│ 09/25 │ 8 days ⚠    │ Ajanta ✓   │ ~₹360   › │ │
│ ● Expiry          │  │ Cetiriz CZ-2408 │ 10/25 │ 21 days     │ Kynoch ✗   │ write-off › │ │
│                   │  │ Amox AX-2407 ?  │ 11/25 │ ⚠ date unsure│ —          │ [Check]   │ │
│                   │  └─────────────────┴───────┴─────────────┴────────────┴────────────┘ │
│                   │  uncertain dates prompt a physical check — never asserted.          │
│                   │                               [ Sort these → return processing › ] │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: lots stack as cards, window-left emphasised; physical-check is a per-card action.
**Interaction notes.** The list is **proactive & reconciled** — no shelf-hunt except at flagged uncertainty. Windows and returnability are surfaced, never memorised.
**State variants.** *Returnable* · *non-returnable (write-off)* · *date uncertain (check)* · *sunk-to-back (surfaced)*.

---

#### SCR‑28 · Expiry return processing  — *"Sort each dying lot into its fate and build the return."*  (W6 · WF‑20)

**Purpose.** Help sort each strip into **return / sell-in-last-days / destroy**; build the return **consignment** (by distributor, with purchase references & expected credit); surface non-returnable as a write-off; route expired to disposal.
**Primary user goal.** Sorted + consignment built → dispatch; expired → disposal.
**Information hierarchy.** Primary: the **three-fate sort**. Secondary: consignment build (per distributor). Supporting: purchase reference, expected credit. Audit: the Return Consignment.
**Sections.** ① Three-fate sort per lot. ② Consignment builder (grouped by distributor).
**Tables.** Sort table (lot · fate · distributor · purchase ref · expected credit).
**Status indicators.** «within window ✓» · «write-off (non-returnable)» · «→ dispose».
**Quick actions.** `[Return]` / `[Sell last days]` / `[Destroy]` per lot; `[Build consignment ›]` (→ SCR‑29); `[Route expired → disposal ›]` (→ SCR‑30).
**Warnings.** Window-closed → **visible loss**; non-returnable → visible write-off.
**Audit trail.** The Return Consignment.
**Navigation rules.** Consignment → SCR‑29; expired → SCR‑30.
**Relationships.** From SCR‑27; feeds SCR‑29 & SCR‑30; the reach-behind sale ties to SCR‑07.

```
… shell · Expiry ▸ return processing …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Sort each dying lot into its fate                                                     │
│  ┌ lot ───────────┬ fate ───────────────────────┬ distributor ┬ purchase ref ┬ credit┐│
│  │ Pan-D PD-2409  │ (•Return ○Sell-last ○Destroy)│ Ajanta      │ Inv AJ-5501  │ ₹360 ││
│  │ Cetiriz CZ-2408│ ( ○Return •Sell-last ○Destroy) non-returnable → write-off        ││
│  │ Amox AX-2312   │ ( ○ ○ •Destroy) EXPIRED       │ —           │ —            │ —    ││
│  └────────────────┴──────────────────────────────┴─────────────┴──────────────┴───────┘│
│  ┌ Consignment · Ajanta ──────────────┐    Expired (1) → disposal                      │
│  │ 1 lot · expected credit ~₹360      │    [ Route → disposal (SCR-30) ]               │
│  └────────────────────────────────────┘    [ Build consignment → dispatch (SCR-29) ]  │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: fate is a 3-way segmented control per lot card; consignment/disposal actions pin to bottom.
**Interaction notes.** The **fate sort is human**; the reach-behind (sell last days to a trusting customer) is honoured. Non-returnable is surfaced honestly, not buried.
**State variants.** *Return* · *sell-last-days* · *destroy* · *window closed (visible loss)* · *non-returnable (write-off)*.

---

#### SCR‑29 · Return dispatch & CN recovery  — *"Send the return and chase it to money."*  (W6 · WF‑21)

**Purpose.** Dispatch the consignment; track the CN chase **promise → money**; carry a distributor dispute over count/condition (not conceded); net the payable in W5.
**Primary user goal.** Dispatched + CN tracked → seeds W5.
**Information hierarchy.** Primary: the consignment + **CN chase state**. Secondary: expected vs credited. Audit: consignment + CN lifecycle.
**Sections.** Dispatch card + the same **promise→money** chase strip as SCR‑22 (P6 reused).
**Timeline.** CN lifecycle strip.
**Status indicators.** «dispatched» → «CN promised» → «issued» → «applied (W5)»; a «disputed — carried» flag; «never landed — resurfaced».
**Quick actions.** `[Dispatch]`, `[Accept/dispute CN]`, `[View in Payments ›]`.
**Warnings.** A disputed count/condition is **chased, not conceded**; a CN that never lands is **resurfaced before payment**.
**Audit trail.** Consignment + CN lifecycle.
**Navigation rules.** From SCR‑28; carries to W5 (SCR‑36) where the CN nets the payable.
**Relationships.** Feeds SCR‑36; mirrors SCR‑22 (shared chase pattern P6).

```
… shell · Expiry ▸ dispatch …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Return dispatch — Ajanta consignment RC-114                                           │
│  1 lot Pan-D · expected credit ₹360                                                    │
│  ┌ chase: promise → money ────────────────────────────────────────────────────────┐  │
│  │ ● dispatched 20 Jul → ○ CN promised → ○ CN issued → ○ applied to Ajanta (W5)     │  │
│  └──────────────────────────────────────────────────────────────────────────────────┘ │
│  ⚠ if Ajanta disputes count/condition, it's carried and chased — not conceded.         │
│                         [ Mark dispatched ]      seeds Payments (SCR-36) ›             │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: dispatch card + chase strip stack; CN actions are bottom buttons.
**Interaction notes.** A return is **a disputed negotiation, not money yet** — the chase makes that visible and holds it to settlement.
**State variants.** *Dispatched* · *CN issued* · *disputed (carried)* · *never lands (resurfaced)*.

---

#### SCR‑30 · Expired disposal  — *"Destroy the truly expired — provably, kept separate."*  (W6/W9 · WF‑37)

**Purpose.** Track expired stock as **provably segregated**, then disposed, recording the destruction; prevent expired among saleable stock and expired returning to the shelf.
**Primary user goal.** Expired provably disposed → the lot is closed; readiness stays green.
**Information hierarchy.** Primary: the **segregation state** + disposal confirmation. Audit: the disposal record (producible for inspection, INV‑5, CON‑9).
**Sections.** A segregation bin list → a disposal confirm with record.
**Lists.** Segregated expired lots awaiting disposal.
**Status indicators.** «segregated ✓ (out of saleable)» · «disposed ✓ (recorded)».
**Quick actions.** `[Confirm disposal]` (records destruction).
**Warnings.** Expired mistakenly saleable is **blocked** (⛔); the disposal record is producible for inspection.
**Audit trail.** The disposal record.
**Navigation rules.** From SCR‑28; closes the lot; feeds W9 readiness.
**Relationships.** Terminal for a lot; feeds SCR‑38 readiness.

```
… shell · Expiry ▸ disposal …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Expired-stock disposal                                                                │
│  ┌ segregated (out of saleable) ─────────────────────────────────────────────────────┐│
│  │ ✓ Amox AX-2312 · 3 strips · expired 11/25 · in disposal bin                        ││
│  └────────────────────────────────────────────────────────────────────────────────────┘│
│  ⛔ expired can never re-enter saleable stock.                                          │
│  Disposal method ▾ manufacturer take-back / authorised disposal                        │
│                              [ Confirm disposal — record destruction ]                 │
│  a producible disposal record is created for inspection.                               │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: segregated list + confirm button stacked; method picker inline.
**Interaction notes.** Segregation is **enforced**; disposal is **recorded** and producible. Terminal and honest.
**State variants.** *Segregated (awaiting)* · *disposed (recorded)*.

---

### Group G · Customers & Udhar  (W7)

#### SCR‑31 · Customers / receivables  — *"Who owes me, can they pay, how do I ask with dignity?"*  (W7 · WF‑32)

**Purpose.** Turn the legally-void shadow notebook into a proper, reconciled receivable — balances and ageing visible, reminders that preserve face, forgiveness a conscious choice — without stripping the humanity.
**Primary user goal.** Captured / tracked / reminded with dignity, or forgiven.
**Information hierarchy.** Primary: **who owes, how much, how old** (the receivable view). Secondary: ageing/movement. Supporting: family history (to inform, never decide). Historical: settlement pattern. Audit: Credit Entries ↔ Sales.
**Sections.** A receivables ledger list; a festival-season context strip; per-person → SCR‑32.
**Lists.** Debtors (person · balance · oldest · last movement).
**Tables.** Ageing buckets (0–30 / 31–60 / 60+).
**Filters.** *ageing bucket · thinning-kindness signal · festival-settle season*.
**Search.** Find a customer.
**Status indicators.** ageing pill · «reminder sent» · «forgiven (recorded)».
**Quick actions.** `[Remind — private ›]`, `[Open account ›]` (→ SCR‑32).
**Warnings.** **A debt is never announced** to bystanders (privacy is structural); reminders are **timed, private, dignity-preserving**; no auto-refuse by score.
**Audit trail.** Credit Entries ↔ Sales.
**Navigation rules.** Balance surfaces at the counter with the person (SCR‑07); opens SCR‑32.
**Relationships.** Ties every credit to a billed Sale (W2); feeds W10 reconciliation (udhar stream).

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Customers · receivables (udhar)    filter ▾ ageing · festival     │
│  PEOPLE & MONEY   ├──────────────────────────────────────────────────────────────────┤
│ ● Customers       │  ┌ person ─────────┬ balance ┬ oldest ┬ last ────────────────────┐│
│   Deliveries      │  │ Anjali Gupta    │ ₹1,240  │ 16 d   │ paid ₹500 (5 Jul)   › open││
│   Payments        │  │ Iqbal Khan      │ ₹3,050  │ 47 d ⚠ │ —           remind private›││
│                   │  │ Verma ji        │ ₹640    │ 8 d    │ regular              › open││
│                   │  └─────────────────┴─────────┴────────┴───────────────────────────┘│
│                   │  ageing  0–30 ₹1,880 · 31–60 ₹3,050 · 60+ ₹0                       │
│                   │  reminders are private — a debt is never shown to the queue.        │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: debtor rows become cards; ageing summary is a top strip; *remind* is a per-card private action.
**Interaction notes.** History **informs, never decides**; extend/remind/forgive are `[HUMAN-ONLY]`. A reminder is composed to **preserve face** and sent privately.
**State variants.** *Current* · *ageing (gentle flag)* · *reminder sent* · *forgiven* · *festival-settle season*.

---

#### SCR‑32 · Customer / credit account  — *"This person's whole standing, with dignity."*  (W7 · WF‑32)

**Purpose.** The account view: balance, the underlying Sales (every credit ties to a proper billed Sale), reminder/settlement history — and the humane decisions (extend / remind / forgive).
**Primary user goal.** Understand standing and act humanely; capture a new credit as a proper Sale.
**Information hierarchy.** Primary: **balance + creditworthiness context** (for the extend decision). Secondary: ageing, movement. Supporting: family history. Historical: the relationship across years (O4).
**Sections.** Account header (balance · ageing) → entries timeline → actions.
**Timeline.** Credit entries (each links to its Sale) and settlements, chronological.
**Context drawer.** Each entry pivots to its **underlying Sale** (O11); the person's patient link (O3) only if they are the patient (never silently, CON‑1).
**Status indicators.** ageing · «scheduled-on-credit → register enforced».
**Quick actions.** `[Capture credit as Sale]`, `[Settle]`, `[Remind — private]`, `[Forgive — record]`.
**Warnings.** A **scheduled item on credit still needs its register** (⛔); a stranger's request surfaces the judgement (no history), never auto-refused.
**Audit trail.** Credit Entries ↔ their Sales; forgiveness recorded.
**Navigation rules.** Reached from SCR‑31 or from the counter person-panel; entries pivot to Sales.
**Relationships.** Bound to W2 Sales; feeds W10.

```
… shell · Customers ▸ account …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Iqbal Khan — credit account            balance ₹3,050 · oldest 47 days ⚠             │
│  ┌ entries (each = a billed Sale) ──────────────────────────────────────────────────┐ │
│  │ ● 3 Jun  Sale #S-611  ₹1,200 (Amoxicillin — scheduled ✓ register made)  ⇄ sale   │ │
│  │ ● 20 Jun Sale #S-702  ₹1,850                                             ⇄ sale   │ │
│  │ ○ 5 Jul  settlement  −₹0                                                          │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  creditworthiness context: 3-yr regular, seasonal earner (informs — never a score).    │
│      [ Settle ]   [ Remind — private ]   [ Forgive — record ]   [ + Credit as Sale ]  │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: header + timeline stack; each entry taps through to its Sale.
**Interaction notes.** Credit **is** the same billed Sale (never a separate book). Forgiveness is **private and recorded**. Scheduled-on-credit never escapes the register.
**State variants.** *Regular* · *ageing* · *scheduled-on-credit (register enforced)* · *stranger (judgement surfaced)* · *forgiven*.

---

### Group H · Home Delivery  (W8 — the counter turned inside out)

#### SCR‑33 · Deliveries workspace  — *"Right medicine, right hands, blind, and get paid."*  (W8 · WF‑34)

**Purpose.** Perform the counter's duties at a distance, through other hands, blind — a **separate resumable queue** beside the counter; nothing lives in the boy's head.
**Primary user goal.** A verified, packed, tracked, settled delivery — to the right hand.
**Information hierarchy.** Primary: per delivery — **verification state · recipient rule · cold-chain · settlement**. Secondary: counsel to travel, proxy briefing. Historical: this patient's delivery pattern.
**Sections.** The delivery queue (mirrors SCR‑13's park-switch-resume, P5): to-verify · packing · out · handed-over.
**Lists.** Deliveries by stage (person · items · scheduled? · cold? · settlement).
**Filters.** *to verify · cold · scheduled · out for delivery · unsettled*.
**Status indicators.** «blind — verify» · «❄ cold» · «❗scheduled» · «⚠ unsettled cash».
**Quick actions.** `[+ New from phone/photo]`, `[Verify ›]` (→ SCR‑34), `[Pack]`, `[Track]`, `[Reconcile cash]`.
**Warnings.** A **scheduled item on voice alone is refused** (⛔); deliveries stacking get a separate queue (never the counter's memory).
**Audit trail.** Delivery + register + handover + settlement.
**Persistent elements.** Global Frame; the queue coexists with the counter.
**Navigation rules.** New from a phone thread (SCR‑13); each delivery → SCR‑34.
**Relationships.** Consumes W2 phone/photo orders; feeds W10 (settlement), W9 (cold-chain handover).

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Deliveries · today's queue        [ + New from phone/photo ]      │
│  PEOPLE & MONEY   │  filter ▾ to verify · cold · scheduled · unsettled                 │
│ ● Deliveries      ├──────────────────────────────────────────────────────────────────┤
│                   │  TO VERIFY (blind)                                                 │
│                   │   ● Anjali Gupta · 5 items · ⚠ 2 short · ❗1 scheduled  [ Verify › ]│
│                   │  PACKING                                                           │
│                   │   ❄ Mr. Rao · insulin · conditioned pack · recipient = patient    │
│                   │  OUT FOR DELIVERY                                                  │
│                   │   🚴 Sharma ji · 3 items · by 6 PM · ₹420 to collect              │
│                   │  HANDED OVER                                                       │
│                   │   ✓ Verma ji · handover confirmed · settled ₹300                  │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: stages become swipeable columns or a stacked accordion; the "to verify" stage is expanded first.
**Interaction notes.** Delivery is **its own queue** beside the counter (P5). The counsel & recipient rules **travel with the bag**, not the boy's head. Cash is reconciled **to the delivery**.
**State variants.** *To verify* · *packing (cold)* · *out* · *handed over* · *scheduled-by-voice (refused)* · *stacking (separate queue)*.

---

#### SCR‑34 · Delivery detail & handover  — *"Verified blind, into the correct hand, counselled, settled."*  (W8 · WF‑34)

**Purpose.** Doubly verify the blind order (repeat name · confirm strength · box photo) **before commit**; set the cold-chain requirement, recipient rule, expected settlement; carry the proxy briefing and counsel; confirm handover; reconcile doorstep cash.
**Primary user goal.** Verified + delivered to the right hand + counselled + settled.
**Information hierarchy.** Primary: **double verification + recipient identity + cold-chain**. Secondary: counsel, settlement. Supporting: proxy briefing. Audit: Delivery + register + handover.
**Sections.** ① Blind verification. ② Packing (cold/scheduled). ③ Proxy briefing + counsel. ④ Handover + settlement.
**Status indicators.** «verify: name ✓ strength ✓ box-photo ✓» · «recipient: patient's own hand» · «❄ refrigerate at once» · «❗register at distance».
**Quick actions.** `[Verify blind]`, `[Pack + brief]`, `[Confirm handover]`, `[Reconcile cash]`.
**Warnings.** A scheduled item by voice alone → **refused** (⛔); a proxy who cannot reach the patient → **do not leave with a neighbour**; a night emergency → triage toward the doctor/hospital.
**Audit trail.** Delivery + register (if scheduled) + handover + settlement.
**Navigation rules.** From SCR‑33; scheduled → register (SCR‑09 logic at distance); cold → SCR‑40 defensibility.
**Relationships.** Feeds W10, W9.

```
… shell · Deliveries ▸ detail …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Delivery — Anjali Gupta (for Ravi)                                                    │
│  ① VERIFY BLIND (before commit)  repeat name ✓ · confirm strength ✓ · box photo 📷 ✓  │
│  ② PACK   ❗1 scheduled → register + retained Rx travel at distance                    │
│           ❄ 0 cold this trip                                                           │
│  ③ BRIEF  proxy: flat 3B · collect ₹420 · counsel: "after food, finish course"        │
│           recipient rule: PATIENT'S OWN HAND — do not leave with a neighbour           │
│  ④ HANDOVER  ○ awaiting confirmation      SETTLE ▾ cash ₹420 (reconcile to delivery)  │
│                                    [ Send out ]     [ Confirm handover & settle ]     │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: four numbered steps as an accordion; the box-photo capture is camera-first; handover confirm is a big target.
**Interaction notes.** Verification is **doubled and `[HUMAN-ONLY]`**; the AI parses voice/photo as a **proposal** the human verifies. The recipient rule is enforced socially by making it visible with the bag.
**State variants.** *Verified* · *scheduled (register at distance)* · *cold (conditioned + track)* · *night emergency (triage)* · *proxy can't reach patient (do not leave)* · *unsettled (resurfaced)*.

---

### Group I · Paying the Distributors  (W5)

#### SCR‑35 · Payments / payables calendar  — *"Who's due now — pay on time, nothing pending forgotten."*  (W5 · WF‑17)

**Purpose.** Surface the payables calendar (who's due when, how much) so a due date is never missed and the rolling AP ledger no longer lives in his head.
**Primary user goal.** See who's due and open the true-net account to pay.
**Information hierarchy.** Primary: **due date + true net** per distributor. Secondary: CN chases still outstanding (bias to chase before paying). Supporting: recent orders/receipts. Audit: the payment record.
**Sections.** A due-date-ordered calendar list; a CN-pending strip.
**Lists.** Distributors due (name · due-in · true net · pending CN?).
**Filters.** *due this week · overdue · has pending CN*.
**Status indicators.** «due in 2 days» · «⚠ CN unchased» · «overdue».
**Quick actions.** `[Open account ›]` (→ SCR‑36), `[Chase CN ›]`.
**Warnings.** A CN that never landed is surfaced **before** payment (P6).
**Audit trail.** *— payment recorded in* SCR‑36.
**Navigation rules.** Opens SCR‑36; CN chases pivot to their origin (W3/W6) and return.
**Relationships.** Fed by W3/W6 CN chases; feeds SCR‑36; seeds W10.

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Payments · payables calendar     filter ▾ this week · pending CN  │
│  PEOPLE & MONEY   ├──────────────────────────────────────────────────────────────────┤
│   Customers       │  ┌ distributor ──────┬ due ─────┬ true net ┬ pending ────────────┐│
│   Deliveries      │  │ Ajanta            │ in 2 days│ ₹42,000  │ ⚠ 1 CN unchased ₹360││
│ ● Payments        │  │ Kynoch            │ in 5 days│ ₹18,400  │ —                   ││
│                   │  │ Zydus             │ overdue ⚠│ ₹6,100   │ —                   ││
│                   │  └───────────────────┴──────────┴──────────┴──────────────────────┘│
│                   │  chase a pending CN before you pay — it nets the payable.           │
│                   │                                             [ Open Ajanta account › ]│
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: due rows as cards ordered by urgency; pending-CN flag prominent.
**Interaction notes.** The **calendar is computed**, not remembered. True net already reflects CNs/returns/schemes (fully decomposed in SCR‑36).
**State variants.** *Due soon* · *overdue* · *pending CN (chase first)*.

---

#### SCR‑36 · Distributor account (six-in-one)  — *"How much do I really owe — everything on one surface."*  (W5 · WF‑17)  ★ context-preservation exemplar

**Purpose.** The brief's exemplar: while viewing a distributor payment, the pharmacist immediately understands **outstanding invoices · credit terms · returned stock · pending schemes · recent orders · payment history** — **without opening five pages**. Pending CNs surface to chase before paying; payment closes the payable at true net.
**Primary user goal.** *"Settled at true net, on time, nothing pending forgotten."*
**Information hierarchy.** Primary: **due date + true net + its decomposition**. Secondary: the six components. Supporting: recent orders/receipts. Historical: payment history. Audit: the payment + reconciled payable.
**Sections.** A single surface with **six co-visible panels** around a central true-net figure. Each panel is a pivot to its origin that **overlays and returns** (never a page change).
**Cards.** The true-net card (invoices − pending CNs − disputed returns + scheme adj).
**Tables.** Outstanding invoices; payment history.
**Lists.** Pending CNs; in-flight returns; pending schemes; recent orders.
**Timeline.** Payment history strip.
**Context drawer.** Any component → its origin: invoice → W3 Goods Receipt; return → W6 consignment; scheme → W4 — all overlay and return (P2).
**Status indicators.** «CN pending — chase» · «return disputed — net, not full» · «scheme adj applied».
**Quick actions.** `[Chase CN]`, `[Pay true net]`, `[Pivot: invoice / return / scheme ⇄]`.
**Warnings.** A disputed return → **pay net of it, not in full**; a CN that never landed → chase first (P6).
**Audit trail.** The payment + reconciled payable.
**Navigation rules.** **The exemplar of L‑2**: six pages become one canvas; every pivot overlays and returns. A wrong payment is corrected by a **linked entry**, never silent.
**Relationships.** Cross-links to W3, W6, W4; seeds W10, W9.

```
… shell · Payments ▸ Ajanta account …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Ajanta Distributors            due in 2 days           TRUE NET  ₹42,000              │
│  net = invoices ₹44,510  − CNs ₹1,150  − disputed returns ₹1,000  − scheme adj ₹360    │
│  ┌ ① OUTSTANDING INVOICES ─────────┐  ┌ ② CREDIT TERMS ───────────────────────────┐  │
│  │ AJ-5567 ₹8,300  ⇄ goods receipt │  │ 30-day · 2% early-settle · ₹10k free frt  │  │
│  │ AJ-5501 ₹36,210 ⇄ goods receipt │  └────────────────────────────────────────────┘  │
│  └─────────────────────────────────┘  ┌ ③ RETURNED STOCK (in-flight) ─────────────┐  │
│  ┌ ④ PENDING SCHEMES ──────────────┐  │ RC-114 Pan-D ₹360 ⇄  · dispute ₹1,000 ⚠   │  │
│  │ 10+1 Pan-D adj ₹360 ⇄ order     │  └────────────────────────────────────────────┘  │
│  └─────────────────────────────────┘  ┌ ⑤ PENDING CREDIT NOTES ───────────────────┐  │
│  ┌ ⑥ RECENT ORDERS / PAYMENTS ─────┐  │ ⚠ CN ₹1,150 promised, not issued — chase  │  │
│  │ PO-2231 · pay 5 Jul ₹31,000 ✓   │  └────────────────────────────────────────────┘  │
│  └─────────────────────────────────┘        [ Chase CN ]     [ Pay true net ₹42,000 ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
   six components, one surface — no page-hopping. every ⇄ overlays and returns.
```

**Responsive behaviour.** Tablet: the true-net card pins to top; the six panels become a single scrollable priority stack (pending CN + disputed return first, since they change the amount); each panel still pivots in place.
**Interaction notes.** This is the **canonical L‑2 layout** — everything the payment decision needs is co-visible; depth is a drawer, never a page. Disputed returns reduce the amount **visibly**; nothing is silently paid in full.
**State variants.** *Clean net* · *pending CN (chase)* · *disputed return (net not full)* · *non-returnable write-off (visible)*.

---

#### SCR‑37 · Monthly settlement  — *"Square each distributor's month at the true net."*  (W5 · WF‑06)

**Purpose.** Reconcile each distributor's net across *invoices − pending CNs − disputed returns + scheme adjustments* in one view; settle per due date.
**Primary user goal.** Each distributor squared at true net.
**Information hierarchy.** Primary: per-distributor **month-net**. Secondary: pending recoveries. Audit: the settlement reconciliation.
**Sections.** A month grid (distributor · gross · adjustments · net · status); each opens SCR‑36.
**Tables.** The monthly net reconciliation.
**Status indicators.** «squared ✓» · «pending recovery ⚠» · «write-off visible».
**Quick actions.** `[Reconcile]`, `[Settle ›]` (→ SCR‑36).
**Warnings.** A CN pending → chased before settling; a non-returnable write-off → visible.
**Audit trail.** The settlement reconciliation.
**Navigation rules.** Opens per-distributor SCR‑36; a mis-settlement corrected by a linked entry.
**Relationships.** Aggregates the month; feeds W10/W9.

```
… shell · Payments ▸ monthly settlement …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Monthly settlement — July                                                             │
│  ┌ distributor ┬ invoices ┬ − CNs ┬ − disp. returns ┬ + scheme ┬ TRUE NET ┬ status ──┐│
│  │ Ajanta      │ 44,510   │ 1,150 │ 1,000           │ 360      │ 42,000   │ due 2d ⚠ ││
│  │ Kynoch      │ 18,400   │ 0     │ 0               │ 0        │ 18,400   │ due 5d   ││
│  │ Zydus       │ 6,100    │ 0     │ 0               │ 0        │ 6,100    │ overdue⚠ ││
│  └─────────────┴──────────┴───────┴─────────────────┴──────────┴──────────┴───────────┘│
│  one view · no paper archaeology.                          [ Settle a distributor › ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the grid becomes per-distributor net cards; each taps to SCR‑36.
**Interaction notes.** No archaeology — the net is computed across all sources. Disputes and write-offs are visible, never buried.
**State variants.** *Squared* · *pending recovery* · *write-off visible*.

---

### Group J · Compliance & Readiness  (W9 — a state, not a room)

*Reached from the top-bar **🛡 shield**, green by default. Not a place he "goes" — a standing state every other workspace keeps green by leaving its receipt. It opens only to answer the two moments that can end a shop (recall, inspection) and to disposition the cold chain.*

#### SCR‑38 · Compliance & readiness  — *"Can this be questioned — could I prove it today?"*  (W9 · WF‑35 idle)

**Purpose.** One honest view of the convergent surface — registers · invoices · retained prescriptions · cold chain · expiry · stock-vs-record · licence — each provably producible, or its gap explicit and being closed.
**Primary user goal.** *"Provably ready"* — green, or gaps explicit and closing.
**Information hierarchy.** Primary: the **readiness state** + any active recall/excursion. Secondary: the convergent artifacts. Supporting: cold-chain history, audit records. Historical: past inspections/recalls. Audit: *everything* (this workspace **is** the audit lens).
**Sections.** A readiness board of the seven convergent checks; an active-events strip (recall/excursion).
**Cards.** Seven readiness tiles, each ✓ or with an explicit gap + *close it* hop.
**Status indicators.** ✓ green / ⚠ gap (explicit) / ⛔ active event.
**Quick actions.** `[Close gap ›]` (routes to the owning workspace), `[Start inspector mode ›]` (→ SCR‑41).
**Warnings.** A gap is shown **honestly, never papered over** (NN‑5); never a fabricated green (L‑9).
**Audit trail.** The whole surface is the audit lens; each tile is producible.
**Persistent elements.** Global Frame; the shield reflects this state.
**Navigation rules.** Each tile hops to the workspace that made the record and returns; recall → SCR‑39; excursion → SCR‑40; inspector → SCR‑41.
**Relationships.** Fed by every workspace's receipt; hosts WF‑22/23/24/35/36.

```
… shell · 🛡 Readiness (from the shield) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Readiness — 🛡 provably ready (1 gap being closed)                                     │
│  ┌ Registers ─────────┐ ┌ Invoices ─────────┐ ┌ Retained Rx ──────┐ ┌ Cold chain ───┐ │
│  │ ✓ current          │ │ ✓ filed·producible │ │ ✓ producible      │ │ ✓ proven      │ │
│  └────────────────────┘ └───────────────────┘ └───────────────────┘ └───────────────┘ │
│  ┌ Expiry ────────────┐ ┌ Stock vs record ──┐ ┌ Licence ──────────┐                    │
│  │ ✓ segregated       │ │ ⚠ 1 drift open →   │ │ ✓ valid (renew 4mo)│                   │
│  └────────────────────┘ │   close in Audit   │ └───────────────────┘                   │
│                         └───────────────────┘                                          │
│  Active events: none.       [ Inspector visit mode › ]   [ Close the drift → Audit › ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the seven tiles become a single-column checklist; active events pin to top.
**Interaction notes.** Readiness is a **by-product** of doing the work — nothing is built here; it is only surfaced and, where gapped, hopped to its owner. **Honest gaps, never faked.**
**State variants.** *All green* · *gap being closed* · *active recall* (→ SCR‑39) · *active excursion* (→ SCR‑40) · *inspector present* (→ SCR‑41).

---

#### SCR‑39 · Recall handling  — *"A batch is recalled — do I hold it, did I sell it, to whom?"*  (W9 · WF‑24)

**Purpose.** On the named batch, instantly answer **hold / sold / to-whom** from the preserved thread — one hop, complete; withdraw on-hand from saleable; route to return/dispose; identify sold-to buyers for notification.
**Primary user goal.** Held units withdrawn + sold units traced + routed → the recall is answered.
**Information hierarchy.** Primary: **hold / sold / to-whom** for the batch. Secondary: withdrawal + routing. Audit: the recall trace + withdrawal (INV‑20).
**Sections.** A batch-scoped answer (the U2 drawer pre-scoped to recall) + a withdraw/route action zone + a buyer-notification list.
**Timeline.** The lot's life (received → sold → on hand), recall-scoped.
**Status indicators.** «on hand: N — withdraw» · «sold: M to K buyers» · «⚠ thread gap (honest)».
**Quick actions.** `[Withdraw from saleable]`, `[Route → return/dispose ›]` (→ SCR‑29/30), `[Notify buyers]`.
**Warnings.** A batch whose thread was broken is surfaced as an **honest gap, not faked** (NN‑6); loose/severed units are the known recorded exception.
**Audit trail.** The recall trace + withdrawal.
**Navigation rules.** Opens from SCR‑38 or the U2 drawer; routes to W6.
**Relationships.** Uses U2; feeds W6 (return/dispose); the cold-moment trace.

```
… shell · 🛡 Readiness ▸ recall …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  RECALL — batch DL650-2312 (Dolo 650)                the trace comes to you            │
│  ┌ hold ──────────────┐ ┌ sold ─────────────────────┐ ┌ to whom ───────────────────┐  │
│  │ on hand 8 units    │ │ 22 units · 9 customers     │ │ ▾ Sharma ji, Verma ji, …   │  │
│  │ [ Withdraw ] ⛔ non-│ │ (identifiable for notify)  │ │ 1 anonymous ⚠ (honest gap) │  │
│  │  saleable now      │ └───────────────────────────┘ └────────────────────────────┘  │
│  └────────────────────┘                                                                │
│  [ Withdraw 8 → route to return/dispose (SCR-29/30) ]     [ Notify 8 named buyers ]   │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: the three answers stack (hold / sold / to-whom); withdraw is the primary bottom action.
**Interaction notes.** The **trace assembles itself** — nothing reconstructed by hand. A severed thread (anonymous sale) is shown as a **gap**, honestly. This screen is where *"every careful hour"* pays off.
**State variants.** *Clean trace* · *thread gap (honest)* · *withdrawn + routed* · *buyers notified*.

---

#### SCR‑40 · Cold-chain & excursion  — *"Is this cold stock still good — and if not, keep it out of a patient's hand?"*  (W9 · WF‑36)

**Purpose.** Verify integrity from the temperature record; an excursion renders affected stock **non-dispensable regardless of appearance** (Law VII); the disposition (hold non-dispensable / dispose) is the human's, recorded, defensible.
**Primary user goal.** Integrity verified, **or** stock dispositioned non-dispensable → safe.
**Information hierarchy.** Primary: **integrity result + affected stock + dispensability**. Secondary: the temperature trace. Audit: the excursion + disposition (INV‑8).
**Sections.** The integrity verdict + affected-lots list + the human disposition action.
**Timeline.** The temperature trace (out-of-range window highlighted).
**Status indicators.** ✓ intact / ⛔ excursion; per-lot «non-dispensable».
**Quick actions.** `[Hold non-dispensable]`, `[Dispose ›]` (→ SCR‑30), `[View trace]`.
**Warnings.** Appearance **lies** — excursed stock is non-dispensable regardless (⛔); no temperature record → honest *"unknown,"* cautious disposition.
**Audit trail.** The excursion + disposition.
**Navigation rules.** Reached from opening (SCR‑02), receiving (SCR‑21), delivery (SCR‑34); returns to the calling flow; feeds readiness.
**Relationships.** Shared by W1/W3/W8; feeds W9.

```
… shell · 🛡 Readiness ▸ cold-chain (or inline from Open/Receiving) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Cold-chain excursion — 20 Jul 02:10–04:40 (power event)          ⛔ affected stock     │
│  peak 14.2°C · 2h30 out of range        [ view trace ▁▁▃▇▇▅▁ ]                         │
│  ┌ affected lots — NON-DISPENSABLE regardless of appearance (Law VII) ───────────────┐ │
│  │ Insulin glargine INS-2409 · 12 units      Vaccine VX-2405 · 4 units               │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  Disposition (your call, recorded):   [ Hold non-dispensable ]   [ Dispose → SCR-30 ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: verdict + affected lots stack; trace opens full-sheet; disposition buttons pin to bottom.
**Interaction notes.** The **disposition is `[HUMAN-ONLY]`**, then recorded and defensible. The system marks non-dispensable; the human decides hold-vs-dispose. Never dispenses invisibly-dead medicine.
**State variants.** *Intact* · *excursion (disposition)* · *no record (unknown, cautious)* · *borderline (human judges, recorded)*.

---

#### SCR‑41 · Inspector visit mode  — *"Answer the officer from the system, without a scramble."*  (W9 · WF‑35 active)

**Purpose.** Present the readiness state and make every asked artifact **produce itself** from where it was made; show an honest gap with what's being done — never fabricate.
**Primary user goal.** Questions answered from the system → the inspection is met.
**Information hierarchy.** Primary: **the artifact being asked for**, produced on demand. Secondary: the readiness overview. Audit: the inspection record + what was produced (E27).
**Sections.** A calm, large-type **produce-on-demand** surface: a request picker (licence · registers · invoices · prescriptions · cold chain · expiry · stock-vs-record) → the artifact rendered producible.
**Lists.** Askable artifacts as big buttons; the produced artifact below.
**Status indicators.** «produced ✓» · «honest gap — being closed».
**Quick actions.** `[Produce licence]`, `[Produce register]`, `[Produce invoice/Rx]`, `[Explain gap]`.
**Warnings.** A gap is surfaced **honestly**, never papered over (NN‑5).
**Audit trail.** The inspection record + what was produced.
**Navigation rules.** Entered from SCR‑38; each artifact traces to where it was made; a surfaced gap hops to its fix (SCR‑26 etc.).
**Relationships.** Draws on every workspace's receipt; the payoff of *receipt-by-doing*.

```
… shell · 🛡 Readiness ▸ inspector mode (calm, large type) …
┌──────────────────────────────────────────────────────────────────────────────────────┐
│  Inspector visit — produce on demand                        readiness 🛡 ready          │
│  What is being asked?                                                                   │
│   [ Licence ]  [ Scheduled register ]  [ Purchase invoices ]  [ Retained Rx ]          │
│   [ Cold-chain proof ]  [ Expiry/disposal ]  [ Stock vs record ]                       │
│  ┌ produced: Scheduled register (Jul) ───────────────────────────────────────────────┐ │
│  │ 214 entries · complete · each ⇄ its sale + retained Rx · nothing reconstructed     │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  Any gap is shown honestly with what's being done — never fabricated.                  │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: big artifact buttons in a grid; the produced artifact opens full-sheet — easy to turn to the officer.
**Interaction notes.** Everything **traces to where it was made**; no hunting. Honesty is the design — an honest gap beats a fabricated green.
**State variants.** *All producible* · *honest gap (being closed)* · *licence question surfaced*.

---

### Group K · Settings  (SCR‑42)

#### SCR‑42 · Settings  — *"Set up the shop, hardware, and people."*

**Purpose.** The one genuinely module-like surface: store identity, licence details, hardware (scanner/printer/fridge sensor/inverter), and the hands who work here (attribution for cross-hand resume). It is **out of the day's flow** on purpose.
**Primary user goal.** Configure once, rarely returned to; keep licence & hardware honest.
**Information hierarchy.** Primary: store & licence; hardware health. Secondary: people & roles. Supporting: preferences (channels, reminders tone). Audit: config change log.
**Sections.** Store · Licence · Hardware · People & roles · Preferences.
**Lists.** Hardware devices (status); people (role · attribution).
**Status indicators.** licence «valid · renew in 4mo» · device «✓ / ⚠ roll low / ⛔ offline».
**Quick actions.** `[Edit store]`, `[Add person]`, `[Test device]`.
**Warnings.** Licence near expiry surfaces to the Standing Awareness (not buried here).
**Audit trail.** Config change log (who · what · when).
**Navigation rules.** Reached from the rail; not part of any task flow.
**Relationships.** Feeds W9 (licence), DP‑14 hardware, cross-hand attribution (U3).

```
┌───────────────────┬──────────────────────────────────────────────────────────────────┐
│ … nav rail …      │  Settings                                                          │
│                   │  ┌ Store & Licence ─────────────┐ ┌ Hardware ────────────────────┐ │
│ ○ Settings        │  │ Sunrise Medical & General    │ │ Scanner   ✓                  │ │
│                   │  │ DL-20B/21B · renew in 4 mo   │ │ Printer   ⚠ roll low         │ │
│                   │  │ [ Edit ]                     │ │ Fridge sensor ✓ · Inverter ✓ │ │
│                   │  └──────────────────────────────┘ └──────────────────────────────┘ │
│                   │  ┌ People & roles ──────────────┐ ┌ Preferences ─────────────────┐ │
│                   │  │ Priya (owner)  · Ramesh (asst)│ │ Order channels · reminder tone│ │
│                   │  │ [ + Add person ]             │ │ offline sync · read-back      │ │
│                   │  └──────────────────────────────┘ └──────────────────────────────┘ │
└───────────────────┴──────────────────────────────────────────────────────────────────┘
```

**Responsive behaviour.** Tablet: sections stack as an accordion.
**Interaction notes.** Deliberately **outside the flow** — the only place that looks like a module, because config genuinely is one. Hardware health is first-class (the product includes the hardware, DP‑14).
**State variants.** *All healthy* · *device warning* · *licence renewal near* · *person added (attribution)*.

---

## Part 6 · Navigation Relationships

The pharmacist is **never sent** between rooms; each screen surfaces what the next needs. Navigation is therefore mostly **seed-and-carry** (a screen opens another, pre-filled, with the reason attached) and **pivot-in-place** (a drawer overlays and returns). Only the nav rail performs a true "switch of job," and even that parks the current one first.

### 6.1 The day as a route (the happy path)

```mermaid
flowchart LR
  D[SCR-01 Dashboard] -->|▸ Open| O[SCR-02 Open shop]
  O -->|van due| R[SCR-18 Receiving]
  O -->|shutter customer ⧉| C[SCR-07 Counter]
  R --> R2[19 Import] --> R3[20 Verify] --> R4[21 Count] --> R5[23 Label] --> R6[24 Shelve]
  R4 -->|discrepancy| DC[22 CN chase] --> PAY[36 Distributor acct]
  C -->|all day| C
  C -->|scheduled| RG[09 Register]
  C -->|Rx| RX[08 Rx verify]
  C -->|stockout| SO[11 Stockout] --> BL[12 Borrow]
  C -->|credit| UD[32 Credit acct]
  C -->|phone order| DL[33 Deliveries]
  D -->|tired end| ORD[15 Orders] --> R
  D -->|due dates| PAY
  D -->|monthly| EXP[27 Expiry] --> ER[28 Return] --> ED[29 Dispatch] --> PAY
  D -->|▸ Close| CL[03 Close] --> RC[04 Reconcile]
  D -->|▸ Stand back| RV[05/06 Review] --> ORD
  SH[🛡 Readiness] -.recall.-> RCL[39 Recall] -.-> EXP
  SH -.excursion.-> CC[40 Cold-chain] 
  SH -.inspector.-> IN[41 Inspector]
```

### 6.2 Seed-and-carry edges (P1 — the receiving flow opens pre-filled, with the *why*)

| From | Seeds | Into | Carried reason |
|---|---|---|---|
| SCR‑11 Stockout | *"ran out today"* | SCR‑15 Orders (pre-filled line) | the unmet counter need |
| SCR‑05/06 Review | a pattern | SCR‑15 Orders / SCR‑10 care / SCR‑27 Expiry | the read as the reason |
| SCR‑22 Discrepancy | a claim | SCR‑36 Distributor account | net the payable |
| SCR‑29 Return dispatch | a CN | SCR‑36 Distributor account | net the payable |
| SCR‑02 Open | set-asides | SCR‑07 Counter | ready promises |
| SCR‑16 Scheme | free-goods | SCR‑21 Count | verify on arrival |
| SCR‑07 Counter | settlement / register | SCR‑04 Reconcile / SCR‑38 Readiness | the day's streams & duties |
| SCR‑03 Close | parked threads | SCR‑02 Open (tomorrow) | carried-forward state |

### 6.3 Pivot-in-place edges (P2 — overlays and returns, the flow is never lost)

| On screen | Pivot | Drawer/overlay | Returns to |
|---|---|---|---|
| Any strip/lot | ⇄ Where-did-this-come-from | G2 provenance | exact spot |
| SCR‑07 Counter | patient situation / udhar / Rx | O3 / W7 / O5 drawer | the sale |
| SCR‑36 Payments | invoice / return / scheme | W3 / W6 / W4 origin | the payment |
| SCR‑04 Reconcile | a variance | the stream's transactions | the reconciliation |
| SCR‑39 Recall | to-whom | buyer list | the recall answer |
| Any lookup | ⌕ Find-Anything | G1 overlay | the calling task |

### 6.4 Prevent-then-ask gates (P4 — a wall, not a warning)

| Screen | Wall (⛔ prevented at source) | Only-then human judgement |
|---|---|---|
| SCR‑07 | price > MRP (field capped) · scheduled billed as general | safe-to-dispense (clinical) |
| SCR‑09 | settle without register · reclassify scheduled | confirm register accuracy |
| SCR‑18 | blind-accept scheduled/cold | accept / reject / exceptions |
| SCR‑21 | shelve wrong batch | count · condition |
| SCR‑14 | re-enter boxless stock | accept the return |
| SCR‑40 | dispense excursed stock (Law VII) | hold vs dispose |
| SCR‑12/34 | untraceable scheduled movement / voice-only scheduled | the trust / triage call |

### 6.5 The rail is the only "job switch"
A nav-rail click **parks the current job** (P5, U3) and opens the chosen one; the ⧉ Parked chip lets him return to the exact step. There is **no back-button maze** because there is almost no forward-navigation — depth is drawers, breadth is the rail, and the rail remembers.

---

## Part 7 · Interaction Notes (cross-cutting, rendered once, reused everywhere)

A UI designer renders each of the following **once** and reuses it on every screen that needs it (mirrors UX Flow Library §2 patterns P1–P8 and the eight primitives).

### 7.1 The consequence-ranked reveal (L‑1, DP‑2)
Every screen's **first read** is its most consequential fact, top-left. Cards and lists are ordered *safety → compliance → money → convenience*. Secondary facts are present but visually quieter; expert facts (L2/L3) are **pulled**, never pushed onto a novice or a rush.

### 7.2 The proposal with a visible override (L‑3, P3, DP‑11)
A `[RECOMMEND]` is drawn as a **filled default** (the first-expiry batch, the supplier, the line mapping, the placement) with a **‹override›** always beside it. Overriding is one action and is **logged** (optionally with a reason). Nothing safety/money/clinical is pre-committed — those sit unfilled until the human acts.

### 7.3 The block-with-reason (L‑4, P4, DP‑10)
A wrong action is a **disabled control with its reason inline** — the price field caps at MRP; the settle button is locked while the register is incomplete; the shelve step won't accept a mismatched batch. There is **no dismissible warning after the fact**; the error simply cannot be made.

### 7.4 The park affordance & resume tray (L‑5, P5, U3)
Every workspace carries a **⧉ Park** and inherits the **⧉ Parked (n)** chip. A parked card shows *what · whose · where-it-stopped · what's-verified*. A **safety step parked mid-way stays visibly incomplete** and blocks downstream finalise. Cross-hand resume stamps the new hand (attribution).

### 7.5 The record-is-the-task control (L‑6, DP‑17)
The control that **completes** a task is the control that **produces** its record — settle *is* the bill/receipt; confirm-register *is* the statutory entry; confirm-disposal *is* the destruction record. There is never a separate "file it" screen; audit is a by-product.

### 7.6 Silence & calm (L‑7, DP‑3, UX‑8)
When nothing is wrong, the surface is calm: no red, no count badges, no modal. The Standing Awareness shows only **lit** rows; a clean shop shows an empty, calm ribbon. Alerts earn their pixels by consequence.

### 7.7 One surface, two speeds (L‑8, DP‑5/12)
The **mechanical** is fast and reachable (identify, price, print — big targets, scan-first); the **safety step** holds a deliberate pause in its own zone and is never auto-advanced. There is **no "fast mode"** that strips safety; the un-careful shortcut is designed out.

### 7.8 Honest uncertainty (L‑9, NN‑5, UX‑10)
Uncertainty is drawn as *"unknown"* / *"physical check"* / *"gap — being closed"* — never a fabricated number or a false green. The **shelf outranks the screen**; a suspected false zero prompts a check, never asserts "not available."

### 7.9 The four reusable layout families
1. **Task spine** (SCR‑07, 34) — a numbered vertical flow where each step reveals the next; a right-hand context panel carries the person/situation.
2. **Reconcile table** (SCR‑04, 20, 26, 36, 37) — expected-vs-actual with only exceptions foregrounded and a decompose-in-place drawer.
3. **Claim/chase tracker** (SCR‑22, 29) — a promise→money horizontal strip, reused identically for receiving and expiry CNs.
4. **Guided checklist** (SCR‑02, 03, 38) — fixed-order steps with a gate that blocks completion over a red.

### 7.10 The three overlays (G1/G2/G3)
Find (⌕), Provenance (⇄), and Park (⧉) are **global**, invoked from inside any screen, always overlaying and returning. They are the reason the pharmacist never has to "go to a module" to look something up, trace a strip, or set a task aside.

---

## Part 8 · Design Rationale

*Why this visual language, and how each choice discharges a frozen principle rather than a taste.*

**Why a left job-rail, not a module menu.** The rail names **jobs in day-order** (Dashboard → Billing → Buy & Stock → People & Money) because the pharmacist thinks in tasks, never in filing cabinets (DP‑1, IA §1.1). The consequence **dots** turn the rail into a glance-able Standing Awareness so he reads his whole day without opening anything (DP‑4). Modules (*Inventory*, *AP ledger*) appear **only** in Settings, the one place config genuinely is a module.

**Why the Counter is one screen with nine faces.** W2 holds eight workflows because the person in front of him — not the software — decides what the task becomes. Morphing one spine (identify → clear → batch → counsel → record → settle) by request-type means he **never "switches to Returns" or "opens Billing"** (IA W2); returns, credit, scheduled register, chronic care, stockout, borrow all happen *in* the counter (context switches → 0).

**Why the six-in-one payment surface (SCR‑36).** The brief's own exemplar: five pages become one canvas so the payment decision has everything co-visible, with each component a pivot that overlays and returns (DP‑6, L‑2). This is the clearest place the wireframe *shows* context preservation rather than claiming it.

**Why prevention is drawn as a wall, not a warning.** Over-MRP, register-skip, wrong-batch shelving, boxless re-entry, excursed dispensing — each is a **disabled control with its reason**, because confirmation is reserved for *judgement*, never for catching the system's own error (DP‑10, NN‑4/5). A pharmacist under queue pressure cannot make the dangerous move even if he tries.

**Why the record is never a separate screen.** The bill *is* the receipt; confirm-register *is* the statutory entry; confirm-disposal *is* the destruction record. Making the completing control the recording control means the defensible trail is a **by-product**, so inspection (SCR‑41) and recall (SCR‑39) *produce themselves* — the payoff of receipt-by-doing (DP‑17, PB‑3).

**Why calm is a feature.** Silence when nothing is wrong (empty ribbon, quiet dots, no badges) protects the scarcest resource — his attention — so the rare alert that *does* fire is believed (DP‑3, PB‑18). The excursion state is the one exception allowed to pull focus, because it is the day's highest consequence (Law VII).

**Why one surface serves expert and novice.** Speed is handed to the mechanical (scan, price, print) and **withheld** from the safety steps (register, verification), which hold a deliberate pause. There is no "fast mode" that strips safety, so a rushed hand and a careful hand run the *same* safe path (DP‑5/12).

**Why uncertainty is drawn honestly.** *"Unknown," "physical check," "gap — being closed"* appear instead of fabricated confidence, because a confidently-wrong number is more dangerous than an honest blank, and the shelf outranks the screen (NN‑5, PB‑6). This also makes the inspector surface trustworthy: an honest gap beats a faked green.

**Why dignity is structural.** A debt never appears to the queue; reminders are private; a name is never fabricated to complete a field; a lapsed patient is surfaced sensitively. These are **layout constraints** (what is co-visible, what is never co-visible), not copy choices (PB‑22, Law X, CON‑1/2).

**Why the tablet is the primary device.** The counter is served on a hand-held tablet; the responsive rules (scan-first identify, bottom action bars for settle/handover, the person-panel as a collapsible sheet, the rail as a bottom job-bar) assume the pharmacist is standing, one-handed, interrupted — not seated at a desktop (DP‑14, Part 7 of the IA).

---

## Part 9 · Consistency Checklist

Every wireframe in Part 5 was drawn to answer *yes* to each applicable check. This is the gate for any **new** screen a designer adds later — it verifies that form was added **without** adding or removing behaviour (it operationalises the UX Flow Library §5 validation checklist for the drawing layer).

**Frame & navigation**
- [ ] Does the screen live inside the **Global Frame** (rail · identity bar · shield · Find · Parked chip)?
- [ ] Is it reached from a **job/intention** (rail, seed-and-carry, or an overlay) — never a bare module menu?
- [ ] Is the **next action visible** on the screen, so the pharmacist never asks "where now?"

**Consequence & disclosure**
- [ ] Is the **most consequential fact top-left of first read** (safety → compliance → money → convenience)?
- [ ] Is depth a **drawer that overlays and returns**, never a new page (context preserved)?
- [ ] Is the calm state genuinely **calm** — no red/badges/modal when nothing is wrong?

**Decision & automation boundary**
- [ ] Is every proposal a **filled default with a visible, logged override**?
- [ ] Is clinical/legal judgement left **unfilled for the human** (never pre-committed)?

**Error prevention & safety**
- [ ] Is every wrong action a **disabled control with its reason inline** (not a dismissible warning)?
- [ ] Are the specific walls present where relevant: **over-MRP · register-skip · wrong-batch · boxless re-entry · excursed dispense · fabricated identity · untraceable scheduled movement**?
- [ ] Is uncertainty drawn **honestly** ("unknown / physical check"), never a false green?

**Interruption & recovery**
- [ ] Is a **⧉ Park** affordance present, and does the screen appear in the resume tray with *done-vs-remaining*?
- [ ] Does an **interrupted safety step stay visibly incomplete** and block finalise?
- [ ] Does the screen still function **offline** (no safety/compliance control network-gated)?

**Traceability & record**
- [ ] Is the **completing control the recording control** (no separate "file it")?
- [ ] Is a completed act shown as **reversed/corrected via a linked entry**, never a silent edit?

**Dignity**
- [ ] Is a debt **never co-visible** to bystanders; is a reminder private; is a name never coerced or fabricated?

**Responsiveness**
- [ ] Is a **tablet layout** specified (scan-first, bottom action bar, collapsible context panel, bottom job-bar)?
- [ ] Do **consequence dots and the shield survive** the collapsed rail (consequence never hides)?

**Consistency of language**
- [ ] Does it reuse one of the **four layout families** (task spine · reconcile table · claim tracker · guided checklist) rather than inventing a new one?
- [ ] Do the **marks** (● ○ ✓ ◐ ⚠ ⛔ › ⇄ ⧉ ⌕) mean the same thing they mean everywhere else?

---

## Closing Note

This Wireframe Library converts the frozen **UX Flow Library** into **form** — an application sitemap, a workspace map, a forty-two-screen inventory, detailed ASCII wireframes for every screen (with desktop layout, responsive behaviour, interaction notes, and state variants), the navigation relationships between them, the cross-cutting interaction patterns rendered once, the rationale that ties each layout choice to a frozen principle, and a consistency checklist for every future screen.

**It draws only wireframes.** It names no framework, no colour value, no component library, and no code. It specifies **where information sits, what appears together, what opens as a drawer, what is prevented at the source, and what stays calm** — the placement and visual language, not the pixels or the technology. A visual designer can now apply type, colour, and real iconography, and an engineer can wire the behaviour, **without either inventing or removing a single decision** the frozen artifacts already made.

**Provenance and honesty.** No wireframe library existed before this document; it is derived from the frozen UX Flow Library and Information Architecture, which it conforms to and never contradicts. Every screen renders a workspace, a capability, or the Standing Awareness; every state variant renders a UX‑Flow interaction step; the visual language is taken from the approved reference frame and applied consistently. Nothing was invented.

**The quality bar, restated.** When the pharmacist looks at any of these screens, he should think *"I know exactly where to look"* — without training — and the software should **disappear** beneath the work: *opening the shop, serving the person in front of him, receiving the van, chasing the credit note, paying Gayathri at the true net, closing the day honestly* — never once wondering *"where do I go now?"*

*End of the RxPharma Wireframe Library.*






