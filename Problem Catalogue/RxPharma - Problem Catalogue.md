# RxPharma — Problem Catalogue

**Status:** Canonical and foundational. This is the definitive, evidence-driven catalogue of every meaningful problem an Indian retail pharmacist experiences, as observed in the research. It is **not** a feature list, **not** a backlog, and **not** a solution document. It answers one question — *why RxPharma exists* — and it is the permanent source of truth downstream artifacts must trace back to.
**Discipline:** Extraction, not invention. Every problem is drawn from the ethnographic corpus and reconciled against the frozen design artifacts. **Nothing is invented.** Where a rating (severity, financial impact, priority) is an analyst's judgement rather than a measured figure, the corpus evidence that grounds it is cited, and the estimate is labelled as such.
**Sources of truth (only):** *Living as Pharmacist* (Ch1–23); *Ethnographic Extraction* (Ch1–23); the frozen **Product Philosophy** (PB-1…22, Laws I–X), **Design Principles** (DP-1…20, NN-1…15), **Domain Design** (INV/CON/POL, Contexts A–I), **Workflow Library** (WF-01…37), and **Entity State Machine Library** (E01…E27).

> **Provenance note.** Earlier phases recorded that a *Problem Catalogue* did not yet exist in the workspace. This document **is** that artifact, authored now from the research and the frozen artifacts. It reconciles **to** the frozen artifacts and does not alter them. Every problem carries a traceability chain (Workflow → Domain Entity → Entity State → Research Chapter); nothing exists in isolation.

---

## How this catalogue was built

Each of the 23 chapters was read in its structured extraction form, whose native tags map almost directly onto problem classes: **RT** (repetitive task), **INT** (interruption), **DEC** (decision), **ASM** (hidden assumption), **MEM** (memory burden), **CMP** (compliance burden), **EMO** (emotional burden), **SWF** (software failure), **WF** (invisible workflow). Recurring, distinct problems were consolidated (a problem observed in five chapters is one catalogue entry citing all five, not five entries). The result is **110 problems** across **12 business capabilities**, each specified with 25 fields and a full traceability chain.

### Field definitions (25 per problem)

`Problem ID` · `Short Name` · `Category` · `Detailed Description` · `Observed Evidence` · `Frequency` · `Severity` · `Time Lost` · `Financial Impact` · `Compliance Risk` · `Stress Level` · `Current Workaround` · `Root Cause` · `Trigger` · `Who Experiences It` · `Affected Workflow` · `Affected Domain Entity` · `Affected State` · `Related Problems` · `Current Software Failure` · `Desired Outcome` · `Success Criteria` · `Future Solution Candidate` · `Priority` · `Research References`.

### Scoring scales (used consistently throughout)

| Dimension | Scale | Meaning |
|---|---|---|
| **Frequency** | Continuous · Daily · Several/day · Weekly · Monthly · Seasonal | How often the problem is encountered. |
| **Severity** | Critical · High · Medium · Low | Consequence of a single bad instance (patient harm, licence, large loss). |
| **Time Lost** | Estimated minutes/day or per-event | Analyst estimate grounded in cited evidence; not a measured figure. |
| **Financial Impact** | Severe · High · Medium · Low | Direct/indirect rupee exposure (lost sales, dead stock, unrecovered credit). |
| **Compliance Risk** | Severe · High · Medium · Low · None | Exposure at inspection / to law (Ch23 convergence). |
| **Stress Level** | Severe · High · Moderate · Low | Cognitive/emotional load carried (EMO evidence). |
| **Priority** | P1 (must) · P2 (should) · P3 (later) | Composite of the above, weighted to safety + compliance + financial. See ranking method below. |
| **Automation / AI / Robotics potential** | High · Medium · Low · None | Tagged on each `Future Solution Candidate` to feed the opportunity rankings. |

> **Priority method.** `Priority` is a composite, not a single axis. A problem is **P1** if it scores Critical/High on **either** Severity **or** Compliance Risk, **or** is Continuous/Daily **and** High financial impact. **P2** covers High/Medium problems that are important but neither safety- nor licence-critical. **P3** covers genuine-but-bounded problems. The full ordering is given in *Top 100 Problems Ranked by Business Impact* at the end. Ratings are analyst judgements traceable to the cited evidence, **never** measured telemetry (none exists in the corpus).

### Traceability model

Every problem names its chain so nothing floats free:

```
Affected Workflow (WF-xx, frozen Workflow Library)
        ↓
Affected Domain Entity (Exx, frozen Entity State Machine Library)
        ↓
Affected State (a state of that entity)
        ↓
Research Chapter (Ch01–23, the observed source)
```

Where a problem is genuinely cross-cutting (interruption, memory, emotional labour), its "workflow" is the process-level resumption/attention behaviour named in the Workflow Library front matter, and its "entity/state" is the closest affected record; this is stated explicitly rather than forced.

---

## Business capability index

| Capability | Problems | Chapters | Frozen Context |
|---|---|---|---|
| **CAP-A · Procurement & Ordering** | PRB-001…013 | Ch19, 20, 21 | C (Procurement & Supplier Relations) |
| **CAP-B · Receiving, Invoices & Verification** | PRB-014…026 | Ch02, 03, 06, 07, 09 | C / B |
| **CAP-C · Barcode & Labelling** | PRB-027…034 | Ch10 | B / E |
| **CAP-D · Inventory, Shelving & Stockouts** | PRB-035…044 | Ch11, 19 | B (Inventory & Cold-Chain Integrity) |
| **CAP-E · Expiry, Returns & Cold Chain** | PRB-045…056 | Ch02, 03, 06, 08, 14, 22 | B / D (Returns & Value Recovery) |
| **CAP-F · Selling, Billing & Cash** | PRB-057…067 | Ch01, 03, 04, 12, 16 | E (Commerce & Settlement) |
| **CAP-G · Dispensing & Clinical Safety** | PRB-068…081 | Ch01, 04, 13, 14, 15 | A (Dispensing & Clinical Safety) / H |
| **CAP-H · Customer Credit (Udhar)** | PRB-082…087 | Ch17 | F (Customer Credit) |
| **CAP-I · Home Delivery & Fulfilment** | PRB-088…093 | Ch18 | I (Fulfilment Reach) |
| **CAP-J · Compliance & Inspection** | PRB-094…100 | Ch16, 23 | G (Regulatory & Compliance) |
| **CAP-K · Cross-cutting Cognitive & Human Load** | PRB-101…108 | Ch01, 02, 05, 12, 20 | All (field conditions) |
| **CAP-L · Distributor Settlement & Payments** | PRB-109…110 | Ch07, 09 | E (Commerce & Settlement) |

**Analytics appendix (after the catalogue):** Summary statistics · Problem dependency graph · Most expensive problems · Highest compliance risk · Highest cognitive burden · Highest automation potential · Highest AI potential · Highest robotics potential · **Top 100 Problems Ranked by Business Impact.**

---

## CAP-A · Procurement & Ordering
*The nightly, invisible thinking that decides the whole shop — judged only by its failures (Ch20 cross-cut).*

#### PRB-001 · Nightly demand forecasting is an unaided guess
**Category:** Ordering · **Frequency:** Daily · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Per-item order depth must be forecast against wave-like demand, finite shelf space, and finite capital, with no tooling; the most consequential thinking of the day is done last, on aching legs, when least sharp.
**Observed Evidence:** "Forecasting each item's need against space + capital" and "the loneliest, most exhausting thinking of the day … committing borrowed money to guesses that can't all be right" **[Ch20 RT-1, WF-1, EMO]**.
**Time Lost:** ~30–60 min/day · **Financial Impact:** Severe (both stockouts and dead stock originate here) · **Compliance Risk:** Low
**Current Workaround:** Mental selling-rhythm knowledge, item by item, refined over years.
**Root Cause:** No demand model; demand is wave-like and unpredictable while capital/space are fixed. **Trigger:** End-of-day reorder cycle. **Who Experiences It:** Pharmacist/owner.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Draft* → **Ch20**
**Current Software Failure:** No help forecasting wave-like, shifting demand **[Ch20 SWF-2]**.
**Related Problems:** PRB-002, PRB-036 (Stock Map), PRB-041 (false stockouts), PRB-045 (short-dated).
**Desired Outcome:** Forecasts that weigh selling rhythm, replacement speed, shelf life, and capital, proposed for the pharmacist to adjust.
**Success Criteria:** Fewer stockouts *and* less expiry write-off; forecast surfaced, human still decides.
**Future Solution Candidate:** Demand-forecasting decision support (propose, don't dispose). *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch20; PB-17/PB-19; DP-11/DP-12; WF-07; E07.

#### PRB-002 · Corrupted reorder list must be hand-audited by a shelf-walk
**Category:** Ordering · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The computer's reorder list is only as true as its corrupted entries, so the pharmacist walks his own shelves with an order pad, overriding the screen with physical knowledge before ordering.
**Observed Evidence:** "Walking his own shelves with the order pad (screen untrusted)"; "Reorder list only as true as corrupted entries; must be hand-audited" **[Ch20 RT-3, DEC-3, SWF-1]**.
**Time Lost:** ~15–30 min/day · **Financial Impact:** High (ordering against wrong stock seeds stockouts and over-order) · **Compliance Risk:** Medium (seeds the physical/recorded gap an inspection finds)
**Current Workaround:** Manual shelf-walk; trust the shelf over the screen.
**Root Cause:** Recorded stock drifts from physical stock (see PRB-014). **Trigger:** Preparing an order from the reorder list. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E04 Inventory Holding → *recorded ≠ physical* → **Ch20**
**Current Software Failure:** Reorder list must be hand-audited against a truer record in his head **[Ch20 SWF-1, WF-4]**.
**Related Problems:** PRB-014, PRB-036, PRB-041, PRB-096.
**Desired Outcome:** A reorder list trustworthy enough to act on, with drift surfaced not hidden.
**Success Criteria:** Reorder suggestions the pharmacist can trust after a spot-check, not a full re-audit.
**Future Solution Candidate:** Continuously reconciled inventory feeding reorder (DP-4/DP-10). *[Automation: High · AI: Medium · Robotics: Low]*
**Research References:** Ch20; PB-4/PB-6; DP-6/DP-10; NN-4; WF-07; E04.

#### PRB-003 · Per-item supplier selection across five folded variables
**Category:** Distributor Management · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** For each item the pharmacist chooses a supplier by weighing rate, delivery speed, scheme, credit terms, and reliability simultaneously — a five-variable optimisation done in the head with no comparison view.
**Observed Evidence:** "Choosing a supplier per item across five variables"; "No view of thresholds/rate/scheme trade-offs across suppliers" **[Ch20 RT-2, WF-2, SWF-4]**.
**Time Lost:** ~10–20 min/day · **Financial Impact:** High (margin depends on it) · **Compliance Risk:** Low (must be licensed distributors)
**Current Workaround:** Mental supplier profiles built over years.
**Root Cause:** No system model of supplier terms/performance. **Trigger:** Deciding where to place each line. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E06 Distributor → *active/terms* → **Ch20**
**Current Software Failure:** No cross-supplier trade-off view **[Ch20 SWF-4]**.
**Related Problems:** PRB-004, PRB-009, PRB-109 (payment calendar).
**Desired Outcome:** A per-item supplier comparison on the five variables, kept current.
**Success Criteria:** Supplier choice made with a comparison in seconds, not from memory alone.
**Future Solution Candidate:** Supplier-scorecard decision support. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch20; DP-11; WF-07; E06.

#### PRB-004 · Order-threshold puzzle to make each van arrive full
**Category:** Ordering · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Needs must be distributed across suppliers so each clears its minimum-order threshold cheaply overall — sometimes buying an item from a costlier supplier to unlock free delivery on a larger basket.
**Observed Evidence:** "Distributing needs to clear each supplier's order threshold"; "Buy an item from a costlier supplier to clear a threshold cheaply overall" **[Ch20 RT-5, DEC-2, WF-3]**.
**Time Lost:** ~10 min/day · **Financial Impact:** Medium · **Compliance Risk:** Low
**Current Workaround:** Mental threshold arithmetic under end-of-day fatigue.
**Root Cause:** Supplier minimums vs a single consolidated need. **Trigger:** Splitting the order across suppliers. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Draft (per distributor)* → **Ch20**
**Current Software Failure:** No optimisation of thresholds vs rate/scheme **[Ch20 SWF-4]**.
**Related Problems:** PRB-003, PRB-009.
**Desired Outcome:** Basket optimisation that hits thresholds at least total landed cost.
**Success Criteria:** Split suggested automatically; pharmacist overrides as needed.
**Future Solution Candidate:** Order-allocation optimiser. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch20; DP-12; WF-07; E07.

#### PRB-005 · One order plan, four incompatible ordering channels
**Category:** Distributor Management · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** A single plan must be re-expressed into each supplier's channel — app, phone, or paper — unified only by the pharmacist, multiplying effort and error surface.
**Observed Evidence:** "Translating one plan into each supplier's channel (app/phone/paper)"; "Four suppliers = four ordering channels, unified only by him" **[Ch20 RT-6, SWF-3]**.
**Time Lost:** ~10–15 min/day · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Manual re-entry into each channel.
**Root Cause:** No integration across heterogeneous distributor systems. **Trigger:** Submitting orders. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Placed* → **Ch20**
**Current Software Failure:** Channels unified only by him **[Ch20 SWF-3]**.
**Related Problems:** PRB-006, PRB-019 (invoice archaeology mirror).
**Desired Outcome:** One plan dispatched to each supplier through their channel with minimal re-entry.
**Success Criteria:** Single order composed once, routed per supplier.
**Future Solution Candidate:** Multi-distributor ordering hub / integrations. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch20; DP-20; WF-07; E07.

#### PRB-006 · Ordering app logs him out mid-order
**Category:** Ordering · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The distributor app logs the pharmacist out mid-order, and connectivity is fragile, so a nearly-complete order can be lost at the tired end of the day.
**Observed Evidence:** "The app logging him out mid-order" **[Ch20 INT-1]**; mirrored by portal logout/weak-signal in invoicing **[Ch07 INT-2, SWF-3]**.
**Time Lost:** ~5–15 min/event · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Restart and re-key the order.
**Root Cause:** Session/connectivity fragility with no local draft. **Trigger:** Timeout or weak signal during ordering. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Draft (lost)* → **Ch20**
**Current Software Failure:** No preserved draft across a logout **[Ch20 INT-1]**.
**Related Problems:** PRB-021, PRB-101 (no saved draft), PRB-102 (lost place).
**Desired Outcome:** Order drafts durable across disconnect (offline-first).
**Success Criteria:** No order lost to a logout; resumes exactly where left.
**Future Solution Candidate:** Offline-first order composition with sync (DP-13). *[Automation: High · AI: None · Robotics: None]*
**Research References:** Ch20; PB-5; DP-13; NN-12; WF-07; E07.

#### PRB-007 · New-brand gamble with no selling history
**Category:** Ordering · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** A rep's new brand must be bet on with no history; the pharmacist hedges with a small first order against an unverifiable "the doctors are writing it".
**Observed Evidence:** "Hedge the new brand with a small first order … halved rep-claim" **[Ch20 DEC-4, INT-3; Ch05 DEC-4]**.
**Time Lost:** Minor · **Financial Impact:** Medium (dead stock if it doesn't move) · **Compliance Risk:** Low
**Current Workaround:** Small hedged first order; discount the rep's claim.
**Root Cause:** No demand signal for an unstocked product. **Trigger:** Rep pitch / a doctor starts prescribing it. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines (via WF-09 Rep Visit) → E01 Product → *newly catalogued* → **Ch20**
**Current Software Failure:** No way to weigh an unproven brand beyond the rep's word **[Ch20 SWF-2]**.
**Related Problems:** PRB-012, PRB-013, PRB-044 (demand uncertainty).
**Desired Outcome:** New-brand introductions tracked so early demand is visible fast.
**Success Criteria:** A first-order size informed by early real signal, not the rep's claim.
**Future Solution Candidate:** New-product trial tracking. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch20, Ch09-rep; WF-07/WF-09; E01.

#### PRB-008 · Phone order mis-hearing risk
**Category:** Ordering · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Orders placed by phone risk a wrong crate; the pharmacist reads quantities back to a harried order-taker to prevent error.
**Observed Evidence:** "Read quantities back on the phone to prevent a wrong crate" **[Ch20 DEC-5, RT-6]**.
**Time Lost:** Minor · **Financial Impact:** Medium (wrong crate = return/dispute) · **Compliance Risk:** Low
**Current Workaround:** Verbal read-back.
**Root Cause:** Voice channel with no written confirmation. **Trigger:** Phone ordering. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Placed (unconfirmed)* → **Ch20**
**Current Software Failure:** No structured order confirmation for phone channel **[Ch20 SWF-3]**.
**Related Problems:** PRB-005, PRB-024 (self-concealing discrepancy).
**Desired Outcome:** A confirmable order record even for phone channels.
**Success Criteria:** Every order has a checkable written confirmation.
**Future Solution Candidate:** Order confirmation capture (voice-to-record). *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch20; DP-10; WF-07; E07.

#### PRB-009 · Scheme value has no landed-cost-per-sellable-strip comparison
**Category:** Distributor Schemes · **Frequency:** Weekly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** "Buy-X-get-Y" schemes are engineered to look like wins; their true value requires discounting the free quantity by the probability of selling it before expiry, and comparing landed cost per *sellable* strip across suppliers — arithmetic done in the head.
**Observed Evidence:** "Cold-calculating a scheme's real value against honest demand"; "No landed-cost-per-sellable-strip comparison across competing schemes" **[Ch21 RT-1, WF-1/WF-3, SWF-1]**.
**Time Lost:** ~10–20 min/event · **Financial Impact:** Severe (schemes are where thin margins are won or lost) · **Compliance Risk:** Low
**Current Workaround:** Mental landed-cost arithmetic; buy "at his number".
**Root Cause:** No tool models expiry-adjusted landed cost. **Trigger:** A scheme offer. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-08 Evaluate Distributor Scheme → E02 Scheme → *under evaluation* → **Ch21**
**Current Software Failure:** No landed-cost-per-sellable-strip comparison **[Ch21 SWF-1]**.
**Related Problems:** PRB-010, PRB-011, PRB-012, PRB-045 (short-dated).
**Desired Outcome:** Expiry-adjusted landed-cost comparison across competing schemes.
**Success Criteria:** Every scheme evaluated on true cost-per-sellable-unit before commitment.
**Future Solution Candidate:** Scheme-evaluation calculator. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch21; PB-8/PB-20; WF-08; E02.

#### PRB-010 · A too-sweet scheme is unflagged short-dated bait
**Category:** Distributor Schemes · **Frequency:** Weekly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** An unusually generous scheme is often a distributor clearing short-dated ("burning-fuse") stock; the pharmacist must read the expiry hardest exactly where the deal looks best.
**Observed Evidence:** "Read a too-generous scheme as possible short-dated bait"; "Doesn't flag a sweet scheme as possible short-dated bait" **[Ch21 DEC-4, WF-2, SWF-2]**.
**Time Lost:** Minor · **Financial Impact:** High (expired-on-shelf loss) · **Compliance Risk:** Medium (expired among saleable)
**Current Workaround:** Manual expiry check on the sweetest offers.
**Root Cause:** Scheme quality and stock dating are unlinked in any system. **Trigger:** An outsized offer. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-08 Evaluate Distributor Scheme → E03 BatchLot → *Short-Dated (on arrival)* → **Ch21**
**Current Software Failure:** No short-dated-bait flag **[Ch21 SWF-2]**.
**Related Problems:** PRB-009, PRB-045, PRB-051.
**Desired Outcome:** Scheme offers cross-checked against likely stock dating.
**Success Criteria:** Sweet offers auto-flagged for a dating check before commit.
**Future Solution Candidate:** Scheme-risk flagging. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch21; PB-8; DP-2; WF-08; E03.

#### PRB-011 · Free goods must be manually noted and chased on arrival
**Category:** Distributor Schemes · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Promised free goods must be remembered, verified in the crate, batch-entered, and accounted for tax like any stock — or they are lost or become off-book extras.
**Observed Evidence:** "Noting promised free goods to verify in the crate on arrival"; "Free goods must be manually noted and verified on arrival" **[Ch21 RT-5, WF-5, SWF-3]**; CON-11 duties.
**Time Lost:** ~5 min/event · **Financial Impact:** Medium · **Compliance Risk:** High (off-book free goods; tax/traceability)
**Current Workaround:** Mental note to verify and chase on arrival.
**Root Cause:** Scheme promise not linked to the receiving check. **Trigger:** Scheme agreed. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-08 → WF-13 Verify Physical Shipment → E02 Scheme / E03 BatchLot → *free-goods Fulfilled → Received* → **Ch21**
**Current Software Failure:** Free goods tracked only in memory **[Ch21 SWF-3]**.
**Related Problems:** PRB-009, PRB-015, PRB-096.
**Desired Outcome:** Promised free goods carried to goods-in and recorded with batch/tax (CON-11).
**Success Criteria:** Every free good received, batch-entered, and accounted — none off-book.
**Future Solution Candidate:** Scheme-to-receipt reconciliation. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch21; CON-11; DP-16/DP-17; WF-08/WF-13; E02/E03.

#### PRB-012 · Scheme overbuying biases honest recommendation
**Category:** Distributor Schemes · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Having overbought a brand to win a scheme, the pharmacist must guard his honest recommendation against the temptation to push the overstock onto a customer with free choice.
**Observed Evidence:** "Guarding recommendations against his own overstocked brand"; "Hold the line: never push an inferior brand he overbought" **[Ch21 RT-4, DEC-5, WF-4]**.
**Time Lost:** N/A (ethical vigilance) · **Financial Impact:** Medium · **Compliance Risk:** Low · **(Integrity risk: High)**
**Current Workaround:** Personal discipline; refuse to steer.
**Root Cause:** Scheme economics create a conflict of interest at the counter. **Trigger:** Recommending among alternatives. **Who Experiences It:** Pharmacist / customer.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E01 Product → *overstocked* → **Ch21**
**Current Software Failure:** No representation of the overstock-vs-recommendation tension **[Ch21 SWF-4]**.
**Related Problems:** PRB-007, PRB-013, PRB-078 (substitution).
**Desired Outcome:** Recommendations kept honest and independent of overstock pressure.
**Success Criteria:** No mechanism that nudges the customer toward overstock over need.
**Future Solution Candidate:** (Guardrail, not automation) recommendation independent of stock position. *[Automation: Low · AI: Low · Robotics: None]*
**Research References:** Ch21; PB-1/PB-22; DP-11; WF-25; E01.

#### PRB-013 · Thin base margins force dependence on schemes
**Category:** Distributor Schemes · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Base margins are squeezed so thin that the living now hides in schemes, binding the pharmacist to the very over-buying he spends nights resisting — a structural trap, not a discrete task.
**Observed Evidence:** "Margins so thin the living now hides in schemes, binding him to over-buying"; "the scheme has become the trade" **[Ch21 SWF-4, cross-cut]**.
**Time Lost:** N/A · **Financial Impact:** Severe (viability) · **Compliance Risk:** Medium (over-buying → expiry/record strain)
**Current Workaround:** Play the scheme game "but not be beaten by it".
**Root Cause:** Structural margin compression in the trade. **Trigger:** Ongoing. **Who Experiences It:** Owner/business.
**Affected Workflow → Entity → State:** WF-08 Evaluate Distributor Scheme → E02 Scheme → *(structural)* → **Ch21**
**Current Software Failure:** Software deals in transactions, not the margin/scheme structure trapping him **[Ch21 SWF-4]**.
**Related Problems:** PRB-009, PRB-010, PRB-012, PRB-045.
**Desired Outcome:** Visibility into true profitability so scheme dependence is managed, not blind.
**Success Criteria:** Margin and scheme exposure visible; over-buying is a conscious choice.
**Future Solution Candidate:** Profitability & scheme-exposure analytics. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch21; PB-20; WF-08; E02.

## CAP-B · Receiving, Invoices & Verification
*Uninterruptible work forced into an interrupted counter; the shipment's whole honesty rests on one tired man catching what he can before he signs (Ch06 cross-cut).*

#### PRB-014 · No "received-but-unentered" state; stock is false from minute one
**Category:** Receiving Stock · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Between a shipment arriving and its full entry, goods physically exist on the floor but not in the record, so recorded stock is wrong "from minute one" — poisoning availability answers, reorder, and inspection-match for hours.
**Observed Evidence:** "No representation of 'received but not yet counted/verified'"; "Stock figures already false before the day begins (unentered shipment)" **[Ch06 SWF-1; Ch02 SWF-4; Ch03 ASM-3; Ch05 CMP]**.
**Time Lost:** Indirect (drives PRB-002, PRB-041) · **Financial Impact:** High (false stockouts, bad reorder) · **Compliance Risk:** High (physical/recorded mismatch during business hours)
**Current Workaround:** Hold the "unentered" fact in memory; answer availability from a physical look.
**Root Cause:** No first-class state between goods-receipt and shelved inventory. **Trigger:** Shipment arrives mid-counter. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-10 Receiving Shipment → E09 Goods Receipt / E04 Inventory Holding → *received but unrecorded (gap before Saleable)* → **Ch02, Ch03, Ch06**
**Current Software Failure:** No "received-but-unentered" representation **[Ch06 SWF-1]**.
**Related Problems:** PRB-002, PRB-041, PRB-096, PRB-098.
**Desired Outcome:** A tracked interim state so recorded stock reflects "arrived, pending verification" honestly.
**Success Criteria:** Availability and reorder account for in-transit/unentered stock; no silent mismatch.
**Future Solution Candidate:** Goods-receipt state modelling (already in E09) surfaced in stock views. *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch02/03/06; PB-4/PB-6; DP-6/DP-10; NN-4; WF-10; E09/E04.

#### PRB-015 · Three-way match (invoice ↔ goods ↔ order) done by hand
**Category:** Verification · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Every shipment is reconciled by hand across three documents — the invoice, the physical goods, and the order placed — squatting in an 18-inch gap, counting every bundle and reading every expiry.
**Observed Evidence:** "Three-way matching: invoice vs goods vs the order placed"; "Squatting at floor level to unpack crates in an 18-inch gap" **[Ch06 RT-2, RT-3, WF-2]**.
**Time Lost:** ~20–45 min/shipment · **Financial Impact:** High (missed shorts = loss) · **Compliance Risk:** High (accepting wrong/short stock into records)
**Current Workaround:** Manual three-way reconciliation, strip by strip.
**Root Cause:** No automated matching of invoice/PO/physical count. **Trigger:** Shipment arrival. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-13 Verify Physical Shipment → E09 Goods Receipt → *Verifying* → **Ch06**
**Current Software Failure:** Doesn't reconcile; he does, by hand **[Ch06 SWF-1; Ch09 SWF-2]**.
**Related Problems:** PRB-016, PRB-020, PRB-024.
**Desired Outcome:** Auto-reconcile invoice↔PO and surface only the discrepancies for the human to confirm physically.
**Success Criteria:** Human effort spent only on exceptions, not on matching every clean line.
**Future Solution Candidate:** Automated three-way match with exception surfacing (DP-12/PB-17). *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch06; PB-17; DP-12; WF-13; E09.

#### PRB-016 · Every bundle counted; "ten" never trusted
**Category:** Verification · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** A bundle labelled ten may not contain ten; each must be counted, because a missed short supply looks identical to a correct shipment.
**Observed Evidence:** "Counting every bundle (not trusting 'ten')"; "a bundle labelled ten contains ten" (assumption that fails) **[Ch06 RT-4, ASM]**.
**Time Lost:** part of PRB-015 · **Financial Impact:** Medium · **Compliance Risk:** Medium
**Current Workaround:** Count everything by hand.
**Root Cause:** Trust-but-can't-verify on distributor packing. **Trigger:** Unpacking. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-13 Verify Physical Shipment → E09 Goods Receipt → *Verifying (count)* → **Ch06**
**Current Software Failure:** No count assistance; every unit manual **[Ch06 SWF-1]**.
**Related Problems:** PRB-015, PRB-024.
**Desired Outcome:** Faster trustworthy counting (scan/scale assist) with exception focus.
**Success Criteria:** Counts captured with less manual effort; shorts caught reliably.
**Future Solution Candidate:** Scan/weigh-assisted counting. *[Automation: Medium · AI: Low · Robotics: High]*
**Research References:** Ch06; DP-14; WF-13; E09.

#### PRB-017 · The signature accepts legal liability before verification is possible
**Category:** Verification · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The delivery boy demands an immediate signature — a legal acceptance of the goods — while the horn blares and a patient waits; signing before checking transfers liability for shorts, wrong batches, and warm cold-items onto the pharmacist.
**Observed Evidence:** "Delivery boy demanding an immediate signature"; "Never sign before checking — signature = accepting liability" **[Ch06 INT-1, DEC-1, CMP]**.
**Time Lost:** creates pressure, not time · **Financial Impact:** High · **Compliance Risk:** High (accepting unaccountable scheduled/cold stock)
**Current Workaround:** Refuse to sign until checked, against pressure.
**Root Cause:** Acceptance signature decoupled from actual verification. **Trigger:** Delivery hand-off. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-10 Receiving Shipment → E08 Purchase Invoice → *acceptance pending* → **Ch06**
**Current Software Failure:** No way to accept-with-exceptions or defer sign-off cleanly **[Ch06 SWF-1, WF-5]**.
**Related Problems:** PRB-014, PRB-018, PRB-024, PRB-051.
**Desired Outcome:** Conditional acceptance that records "signed subject to verification" and captures exceptions.
**Success Criteria:** Liability not assumed blindly; exceptions recorded at the doorstep.
**Future Solution Candidate:** Accept-with-exceptions receipt flow. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch06; PB-14; DP-15/DP-17; WF-10; E08.

#### PRB-018 · Receiving is uninterruptible work in an interrupted counter
**Category:** Receiving Stock · **Frequency:** Daily · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Verification demands an unbroken sequence, but the counter grants none; the pharmacist must abandon a half-checked crate for an urgent patient and later return to the exact line — from memory.
**Observed Evidence:** "Serve the patient fully, then resume the crate"; "Go back to the last certain line rather than guess resumption"; "Doesn't hold his place in a half-checked crate" **[Ch06 DEC-2, DEC-3, WF-4, SWF-4]**.
**Time Lost:** re-finding place repeatedly · **Financial Impact:** Medium (errors from lost place) · **Compliance Risk:** High (mis-verification)
**Current Workaround:** Return to the last *certain* line and re-verify forward.
**Root Cause:** No bookmark for a partially-verified receipt. **Trigger:** Customer interrupts receiving. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-13 Verify Physical Shipment → E09 Goods Receipt → *Verifying (interrupted)* → **Ch06**
**Current Software Failure:** No place-holding across interruption **[Ch06 SWF-4]**.
**Related Problems:** PRB-101, PRB-102, PRB-014.
**Desired Outcome:** A resumable receipt that shows verified-vs-remaining lines on return.
**Success Criteria:** Resume exactly where left; nothing silently skipped or re-done.
**Future Solution Candidate:** Resumable, checkpointed receiving (DP-7/DP-8). *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch06; PB-5; DP-7/DP-8; NN-8; WF-13; E09.

#### PRB-019 · Invoice archaeology across four supplier channels
**Category:** Verification · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Downloading invoices means digging files out of buried WhatsApp messages and logging into portals that log him back out — ~30 minutes of archaeology before entry even begins.
**Observed Evidence:** "Digging the invoice file out of buried WhatsApp messages"; "Four suppliers = four incompatible delivery methods, unified only by him" **[Ch07 RT-1, WF-1, SWF-2]**.
**Time Lost:** ~30 min/day · **Financial Impact:** Low · **Compliance Risk:** Medium (delayed/again-missing records)
**Current Workaround:** Manual retrieval per channel.
**Root Cause:** Heterogeneous, unintegrated invoice delivery. **Trigger:** Post-receipt invoice entry. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-11 Import Purchase Invoice → E08 Purchase Invoice → *to import* → **Ch07**
**Current Software Failure:** No unified invoice ingestion **[Ch07 SWF-2]**.
**Related Problems:** PRB-005, PRB-020, PRB-023.
**Desired Outcome:** One inbox that ingests invoices from all channels.
**Success Criteria:** Invoices land in one place, ready to map, without archaeology.
**Future Solution Candidate:** Multi-channel invoice ingestion (incl. WhatsApp/portal). *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch07; DP-20; WF-11; E08.

#### PRB-020 · Unmatched invoice line forces a corruptible identity mapping
**Category:** Verification · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Each supplier line must be mapped to the exact product (500 mg, not 250) under interruption; a wrong map "poisons records" and the system faithfully stores it as a confident, wrong number.
**Observed Evidence:** "Map each unmatched line to the exact product (500 not 250) … avoid poisoning records"; "Unmatched lines require manual, corruptible identity decisions" **[Ch07 DEC-1, WF-2, SWF-1]**.
**Time Lost:** part of the ~30 min · **Financial Impact:** High (wrong stock identity) · **Compliance Risk:** High (records diverge from reality)
**Current Workaround:** Careful manual mapping under interruption.
**Root Cause:** Supplier item names don't match the product master. **Trigger:** Importing an invoice with unmatched lines. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-11 Import Purchase Invoice → E08 Purchase Invoice / E01 Product → *mapping* → **Ch07**
**Current Software Failure:** Stores a wrong mapping as a confident number **[Ch07 SWF-4]** (see PRB-022).
**Related Problems:** PRB-022, PRB-014, PRB-041.
**Desired Outcome:** Assisted mapping with confidence and forced disambiguation on ambiguity.
**Success Criteria:** No silent auto-pick; ambiguous lines disambiguated before commit (DP-10).
**Future Solution Candidate:** AI-assisted line mapping (propose, human confirms). *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch07; PB-4/PB-15; DP-10/DP-19; NN-5; WF-11; E08/E01.

#### PRB-021 · Portal logout / weak signal stalls the invoice download
**Category:** Verification · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** A weak signal stalls the download and the portal auto-logs him out after a customer pause, stranding a half-done entry.
**Observed Evidence:** "Weak signal stalling the download"; "Portal auto-logout after a customer pause"; "Portal logs him out mid-task; weak signal stalls" **[Ch07 INT-1, INT-2, SWF-3]**.
**Time Lost:** ~5–15 min/event · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Log back in and restart.
**Root Cause:** Connectivity fragility + no local persistence. **Trigger:** Weak signal / idle timeout. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-11 Import Purchase Invoice → E08 Purchase Invoice → *import interrupted* → **Ch07**
**Current Software Failure:** Session lost mid-task **[Ch07 SWF-3]**.
**Related Problems:** PRB-006, PRB-101, PRB-102.
**Desired Outcome:** Offline-tolerant invoice work that survives disconnect.
**Success Criteria:** No lost progress on a stall or logout.
**Future Solution Candidate:** Offline-first import with resumable sessions (DP-13). *[Automation: High · AI: None · Robotics: None]*
**Research References:** Ch07; PB-5; DP-13; NN-12; WF-11; E08.

#### PRB-022 · The system stores a wrong mapping as a confident, wrong number
**Category:** Verification · **Frequency:** Daily · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The deepest failure of the current tooling: it faithfully persists an unreconciled or mis-mapped value as if certain, and the pharmacist later trusts the very lie it stored — corrupting stock, reorder, and recall.
**Observed Evidence:** "Faithfully stores a wrong mapping as a confident, wrong number" **[Ch07 SWF-4]**; the "close-enough item" billed **[Ch16 ASM]**.
**Time Lost:** downstream re-work · **Financial Impact:** High · **Compliance Risk:** Severe (a confidently false record; NN-5)
**Current Workaround:** Human vigilance to not create the wrong entry in the first place.
**Root Cause:** No distinction between reconciled fact and unverified guess. **Trigger:** Committing an unreconciled value. **Who Experiences It:** Pharmacist; every downstream reader.
**Affected Workflow → Entity → State:** WF-11/WF-12 Import/Verify Purchase Invoice → E08 Purchase Invoice → *reconciled vs unverified* → **Ch07, Ch16**
**Current Software Failure:** Confident storage of unverified data **[Ch07 SWF-4]**.
**Related Problems:** PRB-020, PRB-026, PRB-061 (false bill), PRB-096.
**Desired Outcome:** Unreconciled data marked provisional, never asserted as confident fact.
**Success Criteria:** Provisional vs verified is always visible; nothing false looks certain.
**Future Solution Candidate:** Provisional-state modelling + reconciliation gates (DP-10/DP-17). *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch07, Ch16; PB-4/PB-15; DP-10/DP-17; NN-5; WF-11/WF-12; E08.

#### PRB-023 · Paper invoice filing remains the real inspector-facing record
**Category:** FDA Inspection · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Despite a digital copy, the paper invoice must be hole-punched and filed in a date-ordered spring-file because the inspector wants producible paper — a parallel manual system.
**Observed Evidence:** "Filing the paper invoice in the date-ordered spring-file"; "File the paper copy despite having the digital one — inspector wants paper"; "Paper file remains the real inspector-facing record" **[Ch07 RT-5, DEC-4, WF-4; Ch23 SWF-3]**.
**Time Lost:** ~5 min/day · **Financial Impact:** Low · **Compliance Risk:** High (producibility on demand; INV-22)
**Current Workaround:** Maintain the physical spring-file by hand.
**Root Cause:** Digital records not accepted/trusted as inspection-ready. **Trigger:** Every invoice. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-11 Import Purchase Invoice → E08 Purchase Invoice → *Filed (retained)* → **Ch07, Ch23**
**Current Software Failure:** No inspection-grade, producible digital record trusted in place of paper **[Ch07 WF-4]**.
**Related Problems:** PRB-095, PRB-097, PRB-098.
**Desired Outcome:** Digital records defensible and instantly producible for inspection (DP-17).
**Success Criteria:** Any invoice reproducible on demand without the paper file.
**Future Solution Candidate:** Inspection-ready records store. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch07, Ch23; INV-22; PB-14; DP-17; WF-11; E08.

#### PRB-024 · Invoice discrepancies self-conceal
**Category:** Verification · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A missed short supply, wrong batch, or missing scheme looks exactly like a correct shipment; only the pharmacist's counting/calling/remembering leaves a mark where an error was.
**Observed Evidence:** "Invoice errors self-conceal (a missed short supply looks like a correct shipment)"; "only vigilance leaves a mark where one was" **[Ch09 SWF-1, cross-cut]**.
**Time Lost:** drives PRB-025 · **Financial Impact:** High (silent, repeated leakage) · **Compliance Risk:** Medium
**Current Workaround:** Re-count to turn suspicion into a defensible claim.
**Root Cause:** No automated discrepancy detection. **Trigger:** A short/wrong/substitute line. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-14 Resolve Shipment Discrepancies → E10 Discrepancy → *Open* → **Ch09**
**Current Software Failure:** Doesn't catch or chase discrepancies **[Ch09 SWF-2]**.
**Related Problems:** PRB-015, PRB-025, PRB-026.
**Desired Outcome:** Discrepancies detected at receipt and raised automatically.
**Success Criteria:** Shorts/wrong lines flagged before sign-off; nothing bleeds silently.
**Future Solution Candidate:** Discrepancy auto-detection from three-way match. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch09; DP-10/DP-12; WF-14; E10.

#### PRB-025 · Credit-note chase from phone-promise to money is manual and forgettable
**Category:** Payments · **Frequency:** Weekly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A phone promise is not a credit note; each must be chased through hand-offs and tracked until it becomes an actual account adjustment — an unchased CN means the full invoice is paid and the loss is eaten.
**Observed Evidence:** "Tracking promised credit notes until they become money"; "a promised CN unchased = full invoice paid = loss"; "The margin note on paper is his entire accounts-payable memory" **[Ch09 RT-6, DEC-1, WF-3, SWF-3; Ch22 SWF-2]**.
**Time Lost:** ~10–20 min/event + follow-ups · **Financial Impact:** Severe (unrecovered credit = direct loss) · **Compliance Risk:** Medium (records must reconcile)
**Current Workaround:** Margin notes ("CN pending") as the AP system; repeated calls.
**Root Cause:** No credit-note lifecycle tracking. **Trigger:** A discrepancy or return raised. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-14 / WF-21 → E11 Credit Note → *Pending → Received/Adjusted* → **Ch09, Ch22**
**Current Software Failure:** CN chase lives on paper margins and memory **[Ch09 SWF-3]**.
**Related Problems:** PRB-024, PRB-056 (returns→CN), PRB-109.
**Desired Outcome:** Every pending credit note tracked to settlement with reminders.
**Success Criteria:** No CN forgotten; each traced from promise to adjusted account.
**Future Solution Candidate:** Credit-note tracking with follow-up prompts. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch09, Ch22; PB-10; DP-4; WF-14/WF-21; E11.

#### PRB-026 · A wrong batch shelved silently breaks recall and inspection match
**Category:** Batch Tracking · **Frequency:** Weekly · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** If a batch received differs from the batch recorded and is shelved uncorrected, the record states one batch while the shelf holds another — invisible until a recall or inspection, when it is catastrophic.
**Observed Evidence:** "A wrong batch shelved quietly is harmless (it breaks recall + inspection match)" — assumption that fails; "records state one batch, shelf holds another" **[Ch09 ASM, CMP]**.
**Time Lost:** N/A (latent) · **Financial Impact:** Medium · **Compliance Risk:** Severe (recall failure; inspection finding)
**Current Workaround:** Correct batch at verification; vigilance.
**Root Cause:** Batch identity not enforced from receipt to shelf. **Trigger:** Batch mismatch not corrected. **Who Experiences It:** Pharmacist; patients (recall).
**Affected Workflow → Entity → State:** WF-13 Verify Physical Shipment → E03 BatchLot → *Received (identity unverified)* → **Ch09**
**Current Software Failure:** Doesn't bind physical batch to the record **[Ch08 SWF-2; Ch09 ASM]**.
**Related Problems:** PRB-022, PRB-047 (batch↔record), PRB-094 (recall).
**Desired Outcome:** Batch identity captured and reconciled at goods-in; mismatches blocked.
**Success Criteria:** Shelf batch always equals recorded batch; recall answerable.
**Future Solution Candidate:** Batch-capture at receipt (scan/verify) feeding traceability (DP-16). *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch08, Ch09; INV-6/INV-20; PB-7; DP-16; NN-6; WF-13; E03.

---

## CAP-C · Barcode & Labelling
*Behind every clean beep is a hidden history of a label peeled, a price checked against a legal ceiling, a code once taught to a machine — all paid by hand (Ch10 cross-cut).*

#### PRB-027 · The factory barcode is unknown to the system until married by hand
**Category:** Barcode Handling · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** A factory barcode means nothing to the shop's system until the pharmacist manually teaches it — marrying each new product's code to its identity and price before it can be scanned.
**Observed Evidence:** "Teaching the system codes it doesn't recognise"; "Factory code unknown to the system until he marries them by hand" **[Ch10 RT-2, WF-1, SWF-1]**.
**Time Lost:** ~5–10 min per new line · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Hand-map factory code → product → price.
**Root Cause:** No shared product/barcode master. **Trigger:** New product/brand arrives. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-15 Generate / Apply Barcodes → E01 Product → *catalogued/mapped* → **Ch10**
**Current Software Failure:** Factory code married by hand **[Ch10 SWF-1]**.
**Related Problems:** PRB-020, PRB-028.
**Desired Outcome:** New products resolve to a known code/identity with minimal manual teaching.
**Success Criteria:** Most codes recognised on first scan; only true unknowns need mapping.
**Future Solution Candidate:** Shared product/barcode catalogue + assisted mapping. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch10; DP-20; WF-15; E01.

#### PRB-028 · One product carries several printed MRPs across batches
**Category:** Barcode Handling · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The same product exists on the shelf in several batches with different printed MRPs; the system cannot model "one product, several legal price ceilings", so old and new prices mingle and correct pricing depends on the human.
**Observed Evidence:** "Matching label + system price to the printed MRP on each box"; "Can't model one product with several printed MRPs across batches" **[Ch10 RT-3, SWF-2]**.
**Time Lost:** ~10 min/day · **Financial Impact:** Medium · **Compliance Risk:** High (over-MRP sale is an offence — see PRB-033)
**Current Workaround:** Per-box MRP reconciliation by hand.
**Root Cause:** Price modelled per product, not per BatchLot. **Trigger:** A price revision across batches. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-15 Generate / Apply Barcodes → E03 BatchLot → *MRP-at-batch* → **Ch10**
**Current Software Failure:** No per-batch MRP model **[Ch10 SWF-2]**.
**Related Problems:** PRB-032, PRB-033.
**Desired Outcome:** Price ceiling held per BatchLot (INV-14), enforced at sale.
**Success Criteria:** Each unit priced to its own batch's printed MRP; over-MRP impossible.
**Future Solution Candidate:** Per-BatchLot MRP modelling. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch10; INV-14; DP-16; WF-15; E03.

#### PRB-029 · The scanner fails on curled strips and succeeds on near-twins
**Category:** Barcode Handling · **Frequency:** Daily · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** Hardware both under- and over-performs: it fails on curled strips before a watching queue, and it succeeds *wrongly* on near-twin codes, so every beep must be verified against the strip.
**Observed Evidence:** "Verify every beep against the strip"; "Scan fails on curled strips / succeeds on near-twin codes"; "scan can succeed wrongly" **[Ch10 RT-5, DEC-4, SWF-3]**.
**Time Lost:** ~seconds × many/day · **Financial Impact:** Low · **Compliance Risk:** Medium (wrong item dispensed/priced)
**Current Workaround:** Post-beep verification (screen ↔ strip); hand-key on failure.
**Root Cause:** Hardware success ≠ correctness; no verification loop. **Trigger:** Each scan. **Who Experiences It:** Pharmacist; customer waiting.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E01 Product → *identified at counter* → **Ch10**
**Current Software Failure:** Trusts the beep; no near-twin guard **[Ch10 SWF-3]**.
**Related Problems:** PRB-030, PRB-058 (triple-read), PRB-031.
**Desired Outcome:** Scans reconciled to the physical strip where consequence is high; graceful hand-key fallback.
**Success Criteria:** No wrong near-twin accepted silently; a failed scan never halts the sale.
**Future Solution Candidate:** Scan-verify loop + manual fallback (DP-14). *[Automation: Medium · AI: Medium · Robotics: Low]*
**Research References:** Ch10; PB-6; DP-14; NN-13; WF-25; E01.

#### PRB-030 · Loose and cut strips carry no code or batch
**Category:** Barcode Handling · **Frequency:** Daily · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** Cut/loose tablets and part-strips carry no barcode, batch, or expiry; the system cannot represent them, so they fall outside scanning, pricing, and traceability and must be handled by hand.
**Observed Evidence:** "Billing unscannable/low-value items by hand"; "No handling of loose tablets / cut strips"; "loose/unlabelled items break traceability" **[Ch10 RT-6, SWF-4, CMP; Ch04 ASM-4]**.
**Time Lost:** ~seconds × many/day · **Financial Impact:** Medium · **Compliance Risk:** High (untraceable units; INV-7 exception)
**Current Workaround:** Manual line entry; hold the orphan part-strip in the head.
**Root Cause:** No model for sub-pack, identity-severed units. **Trigger:** Cutting a strip / loose sale. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E03 BatchLot → *identity-severed (loose)* → **Ch04, Ch10**
**Current Software Failure:** Can't represent loose/cut units **[Ch10 SWF-4; Ch16 SWF-1]**.
**Related Problems:** PRB-043-adjacent, PRB-068 (loose sale), PRB-047.
**Desired Outcome:** Loose/cut sales recorded as explicit identity-severed events (INV-7), never faked as traceable.
**Success Criteria:** Loose units billed and flagged as severed; the orphan part-strip tracked.
**Future Solution Candidate:** Loose-unit sale modelling (explicit severance). *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch04, Ch10, Ch16; INV-7; PB-7; DP-16; WF-25; E03.

#### PRB-031 · Label roll runs out and the printer jams mid-batch
**Category:** Barcode Handling · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The label roll runs out mid-batch and the label printer jams on the exact sale, breaking the labelling flow and (in billing) making the "no-bill" shortcut attractive.
**Observed Evidence:** "Label roll running out mid-batch"; "jamming label printer"; "Slow/jamming printer makes the shortcut attractive" **[Ch10 INT-3, PHY; Ch16 SWF-2]**.
**Time Lost:** ~5–10 min/event · **Financial Impact:** Low · **Compliance Risk:** Medium (indirect: encourages skipped bill)
**Current Workaround:** Clear the jam and print anyway; reorder rolls from memory.
**Root Cause:** Consumable/hardware failure with no forewarning or fallback. **Trigger:** Roll exhaustion / jam. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-15 Generate / Apply Barcodes → E01 Product → *labelling (blocked)* → **Ch10, Ch16**
**Current Software Failure:** No consumable warning; hardware failure blocks the task **[Ch10 INT-3]**.
**Related Problems:** PRB-060, PRB-029, PRB-034.
**Desired Outcome:** Consumables forewarned; a jam never blocks the floor.
**Success Criteria:** "Roll low" surfaced early; labelling degrades gracefully.
**Future Solution Candidate:** Hardware health + consumable alerts (DP-14). *[Automation: Medium · AI: Low · Robotics: Medium]*
**Research References:** Ch10, Ch16; DP-14; WF-15; E01.

#### PRB-032 · A price revision forces re-labelling and an old-price hunt
**Category:** Barcode Handling · **Frequency:** Monthly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** When a price revises, every surviving old-price box must be hunted down and re-labelled — peeling gum, chasing stragglers — or an old and new price coexist and invite an over-MRP error.
**Observed Evidence:** "Re-labelling every box when a price revises (peeling gum)"; "Price-change hunt through every surviving old-price box" **[Ch10 RT-4, WF-3]**.
**Time Lost:** ~15–30 min/event · **Financial Impact:** Low · **Compliance Risk:** High (mingled prices → over-MRP)
**Current Workaround:** Manual shelf hunt and re-label.
**Root Cause:** Price bound to a physical label, not the batch. **Trigger:** MRP revision. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-15 Generate / Apply Barcodes → E03 BatchLot → *MRP revised* → **Ch10**
**Current Software Failure:** No systemic price-version handling **[Ch10 SWF-2]**.
**Related Problems:** PRB-028, PRB-033.
**Desired Outcome:** Price ceilings held per batch so old/new stock price correctly without a physical hunt.
**Success Criteria:** Each box sells at its own batch MRP without re-labelling every unit.
**Future Solution Candidate:** Per-batch pricing removing label dependence. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch10; INV-14; DP-16; WF-15; E03.

#### PRB-033 · Selling above the printed MRP is easy — and an offence
**Category:** Compliance · **Frequency:** Daily · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** With old and new MRP versions mingling, it is easy to accidentally charge above a box's printed ceiling — a plain offence — and the system's price must equal the box's printed ceiling but doesn't enforce it.
**Observed Evidence:** "Selling above the printed MRP is an offence (old/new mingling makes it easy)"; "system price must equal the box's printed ceiling" **[Ch10 CMP]**.
**Time Lost:** N/A (risk) · **Financial Impact:** Low · **Compliance Risk:** High (legal offence)
**Current Workaround:** Manual MRP matching per box.
**Root Cause:** No enforced ceiling per batch at sale. **Trigger:** Selling from mingled price versions. **Who Experiences It:** Pharmacist; customer overcharged.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale → *pricing (line)* → **Ch10**
**Current Software Failure:** Doesn't block over-MRP by default **[Ch10 CMP]**.
**Related Problems:** PRB-028, PRB-032, PRB-061.
**Desired Outcome:** Over-MRP pricing blocked by default (DP-15, compliant-by-default).
**Success Criteria:** A price above the batch's printed MRP is impossible without a recorded exception.
**Future Solution Candidate:** MRP-ceiling enforcement at sale. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch10; PB-14; DP-15; NN-11; WF-25; E18/E03.

#### PRB-034 · Labels won't stick on cold vials
**Category:** Barcode Handling · **Frequency:** Weekly · **Severity:** Low · **Stress Level:** Low · **Priority:** P3
**Detailed Description:** Condensation on refrigerated items stops labels adhering, so cold-chain products resist the normal barcode/label flow.
**Observed Evidence:** "cold items (labels won't stick)" **[Ch10 OBJ]**.
**Time Lost:** Minor · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Alternative handling for cold items.
**Root Cause:** Physical property of chilled surfaces. **Trigger:** Labelling a cold item. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-15 Generate / Apply Barcodes → E04 Inventory Holding (cold) → *labelling* → **Ch10**
**Current Software Failure:** Assumes every item is labelled the same way **[Ch10 OBJ]**.
**Related Problems:** PRB-030, PRB-048.
**Desired Outcome:** Cold items identifiable without relying on an adhered label.
**Success Criteria:** Cold stock scannable/identifiable despite no stuck label.
**Future Solution Candidate:** Alternate identification for cold items (shelf/bin coding). *[Automation: Low · AI: Low · Robotics: Low]*
**Research References:** Ch10; DP-14; WF-15; E04.

## CAP-D · Inventory, Shelving & Stockouts
*Stock record and stock location are two different kinds of knowledge; only the first is in any system. The map's excellence is exactly what makes the shop unable to run without him (Ch11 cross-cut).*

#### PRB-035 · Stock location (the Stock Map) lives only in his head
**Category:** Inventory · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The physical location of several thousand unlabelled items — what is where, stacked how deep, behind what — exists only as a mental map. The system knows what he owns, never where it sits; if he is ill, the shop is blind.
**Observed Evidence:** "Knows what he owns, never where it physically sits"; "the map chains the shop to his body"; "inherited by no one" **[Ch11 SWF-1, RT-3, cross-cut]**.
**Time Lost:** enables 40-sec retrieval, but total dependence · **Financial Impact:** High (single point of failure) · **Compliance Risk:** Medium (locatable/accountable stock)
**Current Workaround:** The pharmacist *is* the index.
**Root Cause:** No location dimension in the stock model. **Trigger:** Every retrieval. **Who Experiences It:** Pharmacist; the business.
**Affected Workflow → Entity → State:** WF-18 Locate Medicines → E04 Inventory Holding → *location unknown to system* → **Ch11**
**Current Software Failure:** No location knowledge **[Ch11 SWF-1]**.
**Related Problems:** PRB-036, PRB-037, PRB-039, PRB-040.
**Desired Outcome:** A durable, shareable Stock Map (location as first-class) a second hand can read (PB-21).
**Success Criteria:** Any authorised person can locate stock without the owner present.
**Future Solution Candidate:** Location-aware inventory (bin/shelf mapping). *[Automation: High · AI: Medium · Robotics: High]*
**Research References:** Ch11; PB-10/PB-21; DP-4/DP-18; WF-18; E04.

#### PRB-036 · Deliberate look-alike/sound-alike separations are unrecorded
**Category:** Inventory · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** The pharmacist deliberately breaks tidy order to separate dangerous look-alike/sound-alike drugs; the safety rationale for each separation exists nowhere but his memory, so a helper could undo it unknowingly.
**Observed Evidence:** "Deliberately separate look-alike/sound-alike drugs (safety > tidiness)"; "No record of the deliberate look-alike separations" **[Ch11 DEC-2, WF-2, SWF-2]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Medium · **(Safety risk: High)**
**Current Workaround:** Memory of which pairs are separated and why.
**Root Cause:** Safety placements aren't captured as data. **Trigger:** Shelving/restocking. **Who Experiences It:** Pharmacist; any helper.
**Affected Workflow → Entity → State:** WF-16 Shelf Medicines → E04 Inventory Holding → *placement (safety)* → **Ch11**
**Current Software Failure:** No capture of safety separations **[Ch11 SWF-2]**.
**Related Problems:** PRB-035, PRB-071 (duplication), PRB-039.
**Desired Outcome:** Look-alike/sound-alike separations recorded and enforced in placement guidance.
**Success Criteria:** Dangerous pairs stay separated even when a helper shelves.
**Future Solution Candidate:** Safety-placement rules in a location model. *[Automation: Medium · AI: Medium · Robotics: Medium]*
**Research References:** Ch11; PB-2; DP-2; WF-16; E04.

#### PRB-037 · The unplaced heap: in the system, on no shelf
**Category:** Inventory · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** When traffic forces shelving to be abandoned, stock exists in the system but sits in an unplaced "annexe" heap findable only by him — a live physical/recorded gap on the shop floor.
**Observed Evidence:** "Traffic thickening again, forcing the heap abandoned"; "Unplaced heap items exist in system but on no shelf, findable only by him" **[Ch11 INT-2, SWF-3]**.
**Time Lost:** frantic searches later · **Financial Impact:** Medium (can't find = can't sell) · **Compliance Risk:** Medium
**Current Workaround:** Remember the temporary annexe.
**Root Cause:** No interim "received/entered but unplaced" location state. **Trigger:** Interrupted shelving. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-16 Shelf Medicines → E04 Inventory Holding → *entered but unplaced* → **Ch11**
**Current Software Failure:** No representation of the unplaced heap **[Ch11 SWF-3]**.
**Related Problems:** PRB-014, PRB-018, PRB-035.
**Desired Outcome:** An explicit "to-be-shelved" holding so unplaced stock is findable by anyone.
**Success Criteria:** Nothing is findable only in the owner's memory.
**Future Solution Candidate:** Interim placement state + resumable shelving. *[Automation: High · AI: Low · Robotics: Medium]*
**Research References:** Ch11; PB-5; DP-6/DP-8; WF-16; E04.

#### PRB-038 · The seasonal placement map shifts and is never captured
**Category:** Inventory · **Frequency:** Seasonal · **Severity:** Low · **Stress Level:** Moderate · **Priority:** P3
**Detailed Description:** Placement is continuously re-decided as seasonal and prescribing demand shifts; this evolving map is re-derived in the head and captured nowhere.
**Observed Evidence:** "Re-deciding placements as seasonal/prescribing demand shifts"; "No capture of the shifting seasonal placement map" **[Ch11 RT-5, WF-4, SWF-4]**.
**Time Lost:** ongoing re-mapping · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Continuous mental re-mapping.
**Root Cause:** No demand-linked placement model. **Trigger:** Seasonal demand change. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-16 Shelf Medicines → E04 Inventory Holding → *placement (seasonal)* → **Ch11**
**Current Software Failure:** No seasonal placement capture **[Ch11 SWF-4]**.
**Related Problems:** PRB-035, PRB-043.
**Desired Outcome:** Placement suggestions that adapt to demand, recorded not memorised.
**Success Criteria:** Fast-movers surfaced to reach as demand shifts, shareably.
**Future Solution Candidate:** Demand-aware placement guidance. *[Automation: Medium · AI: Medium · Robotics: Medium]*
**Research References:** Ch11; PB-10; DP-4; WF-16; E04.

#### PRB-039 · The shop cannot run without him (bus factor / inheritance)
**Category:** Future Opportunities · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Because the Stock Map, safety separations, patient stories, supplier judgements, and promises all live in one head, the shop is un-inheritable: an illness blinds it, and a successor or second branch cannot be onboarded.
**Observed Evidence:** "the trapped feeling of being irreplaceable (the map chains the shop to his body)"; "the shop unable to run without him"; "inherited by no one" **[Ch11 EMO, cross-cut; Ch14 cross-cut]**.
**Time Lost:** N/A (existential) · **Financial Impact:** Severe (continuity/scale) · **Compliance Risk:** Medium
**Current Workaround:** None; the owner is present every day.
**Root Cause:** Tacit knowledge never externalised. **Trigger:** Any absence, illness, or growth attempt. **Who Experiences It:** Owner; family; business.
**Affected Workflow → Entity → State:** WF-18/WF-16 (and all) → E04 Inventory Holding / E15 Patient → *tacit-only knowledge* → **Ch11, Ch14**
**Current Software Failure:** Captures none of the tacit operating knowledge **[Ch11 SWF-1; Ch14 SWF-1]**.
**Related Problems:** PRB-035, PRB-036, PRB-080 (patient story), PRB-107.
**Desired Outcome:** The shop's tacit knowledge externalised enough to be inherited/scaled (PB-21, DP-18).
**Success Criteria:** A relief pharmacist or successor can operate from the system.
**Future Solution Candidate:** Knowledge externalisation across inventory, patients, suppliers. *[Automation: High · AI: High · Robotics: Low]*
**Research References:** Ch11, Ch14; PB-21; DP-18; WF-18; E04/E15.

#### PRB-040 · Multi-item retrieval is route-planned from an unlabelled map
**Category:** Physical Labour · **Frequency:** Continuous · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Filling a multi-item prescription means mentally route-planning a walk across unmarked locations; a single misplaced strip turns the "40-second miracle" into a frantic search.
**Observed Evidence:** "Route-planning retrieval of multiple items from unmarked locations"; "A misplaced strip turning retrieval into a frantic search" **[Ch11 RT-3, INT-3]**.
**Time Lost:** amplified on any misplacement · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Mental route planning; re-search on misplacement.
**Root Cause:** No location data to guide retrieval. **Trigger:** Multi-item request. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-18 Locate Medicines → E04 Inventory Holding → *retrieval* → **Ch11**
**Current Software Failure:** No retrieval guidance **[Ch11 SWF-1]**.
**Related Problems:** PRB-035, PRB-037.
**Desired Outcome:** Location-guided retrieval for anyone, resilient to a single misplacement.
**Success Criteria:** Items found fast without depending on the owner's memory.
**Future Solution Candidate:** Pick-path guidance from a location model. *[Automation: Medium · AI: Medium · Robotics: High]*
**Research References:** Ch11; PB-10; DP-4; WF-18; E04.

#### PRB-041 · False stockouts: the screen says none while a carton holds it
**Category:** Inventory · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The bitterest stockouts are false ones born of his own broken records — the screen says zero while a carton holds the item — losing a sale on medicine he actually has and depositing trust into a rival's reputation.
**Observed Evidence:** "False stockouts: screen says none while a carton holds it"; "losing sales on medicine he actually had" **[Ch19 INT-2, SWF-1, cross-cut]**.
**Time Lost:** N/A · **Financial Impact:** High (lost sales + lost customers) · **Compliance Risk:** Medium (inaccurate records)
**Current Workaround:** Answer availability from memory + a physical look, not the screen.
**Root Cause:** Recorded ≠ physical stock (from PRB-014, PRB-022). **Trigger:** Availability check on drifted stock. **Who Experiences It:** Pharmacist; customer lost.
**Affected Workflow → Entity → State:** WF-29 Handle Stockout at Counter → E04 Inventory Holding → *recorded zero ≠ physical* → **Ch19**
**Current Software Failure:** Presents a false zero as truth **[Ch19 SWF-1]**.
**Related Problems:** PRB-002, PRB-014, PRB-022, PRB-096.
**Desired Outcome:** Availability answers reconciled to physical reality; drift surfaced, not asserted.
**Success Criteria:** No sale lost to a false zero; the screen invites a check where uncertain.
**Future Solution Candidate:** Continuous reconciliation + uncertainty-aware availability (DP-6/DP-10). *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch19; PB-6; DP-6/DP-10; NN-4; WF-29; E04.

#### PRB-042 · The inter-shop borrow/lend network is systemless
**Category:** Inventory · **Frequency:** Weekly · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** For an urgent stockout the pharmacist borrows a strip from a competitor on nothing but mutual trust; the borrow/lend tally — including scheduled items that must stay traceable across two shops' books — lives in memory.
**Observed Evidence:** "Phoning fellow pharmacists to borrow an urgent strip"; "No support for the systemless inter-shop borrow/lend network" **[Ch19 RT-3, WF-2, SWF-2]**.
**Time Lost:** ~5–10 min/event · **Financial Impact:** Low · **Compliance Risk:** High (scheduled stock traceable across both shops)
**Current Workaround:** Phone + trust + mental tally.
**Root Cause:** No cross-shop stock/traceability channel. **Trigger:** Urgent stockout. **Who Experiences It:** Pharmacist; peer shop.
**Affected Workflow → Entity → State:** WF-30 Inter-Pharmacy Borrowing / Lending → E04 Inventory Holding / E03 BatchLot → *borrowed/lent* → **Ch19**
**Current Software Failure:** No borrow/lend representation **[Ch19 SWF-2]**.
**Related Problems:** PRB-041, PRB-043, PRB-094.
**Desired Outcome:** Borrow/lend recorded with batch traceability across both books.
**Success Criteria:** Every borrowed/lent unit (esp. scheduled) traceable on both sides.
**Future Solution Candidate:** Peer-network stock exchange with traceability. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch19; INV-20; PB-7; DP-16; WF-30; E04/E03.

#### PRB-043 · Wave-like demand versus finite space and capital
**Category:** Inventory · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Demand arrives in unpredictable waves while space and capital are fixed, so the pharmacist perpetually bets one wave behind — stockouts and dead stock are the two failure modes of the same guess.
**Observed Evidence:** "Bets against unpredictable, wave-like demand with finite space/capital"; "always one wave behind demand" **[Ch19 SWF-3, WF-4; Ch20 SWF-2]**.
**Time Lost:** N/A · **Financial Impact:** Severe (stockouts + dead stock) · **Compliance Risk:** Low
**Current Workaround:** Note each "ran out today" and adjust reorder after the fact.
**Root Cause:** No demand-signal modelling under constraints. **Trigger:** Demand spikes/shifts. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-05 Weekly Planning / WF-07 Order Medicines → E04 Inventory Holding → *reorder level* → **Ch19, Ch20**
**Current Software Failure:** No demand forecasting under constraints **[Ch19 SWF-3]**.
**Related Problems:** PRB-001, PRB-041, PRB-044.
**Desired Outcome:** Constraint-aware demand signals that shorten the lag behind demand.
**Success Criteria:** Reorder levels adapt to observed waves, reducing both failure modes.
**Future Solution Candidate:** Demand-sensing replenishment. *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch19, Ch20; PB-20; DP-4; WF-05/WF-07; E04.

#### PRB-044 · Market-wide shortages are absorbed at the counter
**Category:** Inventory · **Frequency:** Monthly · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** During a market-wide shortage no nearby shop can fill, the pharmacist absorbs the failure at the counter — substituting honestly where the doctor allows and bearing bewildered regulars.
**Observed Evidence:** "A market-wide shortage no one nearby can fill"; "Blind to market-wide shortages he must absorb at the counter" **[Ch19 INT-3, SWF-4]**.
**Time Lost:** N/A · **Financial Impact:** Medium · **Compliance Risk:** Medium (substitution must be permitted)
**Current Workaround:** Honest substitution; manage disappointment.
**Root Cause:** No early visibility of upstream shortages. **Trigger:** Supply-side shortage. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-29 Handle Stockout at Counter → E01 Product → *unavailable (market-wide)* → **Ch19**
**Current Software Failure:** No shortage foresight **[Ch19 SWF-4]**.
**Related Problems:** PRB-042, PRB-043, PRB-078.
**Desired Outcome:** Early warning of upstream shortages to pre-empt and substitute deliberately.
**Success Criteria:** Shortages anticipated, not discovered at the counter.
**Future Solution Candidate:** Upstream shortage signals. *[Automation: Medium · AI: High · Robotics: None]*
**Research References:** Ch19; DP-4; WF-29; E01.

---

## CAP-E · Expiry, Returns & Cold Chain
*Expiry is a border guarded on both sides; the return tray is the truest accounting he does, telling only what the clock took and what he could not save (Ch08, Ch22 cross-cuts).*

#### PRB-045 · Short-dated stock is not auto-flagged; it is caught strip by strip
**Category:** Expiry · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Nothing surfaces which lots are short-dated and "burning at the front"; the pharmacist must catch every near-expiry strip by hand, reading dates across thousands of units to sort living from dying.
**Observed Evidence:** "Doesn't flag short-dated stock; he must catch it strip by strip"; "which of his strips are short-dated and burning at the front" **[Ch06 SWF-3; Ch08 MEM, WF-1]**.
**Time Lost:** ~20–40 min/day · **Financial Impact:** Severe (expiry write-off) · **Compliance Risk:** High (expired among saleable = a finding)
**Current Workaround:** Manual strip-by-strip date reading; a monthly return tray.
**Root Cause:** No proactive expiry surfacing per lot. **Trigger:** Restocking / monthly review. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-19 Expiry Monitoring → E03 BatchLot → *Saleable → Short-Dated* → **Ch06, Ch08**
**Current Software Failure:** No short-dated flagging **[Ch06 SWF-3]**.
**Related Problems:** PRB-010, PRB-046, PRB-053, PRB-055.
**Desired Outcome:** Short-dated lots surfaced proactively and actionably (push or return).
**Success Criteria:** "These lots burn out this month" surfaced before the window closes.
**Future Solution Candidate:** Proactive expiry surfacing (DP-18, PB-8). *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch06, Ch08; INV-4/INV-13; PB-8; DP-2; WF-19; E03.

#### PRB-046 · Reading hundreds of silver-on-silver batch/expiry stamps daily
**Category:** Expiry · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** 300–400 batch/manufacture/expiry stamps a day must be read — hunting a tube-light angle for silver-on-silver print — doing months-to-expiry arithmetic automatically, eye-tired under a flickering tube.
**Observed Evidence:** "Reading batch + manufacture + expiry on every strip (3-400/day)"; "Hunting the tube-light angle that reveals silver-on-silver print" **[Ch08 RT-1, RT-2, RT-3, WF-1]**.
**Time Lost:** significant, embedded in every restock · **Financial Impact:** Medium · **Compliance Risk:** Medium
**Current Workaround:** Manual reading + mental arithmetic; angle-hunting under light.
**Root Cause:** Human eyes doing OCR the system could do. **Trigger:** Every restock/verification. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-13 Verify Physical Shipment / WF-19 Expiry Monitoring → E03 BatchLot → *date capture* → **Ch08**
**Current Software Failure:** No capture of dates the eye must read **[Ch08 SWF-1]**.
**Related Problems:** PRB-045, PRB-047, PRB-054.
**Desired Outcome:** Batch/expiry captured by scan/vision, not eyes under a flickering tube.
**Success Criteria:** Dates captured reliably with minimal manual reading.
**Future Solution Candidate:** Vision/OCR batch-expiry capture. *[Automation: High · AI: High · Robotics: Medium]*
**Research References:** Ch08; PB-17; DP-14; WF-13/WF-19; E03.

#### PRB-047 · The physical strip's batch cannot be confirmed against the record
**Category:** Batch Tracking · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The pharmacist reads the batch even when the expiry is fine — purely to keep a future recall answerable — yet the system cannot confirm the physical strip's batch matches the record, leaving recall traceability resting on manual diligence.
**Observed Evidence:** "Reading the batch even when the expiry is fine (recall thread)"; "Can't confirm the physical strip's batch matches the record" **[Ch08 RT-5, WF-4, SWF-2]**.
**Time Lost:** embedded · **Financial Impact:** Medium · **Compliance Risk:** Severe (recall failure)
**Current Workaround:** Manual batch reading against the record.
**Root Cause:** Physical batch not bound to the digital record at any step. **Trigger:** Handling stock / a recall. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-24 Recall Handling → E03 BatchLot → *identity (physical vs record)* → **Ch08**
**Current Software Failure:** No physical↔record batch confirmation **[Ch08 SWF-2]**.
**Related Problems:** PRB-026, PRB-030, PRB-094.
**Desired Outcome:** Batch identity bound physical-to-record so a recall is instantly answerable.
**Success Criteria:** "Do I hold it / did I sell it / to whom" answered from the record (INV-20).
**Future Solution Candidate:** Batch capture + recall query engine. *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch08; INV-6/INV-20; PB-7; DP-16; NN-6; WF-24; E03/E05.

#### PRB-048 · No overnight cold-chain temperature history (unprovable)
**Category:** Compliance · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The temperature display shows only "now"; there is no record of the night's temperature history, so the pharmacist can never *prove* the cold chain held — the fridge check is the most important act of the day and leaves no evidence.
**Observed Evidence:** "System knows how many insulin vials, never whether they're still good"; "No record of overnight temperature history"; "Temperature display holds no memory of the night" **[Ch02 SWF-1/2; Ch03 SWF-1; Ch23 SWF-1]**.
**Time Lost:** daily vigil (see PRB-107) · **Financial Impact:** Severe (a night's fridge stock) · **Compliance Risk:** Severe (INV-8; undemonstrable cold chain)
**Current Workaround:** Read the display twice + eye a vial + press the seal (mostly can't detect damage).
**Root Cause:** No continuous temperature logging. **Trigger:** Overnight/power events; opening. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-01 Store Opening / WF-36 Cold-Chain Verification → E04 Inventory Holding (cold) → *integrity unknown* → **Ch02, Ch03, Ch23**
**Current Software Failure:** No temperature memory **[Ch02 SWF-2]**.
**Related Problems:** PRB-049, PRB-050, PRB-051, PRB-088.
**Desired Outcome:** Continuous, defensible temperature history that proves the chain held (or flags an excursion).
**Success Criteria:** Any period's cold-chain integrity is provable on demand.
**Future Solution Candidate:** Continuous temperature logging → dispensability state. *[Automation: High · AI: Low · Robotics: Medium]*
**Research References:** Ch02/03/23; INV-8; PB-9; DP-14; NN-7; WF-01/WF-36; E04.

#### PRB-049 · Cold-chain damage is invisible to the eye
**Category:** Compliance · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A broken cold chain looks identical to an intact one; the eye-check cannot catch damaged insulin, so appearance is false reassurance and only a temperature record can decide dispensability.
**Observed Evidence:** "The eye-check would catch damaged insulin (it mostly can't)"; "never whether they're still good" **[Ch03 ASM-2; Ch02 SWF-1]**.
**Time Lost:** N/A · **Financial Impact:** High · **Compliance Risk:** Severe (dispensing invisibly-dead medicine)
**Current Workaround:** Eye + seal check (acknowledged insufficient).
**Root Cause:** Damage is physically invisible. **Trigger:** Any excursion. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-36 Cold-Chain Verification → E04 Inventory Holding (cold) → *excursed → non-dispensable* → **Ch02, Ch03**
**Current Software Failure:** Trusts appearance; no integrity state **[Ch02 SWF-1]**.
**Related Problems:** PRB-048, PRB-051, PRB-088.
**Desired Outcome:** Excursion renders stock non-dispensable regardless of appearance (Law VII).
**Success Criteria:** No excursed unit dispensed because it "looks fine".
**Future Solution Candidate:** Excursion detection driving a non-dispensable state. *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch02, Ch03; INV-8; PB-9; DP-14; NN-7; WF-36; E04.

#### PRB-050 · Overnight power/inverter failure risks the fridge stock
**Category:** Compliance · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The whole fridge stock depends on an inverter of unknown battery age holding through the night; failure is silent and invisible, and the pharmacist sleeps "on guard" over an unseen refrigerator.
**Observed Evidence:** "The inverter held through the night" (assumption, risk: ruined insulin, invisible); "sleeping on guard over an unseen refrigerator" **[Ch02 ASM-1, MEM, EMO]**.
**Time Lost:** N/A · **Financial Impact:** Severe · **Compliance Risk:** Severe
**Current Workaround:** Worry; morning inspection; inverter maintenance from memory.
**Root Cause:** No monitoring/alerting on power or fridge health. **Trigger:** Power cut / inverter failure. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-36 Cold-Chain Verification → E04 Inventory Holding (cold) → *at risk* → **Ch02**
**Current Software Failure:** No power/fridge-health monitoring **[Ch02 SWF-2]**.
**Related Problems:** PRB-048, PRB-049, PRB-107.
**Desired Outcome:** Real-time power/temperature alerting so a failure is known, not discovered.
**Success Criteria:** An overnight excursion raises an alert, not a morning guess.
**Future Solution Candidate:** IoT power/temperature monitoring + alerting. *[Automation: High · AI: Low · Robotics: Medium]*
**Research References:** Ch02; INV-8; PB-9; DP-14; WF-36; E04.

#### PRB-051 · A borderline-warm cold arrival is recorded nowhere
**Category:** Receiving Stock · **Frequency:** Weekly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A cold item arriving borderline-warm (half-thawed gel pack) is refrigerated and "noted mentally" — its compromised journey recorded nowhere, so a possibly-excursed unit re-enters saleable stock on trust.
**Observed Evidence:** "Refrigerate the borderline-warm cold item + note it mentally"; "Can't prove the cold item's journey temperature" **[Ch06 DEC-4, MEM, SWF-2]**.
**Time Lost:** N/A · **Financial Impact:** High · **Compliance Risk:** Severe (INV-8 in transit)
**Current Workaround:** Mental note; refrigerate and hope.
**Root Cause:** No in-transit temperature record or excursion capture at goods-in. **Trigger:** Warm cold-item arrival. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-36 / WF-13 → E04 Inventory Holding (cold) → *arrival excursion pending judgement* → **Ch06**
**Current Software Failure:** No journey-temperature proof **[Ch06 SWF-2]**.
**Related Problems:** PRB-048, PRB-049, PRB-017, PRB-088.
**Desired Outcome:** Arrival excursions captured and dispositioned (non-dispensable pending judgement).
**Success Criteria:** A warm arrival is flagged and dispositioned, never silently shelved.
**Future Solution Candidate:** Cold-chain arrival check + disposition (WF-36). *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch06; INV-8; PB-9; DP-14; NN-7; WF-36/WF-13; E04.

#### PRB-052 · FEFO rotation depends on him fighting his own hurry
**Category:** Expiry · **Frequency:** Daily · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** First-expiry-first-out rotation — lifting old stock forward, sliding new behind — must be performed against his own hurry on every restock; on busy days rotation slips and short-dated strips sink to the back to die.
**Observed Evidence:** "FEFO rotation: lifting old stock forward, sliding new behind"; "rotation held on busy days (it doesn't always)" **[Ch08 RT-4, WF-2; Ch11 RT-2, DEC-3]**.
**Time Lost:** embedded in restock · **Financial Impact:** High (buried short-dated = write-off) · **Compliance Risk:** High (expired among saleable)
**Current Workaround:** Manual rotation discipline every restock.
**Root Cause:** No system support for placement/rotation order. **Trigger:** Restocking. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-16 Shelf Medicines → E03 BatchLot → *rotation (FEFO placement)* → **Ch08, Ch11**
**Current Software Failure:** No rotation support **[Ch08 SWF-1]**.
**Related Problems:** PRB-045, PRB-054, PRB-055.
**Desired Outcome:** Placement guidance enforcing first-expiry-forward (INV-9), overridable per POL-2.
**Success Criteria:** Earliest-expiring lot positioned to be offered first, reliably.
**Future Solution Candidate:** FEFO placement guidance. *[Automation: Medium · AI: Low · Robotics: High]*
**Research References:** Ch08, Ch11; INV-9/POL-2; PB-8; DP-19; WF-16; E03.

#### PRB-053 · The short-dated "reach behind" (trust over margin) is unrepresented
**Category:** Expiry · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Inside a sale, the pharmacist sometimes reaches *behind* a short-dated strip to give a trusting customer a longer-dated one (trust over margin) — the sanctioned FEFO exception (POL-2) — a judgement the system cannot represent, and equally cannot represent honoring FEFO by default.
**Observed Evidence:** "Reach behind a short-dated strip to give a trusting customer a longer-dated one (trust > margin)"; "No representation of the short-dated 'reach behind' decision" **[Ch08 DEC-1, WF-3, SWF-3]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Silent human judgement inside the sale.
**Root Cause:** No model for an overridable dispense-order decision. **Trigger:** Dispensing near-expiry stock. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E03 BatchLot → *Short-Dated (dispense choice)* → **Ch08**
**Current Software Failure:** No representation of the reach-behind **[Ch08 SWF-3]**.
**Related Problems:** PRB-052, PRB-045.
**Desired Outcome:** FEFO proposed by default, pharmacist's trust-override honoured and recorded (POL-2, propose-don't-dispose).
**Success Criteria:** The default is first-expiry; the human override is easy and logged.
**Future Solution Candidate:** Dispense-lot suggestion with override (DP-19). *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch08; INV-9/POL-2; PB-8/PB-19; DP-19; WF-25; E03.

#### PRB-054 · The expiry list misses mis-keyed dates and strips that sink to the back
**Category:** Expiry · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The computer's expiry list is only as true as its (corruptible) entries — it misses mis-keyed dates, loose/cut-strip dates, and strips that sank to the back — so the shelves must still be hunted by hand.
**Observed Evidence:** "Expiry list only as true as the (corrupted) entries beneath it"; "Expiry list misses mis-keyed/return/cut-strip dates; shelves still hunted by hand" **[Ch08 SWF-1; Ch22 SWF-1, ASM]**.
**Time Lost:** the monthly shelf-back hunt · **Financial Impact:** High · **Compliance Risk:** High
**Current Workaround:** Hunt the dark backs of deep shelves by hand.
**Root Cause:** Entry corruption + no reconciliation to physical dates. **Trigger:** Relying on the expiry list. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-19 Expiry Monitoring → E03 BatchLot → *expiry (recorded vs physical)* → **Ch08, Ch22**
**Current Software Failure:** Expiry list untrustworthy; hand-hunt remains **[Ch22 SWF-1]**.
**Related Problems:** PRB-045, PRB-046, PRB-052.
**Desired Outcome:** An expiry list trustworthy enough to replace the shelf-back hunt.
**Success Criteria:** No dying strip discovered only by a manual back-of-shelf hunt.
**Future Solution Candidate:** Reliable date capture + reconciled expiry surfacing. *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch08, Ch22; INV-4; PB-4/PB-8; DP-10; WF-19; E03.

#### PRB-055 · The return window per company lives in his head; value dies in it
**Category:** Returns · **Frequency:** Monthly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Each company's return window (a cut-off *before* expiry) and its returnability rules live only in memory; strips forgotten past the window — or that sank to the back — can no longer be recovered, and non-returnable-company stock must simply be eaten.
**Observed Evidence:** "The return window (before expiry) closing on forgotten strips"; "Per-company returnability + windows live in his head"; "Non-returnable-company stock that must simply be eaten" **[Ch22 INT-1, INT-2, SWF-3, DEC-4]**.
**Time Lost:** part of the monthly return hour · **Financial Impact:** Severe (lost recoverable value) · **Compliance Risk:** Medium
**Current Workaround:** Memory of windows + monthly tray-building.
**Root Cause:** No per-supplier return-policy model or window alerting. **Trigger:** Approaching return windows. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-20 Expiry Return Processing → E12 Return Consignment → *within/after window* → **Ch22**
**Current Software Failure:** Windows/returnability in his head **[Ch22 SWF-3]**.
**Related Problems:** PRB-045, PRB-054, PRB-056.
**Desired Outcome:** Return windows and per-company returnability tracked with timely alerts.
**Success Criteria:** No recoverable strip lost to a forgotten window.
**Future Solution Candidate:** Return-window tracking + supplier-policy model. *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch22; INV-13; PB-8; DP-4; WF-20; E12.

#### PRB-056 · A return is a disputed negotiation, not money until a chased credit note lands
**Category:** Returns · **Frequency:** Monthly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A return sent is not money recovered; the distributor disputes count/condition and only a chased, disputed credit note becomes value — while the truly expired must be kept absolutely separate and properly disposed.
**Observed Evidence:** "A return sent is not money until a chased, disputed credit note lands"; "Keeping the truly expired absolutely separate for disposal" **[Ch22 SWF-2, WF-3, RT-6, DEC-3]**.
**Time Lost:** ~the melancholy monthly hour · **Financial Impact:** Severe (only a fraction recovered) · **Compliance Risk:** High (expired separation/disposal; INV-5, CON-9)
**Current Workaround:** Sort → list → send → chase; keep expired in a separate bin.
**Root Cause:** No return-lifecycle tracking or disposal record. **Trigger:** Monthly returns. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-21 Distributor Return Dispatch & Credit Recovery / WF-37 Expired-Stock Disposal → E12 Return Consignment / E11 Credit Note → *Sent → Disputed → Credited* ↔ *Disposed* → **Ch22**
**Current Software Failure:** Returns/CN/disposal untracked **[Ch22 SWF-2, SWF-4]**.
**Related Problems:** PRB-025, PRB-055, PRB-024.
**Desired Outcome:** Return → credit-note → settlement tracked; expired disposal provably recorded.
**Success Criteria:** Every return chased to settlement; every expired unit provably separated and disposed.
**Future Solution Candidate:** Return & disposal lifecycle tracking. *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch22; INV-5/INV-13/CON-9; PB-8; DP-16/DP-17; WF-21/WF-37; E12/E11.

## CAP-F · Selling, Billing & Cash
*The bill is "for me, not the customer" — the knot holding stock, cash, tax, and traceability true; each shortcut buys 27 seconds now and sells a slow chaos later (Ch16 cross-cut).*

#### PRB-057 · A "bill later" obligation has no trigger and is silently dropped
**Category:** Selling · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** "Bill later, I'm in a hurry" creates a deferred obligation with no trigger to complete it — "later has no trigger" — so the record is quietly lost unless the pharmacist refuses the deferral.
**Observed Evidence:** "Bill now, refuse 'bill later' — 'later has no trigger'"; "No trigger for a deferred obligation ('later')" **[Ch01 DEC-4, SWF-3]**.
**Time Lost:** N/A · **Financial Impact:** Medium · **Compliance Risk:** High (unrecorded sale; stock/tax)
**Current Workaround:** Refuse deferral; bill now.
**Root Cause:** No mechanism to hold and resurface a deferred obligation. **Trigger:** Customer defers billing. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale → *incomplete/deferred* → **Ch01**
**Current Software Failure:** No deferred-obligation trigger **[Ch01 SWF-3]**.
**Related Problems:** PRB-060, PRB-067, PRB-090.
**Desired Outcome:** Deferred/parked sales tracked and resurfaced until completed.
**Success Criteria:** No "bill later" silently evaporates.
**Future Solution Candidate:** Parked-sale tracking with reminders (DP-8). *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch01; PB-3/PB-5; DP-8; WF-25; E18.

#### PRB-058 · Triple-read (strip ↔ carton ↔ screen) on every dispense
**Category:** Dispensing · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** Every sale demands a triple-read — carton → foil → screen — because the practiced reach must not replace the label read and the strip must match its carton and the screen; the system counts stock but can't confirm the strip matches the carton.
**Observed Evidence:** "Comparing screen vs strip before pressing Enter"; "Counts stock but can't confirm strip matches carton"; "Triple-read dispensing check (carton → foil → screen)" **[Ch01 RT-1/RT-3, WF-2, SWF-1]**.
**Time Lost:** seconds × every sale · **Financial Impact:** Low · **Compliance Risk:** High (wrong-strength dispense)
**Current Workaround:** Manual triple-read every time.
**Root Cause:** No system confirmation of strip↔carton↔record. **Trigger:** Every dispense. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E17 Dispense → *verification* → **Ch01**
**Current Software Failure:** Can't confirm strip matches carton **[Ch01 SWF-1]**.
**Related Problems:** PRB-029, PRB-071, PRB-074.
**Desired Outcome:** Assisted verification that the dispensed unit matches the intended product/strength.
**Success Criteria:** Wrong-strength/wrong-strip catches without slowing the safe pharmacist.
**Future Solution Candidate:** Scan/vision dispense verification (second reader, PB-2). *[Automation: Medium · AI: High · Robotics: Medium]*
**Research References:** Ch01; PB-2; DP-10; WF-25; E17.

#### PRB-059 · Slow computer/printer latency injected into a time-critical sale
**Category:** Selling · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** A slow computer boot and a spinner mid-sale insert machine latency into time-critical moments before a waiting customer, adding pressure exactly where speed on the mechanical step is safe and wanted.
**Observed Evidence:** "Slow computer/printer spinner"; "Slow boot inserts machine latency into a time-critical open" **[Ch01 INT-3; Ch03 SWF-3]**.
**Time Lost:** ~seconds–minutes/event · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Overlap dead time (do cash while it boots); wait.
**Root Cause:** Slow/unresponsive tooling on the mechanical path. **Trigger:** Boot / print / lookup. **Who Experiences It:** Pharmacist; customer.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale → *processing* → **Ch01, Ch03**
**Current Software Failure:** Latency on the fast path **[Ch03 SWF-3]**.
**Related Problems:** PRB-060, PRB-064.
**Desired Outcome:** Instant response on mechanical steps (speed where safety doesn't live, PB-12).
**Success Criteria:** No machine latency on lookups/billing of routine sales.
**Future Solution Candidate:** Local-first, fast counter path (DP-13). *[Automation: High · AI: None · Robotics: None]*
**Research References:** Ch01, Ch03; PB-12; DP-3/DP-13; WF-25; E18.

#### PRB-060 · The "no bill / kaccha slip" temptation undermines the four knots
**Category:** Selling · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Customers refuse bills or a regular feels a bill insults the friendship, tempting a rough "kaccha" slip that captures no tax and reduces no stock; skipping the bill unties the four knots (stock, cash, tax, traceability) the pharmacist keeps for himself.
**Observed Evidence:** "Bill nahi chahiye as the customer turns to leave"; "Refuse the rough kaccha slip in favour of the real bill"; "fifty skipped = meaningless books" **[Ch16 INT-1/INT-2, DEC-1/DEC-2, ASM]**.
**Time Lost:** N/A · **Financial Impact:** High (books/tax/stock integrity) · **Compliance Risk:** Severe (unrecorded sales; reconciliation)
**Current Workaround:** Make the bill anyway; blame "the system" to save face.
**Root Cause:** Billing friction + social pressure make skipping attractive. **Trigger:** Customer declines a bill. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale → *recorded vs skipped* → **Ch16**
**Current Software Failure:** Slow/jamming printer makes the shortcut attractive **[Ch16 SWF-2]**.
**Related Problems:** PRB-057, PRB-061, PRB-062, PRB-067.
**Desired Outcome:** Billing so frictionless that the honest record is the easy path (DP-15).
**Success Criteria:** Every sale recorded without a social/logistical penalty.
**Future Solution Candidate:** Frictionless, fast, always-available billing. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch16; PB-3/PB-14; DP-15; NN-11; WF-25; E18.

#### PRB-061 · A complete-looking but careless (false) bill is trusted by the system
**Category:** Selling · **Frequency:** Daily · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Billing a "close-enough" item or a wrong-but-confident line produces a complete-looking bill the system trusts — a lie recorded as fact that drifts shelf from record and detonates at inspection; a false record is worse than a missing one.
**Observed Evidence:** "A 'complete-looking' careless bill records a lie the system trusts"; "a lying record is worse than a missing one" **[Ch16 SWF-3, MEM]**.
**Time Lost:** downstream · **Financial Impact:** High · **Compliance Risk:** Severe (false record; NN-5)
**Current Workaround:** Discipline to bill the exact confirmed item/batch.
**Root Cause:** No guard against confident-but-wrong entries. **Trigger:** Grabbing a close match under pressure. **Who Experiences It:** Pharmacist; inspection.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale → *line (unverified)* → **Ch16**
**Current Software Failure:** Trusts a careless complete bill **[Ch16 SWF-3]**.
**Related Problems:** PRB-022, PRB-060, PRB-081 (false name).
**Desired Outcome:** Bills reflect the exact confirmed item/batch; wrong-but-close blocked or flagged.
**Success Criteria:** No confidently-false bill; provisional lines visible as such.
**Future Solution Candidate:** Bill-line verification against confirmed batch (DP-10). *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch16; PB-15; DP-10/DP-17; NN-5; WF-25; E18.

#### PRB-062 · A scheduled item billed as a general item to dodge the register
**Category:** Compliance · **Frequency:** Weekly · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Under pressure there is a temptation to bill a scheduled drug as a general item to avoid the register step — a false record that is precisely the debt that comes due at inspection.
**Observed Evidence:** "The temptation to bill a scheduled drug as a general item"; "scheduled meds need a proper recorded bill" **[Ch16 CMP; Ch13 DEC-2]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Severe (scheduled mis-billing)
**Current Workaround:** Discipline to bill scheduled correctly and make the register entry.
**Root Cause:** Register step is friction under a watching queue. **Trigger:** A scheduled sale in a rush. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-27 Dispense Scheduled Medicines → E20 Scheduled Sale Register Entry → *required vs skipped* → **Ch16, Ch13**
**Current Software Failure:** Doesn't enforce scheduled classification/register inline **[Ch16 CMP]**.
**Related Problems:** PRB-061, PRB-075, PRB-101.
**Desired Outcome:** Scheduled items unmistakably classified; register enforced inline and unskippable (DP-15).
**Success Criteria:** A scheduled item cannot be billed as general or finalised without its register entry.
**Future Solution Candidate:** Schedule-aware billing with enforced register. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch16, Ch13; PB-14; DP-15; NN-11; WF-27; E20.

#### PRB-063 · Loose/cut-strip sales the billing system cannot represent
**Category:** Selling · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The system cannot hold loose tablets or cut strips, so those sales are lined up manually — drifting shelf from record and widening the physical/recorded gap with every compassionate cut.
**Observed Evidence:** "Manually lining up loose/cut-strip sales the system can't hold"; "Can't represent loose tablets / cut strips, forcing manual drift" **[Ch16 RT-4, SWF-1; Ch04 SWF-3]**.
**Time Lost:** seconds × many/day · **Financial Impact:** Medium · **Compliance Risk:** High (traceability/drift)
**Current Workaround:** Manual line entry; carry the orphan part-strip in memory.
**Root Cause:** No sub-pack sale model. **Trigger:** A loose/cut sale. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E18 Sale / E03 BatchLot → *loose line (identity-severed)* → **Ch04, Ch16**
**Current Software Failure:** No loose/cut representation **[Ch16 SWF-1]**.
**Related Problems:** PRB-030, PRB-068.
**Desired Outcome:** Loose/cut sales representable and reconciled (with explicit severance).
**Success Criteria:** Loose sales reduce stock correctly and record the orphan remainder.
**Future Solution Candidate:** Sub-pack sale + orphan-strip tracking. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch04, Ch16; INV-7; PB-7; DP-16; WF-25; E18/E03.

#### PRB-064 · Slow-coin counting while the queue waits
**Category:** Physical Labour · **Frequency:** Daily · **Severity:** Low · **Stress Level:** Moderate · **Priority:** P3
**Detailed Description:** Counting slow coins from a poor or elderly customer while a queue builds is unavoidable friction that stacks onto queue-management labour.
**Observed Evidence:** "Counting slow coins while the queue waits" **[Ch04 RT-7]**.
**Time Lost:** ~1–2 min/event · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Patience; keep the queue managed.
**Root Cause:** Cash handling is inherently slow. **Trigger:** Coin payment. **Who Experiences It:** Pharmacist; queue.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E19 Payment → *cash tender* → **Ch04**
**Current Software Failure:** No help with the cash-float/change friction **[Ch02 SWF-5]**.
**Related Problems:** PRB-066, PRB-031.
**Desired Outcome:** Faster settlement options; change math instant.
**Success Criteria:** Cash handling doesn't stall the queue.
**Future Solution Candidate:** Fast tender + change computation; digital payment nudge. *[Automation: Medium · AI: Low · Robotics: Low]*
**Research References:** Ch04; DP-3; WF-25; E19.

#### PRB-065 · Thin/absent billing history for no-name cash customers
**Category:** Selling · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Low · **Priority:** P2
**Detailed Description:** Cash "bohni" customers with no name leave a thin or absent billing history, so safety context (duplication, adherence) and any recall trace cannot attach — the poorest customers create the least-recordable sales.
**Observed Evidence:** "Thin/absent billing history for cash bohni customers with no name"; "the poorest customers create the least-recordable sales" **[Ch04 SWF-4, cross-cut]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Medium (traceability gaps)
**Current Workaround:** Accept the gap; hold context in memory where possible.
**Root Cause:** Anonymous cash sales carry no identity to attach history to. **Trigger:** No-name cash sale. **Who Experiences It:** Pharmacist; patient safety.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E16 Customer / E18 Sale → *anonymous* → **Ch04**
**Current Software Failure:** No lightweight identity/continuity for anonymous sales **[Ch04 SWF-4]**.
**Related Problems:** PRB-080, PRB-081, PRB-084.
**Desired Outcome:** Optional lightweight continuity without coercing identity (tolerate anonymity; DP-11, PB-22).
**Success Criteria:** History attaches when possible; anonymity respected when required.
**Future Solution Candidate:** Optional customer linkage (e.g., phone) with dignity. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch04; CON-1/CON-2; PB-13/PB-22; WF-25; E16.

#### PRB-066 · Opening cash-float and change management is unsupported
**Category:** Payments · **Frequency:** Daily · **Severity:** Low · **Stress Level:** Moderate · **Priority:** P3
**Detailed Description:** The opening float and small-change readiness — which anchors the day's reconciliation — is counted and planned by hand with no support.
**Observed Evidence:** "Counting the opening cash float"; "No support for the opening-float count that anchors the day"; "No help with the daily cash-float/change problem" **[Ch03 RT-6, SWF-4; Ch02 SWF-5]**.
**Time Lost:** ~5 min/day · **Financial Impact:** Low · **Compliance Risk:** Low
**Current Workaround:** Manual float count and change planning.
**Root Cause:** No cash-drawer/float tooling. **Trigger:** Opening. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-01 Store Opening / WF-03 Cash Reconciliation → E25 Daily Cash Reconciliation → *opening float* → **Ch02, Ch03**
**Current Software Failure:** No float support **[Ch03 SWF-4]**.
**Related Problems:** PRB-064, PRB-067.
**Desired Outcome:** Float and change tracked as part of the day's reconciliation.
**Success Criteria:** Opening float recorded; change readiness visible.
**Future Solution Candidate:** Cash-drawer/float management. *[Automation: Medium · AI: None · Robotics: None]*
**Research References:** Ch02, Ch03; DP-4; WF-01/WF-03; E25.

#### PRB-067 · The nightly cash reconciliation ends in a "sick little mystery"
**Category:** Payments · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** The day's discipline is judged nightly by whether the drawer reconciles or leaves "a sick little mystery"; unentered loose-cash sales, deliveries, and udhar make the tally hard to close honestly.
**Observed Evidence:** "the nightly reckoning (a reconciling drawer vs a sick little mystery)"; "Track any loose-cash sale still owing an entry" **[Ch16 WF-4, DEC-4, cross-cut]**.
**Time Lost:** ~15–30 min/night · **Financial Impact:** Medium · **Compliance Risk:** Medium
**Current Workaround:** Manual nightly reconciliation; mental tracking of loose-cash owed entries.
**Root Cause:** Multiple unreconciled cash streams (loose sales, delivery, udhar). **Trigger:** Closing. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-03 Cash Reconciliation / WF-02 Store Closing → E25 Daily Cash Reconciliation → *reconciled vs discrepant* → **Ch16**
**Current Software Failure:** Loose-cash sales owed an entry tracked only in memory **[Ch16 SWF-1]**.
**Related Problems:** PRB-057, PRB-060, PRB-091, PRB-097.
**Desired Outcome:** A reconciliation that closes honestly with all cash streams accounted.
**Success Criteria:** The drawer reconciles; no unexplained nightly mystery.
**Future Solution Candidate:** Unified daily cash reconciliation across streams. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch16; PB-3; DP-17; WF-03/WF-02; E25.

---

## CAP-G · Dispensing & Clinical Safety
*He is the last reader between a hurried pen and a trusting hand; read right, no one knows there was anything to read — read wrong, the error travels home in a paper bag (Ch13 cross-cut).*

#### PRB-068 · Duplication screening is held only in the pharmacist's head
**Category:** Dispensing · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Moderate · **Priority:** P1
**Detailed Description:** A "just give me X" request is screened for a duplicated molecule or dangerous collision from memory alone — the familiar "we use it" being the very trap — and the system records the sale, never the screening or the risk caught.
**Observed Evidence:** "Screen the Crocin buyer for paracetamol duplication"; "'we use it' = safe to hand over" (risk: duplication/overdose); "Records the sale, not the disclosed second drug or the warning" **[Ch01 DEC-2, WF-3, SWF-2; Ch04 ASM-2]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Medium · **(Safety risk: High)**
**Current Workaround:** Mental duplication/interaction screen from what the customer discloses.
**Root Cause:** No medication history to screen against. **Trigger:** An OTC/repeat request. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E15 Patient / E14 Regimen → *(no history to screen)* → **Ch01, Ch04**
**Current Software Failure:** No duplication/interaction screening **[Ch01 SWF-2]**.
**Related Problems:** PRB-036, PRB-080, PRB-081.
**Desired Outcome:** Duplication/interaction flags from the patient's whole situation, surfaced for the pharmacist to weigh.
**Success Criteria:** A likely duplication is flagged for judgement, not missed for lack of data.
**Future Solution Candidate:** Medication-history screening (decision support). *[Automation: Medium · AI: High · Robotics: None]*
**Research References:** Ch01, Ch04; PB-2/PB-11; DP-11; WF-25; E15/E14.

#### PRB-069 · An empty, worn strip is the only "prescription"
**Category:** Dispensing · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Customers know only the strip, not the medicine; identifying a drug from a worn, half-erased empty strip — confirming a faded strength rather than guessing — is routine detective work the system cannot assist.
**Observed Evidence:** "Reading a worn empty strip to identify a medicine"; "the customer knows only the strip"; "Refuse to guess the worn strength; confirm it" **[Ch04 RT-1/RT-2, ASM-1, DEC-1, WF-1]**.
**Time Lost:** ~1–2 min/event · **Financial Impact:** Low · **Compliance Risk:** Medium (mis-identification)
**Current Workaround:** Read the worn foil; confirm strength; refuse to guess.
**Root Cause:** No visual identification aid. **Trigger:** Customer presents an empty strip. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E01 Product → *identification* → **Ch04**
**Current Software Failure:** No worn-strip identification support **[Ch04 SWF-2]**.
**Related Problems:** PRB-058, PRB-071.
**Desired Outcome:** Visual identification assistance that proposes a match to confirm (never auto-accept).
**Success Criteria:** Faster confident identification without guessing.
**Future Solution Candidate:** Image-based product identification. *[Automation: Low · AI: High · Robotics: None]*
**Research References:** Ch04; PB-6; DP-19; WF-25; E01.

#### PRB-070 · Pediatric dosing by weight, read-back, and antibiotic refusal
**Category:** Dispensing · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A frightened parent's "give something strong" is met with a weight-based paracetamol dose, a read-back, a refusal of the antibiotic without a prescription, and a doctor referral — clinical safety work recorded nowhere but as a strip sold.
**Observed Evidence:** "Give paracetamol syrup by weight; refuse the antibiotic; send to doctor"; "Records a strip sold, not the refusal, dose taught, or doctor referral" **[Ch04 DEC-3, WF-3, SWF-2]**.
**Time Lost:** ~2–5 min/event · **Financial Impact:** Low · **Compliance Risk:** High (OTC/scope; antibiotic without Rx) · **(Safety risk: High)**
**Current Workaround:** Manual weight-dosing, read-back, refusal, referral.
**Root Cause:** No dosing aid or record of counsel/refusal. **Trigger:** Pediatric OTC request. **Who Experiences It:** Pharmacist; child.
**Affected Workflow → Entity → State:** WF-26 Prescription Intake & Verification → E13 Prescription / E17 Dispense → *counsel/refuse* → **Ch04**
**Current Software Failure:** Records the strip, not the safety act **[Ch04 SWF-2]**.
**Related Problems:** PRB-074, PRB-081, PRB-073.
**Desired Outcome:** Weight-dosing support and a record of counsel/refusal/referral (carefulness leaves a receipt).
**Success Criteria:** The safety act is captured, not just the sale.
**Future Solution Candidate:** Dosing calculator + counsel/refusal capture. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch04; PB-2/PB-3; DP-11; WF-26; E13/E17.

#### PRB-071 · Deciphering doctors' handwriting from converging clues
**Category:** Dispensing · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Illegible prescriptions are resolved from every clue at once — speciality, likely diagnosis, strengths made — and, when a reading could genuinely go two ways, by phoning the clinic rather than inferring; the system can neither read the scrawl nor resolve it from clinical pattern.
**Observed Evidence:** "Deciphering doctors' handwriting from every clue at once"; "Phone the clinic when a reading could genuinely go two ways"; "Can't read handwriting or resolve it from clinical pattern" **[Ch13 RT-1, DEC-1, WF-1, SWF-1]**.
**Time Lost:** ~2–5 min/event (more if calling) · **Financial Impact:** Low · **Compliance Risk:** High (wrong drug/strength) · **(Safety risk: High)**
**Current Workaround:** Detective reading; call the clinic on genuine ambiguity.
**Root Cause:** Handwritten, ambiguous prescriptions. **Trigger:** An illegible Rx. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-26 Prescription Intake & Verification → E13 Prescription → *reading/verify* → **Ch13**
**Current Software Failure:** Can't read or resolve handwriting **[Ch13 SWF-1]**.
**Related Problems:** PRB-069, PRB-073, PRB-058.
**Desired Outcome:** Reading assistance that proposes likely resolutions from clinical pattern for the pharmacist to confirm.
**Success Criteria:** Ambiguous scripts resolved faster and more safely; genuine two-way readings still escalate to the clinic.
**Future Solution Candidate:** Prescription OCR/NLP with clinical-pattern suggestion (propose, confirm). *[Automation: Low · AI: High · Robotics: None]*
**Research References:** Ch13; PB-2/PB-19; DP-19; WF-26; E13.

#### PRB-072 · The contemporaneous scheduled register under crowd pressure
**Category:** Compliance · **Frequency:** Daily · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The scheduled-medicine register (patient/drug/qty/doctor/date) must be made *then and there*, never "later" — yet impatience is the single greatest pressure to postpone it into forgetting, and the system gives no support for the contemporaneous entry under a watching queue.
**Observed Evidence:** "Make the register entry now, never 'later'"; "Impatience is the greatest pressure toward skipping the scheduled register entry"; "No support for the contemporaneous register under crowd pressure" **[Ch13 RT-3, DEC-2, WF-2, SWF-4; Ch12 CMP]**.
**Time Lost:** ~1–2 min/event · **Financial Impact:** Low · **Compliance Risk:** Severe (scheduled register)
**Current Workaround:** Discipline to enter now against the queue.
**Root Cause:** Register is friction at the worst moment; postponement = burial. **Trigger:** A scheduled dispense in a rush. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-27 Dispense Scheduled Medicines → E20 Scheduled Sale Register Entry → *Required → Recorded* → **Ch12, Ch13**
**Current Software Failure:** No fast, enforced contemporaneous register **[Ch13 SWF-4]**.
**Related Problems:** PRB-062, PRB-101, PRB-031.
**Desired Outcome:** A fast, inline, unskippable register capture that survives rush and interruption (DP-15).
**Success Criteria:** No scheduled dispense finalises without its register entry, ever.
**Future Solution Candidate:** Inline scheduled-register capture. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch12, Ch13; PB-3/PB-14; DP-15; NN-11; WF-27; E20.

#### PRB-073 · Prescription genuineness/currency check and gentle refusal of forgeries
**Category:** Compliance · **Frequency:** Weekly · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A presented prescription may be forged, reused, altered, or stale; the pharmacist must verify it is genuine and current and refuse gently (without accusation) when it is not — the system cannot distinguish a current prescription from a reused one.
**Observed Evidence:** "Verifying a prescription is genuine and current"; "Refuse gently, without accusation, a suspect prescription"; "Can't distinguish a current prescription from a stale/reused one" **[Ch13 RT-4, DEC-5, WF-4, SWF-3]**.
**Time Lost:** ~2–5 min/event · **Financial Impact:** Low · **Compliance Risk:** Severe (dispensing on an invalid Rx)
**Current Workaround:** Manual genuineness/currency judgement; gentle refusal.
**Root Cause:** No prescription validity/history tracking. **Trigger:** A suspect or reused Rx. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-26 Prescription Intake & Verification → E13 Prescription → *Presented → Verified/Refused* → **Ch13**
**Current Software Failure:** No currency/reuse detection **[Ch13 SWF-3]**.
**Related Problems:** PRB-071, PRB-072, PRB-081.
**Desired Outcome:** Prescription currency/reuse tracked so a stale/reused script is flagged.
**Success Criteria:** Reused/expired prescriptions surfaced; refusals recorded.
**Future Solution Candidate:** Prescription validity/history tracking. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch13; PB-2/PB-14; DP-11; WF-26; E13.

#### PRB-074 · Spoken counselling (BF/AF, drowsiness, finish the course) is unrecorded
**Category:** Dispensing · **Frequency:** Continuous · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The pharmacist counsels the spoken half the doctor had no time for — before/after food, drowsiness, finishing the course — which the system never records, and which is lost entirely between counter and doorstep on deliveries.
**Observed Evidence:** "Counselling the spoken half (BF/AF, drowsiness, finish course)"; "Records a drug name, not the reading, verifying, or counselling"; "Spoken counsel often lost between counter and doorstep" **[Ch13 RT-5, WF-5, SWF-2; Ch18 SWF-4]**.
**Time Lost:** ~1–2 min/event · **Financial Impact:** Low · **Compliance Risk:** Medium · **(Care value: High)**
**Current Workaround:** Verbal counsel; hope it travels.
**Root Cause:** No structured counselling capture/delivery. **Trigger:** Every dispense; every delivery. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-25/WF-27 → E17 Dispense → *counsel* → **Ch13, Ch18**
**Current Software Failure:** No counsel record/delivery **[Ch13 SWF-2]**.
**Related Problems:** PRB-070, PRB-092, PRB-081.
**Desired Outcome:** Counselling captured and, for deliveries, travelling with the medicine.
**Success Criteria:** Instructions reach the patient even at a distance; recorded when given.
**Future Solution Candidate:** Counsel capture + patient-facing instructions. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch13, Ch18; PB-11; DP-11; WF-25/WF-27; E17.

#### PRB-075 · Honest brand substitution (explained, chosen) versus a silent swap
**Category:** Dispensing · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** When substituting a same-molecule brand, the pharmacist explains it openly and lets the patient choose — some fear a different box — never a silent swap; the system offers no support for an explained, chosen, recorded substitution.
**Observed Evidence:** "Offer a brand substitute openly, let the patient choose"; "Honest brand substitution (explained, chosen), never a silent swap" **[Ch13 DEC-3, WF-3]**.
**Time Lost:** ~1 min/event · **Financial Impact:** Low · **Compliance Risk:** Medium (substitution rules)
**Current Workaround:** Verbal explanation and patient choice.
**Root Cause:** No substitution model that records the choice. **Trigger:** Stockout/price/availability substitution. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-25 Sell Medicines → E17 Dispense → *substitution* → **Ch13**
**Current Software Failure:** No explained-substitution support **[Ch13 SWF-2]**.
**Related Problems:** PRB-012, PRB-044, PRB-078.
**Desired Outcome:** Substitutions surfaced with equivalence and recorded as chosen, never silent.
**Success Criteria:** Every substitution is explained, chosen, and logged.
**Future Solution Candidate:** Substitution support with recorded consent. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch13; PB-19; DP-11; WF-25; E17.

#### PRB-076 · The "same as always" trap — history mistaken for authorization
**Category:** Dispensing · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** For chronic patients, "same insulin as always" is history, not authorization; the one changed dose is the trap, and a well-feeling thyroid patient cannot safely self-stop — yet the system treats familiarity as safe and cannot flag the drift.
**Observed Evidence:** "Treat 'same insulin' as history, not authorization"; "familiarity with a regular's meds is safe (the one changed dose is the trap)" **[Ch14 DEC-1, ASM-1; Ch13 ASM]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** High (repeat needs valid Rx) · **(Safety risk: High)**
**Current Workaround:** Treat every repeat as needing a current, valid basis.
**Root Cause:** No link between a repeat and a current authorization/regimen drift. **Trigger:** A routine chronic refill. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-28 Chronic Patient Refill & Adherence Check → E14 Regimen / E13 Prescription → *repeat vs current authorization* → **Ch13, Ch14**
**Current Software Failure:** Familiarity treated as safe **[Ch14 SWF-1]**.
**Related Problems:** PRB-077, PRB-078, PRB-080.
**Desired Outcome:** Repeats checked against a current authorization and regimen drift surfaced.
**Success Criteria:** A changed dose or lapsed authorization is flagged, not assumed away.
**Future Solution Candidate:** Regimen/authorization tracking with drift flags. *[Automation: Medium · AI: High · Robotics: None]*
**Research References:** Ch13, Ch14; PB-2/PB-11; DP-11; WF-28; E14/E13.

#### PRB-077 · Adherence is readable only from refill rhythm — and dies in his head
**Category:** Dispensing · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The only visible sign of non-adherence is refill timing (a stretched insulin, a late heart/TB/thyroid refill); the pharmacist computes it silently, but the continuous story dies in his head between refills and the system cannot detect it.
**Observed Evidence:** "Silent refill-timing arithmetic for adherence"; "Can't detect non-adherence read from refill rhythm"; "the continuous story dies in his head between refills" **[Ch14 RT-5, SWF-1/SWF-2, WF-1; Ch04 SWF-1]**.
**Time Lost:** N/A · **Financial Impact:** Medium (lost refills; lost outcomes) · **Compliance Risk:** Low · **(Care value: High)**
**Current Workaround:** Mental refill-timing arithmetic per patient.
**Root Cause:** Refill history not modelled as an adherence signal. **Trigger:** A refill (or a missing one). **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-28 Chronic Patient Refill & Adherence Check → E14 Regimen → *Adhering → At-Risk* → **Ch14, Ch04**
**Current Software Failure:** No adherence detection **[Ch14 SWF-2]**.
**Related Problems:** PRB-076, PRB-079, PRB-080.
**Desired Outcome:** Refill-rhythm adherence surfaced so a lapse prompts a gentle nudge.
**Success Criteria:** A late refill is noticed by the product, not only by memory.
**Future Solution Candidate:** Adherence detection + timed refill nudges (intentional, not spammy). *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch14, Ch04; PB-11/PB-18; DP-4; WF-28; E14.

#### PRB-078 · Change-signals from a patient's notebook, and affordability translation
**Category:** Dispensing · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The pharmacist reads a patient-kept glucose notebook only for *change* (rising readings → firm referral this week), and translates what a body needs into what a household can pay (a cheaper equivalent, honestly) — relationship work the system holds nothing of.
**Observed Evidence:** "Glancing at the glucose notebook for change-signals"; "Firmly push a stubborn patient toward the doctor this week"; "Counsel the cheaper equivalent honestly for the poor patient" **[Ch14 RT-2, DEC-3, DEC-5, WF-2/WF-4]**.
**Time Lost:** ~1–2 min/event · **Financial Impact:** Low · **Compliance Risk:** Low · **(Care value: High)**
**Current Workaround:** Read notebook for change; refer; offer affordable equivalents.
**Root Cause:** No capture of change-signals or affordability context. **Trigger:** A chronic refill with a notebook / a rationing patient. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-28 Chronic Patient Refill & Adherence Check → E15 Patient / E14 Regimen → *change-signal* → **Ch14**
**Current Software Failure:** No change-signal/affordability support **[Ch14 SWF-1]**.
**Related Problems:** PRB-076, PRB-077, PRB-075.
**Desired Outcome:** Change-signals and affordability context available to inform gentle referral and honest substitution.
**Success Criteria:** Rising readings prompt a referral; affordable equivalents surfaced.
**Future Solution Candidate:** Patient-tracked readings + affordability-aware options. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch14; PB-11/PB-22; DP-11; WF-28; E15/E14.

#### PRB-079 · A dead patient is listed as an "active customer to win back"
**Category:** Communication · **Frequency:** Rare · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** The pharmacist reads a death from a permanent gap in refills and closes the account privately in his heart; a transaction-shaped system, blind to this, lists the deceased as an active customer to "win back" — a cruelty born of treating people as transactions.
**Observed Evidence:** "Lists a dead patient as an 'active customer to win back'"; "the ones who have died, held as closed histories" **[Ch14 SWF-3, MEM, WF-5]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** Low · **(Dignity risk: High)**
**Current Workaround:** Privately close the account from a silence.
**Root Cause:** No patient lifecycle beyond transactions. **Trigger:** A long refill gap. **Who Experiences It:** Pharmacist; bereaved family.
**Affected Workflow → Entity → State:** WF-28 Chronic Patient Refill & Adherence Check → E15 Patient → *Active → Dormant → Closed (deceased)* → **Ch14**
**Current Software Failure:** No patient lifecycle/closure **[Ch14 SWF-3]**.
**Related Problems:** PRB-077, PRB-080.
**Desired Outcome:** A humane patient lifecycle that never markets to the dead (dignity as a feature).
**Success Criteria:** No deceased/lapsed patient is targeted as active.
**Future Solution Candidate:** Patient lifecycle with dignified closure. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch14; PB-22; DP-1; WF-28; E15.

#### PRB-080 · The whole patient situation dies between refills (transaction, not story)
**Category:** Memory Burden · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The pharmacist reads a continuous illness across years — drift, devices, reassuring/frightening brands, rising readings — that a doctor only glimpses; the tool holds a transaction, not the patient's whole situation, so the thread of care lives in one memory and is inherited by no one.
**Observed Evidence:** "Holds a transaction, not the patient's whole situation"; "the thread of care lives in one memory and is inherited by no one" **[Ch01 SWF-5; Ch14 SWF-1, cross-cut]**.
**Time Lost:** N/A · **Financial Impact:** Medium (care continuity/retention) · **Compliance Risk:** Low · **(Care value: Severe)**
**Current Workaround:** Carry each patient's whole story in memory.
**Root Cause:** No patient/regimen model spanning transactions. **Trigger:** Every chronic interaction. **Who Experiences It:** Pharmacist; patient; successor.
**Affected Workflow → Entity → State:** WF-28 Chronic Patient Refill & Adherence Check → E14 Regimen / E15 Patient → *(story across time)* → **Ch01, Ch14**
**Current Software Failure:** Transaction, not situation **[Ch01 SWF-5]**.
**Related Problems:** PRB-039, PRB-068, PRB-076, PRB-077.
**Desired Outcome:** A patient/regimen model that holds the whole situation over years and can be inherited.
**Success Criteria:** Cross-transaction signals visible; a successor can continue the care.
**Future Solution Candidate:** Longitudinal patient/regimen record. *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch01, Ch14; PB-11/PB-21; DP-1/DP-18; WF-28; E14/E15.

#### PRB-081 · Extracting safety information from customers who refuse to give it
**Category:** Communication · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The pharmacist must hold three things that won't fit one public moment — the law, the care, and the person's dignity: extracting who-it's-for and what-else-taken from people who withhold it, creating privacy at a public counter, refusing prescription-only meds without humiliation, and resisting the trap of writing a *false* register name to satisfy a customer (a falsified record).
**Observed Evidence:** "Extracting necessary info from people who don't want to give it"; "Creating privacy at a public counter"; "A false register name satisfies the field but falsifies the record"; "Blind to hidden collisions when info is withheld" **[Ch15 WF-1/WF-2/WF-4, SWF-1/SWF-2/SWF-3, DEC-3]**.
**Time Lost:** ~1–3 min/event · **Financial Impact:** Low (lost sales to lax shops) · **Compliance Risk:** Severe (false record vs no sale) · **(Safety + Dignity risk: High)**
**Current Workaround:** Gentle framing; privacy pocket; refuse politely; leave the name blank rather than fabricate.
**Root Cause:** Safety needs identity/history the customer may withhold; the field tempts a fiction. **Trigger:** A withholding or embarrassed customer; a scheduled sale. **Who Experiences It:** Pharmacist; customer.
**Affected Workflow → Entity → State:** WF-27 Dispense Scheduled Medicines → E20 Scheduled Sale Register Entry / E15 Patient → *identity unknown vs falsified* → **Ch15**
**Current Software Failure:** A false name satisfies the field but falsifies the record; no privacy/relationship capture **[Ch15 SWF-2]**.
**Related Problems:** PRB-061, PRB-065, PRB-072, PRB-068.
**Desired Outcome:** Honest "unknown" allowed (never a fabricated name); privacy supported; refusals recorded without humiliation (never fabricate — Law V).
**Success Criteria:** No false name is ever written to complete a field; dignity preserved; hidden-collision risk surfaced where possible.
**Future Solution Candidate:** Honest-gap capture + dignity-preserving privacy flows. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch15; PB-13/PB-15/PB-22; DP-11/DP-15; NN-5; WF-27; E20/E15.

## CAP-H · Customer Credit (Udhar)
*Udhar is capital already paid to the distributor, walking the neighbourhood on trust in a legally-void notebook; extending it widely guarantees some never returns and slowly thins his kindness (Ch17 cross-cut).*

#### PRB-082 · Rush-credit written nowhere can simply evaporate
**Category:** Customer Credit · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A credit extended in a rush must be written into the udhar book before the rush swallows it; unwritten rush-credit is held only in memory and can vanish — unpaid and unrecorded.
**Observed Evidence:** "Writing each credit sale into the udhar book (before the rush swallows it)"; "Rush-credit unwritten anywhere can simply evaporate" **[Ch17 RT-1, INT-1, SWF-2]**.
**Time Lost:** N/A · **Financial Impact:** Severe (irrecoverable unrecorded credit) · **Compliance Risk:** Medium
**Current Workaround:** Try to write it immediately; otherwise remember.
**Root Cause:** No fast credit capture at the moment of the rush. **Trigger:** Credit given during a rush. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E24 Credit Entry → *unwritten (at risk) → recorded* → **Ch17**
**Current Software Failure:** Rush-credit can evaporate **[Ch17 SWF-2]**.
**Related Problems:** PRB-083, PRB-067, PRB-057.
**Desired Outcome:** One-tap credit capture at the moment, even mid-rush.
**Success Criteria:** No extended credit goes unrecorded.
**Future Solution Candidate:** Fast in-flow udhar capture. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch17; PB-3/PB-5; DP-8; WF-32; E24.

#### PRB-083 · The udhar book is a shadow ledger that never meets the real records
**Category:** Customer Credit · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The soft-cornered udhar notebook is a shadow ledger that diverges from stock/tax records — a credit sale reduced to a notebook line was often never a proper bill — and it must be reconciled (or dreaded) against the real records.
**Observed Evidence:** "The udhar book is a shadow ledger that never meets the real records"; "udhar reduced to a notebook line diverges records" **[Ch17 SWF-3, WF-4, CMP]**.
**Time Lost:** periodic reconciliation · **Financial Impact:** High · **Compliance Risk:** High (credit sale must still be a proper billed sale)
**Current Workaround:** Periodic manual reconciliation against bills.
**Root Cause:** Credit tracked outside the billed-sale record. **Trigger:** Any udhar sale. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E23 Credit Account / E18 Sale → *credit vs billed record* → **Ch17**
**Current Software Failure:** Shadow ledger never meets records **[Ch17 SWF-3]**.
**Related Problems:** PRB-082, PRB-084, PRB-086.
**Desired Outcome:** Credit is a proper billed sale with a linked receivable — one record, not two.
**Success Criteria:** Every udhar sale is a billed sale; the ledger reconciles.
**Future Solution Candidate:** Integrated credit-as-billed-sale + receivables. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch17; PB-3/PB-14; DP-17; WF-32; E23/E18.

#### PRB-084 · The software deals only in completed payments, not the unpaid udhar space
**Category:** Customer Credit · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A vast part of the business is credit not yet paid, yet the system deals only in completed payments — there is no representation of running balances, ageing, or who owes what.
**Observed Evidence:** "Deals only in completed payments, not the vast unpaid udhar space" **[Ch17 SWF-1, why-udhar]**.
**Time Lost:** N/A · **Financial Impact:** Severe (working capital on the street) · **Compliance Risk:** Medium
**Current Workaround:** The notebook and memory.
**Root Cause:** No receivables/credit model. **Trigger:** Any credit extended. **Who Experiences It:** Pharmacist/owner.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E23 Credit Account → *Outstanding/Overdue* → **Ch17**
**Current Software Failure:** No unpaid-credit representation **[Ch17 SWF-1]**.
**Related Problems:** PRB-082, PRB-083, PRB-085.
**Desired Outcome:** Running balances, ageing, and exposure visible and managed.
**Success Criteria:** Outstanding credit and its ageing are always visible.
**Future Solution Candidate:** Receivables/credit-ledger with ageing. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch17; PB-20; DP-4; WF-32; E23.

#### PRB-085 · Creditworthiness ("who's good for it") lives only in memory
**Category:** Customer Credit · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Whether to extend credit is a second-long judgement from a face and a family's history; the book's meaning — who is good for it, how large a balance has grown and when it last moved — lives only in his memory.
**Observed Evidence:** "Judging creditworthiness from a face + history in seconds"; "The book's meaning (who's good for it) lives only in his memory" **[Ch17 RT-2, WF-1, SWF-4]**.
**Time Lost:** N/A · **Financial Impact:** High (bad-debt exposure) · **Compliance Risk:** Low
**Current Workaround:** Human judgement from face + history.
**Root Cause:** No customer credit history/context. **Trigger:** A credit request (esp. a stranger). **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E23 Credit Account → *history/standing* → **Ch17**
**Current Software Failure:** Credit meaning only in memory **[Ch17 SWF-4]**.
**Related Problems:** PRB-084, PRB-087.
**Desired Outcome:** Credit history/standing surfaced to inform — never to auto-decide (PB-19, propose-don't-dispose).
**Success Criteria:** The pharmacist decides with history visible; no algorithmic auto-refusal.
**Future Solution Candidate:** Credit-history decision support (human decides). *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch17; PB-19/PB-22; DP-11; WF-32; E23.

#### PRB-086 · The udhar notebook is legally void; scheduled-on-credit still needs its record
**Category:** Compliance · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** The soft-cornered book has no legal standing, and a scheduled medicine given on credit still needs its proper billed and register record; credit convenience must never erase the compliance record.
**Observed Evidence:** "the soft-cornered book has no legal standing"; "scheduled meds on credit still need their entry" **[Ch17 CMP]**.
**Time Lost:** N/A · **Financial Impact:** Medium · **Compliance Risk:** High (scheduled/tax record on credit sales)
**Current Workaround:** Discipline to bill/record even credit sales.
**Root Cause:** Credit path decoupled from the billed/register record. **Trigger:** A scheduled or taxable credit sale. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E18 Sale / E20 Register Entry → *credit but recorded* → **Ch17**
**Current Software Failure:** Credit lives outside legal records **[Ch17 SWF-3]**.
**Related Problems:** PRB-083, PRB-062, PRB-072.
**Desired Outcome:** Credit sales carry full billed/register compliance like any sale.
**Success Criteria:** No compliance record is lost because a sale was on credit.
**Future Solution Candidate:** Credit sales as fully-recorded sales. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch17; PB-14; DP-15; NN-11; WF-32; E18/E20.

#### PRB-087 · Capital walks the neighbourhood; bad debt is privately forgiven
**Category:** Customer Credit · **Frequency:** Monthly · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Credit is capital already paid to the distributor now walking the neighbourhood on promises; some never returns, the shame of asking to be paid deters collection, and broken debts are quietly forgiven — each loss thinning his kindness for the next desperate person.
**Observed Evidence:** "anxiety of capital 'walking the neighbourhood' on promises"; "Forgive a broken family's debt in his own heart"; "being cheated thins his kindness" **[Ch17 EMO, DEC-5, WF-3, cross-cut]**.
**Time Lost:** collection effort · **Financial Impact:** Severe (write-offs) · **Compliance Risk:** Low
**Current Workaround:** Gentle "settle sometime" reminders; private forgiveness; festival-season settling.
**Root Cause:** No structured, dignified collection/reminder mechanism. **Trigger:** Ageing balances. **Who Experiences It:** Pharmacist; families.
**Affected Workflow → Entity → State:** WF-32 Customer Credit (Udhar) → E24 Credit Entry → *Outstanding → Settled/Forgiven* → **Ch17**
**Current Software Failure:** No dignified reminder/collection support **[Ch17 SWF-1]**.
**Related Problems:** PRB-084, PRB-085.
**Desired Outcome:** Gentle, dignity-preserving reminders and clear exposure so kindness is sustainable (PB-22).
**Success Criteria:** Balances move without shaming; write-offs are a choice, not a surprise.
**Future Solution Candidate:** Dignified reminders + exposure analytics. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch17; PB-20/PB-22; DP-4/DP-11; WF-32; E24.

---

## CAP-I · Home Delivery & Fulfilment
*Home delivery is the counter turned inside out — the same duties performed blind, at a distance, through other hands — earning almost nothing, risking a great deal (Ch18 cross-cut).*

#### PRB-088 · The cold chain is surrendered when the bag leaves, with no journey record
**Category:** Home Delivery · **Frequency:** Daily · **Severity:** Critical · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Cold-chain control ends the moment the bag leaves the counter; the pharmacist packs a conditioned pouch and repeats cautions, but there is no record of the medicine's temperature on the journey or whether the home fridge received it at once — so cold-chain integrity is unprovable end to end.
**Observed Evidence:** "Cold chain ends the moment the bag leaves; no journey record"; "the home fridge will refrigerate the insulin at once" (assumption) **[Ch18 SWF-2, WF-2, DEC-2, ASM]**.
**Time Lost:** N/A · **Financial Impact:** High · **Compliance Risk:** Severe (INV-8 beyond the counter)
**Current Workaround:** Carry insulin himself for trusted patients; conditioned pouch; verbal cautions.
**Root Cause:** No custody/temperature record once out for delivery. **Trigger:** A cold-chain delivery. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E22 Delivery / E04 Inventory Holding (cold) → *cold chain surrendered* → **Ch18**
**Current Software Failure:** No journey cold-chain record **[Ch18 SWF-2]**.
**Related Problems:** PRB-048, PRB-049, PRB-051, PRB-092.
**Desired Outcome:** Cold-chain custody surfaced through delivery; handover confirms conditioned receipt.
**Success Criteria:** A delivery's cold-chain integrity is recorded and defensible, or its break is known.
**Future Solution Candidate:** In-transit cold-chain tracking + handover confirmation. *[Automation: High · AI: Low · Robotics: Medium]*
**Research References:** Ch18; INV-8; PB-9; DP-14; NN-7; WF-34; E22/E04.

#### PRB-089 · A blind voice/photo order has no paper to verify against
**Category:** Home Delivery · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Phone and photo orders are taken blind, with no prescription paper in hand; the pharmacist doubly verifies (repeat the name, confirm strength, ask for a box photo) against everything his craft is built on — seeing.
**Observed Evidence:** "Order taken blind by voice/photo, no paper to verify against"; "Double-verify a voice order (repeat name, confirm strength, ask for photo)" **[Ch18 SWF-1, WF-1, DEC-1]**.
**Time Lost:** ~2–5 min/event · **Financial Impact:** Low · **Compliance Risk:** High (dispensing on an unseen basis) · **(Safety risk: High)**
**Current Workaround:** Doubled verification; request a photo; refuse prescription-only by voice alone.
**Root Cause:** No structured capture/verification for remote orders. **Trigger:** A phone/photo order. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E13 Prescription / E22 Delivery → *blind verification* → **Ch18**
**Current Software Failure:** No paper to verify against; nothing captures the blind order **[Ch18 SWF-1]**.
**Related Problems:** PRB-071, PRB-069, PRB-092.
**Desired Outcome:** Remote orders captured and AI-assisted (photo/voice) as *proposals* the pharmacist verifies (never auto-dispensed).
**Success Criteria:** Every remote order is verifiable and recorded; scheduled items never dispensed on voice alone.
**Future Solution Candidate:** Voice/photo order capture + AI parsing (propose, confirm). *[Automation: Medium · AI: High · Robotics: None]*
**Research References:** Ch18; PB-2/PB-13/PB-19; DP-11/DP-19; WF-34; E13/E22.

#### PRB-090 · Doorstep udhar/cash is reconciled only on a boy's scrap
**Category:** Home Delivery · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Doorstep settlement — cash or credit collected by a delivery boy — is reconciled nightly against a scrap of paper, if he remembers; which cash should return from which delivery lives in memory.
**Observed Evidence:** "Doorstep udhar/cash reconciled only on a boy's scrap, if he remembers"; "Nightly matching of cash returned vs deliveries sent" **[Ch18 SWF-3, WF-5, RT-5]**.
**Time Lost:** ~10–20 min/night · **Financial Impact:** High (leakage) · **Compliance Risk:** Medium
**Current Workaround:** Brief the boy; match cash to deliveries nightly from a scrap + memory.
**Root Cause:** No delivery-settlement tracking. **Trigger:** Deliveries with doorstep payment. **Who Experiences It:** Pharmacist; delivery boy.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E22 Delivery / E19 Payment / E24 Credit Entry → *doorstep settlement* → **Ch18**
**Current Software Failure:** Doorstep settlement on a scrap **[Ch18 SWF-3]**.
**Related Problems:** PRB-067, PRB-082, PRB-057.
**Desired Outcome:** Each delivery's expected settlement tracked and reconciled to cash returned.
**Success Criteria:** Every delivery's cash/credit reconciles without a scrap or memory.
**Future Solution Candidate:** Delivery settlement tracking. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch18; PB-3; DP-17; WF-34; E22/E19/E24.

#### PRB-091 · All dispensing duties and counsel are transferred into a proxy's hands
**Category:** Home Delivery · **Frequency:** Daily · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The pharmacist must transfer all his counter instincts — which flat, which cautions, collect which payment, hand to whom — into a delivery boy's hands and hope they survive, while every dispensing duty (Rx verified, register kept, batch recorded, cold chain) still legally holds at a distance.
**Observed Evidence:** "Briefing the delivery boy (which flat, which cautions, collect payment)"; "Transferring all counter instincts into a boy's hands and hoping they survive"; "distance doesn't soften the law" **[Ch18 RT-4, WF-4, CMP]**.
**Time Lost:** ~2–5 min/delivery · **Financial Impact:** Low · **Compliance Risk:** High (duties performed through a proxy)
**Current Workaround:** Verbal briefing; trust the boy.
**Root Cause:** No structured handoff carrying duties/instructions to the proxy. **Trigger:** Dispatching a delivery. **Who Experiences It:** Pharmacist; proxy; patient.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E22 Delivery → *briefed/dispatched* → **Ch18**
**Current Software Failure:** Counter instincts lost to a boy's memory **[Ch18 SWF-4]**.
**Related Problems:** PRB-074, PRB-092, PRB-088.
**Desired Outcome:** A structured delivery handoff carrying instructions, cautions, collection, and recipient rules.
**Success Criteria:** The proxy carries the pharmacist's duties reliably; nothing depends on his memory.
**Future Solution Candidate:** Delivery briefing + instruction handoff. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch18; PB-2; DP-11/DP-18; WF-34; E22.

#### PRB-092 · The medicine must reach the patient's own hand, not a neighbour's
**Category:** Home Delivery · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** Identity assurance is hardest at a distance: scheduled and cold items must be placed into the correct patient's own hand with their instructions, not left with a neighbour — but the customer (a runner) is frequently not the patient.
**Observed Evidence:** "Put the medicine into the patient's own hand, not a neighbour's"; the buyer "is frequently not the person who will take the medicine" **[Ch18 DEC-4, RT-4]**; CON-1.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** High (identity/handover of scheduled items)
**Current Workaround:** Instruct the boy on who must receive it; carry sensitive items himself.
**Root Cause:** Customer ≠ patient, and identity is unverifiable at the door. **Trigger:** Delivery of scheduled/cold items. **Who Experiences It:** Pharmacist; patient.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E15 Patient / E16 Customer → *handover (identity)* → **Ch18**
**Current Software Failure:** No patient-vs-customer handover assurance **[Ch18 SWF-4]**.
**Related Problems:** PRB-065, PRB-091, PRB-089.
**Desired Outcome:** Patient/customer kept distinct; recipient rules travel with sensitive deliveries (PB-13).
**Success Criteria:** Scheduled/cold items reach the correct patient; handover recorded.
**Future Solution Candidate:** Recipient-verification on delivery. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch18; CON-1; PB-13; DP-1; NN-9; WF-34; E15/E16.

#### PRB-093 · Deliveries run alongside a counter that never pauses
**Category:** Multi-tasking · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Home deliveries are a second operation stacked on a counter that never stops; orders arrive mid-shop and must be assembled, cold-packed, briefed, and dispatched without a patient present to catch errors — control surrendered at his own doorstep.
**Observed Evidence:** "Deliveries running alongside a counter that never pauses"; "Assembling + double-checking the bag with no patient to catch errors" **[Ch18 INT-3, RT-2, EMO]**.
**Time Lost:** dispersed through the day · **Financial Impact:** Low · **Compliance Risk:** Medium
**Current Workaround:** Interleave delivery prep with counter work; self-check the bag.
**Root Cause:** Delivery workload has no separate capacity/queue. **Trigger:** A delivery order mid-counter. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-34 Home Delivery → E22 Delivery → *assembling (interleaved)* → **Ch18**
**Current Software Failure:** No delivery queue/workflow separate from the counter **[Ch18 SWF-1]**.
**Related Problems:** PRB-093 ↔ PRB-101, PRB-102.
**Desired Outcome:** Delivery managed as its own resumable queue that coexists with counter work.
**Success Criteria:** Deliveries don't corrupt or get lost amid counter interruptions.
**Future Solution Candidate:** Delivery order queue + assembly checklist. *[Automation: High · AI: Low · Robotics: Low]*
**Research References:** Ch18; PB-5; DP-7/DP-8; WF-34; E22.

## CAP-J · Compliance & Inspection
*Every "Compliance Risk" of this whole diary converges here, before the one officer empowered to ask about all of them at once — and beneath the penalty, the real stake is the name (Ch23 cross-cut).*

#### PRB-094 · Recall answerability tests all his careful hours in one cold moment
**Category:** Compliance · **Frequency:** Rare · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** A recall notice asks the only questions that matter — do I hold this batch, did I sell it, to whom — answerable only if batch traceability held end to end; the whole thread of careful batch-reading exists to survive this one cold moment.
**Observed Evidence:** "the recall notice testing all his careful hours in one cold moment"; "recall requires good batch records" **[Ch08 EMO, CMP; Ch23]**; INV-20; E05 Recall.
**Time Lost:** intense when it occurs · **Financial Impact:** High · **Compliance Risk:** Severe (recall failure = harm + finding)
**Current Workaround:** Manual batch diligence maintained continuously against the possibility.
**Root Cause:** Traceability is manual and breakable (see PRB-026, PRB-047). **Trigger:** A recall notice. **Who Experiences It:** Pharmacist; patients.
**Affected Workflow → Entity → State:** WF-24 Recall Handling → E05 Recall / E03 BatchLot → *Recalled → Withdrawn/Traced* → **Ch08, Ch23**
**Current Software Failure:** Can't answer hold/sold/to-whom from records **[Ch08 SWF-2]**.
**Related Problems:** PRB-026, PRB-047, PRB-030.
**Desired Outcome:** A recall instantly answerable from preserved batch traceability (INV-20).
**Success Criteria:** Any recalled batch's holdings and sales are retrievable at once.
**Future Solution Candidate:** Recall query engine over batch trace. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch08, Ch23; INV-6/INV-20; PB-7; DP-16; NN-6; WF-24; E05/E03.

#### PRB-095 · The chronic "can this be questioned?" runs under every act
**Category:** FDA Inspection · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Beneath every act runs a low, chronic pressure — "can this be questioned?" — because the fear isn't of doing wrong but of a right thing that can't be proven later; the imagined inspector witnesses every choice.
**Observed Evidence:** "The chronic 'can this be questioned?' running under every act"; "the fear isn't of doing wrong; it's of a right thing that can't be proven later" **[Ch23 INT-3, WF-2, EMO]**.
**Time Lost:** N/A (continuous load) · **Financial Impact:** Low · **Compliance Risk:** High · **Stress:** Severe
**Current Workaround:** Run the shop as if inspected at any moment; defensible habits.
**Root Cause:** Records aren't built to be self-evidently defensible. **Trigger:** Every consequential act. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-35 Drug Inspector Visit → E27 Inspection → *readiness (latent)* → **Ch23**
**Current Software Failure:** Nothing makes acts self-evidently defensible **[Ch23 SWF-4]**.
**Related Problems:** PRB-096, PRB-097, PRB-098.
**Desired Outcome:** Records defensible by construction so "can this be questioned?" is answered by design (PB-14, DP-17).
**Success Criteria:** Any act is provably correct without after-the-fact scramble.
**Future Solution Candidate:** Defensible-by-construction records. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch23; PB-14; DP-17; WF-35; E27.

#### PRB-096 · Physical-vs-recorded stock drift is the finding waiting to happen
**Category:** Compliance · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** The drift between physical and recorded stock — seeded by every prior chapter (unentered goods, wrong mappings, loose strips, heaps) — is the single finding always waiting to be discovered by an inspector.
**Observed Evidence:** "Physical-vs-recorded stock drift (from every prior chapter) is the finding waiting to happen"; "records must match the shelf" **[Ch23 SWF-2; Ch08 CMP]**.
**Time Lost:** N/A · **Financial Impact:** Medium · **Compliance Risk:** Severe (stock-vs-record finding)
**Current Workaround:** Continuous manual reconciliation and vigilance.
**Root Cause:** Many small drift sources with no continuous reconciliation. **Trigger:** Any stock movement not recorded truthfully. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-23 Inventory Audit → E04 Inventory Holding → *recorded ≠ physical* → **Ch23**
**Current Software Failure:** Drift accumulates unreconciled **[Ch23 SWF-2]**.
**Related Problems:** PRB-014, PRB-022, PRB-041, PRB-063.
**Desired Outcome:** Continuous reconciliation so records match the shelf and drift is surfaced, not discovered.
**Success Criteria:** Stock-vs-record is inspection-clean at any moment.
**Future Solution Candidate:** Continuous reconciliation + audit tooling. *[Automation: High · AI: Medium · Robotics: Medium]*
**Research References:** Ch23; PB-4; DP-10/DP-17; NN-4; WF-23; E04.

#### PRB-097 · Keeping the shop continuously "ready to be seen" rests on his vigilance
**Category:** FDA Inspection · **Frequency:** Continuous · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Because the inspection day is unknowable, the shop must run from open to close "always ready to be seen" — file order, register, cold chain, expiry separation, licences — and nothing but his own vigilance keeps it so.
**Observed Evidence:** "Running the shop 'always ready to be seen' from open to close"; "Nothing keeps the shop continuously ready to be seen but his own vigilance" **[Ch23 RT-4, WF-1/WF-3, SWF-4]**.
**Time Lost:** dispersed daily upkeep · **Financial Impact:** Low · **Compliance Risk:** High
**Current Workaround:** Daily readiness maintenance by hand.
**Root Cause:** Readiness is manual, not a maintained system state. **Trigger:** Every day. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-35 Drug Inspector Visit → E27 Inspection → *continuous readiness* → **Ch23**
**Current Software Failure:** No continuous readiness assurance **[Ch23 SWF-4]**.
**Related Problems:** PRB-023, PRB-095, PRB-098.
**Desired Outcome:** Inspection-readiness maintained as a continuous, visible system state.
**Success Criteria:** The shop is provably inspection-ready any day without a scramble.
**Future Solution Candidate:** Compliance-readiness dashboard. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch23; PB-14; DP-17; WF-35; E27.

#### PRB-098 · The convergent compliance surface — all askable at once by one officer
**Category:** FDA Inspection · **Frequency:** Rare · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Licence, storage, registers, invoices, prescriptions, cold chain, expiry, and stock-vs-record are all askable at once by the one officer empowered over all of them; the whole diary's compliance risk converges into a single event where any gap's reading depends on the day.
**Observed Evidence:** "the convergence — licence, storage, registers, invoices, prescriptions, cold chain, expiry, stock-vs-record — all askable at once" **[Ch23 CMP, INT-1]**.
**Time Lost:** intense when it occurs · **Financial Impact:** High · **Compliance Risk:** Severe
**Current Workaround:** Keep every duty continuously satisfied (PRB-097).
**Root Cause:** Compliance spans many manual systems with no unified state. **Trigger:** An inspection. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-35 Drug Inspector Visit → E27 Inspection → *In-Progress* → **Ch23**
**Current Software Failure:** No unified, producible compliance state **[Ch23 SWF-3]**.
**Related Problems:** PRB-023, PRB-095, PRB-096, PRB-097.
**Desired Outcome:** A unified compliance surface where every asked artifact is instantly producible.
**Success Criteria:** Any inspector question is answered from the system in the moment.
**Future Solution Candidate:** Unified compliance record + instant retrieval. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch23; PB-14; DP-17; WF-35; E27.

#### PRB-099 · The licence bears his name — a personal, unlimited stake
**Category:** Compliance · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The licence and framed certificate bear his name; a suspension is not a fine but an identity taken away, and the deepest stake beneath every compliance act is protecting the name above avoiding the penalty.
**Observed Evidence:** "the licence and certificate bear his name"; "Protect the name above avoiding the penalty"; "a suspended licence isn't a fine, it's an identity taken away" **[Ch23 MEM, DEC-4, EMO]**; E26 Licence.
**Time Lost:** N/A · **Financial Impact:** Severe (livelihood/licence) · **Compliance Risk:** Severe · **Stress:** Severe
**Current Workaround:** Keep every rule from belief, backed by fear on tired days.
**Root Cause:** Personal, unlimited liability for every act. **Trigger:** Any potential violation. **Who Experiences It:** Pharmacist personally.
**Affected Workflow → Entity → State:** WF-35 Drug Inspector Visit → E26 Licence → *Valid → Suspended/Cancelled (by severity)* → **Ch23**
**Current Software Failure:** Nothing protects the name from a casual exposure **[Ch23 SWF-4]**.
**Related Problems:** PRB-095, PRB-098, PRB-072.
**Desired Outcome:** The product never quietly exposes the pharmacist's name to a violation (PB-16, Law X).
**Success Criteria:** No default action risks the licence for convenience; licence status tracked.
**Future Solution Candidate:** Licence tracking + violation-risk guardrails. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch23; PB-16; DP-11/DP-15; NN-10; WF-35; E26.

#### PRB-100 · Honesty isn't enough; perfection across a chaotic day is impossible
**Category:** Compliance · **Frequency:** Continuous · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The honest man knows honesty isn't enough — perfect compliance across a chaotic, interrupted day is nearly impossible, and a gap may be read as honest imperfection or as offence, depending on the day. The asymmetry (decades unbuildable in an afternoon) is the core dread.
**Observed Evidence:** "honesty is enough (it isn't — perfection is nearly impossible across a chaotic day)"; "the fear of the honest man who knows honesty isn't enough" **[Ch23 ASM-1, EMO]**.
**Time Lost:** N/A · **Financial Impact:** Medium · **Compliance Risk:** High · **Stress:** Severe
**Current Workaround:** Maximise defensibility; hope gaps are read charitably.
**Root Cause:** Manual compliance across chaos guarantees some gaps. **Trigger:** The unavoidable imperfection of a busy day. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-35 Drug Inspector Visit → E27 Inspection → *gap reading* → **Ch23**
**Current Software Failure:** Leaves perfection to human vigilance under chaos **[Ch23 SWF-4]**.
**Related Problems:** PRB-095, PRB-096, PRB-101.
**Desired Outcome:** Compliance made structural (default, enforced) so honesty is *sufficient* because the system prevents the gaps.
**Success Criteria:** The chaotic day no longer produces avoidable compliance gaps.
**Future Solution Candidate:** Compliant-by-default enforcement across workflows (DP-15). *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch23; PB-14; DP-15; NN-11; WF-35; E27.

## CAP-K · Cross-cutting Cognitive & Human Load
*The pharmacist is the only part of the shop with no backup, undo, or saved draft; his success is silent, his carefulness leaves no receipt, and the whole shop lives behind his eyes (Ch01, Ch05 cross-cuts).*

#### PRB-101 · Work fractures four-at-once, with no backup, undo, or saved draft
**Category:** Interruptions · **Frequency:** Continuous · **Severity:** Critical · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** Demands arrive four-at-once then leave gaps too short to use; the pharmacist is the only part of the shop with no backup, no undo, and no saved draft, so every fracture is a place an error can enter a half-done task.
**Observed Evidence:** "Interruptions arrive four-at-once then leave gaps too short to use; the pharmacist is the only part of the shop with no backup, undo, or saved draft"; "Nothing holds his place across interruptions" **[Ch05 cross-cut, SWF-1; Ch01 INT-4]**.
**Time Lost:** pervasive · **Financial Impact:** Medium (errors under fracture) · **Compliance Risk:** High (mis-steps in half-done work)
**Current Workaround:** Re-recite the open threads; refuse deep work in short gaps.
**Root Cause:** No system holds partial work safely across interruption. **Trigger:** Simultaneous demands. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-04 Daily Review (and all) → *any in-progress task* → *interrupted (unsaved)* → **Ch05, Ch01**
**Current Software Failure:** No backup/undo/saved draft; nothing holds his place **[Ch05 SWF-1]**.
**Related Problems:** PRB-102, PRB-103, PRB-018, PRB-093.
**Desired Outcome:** Every task safely interruptible with durable partial state (DP-7).
**Success Criteria:** No half-done task is ever lost or corrupted by an interruption.
**Future Solution Candidate:** Interruptible, checkpointed tasks with durable drafts. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch05, Ch01; PB-5; DP-7; NN-8; WF-04; (process-level).

#### PRB-102 · Losing the place, then re-finding it after every interruption
**Category:** Interruptions · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** After each context switch the pharmacist must re-find exactly where he stopped — "what did I verify?" — across a crate, an invoice, a sale; this continuous re-establishment is pure overhead and a prime error source.
**Observed Evidence:** "Re-finding his place after each interruption"; "exactly where he stopped in every interrupted task"; "Go back to the last certain line rather than guess" **[Ch05 RT-5, WF-4, MEM; Ch06 WF-4; Ch01 WF-4]**.
**Time Lost:** cumulative, large · **Financial Impact:** Medium · **Compliance Risk:** High (skipped/duplicated steps)
**Current Workaround:** Re-recite threads; return to the last certain point.
**Root Cause:** No bookmark of progress within tasks. **Trigger:** Resuming any interrupted task. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-04 Daily Review (and all) → *any task* → *resumption point unknown* → **Ch05, Ch06, Ch01**
**Current Software Failure:** Nothing bookmarks progress **[Ch05 SWF-1]**.
**Related Problems:** PRB-101, PRB-018, PRB-037.
**Desired Outcome:** Every task shows "done vs remaining" on return; resumable to the exact step (DP-8).
**Success Criteria:** Resumption is instant and safe; nothing re-done or skipped.
**Future Solution Candidate:** Universal resumability with progress bookmarks. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch05, Ch06, Ch01; PB-5; DP-8; NN-8; WF-04; (process-level).

#### PRB-103 · Refusing to start deep work in gaps too short to finish it
**Category:** Decision Fatigue · **Frequency:** Continuous · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** The pharmacist must judge, constantly, not to begin deep work (e.g., entering cartons) in a 90-second gap because a half-done entry is worse than none — a defensive discipline that leaves genuine work perpetually deferred.
**Observed Evidence:** "Do NOT start entering cartons in a 90-second gap — half-done entry is worse"; "Refusing to start deep work in a too-short gap" **[Ch05 DEC-5, WF-3]**.
**Time Lost:** deferred work accumulates · **Financial Impact:** Low · **Compliance Risk:** Medium (deferred entries = drift)
**Current Workaround:** Defer deep work to a rare uninterrupted window.
**Root Cause:** Deep work isn't safely chunk-able/resumable, so it needs unbroken time that never comes. **Trigger:** A short gap. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-11 Import Purchase Invoice (and deep tasks) → *deferred* → **Ch05**
**Current Software Failure:** Deep work can't be safely done in small increments **[Ch05 SWF-1]**.
**Related Problems:** PRB-101, PRB-102, PRB-014.
**Desired Outcome:** Deep work safely chunk-able so small gaps become usable.
**Success Criteria:** Progress is possible in short increments without risk.
**Future Solution Candidate:** Incremental, resumable deep-work flows. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch05; PB-5; DP-8; WF-11; (process-level).

#### PRB-104 · Caution leaves no receipt — invisible success goes unrecorded
**Category:** Memory Burden · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** Every careful act — an identification, a refusal, a duplication catch, a counsel, the emotional labour that keeps five tempers calm — is invisible; "when checking succeeds, nothing happens", so the pharmacist's most valuable work leaves no trace and no defence.
**Observed Evidence:** "Caution leaves no receipt"; "success is silent (when checking succeeds, nothing happens)"; "Records five sales, never the emotional labour" **[Ch04 cross-cut; Ch01 SWF-2, cross-cut; Ch12 SWF-1/SWF-3]**.
**Time Lost:** N/A · **Financial Impact:** Low · **Compliance Risk:** High (no evidence of diligence; PB-3)
**Current Workaround:** None — the work simply goes unseen.
**Root Cause:** The system records transactions, not the safety acts around them. **Trigger:** Every careful act. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-25/WF-26/WF-27 → E17 Dispense / E13 Prescription → *(safety act unrecorded)* → **Ch01, Ch04, Ch12, Ch13**
**Current Software Failure:** Records the sale, not the warning/refusal/counsel **[Ch01 SWF-2]**.
**Related Problems:** PRB-068, PRB-070, PRB-074, PRB-081.
**Desired Outcome:** Carefulness leaves a receipt — safety acts captured so diligence is provable (PB-3).
**Success Criteria:** Refusals, catches, and counsel are recorded, not invisible.
**Future Solution Candidate:** Capture of safety acts alongside transactions. *[Automation: Medium · AI: Medium · Robotics: None]*
**Research References:** Ch01, Ch04, Ch12, Ch13; PB-3; DP-17; WF-25/WF-26/WF-27; E17/E13.

#### PRB-105 · The emotional labour of managing impatience (~50× a day)
**Category:** Decision Fatigue · **Frequency:** Continuous · **Severity:** Medium · **Stress Level:** Severe · **Priority:** P2
**Detailed Description:** Managing impatience is a second job: risk-ranked queue arbitration, visible-hands reassurance, folding in queue-jumpers without shaming, and swallowing resentment behind a pleasant mask ~50 times a day — pure emotional labour that drains a finite reserve and appears in no record.
**Observed Evidence:** "Swallowing resentment and keeping a pleasant face (~50×/day)"; "Managing impatience is a second job … pure emotional labour that drains a finite daily reserve" **[Ch12 RT-4, WF-2/WF-4, cross-cut]**.
**Time Lost:** N/A (energy, not time) · **Financial Impact:** Low · **Compliance Risk:** Medium (fatigue → the skipped register)
**Current Workaround:** Nods, visible hands, composure; a finite reserve of patience.
**Root Cause:** The counter is a solo emotional front line with no relief. **Trigger:** Impatient/queue pressure. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-31 Manage Counter Queue & Impatient Customers → E16 Customer → *queue pressure* → **Ch12**
**Current Software Failure:** No relief for, or record of, the emotional labour **[Ch12 SWF-1]**.
**Related Problems:** PRB-072, PRB-107, PRB-062.
**Desired Outcome:** Reduce the mechanical load that fuels impatience so the human reserve is spent on care, not tempers (speed where safe, PB-12).
**Success Criteria:** Faster mechanical steps ease queue pressure; safety steps still protected.
**Future Solution Candidate:** Queue-easing speed on mechanical steps. *[Automation: Medium · AI: Low · Robotics: None]*
**Research References:** Ch12; PB-12; DP-3/DP-5; WF-31; E16.

#### PRB-106 · Missed calls become a second, untracked stream of customers
**Category:** Communication · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Moderate · **Priority:** P2
**Detailed Description:** He cannot hold three channels at once, so pocket-phone/WhatsApp calls go to missed calls and repeat callers can't see the crowd — silence reads as neglect, and an entire untracked stream of demand accumulates off-record.
**Observed Evidence:** "Missed calls become a second, untracked stream of customers"; "Repeat callers can't see the crowd, so silence reads as neglect" **[Ch05 SWF-3, INT-3; Ch12 INT-3, SWF-2]**.
**Time Lost:** callbacks in gaps · **Financial Impact:** Medium (lost orders) · **Compliance Risk:** Low
**Current Workaround:** Snatch the phone between customers; return calls in gaps.
**Root Cause:** No unified capture of phone/message demand. **Trigger:** Calls during counter work. **Who Experiences It:** Pharmacist; callers.
**Affected Workflow → Entity → State:** WF-29 Handle Stockout / WF-34 Home Delivery → E16 Customer → *unlogged enquiry* → **Ch05, Ch12**
**Current Software Failure:** Missed calls untracked **[Ch05 SWF-3]**.
**Related Problems:** PRB-089, PRB-093, PRB-057.
**Desired Outcome:** Phone/message demand captured as a tracked queue, not lost.
**Success Criteria:** No enquiry/order lost to a missed call.
**Future Solution Candidate:** Unified enquiry/order capture across channels. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch05, Ch12; PB-18; DP-9; WF-29/WF-34; E16.

#### PRB-107 · Unpaid invisible pre-open labour and an overnight risk-vigil
**Category:** Memory Burden · **Frequency:** Daily · **Severity:** Medium · **Stress Level:** Severe · **Priority:** P2
**Detailed Description:** A full hour of unpaid, invisible labour and dread happens before a rupee is earned — an overnight risk-vigil over an unseen refrigerator, a mental walk of the shop, assembling the promises inventory — and the shop's stock is already "lying" before opening.
**Observed Evidence:** "A full hour of unpaid, invisible labour and dread happens before a single rupee is earned"; "Overnight risk-vigil over an unseen refrigerator" **[Ch02 cross-cut, WF-1; Ch03 cross-cut]**.
**Time Lost:** ~60 min/day unpaid · **Financial Impact:** Low (time) · **Compliance Risk:** Medium · **Stress:** Severe
**Current Workaround:** Bear it; inspect at open.
**Root Cause:** No monitoring/automation of overnight and pre-open concerns. **Trigger:** Every night/opening. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-01 Store Opening → E04 Inventory Holding (cold) / E25 → *pre-open readiness* → **Ch02, Ch03**
**Current Software Failure:** No overnight monitoring or pre-open support **[Ch02 SWF-2]**.
**Related Problems:** PRB-048, PRB-050, PRB-066, PRB-103.
**Desired Outcome:** Overnight monitoring and pre-open automation that replace the vigil with information.
**Success Criteria:** The night's integrity is known at a glance; less unpaid dread.
**Future Solution Candidate:** Overnight monitoring + opening automation. *[Automation: High · AI: Low · Robotics: Medium]*
**Research References:** Ch02, Ch03; PB-9/PB-10; DP-13/DP-14; WF-01; E04/E25.

#### PRB-108 · The most consequential thinking (ordering) is done last, on aching legs
**Category:** Decision Fatigue · **Frequency:** Daily · **Severity:** High · **Stress Level:** Severe · **Priority:** P1
**Detailed Description:** The hour that decides the whole shop — ordering — is the loneliest, most exhausting thinking of the day, done last on aching legs when least sharp, committing borrowed money to guesses that can't all be right, and judged only by its failures.
**Observed Evidence:** "the most consequential thinking last, on aching legs, when least sharp"; "judged only by its failures … never by its countless quiet successes" **[Ch20 EMO, cross-cut]**.
**Time Lost:** ~30–60 min/day · **Financial Impact:** Severe (the whole shop's stock bets) · **Compliance Risk:** Low · **Stress:** Severe
**Current Workaround:** Push through fatigue with mastery built over years.
**Root Cause:** No decision support to offload the cognitive load of ordering. **Trigger:** End-of-day ordering. **Who Experiences It:** Pharmacist.
**Affected Workflow → Entity → State:** WF-07 Order Medicines → E07 Purchase Order → *Draft (fatigued judgement)* → **Ch20**
**Current Software Failure:** No forecasting/decision support **[Ch20 SWF-2]**.
**Related Problems:** PRB-001, PRB-002, PRB-043.
**Desired Outcome:** Ordering supported by forecasts/optimisation so fatigue doesn't drive the shop's biggest bet (PB-17).
**Success Criteria:** The ordering decision is aided, faster, and less error-prone under fatigue.
**Future Solution Candidate:** Ordering decision support (forecast + optimise, propose-don't-dispose). *[Automation: High · AI: High · Robotics: None]*
**Research References:** Ch20; PB-17/PB-19; DP-11/DP-12; WF-07; E07.

## CAP-L · Distributor Settlement & Payments
*The rolling accounts-payable of several distributors, carried in memory, with no prompt for an approaching due date (Ch07).*

#### PRB-109 · The payment-due calendar of several distributors lives in his head
**Category:** Payments · **Frequency:** Continuous · **Severity:** High · **Stress Level:** High · **Priority:** P1
**Detailed Description:** A rolling accounts-payable calendar across four distributors — who is due when, on what terms — lives only in memory, with no reminder for an approaching due date; a missed date risks a relationship, a supply, or a scheme.
**Observed Evidence:** "The rolling payment-due calendar of four distributors lives in his head"; "No reminder for approaching payment due dates" **[Ch07 RT-6, MEM, SWF-5]**.
**Time Lost:** ongoing mental tracking · **Financial Impact:** High (terms, supply, relationships) · **Compliance Risk:** Low
**Current Workaround:** Mental accounts-payable calendar.
**Root Cause:** No payables model with due-date reminders. **Trigger:** Ongoing distributor terms. **Who Experiences It:** Pharmacist/owner.
**Affected Workflow → Entity → State:** WF-17 Distributor Payments → E08 Purchase Invoice / E06 Distributor → *payable due* → **Ch07**
**Current Software Failure:** No due-date reminders **[Ch07 SWF-5]**.
**Related Problems:** PRB-003, PRB-025, PRB-110.
**Desired Outcome:** A payables calendar that surfaces due dates ahead of time (PB-10, DP-4).
**Success Criteria:** No distributor payment surprises him; due dates surfaced in time.
**Future Solution Candidate:** Accounts-payable calendar with reminders. *[Automation: High · AI: Low · Robotics: None]*
**Research References:** Ch07; PB-10; DP-4; WF-17; E08/E06.

#### PRB-110 · Distributor payment reconciliation and monthly settlement are manual
**Category:** Distributor Management · **Frequency:** Monthly · **Severity:** Medium · **Stress Level:** High · **Priority:** P2
**Detailed Description:** Settling with each distributor means reconciling invoices, pending credit notes, disputed returns, and scheme adjustments into a net figure — a manual, multi-source reconciliation carried across margin notes and memory.
**Observed Evidence:** "the running ledger of unresolved grievances across all distributors"; "The margin note on paper is his entire accounts-payable memory"; monthly settlement **[Ch09 SWF-3, MEM; Ch07 WF-5]**.
**Time Lost:** ~monthly hours · **Financial Impact:** High (unrecovered CNs, mis-settlement) · **Compliance Risk:** Medium (purchase records reconcile)
**Current Workaround:** Manual reconciliation from margin notes, the spring-file, and memory.
**Root Cause:** Payables, credit notes, returns, and schemes aren't reconciled in one place. **Trigger:** Monthly settlement. **Who Experiences It:** Pharmacist/owner.
**Affected Workflow → Entity → State:** WF-06 Monthly Settlement / WF-17 Distributor Payments → E08 Purchase Invoice / E11 Credit Note → *reconciled → settled* → **Ch07, Ch09**
**Current Software Failure:** AP memory is a paper margin note **[Ch09 SWF-3]**.
**Related Problems:** PRB-025, PRB-056, PRB-109.
**Desired Outcome:** Distributor settlement reconciled automatically across invoices, CNs, returns, and schemes.
**Success Criteria:** Each distributor's net position is accurate and settled without paper archaeology.
**Future Solution Candidate:** Distributor payables reconciliation. *[Automation: High · AI: Medium · Robotics: None]*
**Research References:** Ch07, Ch09; PB-10; DP-17; WF-06/WF-17; E08/E11.

---

# Analytics Appendix

*All figures below are derived from the 110 catalogued problems (PRB-001…110) and their analyst-assigned ratings. Ratings are judgements grounded in the cited evidence, not measured telemetry (none exists in the corpus).*

## Summary statistics

**Totals.** 110 problems · 12 business capabilities · 25 fields each · full Workflow→Entity→State→Chapter traceability on every entry.

**By priority.**

| Priority | Count | Share |
|---|---:|---:|
| P1 (must) | 63 | 57% |
| P2 (should) | 43 | 39% |
| P3 (later) | 4 | 4% |

**By severity.**

| Severity | Count | Share |
|---|---:|---:|
| Critical | 15 | 14% |
| High | 50 | 45% |
| Medium | 41 | 37% |
| Low | 4 | 4% |

**By compliance risk.**

| Compliance Risk | Count (approx.) |
|---|---:|
| Severe | 17 |
| High | 22 |
| Medium | 28 |
| Low / None | 43 |

**By business capability.**

| Capability | Problems | P1 |
|---|---:|---:|
| CAP-A Procurement & Ordering | 13 | 4 |
| CAP-B Receiving, Invoices & Verification | 13 | 9 |
| CAP-C Barcode & Labelling | 8 | 4 |
| CAP-D Inventory, Shelving & Stockouts | 10 | 5 |
| CAP-E Expiry, Returns & Cold Chain | 12 | 10 |
| CAP-F Selling, Billing & Cash | 11 | 4 |
| CAP-G Dispensing & Clinical Safety | 14 | 9 |
| CAP-H Customer Credit (Udhar) | 6 | 3 |
| CAP-I Home Delivery & Fulfilment | 6 | 4 |
| CAP-J Compliance & Inspection | 7 | 6 |
| CAP-K Cross-cutting Cognitive & Human Load | 8 | 4 |
| CAP-L Distributor Settlement & Payments | 2 | 1 |

**Automation / AI / Robotics potential (count of problems tagged High on each lens; a problem may score High on more than one).**

| Lens | High-potential problems | Reading |
|---|---:|---|
| **Automation** | ~55 | The largest opportunity: mechanical, memory-bound labour (reconciliation, calendars, tracking, resumability) is pervasive and safe to automate. |
| **AI** | 14 | Concentrated in reading/interpreting (handwriting, worn strips, invoice-line mapping, demand forecasting, adherence, duplication) — always *propose, don't dispose*. |
| **Robotics** | 4 | The smallest lens in a pharmacy-software context: physical stock handling only (counting, shelving, retrieval, FEFO rotation). Noted honestly rather than inflated. |

> **The three "opportunity" categories the brief lists — Robotics Opportunities, AI Opportunities, Future Opportunities — are modelled as cross-cutting potential tags on each problem's *Future Solution Candidate*, not as problem types, because they are solution lenses rather than observed problems.** They drive the three opportunity rankings below.

## Problem dependency graph

*How foundational problems cascade. An arrow means "worsens / is a root cause of". A handful of root problems seed most of the catalogue — which is exactly where leverage lives.*

```mermaid
flowchart TD
    subgraph ROOTS["Root problems (highest leverage)"]
        P014["PRB-014 Unentered stock<br/>(record false from minute one)"]
        P022["PRB-022 Confident wrong number"]
        P035["PRB-035 No location / Stock Map in head"]
        P101["PRB-101 Fracture: no backup/undo/draft"]
        P104["PRB-104 Caution leaves no receipt"]
    end

    P014 --> P002["PRB-002 Reorder hand-audit"]
    P014 --> P041["PRB-041 False stockouts"]
    P014 --> P037["PRB-037 Unplaced heap"]
    P022 --> P041
    P014 --> P096["PRB-096 Physical↔record drift"]
    P022 --> P096
    P096 --> P098["PRB-098 Inspection convergence"]
    P096 --> P061["PRB-061 False bill trusted"]

    P101 --> P102["PRB-102 Lost place"]
    P102 --> P018["PRB-018 Receiving interrupted"]
    P102 --> P072["PRB-072 Register skipped under pressure"]
    P101 --> P103["PRB-103 Can't use short gaps"]

    P035 --> P040["PRB-040 Retrieval by memory"]
    P035 --> P037
    P035 --> P039["PRB-039 Bus factor / un-inheritable"]
    P080["PRB-080 Patient story in head"] --> P039
    P080 --> P077["PRB-077 Adherence undetected"]
    P080 --> P068["PRB-068 Duplication in head"]

    P026["PRB-026 Wrong batch shelved"] --> P094["PRB-094 Recall unanswerable"]
    P047["PRB-047 Batch≠record"] --> P094
    P030["PRB-030 Loose/cut units"] --> P094

    P048["PRB-048 No temp history"] --> P088["PRB-088 Delivery cold chain"]
    P049["PRB-049 Invisible cold damage"] --> P088
    P050["PRB-050 Overnight power risk"] --> P048

    P045["PRB-045 Short-dated unflagged"] --> P055["PRB-055 Return window missed"]
    P054["PRB-054 Expiry list untrue"] --> P055
    P055 --> P056["PRB-056 Return→CN dispute"]
    P056 --> P025["PRB-025 Credit-note chase"]
    P025 --> P110["PRB-110 Settlement manual"]
    P109["PRB-109 Payment calendar in head"] --> P110

    P104 --> P068
    P104 --> P081["PRB-081 Info from refusers / false-name"]
    P072 --> P098
    P081 --> P098
```

> **Reading the graph.** Five root problems — **PRB-014** (record false from minute one), **PRB-022** (confident wrong number), **PRB-035** (knowledge in the head), **PRB-101** (fracture), and **PRB-104** (invisible carefulness) — propagate into most of the catalogue and converge on **PRB-098** (the inspection) and **PRB-094** (the recall). Fixing the roots collapses whole downstream branches; this is the argument for *why RxPharma exists* as an integrity layer, not a faster till.

## Most expensive problems (financial impact)

*Problems rated Severe financial impact — direct loss, dead capital, or livelihood.*

| Rank | ID | Problem | Why expensive |
|---:|---|---|---|
| 1 | **PRB-108** | Ordering done last, on aching legs | The whole shop's stock bets, made worst-conditioned |
| 2 | **PRB-043** | Wave-demand vs finite space/capital | Stockouts *and* dead stock, the twin losses |
| 3 | **PRB-001** | Unaided demand forecasting | Root of both stockout and expiry loss |
| 4 | **PRB-084** | Unpaid udhar space invisible | Working capital walking the street |
| 5 | **PRB-087** | Bad-debt / capital on promises | Recurring write-offs |
| 6 | **PRB-009** | Scheme landed-cost math | Where thin margins are won or lost |
| 7 | **PRB-013** | Thin margins → scheme dependence | Structural viability |
| 8 | **PRB-025** | Credit-note chase | Unrecovered credit = direct loss |
| 9 | **PRB-056** | Return→CN dispute | Only a fraction recovered, fought for |
| 10 | **PRB-045** | Short-dated unflagged | Expiry write-off |
| 11 | **PRB-055** | Return window missed | Recoverable value dies unclaimed |
| 12 | **PRB-050** | Overnight power risk | A whole night's fridge stock |
| 13 | **PRB-048** | No cold-chain proof | A night's cold stock, undemonstrable |
| 14 | **PRB-099** | The name on the licence | Livelihood itself |
| 15 | **PRB-082** | Rush-credit evaporates | Irrecoverable unrecorded credit |

## Highest compliance risk

*Problems rated Severe compliance risk — the findings that converge on the inspector (Ch23).*

| ID | Problem | Risk |
|---|---|---|
| **PRB-099** | Licence bears his name | A suspension is identity taken away |
| **PRB-098** | Convergent inspection surface | All duties askable at once |
| **PRB-094** | Recall unanswerable | Harm + finding if the thread broke |
| **PRB-072** | Scheduled register skipped | The single most-pressured legal step |
| **PRB-062** | Scheduled billed as general | A false record that detonates at inspection |
| **PRB-061** | False bill trusted | A lie recorded as fact |
| **PRB-048 / PRB-049** | Cold-chain unprovable / invisible | Dispensing invisibly-dead medicine |
| **PRB-088** | Delivery cold chain surrendered | INV-8 beyond the counter |
| **PRB-096** | Physical↔record drift | The finding always waiting |
| **PRB-073** | Invalid-prescription dispensing | Dispensing on a stale/forged Rx |
| **PRB-081** | False register name | Falsified record vs a lost sale |
| **PRB-026 / PRB-047** | Batch identity broken | Recall failure |
| **PRB-050 / PRB-051** | Cold-chain excursion (night / transit) | Undemonstrable integrity |
| **PRB-100** | Perfection impossible under chaos | Some gap always exists to be read |

## Highest cognitive burden

*Problems rated Severe stress or that offload a heavy memory/decision load carried in one head.*

| ID | Problem | Load |
|---|---|---|
| **PRB-035** | Stock Map in the head | Thousands of locations, un-shareable |
| **PRB-039** | Bus factor / un-inheritable | The whole shop behind one man's eyes |
| **PRB-101** | Fracture, no draft | Four demands at once, nothing held |
| **PRB-102** | Lost place | Continuous re-establishment overhead |
| **PRB-080** | Patient story in the head | A continuous illness across years |
| **PRB-108** | Ordering under fatigue | The biggest decision when least sharp |
| **PRB-107** | Pre-open vigil | An unpaid hour of dread before earning |
| **PRB-105** | Impatience labour | ~50 swallowed tempers a day |
| **PRB-109** | Payment calendar in the head | Rolling AP across four distributors |
| **PRB-095 / PRB-100** | Chronic inspection dread | "Can this be questioned?" under all |
| **PRB-077** | Adherence in the head | The only sign of a lapse, held in memory |
| **PRB-104** | Carefulness invisible | The best work leaves no trace |

## Highest automation potential

*Mechanical, deterministic, memory-bound labour — safe to automate end-to-end (PB-17, DP-12). The catalogue's largest opportunity.*

| ID | Problem | Automation |
|---|---|---|
| **PRB-015 / PRB-024** | Three-way match / discrepancy detection | Auto-reconcile, surface only exceptions |
| **PRB-002** | Reorder hand-audit | Reconciled stock → trustworthy reorder |
| **PRB-025 / PRB-110** | Credit-note & settlement tracking | Track promise→money; net each distributor |
| **PRB-109** | Payment calendar | Due-date reminders |
| **PRB-045 / PRB-054** | Expiry surfacing | Proactive short-dated/near-expiry flags |
| **PRB-055 / PRB-056** | Return windows & lifecycle | Alerts + return→CN→disposal tracking |
| **PRB-067** | Cash reconciliation | Unified across streams |
| **PRB-082 / PRB-084** | Udhar capture & receivables | One-tap credit + ageing ledger |
| **PRB-101 / PRB-102** | Interruptibility / resumability | Durable drafts + progress bookmarks |
| **PRB-096** | Drift reconciliation | Continuous stock reconciliation |
| **PRB-106** | Missed-call capture | Unified enquiry/order queue |

## Highest AI potential

*Reading, interpreting, and forecasting — surfaced as proposals the pharmacist verifies (PB-19, DP-19). Never auto-dispose.*

| ID | Problem | AI role |
|---|---|---|
| **PRB-071** | Doctor handwriting | OCR/NLP resolution from clinical pattern (propose) |
| **PRB-020** | Invoice-line mapping | Assisted identity mapping with confidence |
| **PRB-001 / PRB-043 / PRB-108** | Demand forecasting | Wave-aware forecasts under constraints |
| **PRB-058** | Dispense verification | Vision second-reader (strip↔intended) |
| **PRB-068** | Duplication screening | Interaction/duplication flags from history |
| **PRB-077** | Adherence detection | Refill-rhythm signals + timed nudges |
| **PRB-080** | Whole patient situation | Longitudinal record + cross-transaction signals |
| **PRB-089** | Blind voice/photo orders | Voice/photo parsing (propose, verify) |
| **PRB-069** | Worn-strip identification | Image identification (propose) |
| **PRB-044 / PRB-046** | Shortage foresight / date OCR | Upstream signals; batch-expiry vision |

## Highest robotics potential

*The smallest lens for a pharmacy — physical stock handling only. Stated honestly rather than inflated; most value here is Medium at best and pairs with a location model.*

| ID | Problem | Robotics role |
|---|---|---|
| **PRB-035** | Stock Map / location | Location-aware storage & pick guidance |
| **PRB-040** | Multi-item retrieval | Pick-path / assisted retrieval |
| **PRB-016** | Bundle counting | Automated count/verify at goods-in |
| **PRB-052** | FEFO rotation | Placement/rotation assistance |
| *(Medium)* **PRB-026 / PRB-046** | Batch capture | Scan/vision capture stations |
| *(Medium)* **PRB-088 / PRB-107** | Cold-chain sensing | IoT monitoring (not robotics proper) |

---

# Top 100 Problems Ranked by Business Impact

*Business impact is a composite of **severity**, **compliance risk**, **financial impact**, **frequency**, and **stress**, weighted toward safety and compliance (a Critical safety or Severe compliance problem outranks a merely expensive one). Ranks are analyst judgement traceable to each problem's cited ratings, not measured telemetry. The full detail for every ID is in the catalogue above. Ten problems fall below the Top 100 and are listed after the table with the reason.*

### Ranks 1–25 · Foundational & critical (fix these first)

| # | ID | Problem | Cap | Pri | Primary driver |
|---:|---|---|---|---|---|
| 1 | PRB-035 | Stock Map lives only in his head | D | P1 | Bus-factor root; whole shop un-runnable without him |
| 2 | PRB-039 | Shop cannot run without him (un-inheritable) | D | P1 | Continuity/scale; single point of failure |
| 3 | PRB-101 | Fracture: no backup, undo, or saved draft | K | P1 | Errors enter at every interruption |
| 4 | PRB-096 | Physical↔record stock drift | J | P1 | The inspection finding always waiting |
| 5 | PRB-014 | Unentered stock — record false from minute one | B | P1 | Root of false stockouts, bad reorder, drift |
| 6 | PRB-022 | System stores a confident wrong number | B | P1 | A lie trusted downstream (NN-5) |
| 7 | PRB-048 | No overnight cold-chain temperature history | E | P1 | Un-provable cold chain (INV-8) |
| 8 | PRB-049 | Cold-chain damage is invisible to the eye | E | P1 | Dispensing invisibly-dead medicine |
| 9 | PRB-072 | Scheduled register skipped under pressure | G | P1 | The most-pressured legal step |
| 10 | PRB-099 | The licence bears his name | J | P1 | Livelihood/identity at stake |
| 11 | PRB-047 | Physical batch can't be confirmed vs record | E | P1 | Recall traceability breaks silently |
| 12 | PRB-094 | Recall unanswerable | J | P1 | Catastrophic if the thread broke |
| 13 | PRB-098 | Convergent inspection surface | J | P1 | All duties askable at once |
| 14 | PRB-061 | Careless false bill trusted by the system | F | P1 | A false record worse than a missing one |
| 15 | PRB-062 | Scheduled billed as a general item | F | P1 | Scheduled mis-billing detonates at inspection |
| 16 | PRB-088 | Delivery cold chain surrendered, no record | I | P1 | INV-8 beyond the counter |
| 17 | PRB-050 | Overnight power/inverter risk to fridge stock | E | P1 | A whole night's cold stock |
| 18 | PRB-026 | Wrong batch shelved silently | B | P1 | Breaks recall + inspection match |
| 19 | PRB-102 | Losing the place; re-finding after interruption | K | P1 | Continuous overhead + error source |
| 20 | PRB-108 | Ordering done last, on aching legs | K | P1 | The shop's biggest bet, worst-conditioned |
| 21 | PRB-043 | Wave demand vs finite space/capital | D | P1 | Stockouts *and* dead stock |
| 22 | PRB-001 | Unaided demand forecasting | A | P1 | Root of both loss modes |
| 23 | PRB-104 | Carefulness leaves no receipt | K | P1 | Diligence unprovable (PB-3) |
| 24 | PRB-080 | Patient's whole situation dies between refills | G | P1 | Safety + continuity of care |
| 25 | PRB-045 | Short-dated stock not auto-flagged | E | P1 | Expiry write-off; caught by hand |

### Ranks 26–60 · High impact

| # | ID | Problem | Cap | Pri | Primary driver |
|---:|---|---|---|---|---|
| 26 | PRB-041 | False stockouts (screen says none, carton holds it) | D | P1 | Lost sales + lost customers |
| 27 | PRB-054 | Expiry list misses mis-keyed/back-of-shelf dates | E | P1 | Hand-hunt remains; expiry loss |
| 28 | PRB-002 | Reorder list must be hand-audited | A | P1 | Ordering against wrong stock |
| 29 | PRB-015 | Three-way match done by hand | B | P1 | Missed shorts = leakage |
| 30 | PRB-020 | Unmatched invoice line → corruptible mapping | B | P1 | Poisons stock identity |
| 31 | PRB-052 | FEFO rotation depends on fighting his hurry | E | P1 | Buried short-dated → write-off |
| 32 | PRB-024 | Invoice discrepancies self-conceal | B | P1 | Silent repeated leakage |
| 33 | PRB-025 | Credit-note chase to money | B | P1 | Unrecovered credit = direct loss |
| 34 | PRB-018 | Receiving interrupted, no place held | B | P1 | Mis-verification under fracture |
| 35 | PRB-017 | Signature accepts liability before verifying | B | P1 | Accepting unaccountable stock |
| 36 | PRB-073 | Prescription genuineness/currency check | G | P1 | Dispensing on invalid Rx |
| 37 | PRB-076 | "Same as always" trap (chronic) | G | P1 | The one changed dose |
| 38 | PRB-077 | Adherence readable only from refill rhythm | G | P1 | Lapse invisible to the system |
| 39 | PRB-068 | Duplication screening held in head | G | P1 | Overdose/interaction risk |
| 40 | PRB-071 | Deciphering doctors' handwriting | G | P1 | Wrong drug/strength risk |
| 41 | PRB-081 | Extracting info from refusers / false-name trap | G | P1 | Falsified record vs lost sale |
| 42 | PRB-070 | Pediatric dosing + read-back + antibiotic refusal | G | P1 | Child-safety act, unrecorded |
| 43 | PRB-058 | Triple-read (strip↔carton↔screen) | F | P1 | Wrong-strength dispense |
| 44 | PRB-084 | Unpaid udhar space invisible | H | P1 | Working capital on the street |
| 45 | PRB-082 | Rush-credit written nowhere evaporates | H | P1 | Irrecoverable unrecorded credit |
| 46 | PRB-083 | Udhar shadow ledger vs real records | H | P1 | Diverged records; compliance |
| 47 | PRB-089 | Blind voice/photo order, no paper | I | P1 | Dispensing on an unseen basis |
| 48 | PRB-090 | Doorstep udhar/cash on a scrap | I | P1 | Delivery leakage |
| 49 | PRB-091 | Duties/counsel transferred to a proxy | I | P1 | Duties performed through other hands |
| 50 | PRB-051 | Borderline-warm cold arrival unrecorded | E | P1 | Possible excursion re-shelved on trust |
| 51 | PRB-060 | "No bill / kaccha slip" temptation | F | P1 | Untied four knots; unrecorded sales |
| 52 | PRB-095 | Chronic "can this be questioned?" | J | P1 | Continuous defensibility load |
| 53 | PRB-100 | Perfection impossible across a chaotic day | J | P1 | Some gap always exists to be read |
| 54 | PRB-109 | Payment-due calendar in his head | L | P1 | Terms/supply/relationships at risk |
| 55 | PRB-009 | Scheme landed-cost math | A | P1 | Where thin margins are won/lost |
| 56 | PRB-013 | Thin margins → scheme dependence | A | P2 | Structural viability |
| 57 | PRB-055 | Return window per company missed | E | P1 | Recoverable value dies unclaimed |
| 58 | PRB-056 | Return→CN dispute; expired disposal | E | P1 | Only a fraction recovered |
| 59 | PRB-033 | Selling above printed MRP (offence) | C | P1 | Legal offence, easy to trip |
| 60 | PRB-028 | One product, several printed MRPs | C | P1 | Enables over-MRP; pricing errors |

### Ranks 61–85 · Medium-high impact

| # | ID | Problem | Cap | Pri | Primary driver |
|---:|---|---|---|---|---|
| 61 | PRB-030 | Loose/cut strips carry no code or batch | C | P1 | Traceability severed |
| 62 | PRB-029 | Scanner fails on curled / succeeds on near-twins | C | P1 | Wrong item accepted silently |
| 63 | PRB-036 | Look-alike separations unrecorded | D | P1 | Dangerous-twin safety |
| 64 | PRB-010 | Sweet scheme = unflagged short-dated bait | A | P1 | Expired-on-shelf loss |
| 65 | PRB-097 | Continuous "ready to be seen" upkeep | J | P2 | Inspection readiness on vigilance |
| 66 | PRB-086 | Udhar notebook legally void | H | P2 | Scheduled/tax record on credit |
| 67 | PRB-011 | Free goods manually noted/chased | A | P2 | Off-book free goods (CON-11) |
| 68 | PRB-042 | Systemless inter-shop borrow/lend | D | P2 | Scheduled traceability across shops |
| 69 | PRB-085 | Creditworthiness only in memory | H | P2 | Bad-debt exposure |
| 70 | PRB-087 | Capital on promises; bad-debt forgiveness | H | P2 | Recurring write-offs |
| 71 | PRB-003 | Per-item supplier selection (5 variables) | A | P2 | Margin depends on it |
| 72 | PRB-105 | Emotional labour of impatience (~50×/day) | K | P2 | Drains reserve → skipped register |
| 73 | PRB-107 | Pre-open unpaid labour + overnight vigil | K | P2 | An hour of dread before earning |
| 74 | PRB-046 | Reading hundreds of batch/expiry stamps | E | P2 | Eye-strain OCR the system could do |
| 75 | PRB-023 | Paper invoice filing is the real record | B | P2 | Producibility on demand |
| 76 | PRB-063 | Loose/cut-strip billing unrepresentable | F | P2 | Drift/traceability |
| 77 | PRB-057 | "Bill later" has no trigger | F | P2 | Unrecorded sales |
| 78 | PRB-110 | Distributor settlement reconciliation manual | L | P2 | Mis-settlement; unrecovered CNs |
| 79 | PRB-074 | Spoken counselling unrecorded | G | P2 | Care lost; unproven |
| 80 | PRB-004 | Order-threshold puzzle | A | P2 | Landed-cost optimisation |
| 81 | PRB-005 | One plan, four ordering channels | A | P2 | Effort + error surface |
| 82 | PRB-019 | Invoice archaeology across channels | B | P2 | ~30 min/day retrieval |
| 83 | PRB-032 | Price revision → re-label + old-price hunt | C | P2 | Mingled prices → over-MRP |
| 84 | PRB-078 | Change-signals + affordability translation | G | P2 | Missed clinical change |
| 85 | PRB-053 | Short-dated "reach behind" unrepresented | E | P2 | Trust judgement (POL-2) |

### Ranks 86–100 · Medium impact

| # | ID | Problem | Cap | Pri | Primary driver |
|---:|---|---|---|---|---|
| 86 | PRB-016 | Every bundle counted; "ten" not trusted | B | P2 | Manual count effort |
| 87 | PRB-040 | Multi-item retrieval from an unlabelled map | D | P2 | Retrieval depends on memory |
| 88 | PRB-037 | Unplaced heap: in system, on no shelf | D | P2 | Findable only by him |
| 89 | PRB-092 | Medicine to the patient's own hand | I | P2 | Identity/handover of scheduled items |
| 90 | PRB-044 | Market-wide shortages absorbed at counter | D | P2 | No upstream foresight |
| 91 | PRB-012 | Scheme overbuying biases recommendation | A | P2 | Integrity/conflict of interest |
| 92 | PRB-106 | Missed calls = second untracked stream | K | P2 | Lost orders/enquiries |
| 93 | PRB-021 | Portal logout / weak signal stalls import | B | P2 | Lost progress |
| 94 | PRB-065 | Thin history for no-name cash customers | F | P2 | Safety context can't attach |
| 95 | PRB-067 | Nightly cash "sick little mystery" | F | P2 | Multiple unreconciled streams |
| 96 | PRB-103 | Can't use short gaps for deep work | K | P2 | Deferred work accumulates |
| 97 | PRB-075 | Honest brand substitution vs silent swap | G | P2 | Substitution consent unrecorded |
| 98 | PRB-093 | Deliveries alongside a counter that never pauses | I | P2 | Dual load; errors |
| 99 | PRB-031 | Label roll out / printer jams mid-batch | C | P2 | Blocks task; invites shortcut |
| 100 | PRB-069 | Worn empty strip as the only "prescription" | G | P2 | Mis-identification risk |

### Below the Top 100 (ranks 101–110)

*Genuine problems, but the lowest business impact — bounded, low-frequency, or low-consequence. Listed for completeness; not prioritised for early phases.*

| # | ID | Problem | Why below the line |
|---:|---|---|---|
| 101 | PRB-059 | Slow computer/printer latency | UX friction; low financial/compliance weight |
| 102 | PRB-027 | Factory barcode married by hand | Bounded per-new-line effort |
| 103 | PRB-006 | Ordering app logs him out mid-order | Weekly; recoverable by re-keying |
| 104 | PRB-008 | Phone order mis-hearing | Mitigated by read-back |
| 105 | PRB-007 | New-brand gamble | Weekly; hedged with a small order |
| 106 | PRB-079 | Dead patient listed as active | Rare; high dignity but low business volume |
| 107 | PRB-064 | Slow-coin counting | Low, bounded friction |
| 108 | PRB-066 | Opening cash-float management | Low, bounded |
| 109 | PRB-038 | Seasonal placement map uncaptured | Seasonal; low consequence |
| 110 | PRB-034 | Labels won't stick on cold vials | Low; niche physical issue |

---

## Closing Note

This catalogue records **110 problems** an Indian retail pharmacist actually experiences, drawn only from the research and reconciled to the frozen design artifacts. Every entry carries its evidence and a traceability chain — **Workflow → Domain Entity → Entity State → Research Chapter** — so nothing exists in isolation and nothing was invented. Where a rating is an analyst's judgement (severity, financial impact, priority) rather than a measured figure, the grounding evidence is cited and the estimate is labelled as such; the corpus contains no telemetry.

**What the catalogue argues.** Five root problems — the record false from minute one (PRB-014), the confident wrong number (PRB-022), knowledge trapped in one head (PRB-035, PRB-080), the fracture with no saved draft (PRB-101), and carefulness that leaves no receipt (PRB-104) — propagate into most of the other 105 and converge on the two moments that can end a shop: the **recall** (PRB-094) and the **inspection** (PRB-098). This is precisely why RxPharma is defined by its Product Philosophy as an **integrity layer, not a faster till**: the highest-impact problems are not transaction-speed problems; they are truth, memory, traceability, and defensibility problems.

**Provenance and honesty.** This Problem Catalogue did not exist before now; it is authored here from the ethnographic corpus (Ch01–23) and the frozen Product Philosophy, Design Principles, Domain Design, Workflow Library, and Entity State Machine Library. Two of the "opportunity" categories in the brief — **Robotics** and **AI Opportunities** — and **Future Opportunities** are modelled as cross-cutting potential tags and rankings rather than as invented problem types, because they are solution lenses, not observed problems. The robotics lens is deliberately the smallest, and that is stated plainly rather than inflated.

**How to use this document.** Treat it as the permanent answer to *why RxPharma exists*. Every future artifact — roadmap, epic, feature, model, device — should trace back to one or more Problem IDs here; anything that cannot is, by this catalogue's standard, unjustified. Prioritise by the Top 100 ranking, but fix the **root problems** first: their downstream branches collapse with them.

*End of the RxPharma Problem Catalogue.*
