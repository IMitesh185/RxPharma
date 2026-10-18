# RxPharma — Workflow Library

**Status:** Canonical. Intended to remain stable for years as the description of *how work flows* through the pharmacy. It will later drive Information Architecture, UX, Technical Architecture, Automation, and Robotics — but it contains none of those.
**Discipline:** Workflow Design — *observed work only*. This document describes how work is performed; it does **not** design screens, interfaces, buttons, APIs, databases, or any implementation, and it does **not** propose solutions. It only describes.
**Relationship to the Domain:** The **Domain Design Specification is frozen** and is the sole source of truth for entities, value objects, aggregates, invariants (INV-*), constraints (CON-*), policies (POL-*), domain services, and bounded contexts (A–I). This library **references** those; it never redefines or modifies them.
**Sources of truth (only):** *Living as Pharmacist* (Ch1–23) and *Ethnographic Extraction* (Ch1–23), plus the frozen Domain Design Specification. Bracketed references such as **[Ch14]** point to the research chapter a statement is drawn from; nothing is invented.

> **Note on cited inputs that are not available.** The brief cites *Product Philosophy*, *Design Principles*, and *Problem Catalogue* as inputs. **These artifacts are not present in the workspace** (only the 46 research files and the frozen Domain Design exist), consistent with Domain Design §10.1. This library is therefore derived solely from the available sources; any doctrine those three documents may contain must be reconciled when they exist.

---

## How to read this library

- Each workflow is **atomic**: one unit of work with one completion criterion. Large activities are split into multiple linked workflows rather than merged. Workflows are **not** optimised, combined, or solved here — only described.
- Every workflow follows the same fixed structure (Purpose → … → Observed Pain).
- **Business Rules** cite the frozen Domain Design by identifier (e.g., **INV-8**, **CON-10**, **POL-2**) and by entity/service/context name. They are referenced, never redefined.
- **Artifacts Created** name **Domain entities** (e.g., *Sale (Bill)*, *Goods Receipt*, *Return Consignment*), never files or records-as-technology.
- Workflow identifiers (**WF-01 …**) are stable references used in *Related Workflows*.

### Actors (from the frozen Domain)
- **Pharmacist** — the single accountable registered professional; spans every context; the de-facto integrity layer. Personally and non-transferably accountable (Domain: Pharmacist entity).
- **Customer** — the transacting party; may be the Patient or a proxy.
- **Patient** — the person the medicine is for; locus of clinical relevance and adherence.
- **Prescriber** — external author of a Prescription.
- **Distributor** — supplier of stock, usually on credit; issues Purchase Invoices, Credit Notes.
- **Medical Representative (MR)** — a Manufacturer's promoter and scheme conveyor.
- **Manufacturer / Regulatory Authority** — origin of MRP, batches, schemes, and (with the authority) recalls.
- **Drug Inspector** — the state officer empowered to examine compliance and act on findings.
- **Delivery runner / Proxy** — carries a Dispense off-counter (Fulfilment, Context I).
- **Peer Pharmacy** — a neighbouring pharmacist for urgent inter-shop borrowing (Domain OQ-12, deferred actor).

### Field conditions that pervade every workflow (context, not a workflow)
These recur across the whole corpus and colour every workflow below; they are stated once here and not repeated as if novel.
- **Interruption-driven.** Work arrives four-at-once then leaves gaps too short to use; the Pharmacist is the only part of the shop with no backup, undo, or saved draft. **[Ch5, Ch12]**
- **Memory-bound.** Stock location, promises, short-dated lots, udhar, and each patient's story live largely in one memory; this is why the "five truths" drift and must be re-aligned (Domain §2 cross-cutting concern). **[Ch1, Ch11, Ch14]**
- **Invisible success.** "Caution leaves no receipt" — careful work (a refusal, a verification, a re-check) leaves no trace when it succeeds; only failure is visible. **[Ch4, Ch8, Ch13]**
- **Solitary accountability.** One tired person performs the work of several, under a name that a single finding can stain. **[Ch16, Ch23]**
- **Interruption & resumption.** Because work arrives four-at-once, every workflow carries an implicit *bookmark*: the Pharmacist notes where he stopped and, on return, re-establishes it ("what did I verify?") before continuing. Safe resumption of a half-finished task is part of each workflow's interruptions and exceptions, not a separate step. **[Ch1, Ch5, Ch6]**
- **Auditability boundary.** The artifacts these workflows create make the *commercial and regulatory* record reconstructable — who transacted, what was dispensed, when, and under what authority (Sale, Scheduled Sale Register Entry, Purchase Invoice, Credit Note, Customer Return, Recall trace). The *clinical-safety* acts — verification, Counselling, refusals, adherence inference — produce no artifact of their own (per the frozen Domain, Counselling is a value within a Dispense and a refusal is not an entity), so they are, by design, not independently auditable; this boundary is stated once here and echoed in the relevant workflows' Observed Pain. **[Ch4, Ch13]**

---

## Workflow index

**Group A — Store Rhythm**
- WF-01 Store Opening
- WF-02 Store Closing
- WF-03 Cash Reconciliation
- WF-04 Daily Review
- WF-05 Weekly Planning
- WF-06 Monthly Settlement

**Group B — Procurement (Inbound)**
- WF-07 Order Medicines
- WF-08 Evaluate Distributor Scheme
- WF-09 Medical Representative Visit
- WF-10 Receiving Shipment
- WF-11 Import Purchase Invoice
- WF-12 Verify Purchase Invoice
- WF-13 Verify Physical Shipment
- WF-14 Resolve Shipment Discrepancies
- WF-15 Generate / Apply Barcodes
- WF-16 Shelf Medicines
- WF-17 Distributor Payments

**Group C — Inventory Integrity**
- WF-18 Locate Medicines
- WF-19 Expiry Monitoring
- WF-20 Expiry Return Processing
- WF-21 Distributor Return Dispatch & Credit Recovery
- WF-22 Stock Adjustment
- WF-23 Inventory Audit
- WF-24 Recall Handling
- WF-36 Cold-Chain Integrity Verification & Excursion Disposition
- WF-37 Expired-Stock Disposal

**Group D — Dispensing & Commerce (Outbound)**
- WF-25 Sell Medicines (Counter Sale)
- WF-26 Prescription Intake & Verification
- WF-27 Dispense Scheduled Medicines
- WF-28 Chronic Patient Refill & Adherence Check
- WF-29 Handle Stockout at Counter
- WF-30 Inter-Pharmacy Borrowing / Lending
- WF-31 Manage Counter Queue & Impatient Customers
- WF-32 Customer Credit (Udhar)
- WF-33 Customer Returns
- WF-34 Home Delivery

**Group E — Compliance**
- WF-35 Drug Inspector Visit

> *Note: WF-36–WF-37 (listed in Group C above) were added after the initial 1–35 numbering; they sit in Group C by function while earlier numbers are preserved unchanged.*

---

## Group A — Store Rhythm

### WF-01 · Store Opening

**Purpose**
Bring the closed premises to a state that is safe and lawful to dispense from — above all, confirm the cold chain survived the night and that a known cash base exists to transact against. **[Ch2, Ch3]**

**Trigger**
The Pharmacist arrives at the premises at the start of the business day. **[Ch2]**

**Goal**
The shop is verifiably safe and able to transact: cold-chain integrity confirmed (or flagged), opening Cash Float known, premises lit and secured, counter set for the first customer.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Watchman (overnight news), the imminent distributor van, the first waiting customers.

**Preconditions**
Premises licensed and secured overnight; Cold Store powered; the prior day was closed (WF-02).

**Inputs**
Overnight state of the premises (security, power); the physical Cold Store and its contents; the cash for the opening float; the mental "promises inventory." **[Ch2]**

**Outputs**
A shop confirmed open and safe; a known opening Cash Float; a confirmed or flagged cold-chain state; the day's readiness.

**Business Steps**
1. Inspect the shutter for tampering and read the watchman's face for overnight events. **[Ch2]**
2. Enter and move through the shop in a fixed safe order. **[Ch2, Ch3]**
3. Verify cold-chain integrity **first**, via **WF-36** — the refrigerator before the waiting customer. **[Ch3]**
4. Bring the shop to life: lights, fan, counter into its working layout. **[Ch3]**
5. Count and set the opening Cash Float and small change. **[Ch3]**
6. Recall which distributor van is likely today and re-assemble standing promises. **[Ch2]**

**Decisions**
- Cold-chain-first ordering — the refrigerator outranks even a waiting customer, because the display shows only "now" and the night is unseen. **[Ch2 DEC-2, Ch3 DEC-1]**
- Whether opening stock can be trusted given unentered cartons make the record wrong from minute one. **[Ch3 ASM-3]**

**Interruptions**
A customer waiting at the rising shutter, demanding service before the opening ritual completes. **[Ch1 INT-1, Ch3 INT-1]**

**Exceptions**
- Overnight power/inverter failure → possible silent spoilage of cold-chain stock. **[Ch2 ASM-1]**
- Break-in / tampered shutter → scheduled stock to account for. **[Ch2 ASM-2]**
- Cold Store found out of range → affected stock non-dispensable (**INV-8**; dispositioned via **WF-36**).
- Float short or miscounted → the day's reconciliation baseline is broken. **[Ch3 ASM-4]**

**Business Rules**
**INV-8** (cold-chain range throughout custody); **INV-16** (opening float MUST be known; cash reconciliation duty); Cold Store, Cash Float, Daily Cash Reconciliation entities; Bounded Contexts **B** (Inventory & Cold-Chain Integrity) and **E** (Commerce & Settlement).

**Artifacts Created**
Opening Cash Float established (anchors the day's Daily Cash Reconciliation); a flagged cold-chain exception if found.

**Related Workflows**
Precedes every counter workflow. Invokes **WF-36** (opening cold-chain verification). Feeds **WF-03** (opening float) and **WF-10** (van due). Mirrors **WF-02** Store Closing.

**Completion Criteria**
Cold chain checked, float counted, premises lit and secured, counter set — the shop is ready to serve the first (bohni) customer.

**Observed Pain**
A full hour of unpaid, invisible labour and dread before a single rupee is earned. **[Ch2 cross-cut]** Sleeping "on guard" over an unseen refrigerator. **[Ch2]** Cold-chain integrity cannot be proven, only felt — a standing compliance exposure. **[Ch2, Ch3]** The shop's stock is "already lying" before opening because of unentered goods — a financial and compliance risk from minute one. **[Ch2, Ch3]**

---

### WF-02 · Store Closing

**Purpose**
Bring the shop to a verifiably honest, inspection-ready, safe resting state — books reconciled, expired stock segregated, register current, cold chain holding. **[Ch16, Ch22, Ch23]**

**Trigger**
End of the business day / the last customer served.

**Goal**
The day's monetary, physical, and regulatory truths are reconciled as far as possible and the premises are "ready to be seen." **[Ch23]**

**Primary Actor**
Pharmacist.

**Supporting Actors**
Usually none (solitary; sometimes family).

**Preconditions**
The day traded; the opening float is known (WF-01); scheduled sales, credits, and receipts occurred through the day.

**Inputs**
The day's takings; the udhar ledger; the invoice file; the scheduled register; the expiry-return tray; the Cold Store.

**Outputs**
A reconciled cash position (or a flagged variance); a current register; segregated expired/short-dated stock; an ordered invoice file; a shop ready for inspection and for tomorrow's opening.

**Business Steps**
1. Reconcile cash against opening float plus recorded takings. **[Ch16]**
2. Confirm every scheduled dispense of the day is entered in the register. **[Ch23]**
3. Reconstruct and record any loose-cash sales that still owe an entry. **[Ch16]**
4. Keep the invoice file in date order and producible. **[Ch23]**
5. Confirm expired/short-dated stock is segregated and the return tray current. **[Ch22, Ch23]**
6. Final cold-chain check before locking up. **[Ch23]**

**Decisions**
- Whether the drawer truly reconciles or hides "a sick little mystery." **[Ch16 cross-cut]**
- Which unwritten rush-credits to reconstruct from memory before they evaporate. **[Ch17]**
- Whether anything in the shop is not yet "ready to be seen." **[Ch23]**

**Interruptions**
A late customer; a returns/collection van; deep fatigue.

**Exceptions**
- A cash variance that will not resolve (**INV-16** — a defect to investigate). **[Ch16]**
- A scheduled entry missed during the day's rush (**INV-2** breach risk). **[Ch12, Ch13]**
- A loose-cash sale never entered → drawer and stock drift. **[Ch16]**

**Business Rules**
**INV-16** (cash), **INV-10** (stock reconciliation duty), **INV-2** (register completeness), **INV-21 / INV-22** (retained prescriptions / invoices producible), **INV-4 / INV-5 / CON-9** (expiry segregation), **INV-8**; Contexts **E**, **G**, **D**.

**Artifacts Created**
Daily Cash Reconciliation (closed); updated Credit Entries; filed Purchase Invoices; segregated-stock state.

**Related Workflows**
Follows all daytime workflows; consumes **WF-03**; precedes **WF-04** Daily Review and the next day's **WF-01**.

**Completion Criteria**
Cash reconciled or variance flagged, register current, expiry segregated, files ordered, cold chain checked — nothing left that would shame the name if seen tomorrow.

**Observed Pain**
The nightly reckoning after a crushing day, when the shortcut is most tempting. **[Ch16]** The fear that an honest gap will be found on the wrong day. **[Ch23]** Done last and alone, when least sharp.

---

### WF-03 · Cash Reconciliation

**Purpose**
Keep the monetary truth honest: cash on hand must agree with opening float plus recorded takings, and any variance must surface as a defect, not be absorbed. **[Ch3, Ch16]**

**Trigger**
Opening (establish and count the float) and closing (tally the drawer); may be spot-checked mid-day.

**Goal**
Cash is agreed against float plus recorded takings, with any variance explicitly identified.

**Primary Actor**
Pharmacist.

**Supporting Actors**
None (occasionally a trusted hand).

**Preconditions**
Opening float counted (WF-01); Sales and Payments recorded through the day.

**Inputs**
Opening Cash Float; the day's cash Payments; recorded takings; the physical drawer.

**Outputs**
A reconciled cash figure, or an identified variance to investigate.

**Business Steps**
1. Count the opening float at start of day. **[Ch3]**
2. At close, count drawer cash. **[Ch16]**
3. Compare against float plus recorded cash takings.
4. Identify any variance and trace likely causes (unentered loose-cash sale, wrong change, missed bill). **[Ch16]**

**Decisions**
- Whether a small variance is investigated or absorbed — the duty is to investigate, never accept (**INV-16**). **[Ch16]**
- Which loose-cash sales still owe a proper entry. **[Ch16]**

**Interruptions**
Customers; change-seekers; thrice-calling repeat callers. **[Ch5, Ch12]**

**Exceptions**
- A variance that will not resolve.
- The drawer used for non-sale cash (change-making) blurring the tally.
- Loose cash taken "to enter later" and forgotten. **[Ch16]**

**Business Rules**
**INV-16** (reconciliation duty; float must be known); **POL-1** (bohni taken in cash affects the first entry); Cash Float and Daily Cash Reconciliation entities; Context **E** (classified Generic-but-essential, Domain §2.3).

**Artifacts Created**
Daily Cash Reconciliation record; identified variances.

**Related Workflows**
The reconciliation duty referenced within **WF-01** (opening float) and **WF-02** (closing tally) — performed there, not duplicated here; interacts with **WF-32** Udhar (deferred, non-cash) and **WF-25** Sell.

**Completion Criteria**
The drawer agrees with float plus recorded takings, or the variance is explicitly recorded for investigation.

**Observed Pain**
The nightly difference between a reconciling drawer and "a sick little mystery." **[Ch16]** The unaided daily float/change problem. **[Ch2, Ch3]** Financial leakage hides in any unrecorded cash.

---

### WF-04 · Daily Review

**Purpose**
Convert the day's events into tomorrow's actions — what ran out, what must be reordered, who is drifting on adherence or udhar, what remains unreconciled. **[Ch14, Ch16, Ch19, Ch20]**

**Trigger**
End of day, after closing tasks — the quiet reflective window.

**Goal**
The day's signals are consolidated into the reorder need, the follow-ups, and the open loops carried forward.

**Primary Actor**
Pharmacist.

**Supporting Actors**
None.

**Preconditions**
The day traded; closing reconciliation done (WF-02, WF-03).

**Inputs**
The day's stockouts ("ran out today" notes); refill-timing observations; udhar movements; unresolved discrepancies / pending credit notes; promises made. **[Ch9, Ch14, Ch17, Ch19, Ch20]**

**Outputs**
A consolidated reorder need (feeds WF-07); a list of adherence / udhar follow-ups; carried-forward open loops.

**Business Steps**
1. Review each stockout to raise its reorder level. **[Ch19, Ch20]**
2. Note patients whose refill timing signals possible non-adherence. **[Ch14]**
3. Review aging udhar balances. **[Ch17]**
4. Note unresolved supplier claims still to chase. **[Ch9]**
5. Re-assemble the "promises inventory." **[Ch2]**

**Decisions**
- Which stockouts were real versus false (the record lying). **[Ch19]**
- Which follow-ups are urgent enough to act on tomorrow.
- What to reorder thin versus deep (**POL-6**). **[Ch20]**

**Interruptions**
Fatigue; the day bleeding straight into ordering.

**Exceptions**
- A false stockout conceals a real holding (**INV-10**). **[Ch19]**
- An adherence signal missed → a patient drifts silently. **[Ch14]**

**Business Rules**
**POL-3** (adherence inference), **POL-6** (reorder depth), **INV-10** (reconciliation duty); Adherence Inference and Stock Reconciliation domain services; Contexts **H**, **B**, **C**.

**Artifacts Created**
A reorder need (input to a Purchase Order); follow-up notes; adherence signals.

**Related Workflows**
Follows **WF-02**; feeds **WF-07** Order Medicines and **WF-28** chronic-patient follow-up; escalates into **WF-05** Weekly Planning.

**Completion Criteria**
The day's signals are captured into tomorrow's reorder and follow-ups; nothing important is left only in fading memory.

**Observed Pain**
Each patient's continuous story dies in memory between refills. **[Ch14]** The most consequential thinking is done last, when tired. **[Ch20]** Open loops are held only in the head.

---

### WF-05 · Weekly Planning

**Purpose**
Step back from daily firefighting to align replenishment rhythm, supplier balances, shelf/expiry pressure, and shifting demand over a short horizon. **[Ch2, Ch7, Ch8, Ch11, Ch20]**

**Trigger**
A recurring lull or chosen cadence, keyed to van rhythms and supplier cycles. *(The exact "weekly" cadence is an organising convenience; the research shows these activities happening continuously and around supplier cycles rather than as one fixed ritual — recorded honestly, not invented.)* **[Ch2, Ch20]**

**Goal**
Near-term ordering, payments, short-dated pushes, and shelf re-mapping are set for the coming period.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributors (cutoffs, thresholds); MRs (schemes).

**Preconditions**
Daily reviews accrued; awareness of supplier due dates and van schedules.

**Inputs**
Accumulated reorder needs; the supplier payment-due calendar; short-dated / expiry pressure; seasonal demand shifts. **[Ch7, Ch8, Ch11, Ch22]**

**Outputs**
A near-term plan: which suppliers to order from and when (thresholds), which payables fall due, which short-dated lots to push or return, which shelf placements to re-map seasonally.

**Business Steps**
*(This is a planning/rollup workflow: it references the atomic workflows it schedules and does not re-perform their steps.)*
1. Consolidate the accumulated reorder need for **WF-07** across suppliers and thresholds. **[Ch20]**
2. Review the payable calendar that **WF-17** will settle. **[Ch7]**
3. Flag short-dated lots for **WF-19 / WF-20** (push or return). **[Ch8]**
4. Note seasonal placement changes for **WF-16** to apply. **[Ch11]**

**Decisions**
- Supplier mix per item (**POL-5**). **[Ch20]**
- Order depth thin/deep (**POL-6**). **[Ch20]**
- Which slow-movers to demote in the space war. **[Ch11]**

**Interruptions**
The counter never pausing; the plan competing with live demand.

**Exceptions**
- Demand arrives in waves the plan cannot predict. **[Ch19, Ch20]**
- A market-wide shortage upends the plan. **[Ch19]**

**Business Rules**
**POL-5** (supplier selection), **POL-6** (reorder depth), **CON-6** (payable due dates), **INV-13** (return windows); Supplier Selection and Return Eligibility domain services; Contexts **C**, **B**, **D**.

**Artifacts Created**
A near-term ordering plan; a payable schedule; a short-dated push/return list; an updated (tacit) placement map.

**Related Workflows**
Consolidates **WF-04**; drives **WF-07** Order Medicines, **WF-17** Distributor Payments, **WF-20** Expiry Return; rolls up into **WF-06** Monthly Settlement.

**Completion Criteria**
The coming period's orders, payments, pushes, and placements are set and consistent with supplier cycles and shelf pressure.

**Observed Pain**
Forecasting wave-like demand with finite space and borrowed capital. **[Ch20]** The loneliest, most consequential thinking of the week. **[Ch20]** Much of the "plan" lives only in memory.

---

### WF-06 · Monthly Settlement

**Purpose**
Close the longer financial and value-recovery cycles — settle distributor payables due, reconcile credit notes, complete expiry returns, and reckon udhar (especially festival settling). **[Ch7, Ch9, Ch17, Ch22]**

**Trigger**
A month/cycle boundary and supplier due dates; the expiry-return cadence (the tray filled "all month"); the festival settling season. **[Ch17, Ch22]**

**Goal**
Payables due are settled net of credits, credit notes reconciled, expiry returns dispatched within windows, and udhar reckoned.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributors (accounts); van boys (returns); customers (udhar settlement).

**Preconditions**
Invoices filed/verified (WF-12); discrepancies raised (WF-14); returns prepared (WF-20).

**Inputs**
Distributor payables and due dates; pending credit notes; the expiry-return tray; udhar balances. **[Ch7, Ch9, Ch17, Ch22]**

**Outputs**
Settled payables; reconciled credit notes; dispatched expiry-return consignments; collected, rolled, or forgiven udhar.

**Business Steps**
*(This is a cadence/rollup workflow: it schedules the atomic workflows below and does not re-perform their steps.)*
1. Trigger **WF-17** to settle the distributor payables now due, net of credit notes. **[Ch7, Ch9]**
2. Confirm the credit notes from **WF-14 / WF-21** are reconciled to value actually adjusted. **[Ch9]**
3. Trigger **WF-21** to dispatch the month's prepared expiry returns within their windows. **[Ch22]**
4. Reckon udhar via **WF-32** settlement, gently, especially at festivals. **[Ch17]**

**Decisions**
- Which payables to prioritise under cash constraints (**CON-6**). **[Ch7]**
- Which broken debts to quietly forgive. **[Ch17]**
- Which promised credit notes to keep chasing. **[Ch9]**

**Interruptions**
Distributor disputes over a return or claim; cash-flow pressure.

**Exceptions**
- A promised credit note never materialises → full invoice paid = loss. **[Ch9]**
- Udhar that becomes Bad Debt. **[Ch17]**
- A return disputed on count or condition. **[Ch22]**

**Business Rules**
**CON-6** (payable due dates), **INV-22** (invoice reconciliation), **INV-13** (return windows), **INV-19** (udhar ↔ proper Sale); Bad Debt; Contexts **C**, **D**, **F**.

**Artifacts Created**
A completed monthly settlement — confirmation that the payables (**WF-17**), credit-note reconciliations (**WF-14 / WF-21**), expiry-return dispatches (**WF-21**), and udhar reckonings (**WF-32**) are closed for the cycle. The underlying Payments, Credit Notes, Return Consignments, and Bad Debt write-offs are created by those atomic workflows, not here.

**Related Workflows**
Consumes **WF-14**, **WF-17**, **WF-20**, **WF-21**, **WF-32**; rolls up **WF-05**.

**Completion Criteria**
Payables due are cleared net of credits, returns dispatched within windows, and udhar reckoned — the month's money and value cycles closed or explicitly carried forward.

**Observed Pain**
Recovering only a fraction of value, and fighting even for that. **[Ch22]** The shame of asking to be paid. **[Ch17]** Capital "walking the neighbourhood" on trust. **[Ch17]**

---

## Group B — Procurement (Inbound)

### WF-07 · Order Medicines

**Purpose**
Commit borrowed capital and finite shelf space to the right quantities of the right items from the right suppliers, so medicine is simply there when needed without dying on the shelf. **[Ch20]**

**Trigger**
The accumulated reorder need (from Daily Review / stockouts) meeting a supplier's ordering cutoff. **[Ch19, Ch20]**

**Goal**
A coherent order per chosen supplier is placed within cutoffs and thresholds, with quantities confirmed.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributors (order-takers); MRs (new-brand claims); specific patients (foreseeable refills).

**Preconditions**
Known selling rhythm, supplier profiles, thresholds and cutoffs; a corrected view of true stock. **[Ch20]**

**Inputs**
Reorder need; supplier profiles (rate/speed/scheme/credit/reliability); thresholds and cutoffs; patient refill forecasts; scheme offers. **[Ch20, Ch21]**

**Outputs**
One Purchase Order per chosen distributor.

**Business Steps**
1. Forecast each item's need against space and capital. **[Ch20]**
2. Walk the shelves to correct the reorder list against physical reality. **[Ch20]**
3. Count specific patients' foreseeable refills. **[Ch20]**
4. Choose a supplier per item across the five variables. **[Ch20]**
5. Distribute needs to clear each supplier's threshold. **[Ch20]**
6. Place the order per supplier and read quantities back to prevent a wrong crate. **[Ch20]**

**Decisions**
- Thin versus deep per item (**POL-6**). **[Ch20]**
- Which supplier per item (**POL-5**). **[Ch20]**
- Hedge a new brand with a small first order. **[Ch20]**
- Correct the record against personal knowledge; buy at his own number while clearing thresholds economically. **[Ch20]**

**Interruptions**
Cutoffs pressing at the tired day's end; losing an in-progress ordering session; the new-brand gamble. **[Ch20]**

**Exceptions**
- Ordering against inaccurate stock seeds the physical/recorded gap (**INV-10**). **[Ch20]**
- Demand won't match the forecast; a phone order misheard. **[Ch20]**

**Business Rules**
**POL-5** (supplier selection), **POL-6** (reorder depth), **INV-10** (order against reconciled stock), **CON-6** (payable standing bounds ordering); Supplier Selection domain service; Purchase Order entity; ordering only from licensed distributors; Context **C**.

**Artifacts Created**
Purchase Order(s).

**Related Workflows**
Follows **WF-04 / WF-05**; incorporates **WF-08** Evaluate Scheme; precedes **WF-10** Receiving Shipment.

**Completion Criteria**
Each supplier's order is placed within cutoffs, with quantities read back and confirmed.

**Observed Pain**
Committing borrowed money to guesses that cannot all be right. **[Ch20]** The hour that decides the shop, judged only by its failures (the stockout, the dead stock). **[Ch20]** Four suppliers' channels unified only in his head. **[Ch20]**

---

### WF-08 · Evaluate Distributor Scheme

**Purpose**
Decide whether a "buy-X-get-Y" or rate scheme is truly profitable once expiry risk and real demand are honestly discounted — because with thin base margins the scheme has become the trade. **[Ch21]**

**Trigger**
A scheme offered (by MR or distributor) while planning an order. **[Ch21]**

**Goal**
The scheme is accepted at the pharmacist's own quantity, declined, or bettered — with expiry risk priced in.

**Primary Actor**
Pharmacist.

**Supporting Actors**
MR / distributor (offer); competing distributors (rival schemes).

**Preconditions**
An honest demand estimate; awareness of existing overstock; competing offers. **[Ch21]**

**Inputs**
Scheme terms; printed versus landed cost; scheme-stock expiry; selling rhythm; competing schemes. **[Ch21]**

**Outputs**
A scheme decision folded into the Purchase Order; a note of promised free goods to verify on arrival.

**Business Steps**
1. Cold-calculate the scheme's real landed value per sellable unit. **[Ch21]**
2. Check expiry hardest on the sweetest offers. **[Ch21]**
3. Compare competing schemes on the same brand across suppliers. **[Ch21]**
4. Guard recommendations against his own overstock. **[Ch21]**
5. Note promised free goods to verify in the crate. **[Ch21]**

**Decisions**
- Discount the headline by the probability of selling it all in time. **[Ch21]**
- Take at his number; refuse the sweeter over-buy tier. **[Ch21]**
- Read a too-generous scheme as possible short-dated bait; never push an inferior overbought brand. **[Ch21]**

**Interruptions**
The pull of "free" against judgement; a sweeter tier dangled to unlock a bigger lot. **[Ch21]**

**Exceptions**
- Scheme stock is short-dated clearance → expires unsold = loss, not margin (**CON-5**). **[Ch21, Ch22]**
- Free goods treated as invisible extras → mis-recorded (**CON-11**). **[Ch21]**

**Business Rules**
**CON-5** (scheme value only if sold before expiry), **CON-11** (free goods received/batched/recorded/taxed), **POL-5**; Scheme Valuation domain service; Scheme entity; Context **C**.

**Artifacts Created**
A scheme decision (part of the Purchase Order); a note of promised free goods to verify.

**Related Workflows**
Sits within **WF-07**; verified at **WF-13 / WF-14**; consequences surface at **WF-19** Expiry Monitoring.

**Completion Criteria**
The scheme is accepted at a disciplined quantity, declined, or bettered — with expiry risk explicitly priced.

**Observed Pain**
Schemes engineered to make him lose while feeling he won. **[Ch21]** Negotiating with his own greed each time. **[Ch21]** Thin base margins bind him to the very over-buying he resists. **[Ch21]**

---

### WF-09 · Medical Representative Visit

**Purpose**
Receive promotion and scheme information from a Manufacturer's agent and extract the one true signal — real prescriber demand — from the sales pitch. **[Ch5, Ch21]**

**Trigger**
An MR arriving at the counter, often mid-work. **[Ch5]**

**Goal**
Scheme/product information is captured and judged for what (if anything) to act on.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The MR (agent); (implied) the Manufacturer.

**Preconditions**
An open counter; the MR's offer and claims.

**Inputs**
Scheme offers; new-brand promotion; claims of prescriber uptake ("the doctors are writing it"). **[Ch5, Ch21]**

**Outputs**
Captured scheme terms; a discounted read of real demand; a possible small hedged order later.

**Business Steps**
1. Hear the offer while still running the counter. **[Ch5]**
2. Note the scheme to weigh at ordering time. **[Ch21]**
3. Read the MR's enthusiasm for the single real signal — which doctors write it. **[Ch5]**
4. Get schemes in writing, because verbal evaporates. **[Ch9, Ch21]**

**Decisions**
- Discount the rep's claims (reps exaggerate). **[Ch5]**
- Do not start deep work in a too-short gap. **[Ch5]**
- Whether to hedge a new brand small. **[Ch20]**

**Interruptions**
The visit itself interrupts counter work; simultaneous demands (landline, pocket phone, change-seeker). **[Ch5]**

**Exceptions**
- A verbal scheme later not honoured. **[Ch9]**
- Enthusiasm mistaken for real demand → overstock. **[Ch21]**

**Business Rules**
Scheme entity; Medical Representative entity; feeds Scheme Valuation (WF-08); Context **C**.

**Artifacts Created**
Recorded scheme terms (to verify); notes toward an order.

**Related Workflows**
Feeds **WF-08** Evaluate Scheme and **WF-07** Order Medicines.

**Completion Criteria**
Information is captured and judged; nothing is committed beyond a disciplined later decision.

**Observed Pain**
The visit fractures already-fractured attention. **[Ch5]** Reps exaggerate, so every claim must be discounted. **[Ch5]** Both pharmacist and rep are "caught in the same machine." **[Ch21]**

---

### WF-10 · Receiving Shipment

**Purpose**
Take physical custody of ordered goods without accepting liability for what has not yet been verified — the doorstep gate where value and traceability are first protected. **[Ch6]**

**Trigger**
The distributor's van/delivery arriving with crates. **[Ch6]**

**Goal**
Goods are either accepted (signed) after verification, or exceptions are marked *before* signing.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Delivery boy (wants signature); tempo driver (horn); the distributor office behind the paperwork.

**Preconditions**
A Purchase Order was placed (WF-07); an invoice accompanies the goods or is to follow. **[Ch6, Ch7]**

**Inputs**
The crates/sack; the accompanying invoice if present; the placed order (in memory); any cold item. **[Ch6]**

**Outputs**
Accepted goods with liability knowingly taken, OR an invoice marked with exceptions; any cold item refrigerated on arrival.

**Business Steps**
1. Recognise the van; take physical custody without signing. **[Ch6]**
2. Delegate physical verification to **WF-13** (count, batch/expiry, exceptions); do not re-perform it here. **[Ch6]**
3. Refrigerate any borderline-warm cold item immediately (→ **WF-36**) and note it. **[Ch6]**
4. Sign to accept only after WF-13's verification, marking its exceptions on the invoice first. **[Ch6]**

**Decisions**
- Never sign before checking — the signature accepts liability for every line (**INV-12**). **[Ch6]**
- Serve a patient fully, then resume the crate. **[Ch6]**
- Keep or refuse an unordered substitute. **[Ch6]**

**Interruptions**
The delivery boy demanding an immediate signature; the horn; a customer with an urgent prescription mid-unpacking. **[Ch6]**

**Exceptions**
- A cold item arrived warm → non-dispensable (**INV-8**; dispositioned via **WF-36**). **[Ch6]**
- Scheduled items must be accountable from the doorstep. **[Ch6]**
- The crate rarely matches the invoice perfectly (→ WF-14). **[Ch6]**

**Business Rules**
**INV-12** (no acceptance/signature before verification; signature = liability), **INV-8** (cold-chain on arrival), **INV-10** (received-but-unentered = physical/recorded mismatch); Goods Receipt entity; Context **C**.

**Artifacts Created**
Goods Receipt (opened); an invoice marked with exceptions; a refrigerated cold item.

**Related Workflows**
Follows **WF-07**; sequences into **WF-13** Verify Physical Shipment (whose verification gates acceptance here); precedes **WF-11 / WF-12**, **WF-14**, **WF-15**, **WF-16**.

**Completion Criteria**
Goods are verified enough to sign (or exceptions are marked first); acceptance is a knowing act, not a reflex.

**Observed Pain**
Uninterruptible work forced into an interrupted counter. **[Ch6]** The honesty of a shipment rests on one tired man on his knees. **[Ch6]** The cold item's journey temperature cannot be proven. **[Ch6]**

---

### WF-11 · Import Purchase Invoice

**Purpose**
Obtain the distributor's billed invoice and map every billed line to the correct Product identity, so the purchase can enter the records truthfully. **[Ch7]**

**Trigger**
Goods received and/or the distributor transmitting the invoice (however they send it). **[Ch7]**

**Goal**
Each invoice line is matched to the exact Product (correct strength/pack) and the paper copy filed.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributors (multiple transmission methods); the tax authority behind the paper. **[Ch7]**

**Preconditions**
The invoice exists/received; a product master to map against. **[Ch7]**

**Inputs**
The billed invoice (in whatever form the distributor sends); its unmatched lines; rate/scheme/tax fields. **[Ch7]**

**Outputs**
Each line mapped to the exact Product/BatchLot; a paper invoice filed in date order.

**Business Steps**
1. Retrieve the invoice from the distributor's channel. **[Ch7]**
2. Map each unmatched line to the exact product (500 not 250). **[Ch7]**
3. Note rate/scheme/tax fields for later reconciliation. **[Ch7]**
4. File the paper copy in date order. **[Ch7]**

**Decisions**
- Map each line to the exact product to avoid poisoning records. **[Ch7]**
- File paper despite a digital copy — the inspector wants paper. **[Ch7]**

**Interruptions**
A stalled or interrupted transmission; losing an in-progress mapping session; a customer mid-mapping; a promise-keeper arriving. **[Ch7]**

**Exceptions**
- A line maps wrongly → a confident wrong number enters records. **[Ch7]**
- The supplier's item name doesn't match the master. **[Ch7]**

**Business Rules**
**INV-6** (traceability to a Purchase Invoice), **INV-22** (invoice filed/producible/reconciles), **INV-14** (MRP per BatchLot); Purchase Invoice and Invoice Line entities; Contexts **C**, **G**.

**Artifacts Created**
Purchase Invoice (recorded); Invoice Lines mapped to Products/BatchLots; a filed paper invoice.

**Related Workflows**
Follows **WF-10**; where the invoice arrives after the goods, its mapped lines reconcile against the already-verified Goods Receipt (**WF-13**); precedes **WF-12** Verify Purchase Invoice; enables **WF-15** Barcodes and **WF-16** Shelf.

**Completion Criteria**
Every line is mapped to the correct Product and the paper copy filed and producible.

**Observed Pain**
"Just download the invoice" hides ~30 minutes of archaeology and a hundred corruptible identity decisions. **[Ch7]** Four suppliers, four methods, unified only by him. **[Ch7]** Between arrival and full entry, true stock lives only in memory. **[Ch7]**

---

### WF-12 · Verify Purchase Invoice

**Purpose**
Confirm the invoice's rates, scheme values, tax, and batches are correct and reconcile with the goods actually received and the supplier's declaration — before it becomes a payable. **[Ch7, Ch9]**

**Trigger**
An imported/mapped invoice (WF-11) awaiting verification.

**Goal**
The invoice's values reconcile with goods and order (or discrepancies are raised), and the payment due date is registered.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributor (for disputes); the tax authority behind the paper.

**Preconditions**
Invoice imported/mapped (WF-11); goods verified (WF-13).

**Inputs**
Invoice rate/scheme/tax fields; the verified goods; the placed order; the payment due date. **[Ch7]**

**Outputs**
A verified invoice reconciled to goods, or raised discrepancies; a tracked payment due date.

**Business Steps**
1. Check rates, scheme values, and tax slabs line by line. **[Ch7]**
2. Reconcile billed batches/quantities against the goods received. **[Ch7, Ch9]**
3. Register the payment due date on the rolling calendar. **[Ch7]**
4. Hold the invoice for filing and production. **[Ch7]**

**Decisions**
- Whether billed values equal what was agreed. **[Ch7]**
- Which mismatches become discrepancies (→ WF-14). **[Ch9]**

**Interruptions**
Customers mid-check; disputes requiring a call. **[Ch9]**

**Exceptions**
- Billed rate/scheme ≠ agreed; billed batch ≠ delivered batch; missing scheme quantity → discrepancy. **[Ch9]**
- A due date remembered without a prompt slips. **[Ch7]**

**Business Rules**
**INV-22** (recorded values reconcile with goods and the supplier's declaration; filed/producible), **CON-6** (due date bounds payable), **INV-6** (traceability); Purchase Invoice, Discrepancy entities; Contexts **C**, **G**.

**Artifacts Created**
Verified Purchase Invoice; raised Discrepancies (if any); a due-date entry on the payable calendar.

**Related Workflows**
Follows **WF-11** and **WF-13**; raises **WF-14**; feeds **WF-17** Distributor Payments and **WF-06** Monthly Settlement.

**Completion Criteria**
Invoice values reconcile with goods and order (or discrepancies raised) and the due date is captured.

**Observed Pain**
Purchase records must match suppliers' filings for tax. **[Ch7]** A promised credit unchased = full invoice paid = loss. **[Ch9]** The rolling due-date calendar lives in his head. **[Ch7]**

---

### WF-13 · Verify Physical Shipment

**Purpose**
Confirm what physically arrived matches what was billed and ordered — every count, every batch, every expiry — before the goods become saleable stock. **[Ch6, Ch8]**

**Trigger**
Goods received and being unpacked, following **WF-10** custody. **[Ch6]**

**Goal**
Every bundle is counted, every expiry read, short-dated sorted, and exceptions marked.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Delivery boy (waiting); the distributor behind.

**Preconditions**
Goods in hand; the placed order to check against, and the **accompanying** invoice where it arrived with the goods (a later-transmitted invoice is imported and reconciled separately in **WF-11 / WF-12**). **[Ch6, Ch7]**

**Inputs**
The physical crates; pack sizes; batches/expiries on strips; the **accompanying** invoice where present, and the remembered order. **[Ch6, Ch8]**

**Outputs**
A verified physical count; short-dated stock identified; exceptions ready to raise.

**Business Steps**
1. Count every bundle — don't trust "ten." **[Ch6]**
2. Read every batch and expiry. **[Ch6, Ch8]**
3. Sort long-dated from short. **[Ch6, Ch8]**
4. Confirm pack sizes billed equal sizes sent; mark short counts / wrong batches / short dates / breakage. **[Ch6]**

**Decisions**
- Refrigerate a borderline cold item and note it. **[Ch6]**
- Keep or refuse an unordered substitute. **[Ch6]**
- Which short-dated stock to accept versus contest. **[Ch6, Ch8]**

**Interruptions**
The horn; a customer with an urgent prescription; re-finding place in a half-checked crate. **[Ch6]**

**Exceptions**
Short supply; wrong batch; substitute; missing scheme quantity; breakage; short-dated stock cleared onto his shelves — all route to **WF-14**. **[Ch6, Ch9]**

**Business Rules**
**INV-12** (verify before acceptance), **INV-8** (cold-chain), **INV-9** (short-dated placement on receipt), **INV-6** (batch traceability); Goods Receipt, Discrepancy, BatchLot; Contexts **B**, **C**.

**Artifacts Created**
A verified Goods Receipt; identified Discrepancies; batch/expiry facts captured.

**Related Workflows**
Sits within **WF-10**; feeds **WF-12** and **WF-14**; precedes **WF-15** and **WF-16**.

**Completion Criteria**
Counts, batches, and expiries are verified; short-dated sorted; exceptions marked before signing.

**Observed Pain**
A task needing unbroken sequence in a shop that grants none. **[Ch6]** Short-dated stock caught only strip by strip, by hand. **[Ch6]** No way to prove the cold item's journey. **[Ch6]**

---

### WF-14 · Resolve Shipment Discrepancies

**Purpose**
Turn each receipt exception into a defensible claim and pursue it to money (a Credit Note) rather than silently eating the loss. **[Ch9]**

**Trigger**
A discrepancy detected at receipt/verification (WF-13 / WF-12). **[Ch9]**

**Goal**
Each discrepancy is resolved — credited, corrected, or written off — and records reflect reality.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributor office (multiple hand-offs, resistance); absent salesman (verbal scheme); van boy (shown damage). **[Ch9]**

**Preconditions**
A raised Discrepancy with evidence; the invoice held. **[Ch9]**

**Inputs**
The discrepancy (short/wrong-batch/substitute/missing-scheme/breakage); evidence (kept damaged goods, a re-count); invoice margin notes. **[Ch9]**

**Outputs**
A Credit Note (or a correction), or a recorded write-off; corrected stock records.

**Business Steps**
1. Re-count to turn suspicion into a certain, defensible claim. **[Ch9]**
2. Phone the distributor and hold ground through hand-offs. **[Ch9]**
3. Write exceptions in the invoice margin ("CN pending"). **[Ch9]**
4. Keep damaged goods as evidence; track each promised credit note to money. **[Ch9]**

**Decisions**
- Raise every discrepancy rather than eat the loss. **[Ch9]**
- Keep or return a substitute; get schemes in writing; record a wrong batch as actually held. **[Ch9]**

**Interruptions**
A customer mid-argument (cover the phone); the distributor voice moving to the next pharmacist. **[Ch9]**

**Exceptions**
- A phone promise ≠ a credit note. **[Ch9]**
- A wrong batch shelved quietly → records and shelf diverge, breaking recall/inspection match. **[Ch9]**

**Business Rules**
**INV-22** (reconcile with supplier declaration), **CON-6** (adjust payable), **INV-6** (batch traceability), **INV-5** (segregate wrong/damaged); Discrepancy, Credit Note entities; Contexts **C**, **D**.

**Artifacts Created**
Credit Notes (pending → applied); margin notes; corrected stock records; kept evidence.

**Related Workflows**
Follows **WF-12 / WF-13**; feeds **WF-17** Distributor Payments and **WF-06** Monthly Settlement; parallels **WF-21** (return credit chase).

**Completion Criteria**
Every discrepancy is credited, corrected, or explicitly written off, and records match reality.

**Observed Pain**
Invoice errors self-conceal — only vigilance leaves a mark. **[Ch9]** Arguing for what is already his. **[Ch9]** The margin note is his whole accounts-payable memory. **[Ch9]**

---

### WF-15 · Generate / Apply Barcodes

**Purpose**
Make each received item identifiable and priced to its lawful ceiling so it can be sold correctly — without ever obscuring batch or expiry. **[Ch10]**

**Trigger**
Received, verified goods needing to become identifiable and priced. **[Ch10]**

**Goal**
Items carry a correct identity+price label matched to the printed MRP, with critical print left visible.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Customers and the inspector who read the printed MRP. **[Ch10]**

**Preconditions**
Goods verified (WF-13); printed MRP known per box/batch. **[Ch10]**

**Inputs**
The goods; factory identifiers; printed MRP (possibly several versions across batches); old-versus-new price boxes. **[Ch10]**

**Outputs**
Labelled, priced, identifiable stock ready to shelve; unlabelled low-value items handled by hand.

**Business Steps**
1. Apply identity/price labels to each item. **[Ch10]**
2. Match the label price to the printed MRP on each box. **[Ch10]**
3. Re-label when a price revises, hunting every surviving old-price box. **[Ch10]**
4. Verify the applied label against the strip; decide which low-value items aren't worth a label. **[Ch10]**

**Decisions**
- Never sticker over batch/expiry/insulin-box print. **[Ch10]**
- Which items aren't worth a label; verify every applied identity against the strip. **[Ch10]**

**Interruptions**
Lunch rush landing mid-stickering; the label roll running out. **[Ch10]**

**Exceptions**
- Selling above the printed MRP when old/new mingle — an offence (**INV-3**). **[Ch10]**
- A label obscuring expiry/batch; one product with several MRPs across batches (**INV-14**); loose/cut strips carry no identity (**INV-7**). **[Ch10]**

**Business Rules**
**INV-3** (unit price ≤ MRP-at-batch), **INV-14** (MRP per BatchLot), **INV-6 / INV-7** (traceability / loose exception); MRP value object; Contexts **B**, **E**.

**Artifacts Created**
Identity/price labels on stock; a per-box MRP-ceiling reconciliation.

**Related Workflows**
Follows **WF-11 / WF-13**; precedes **WF-16** Shelf and **WF-25** Sell.

**Completion Criteria**
Items are identifiable and priced at or under the printed ceiling, with batch/expiry left visible.

**Observed Pain**
Raw hand-labour behind every clean sale. **[Ch10]** One product with several printed MRPs defeats the current tools. **[Ch10]** Selling above MRP is easy when old and new mingle. **[Ch10]**

---

### WF-16 · Shelf Medicines

**Purpose**
Place stock so it is safe (look-alikes separated, expiry rotated), fast to retrieve, and space-efficient — building and maintaining the tacit Stock Map. **[Ch11]**

**Trigger**
Labelled goods (WF-15), or a restock, needing placement. **[Ch11]**

**Goal**
Each item is placed by the speed/safety/expiry/space rules, old stock rotated forward, and the map updated.

**Primary Actor**
Pharmacist.

**Supporting Actors**
A hire/relative who could not find anything without him. **[Ch11]**

**Preconditions**
Goods verified and labelled (or deliberately left unlabelled as low-value per **WF-15**); the existing (mental) Stock Map. **[Ch11]**

**Inputs**
The goods; fast/slow-mover zones; look-alike/sound-alike pairs; existing placements; seasonal demand. **[Ch11]**

**Outputs**
Placed stock; a rotated shelf (FEFO placement); an updated Stock Map; a temporary "annexe" heap for unplaced items.

**Business Steps**
1. Place fast-movers at arm's reach, slow-movers to corners. **[Ch11]**
2. Deliberately separate look-alike/sound-alike drugs. **[Ch11]**
3. Rotate old stock forward, new behind, every restock. **[Ch11]**
4. Fight the space war (demote a slow-mover for new stock); re-map as demand shifts. **[Ch11]**

**Decisions**
- Safety over tidiness (separate dangerous twins). **[Ch11]**
- FEFO placement every restock; which slow-mover to demote; promote/demote seasonally. **[Ch11]**

**Interruptions**
A 4-item prescription mid-shelving; traffic thickening, forcing the heap abandoned. **[Ch11]**

**Exceptions**
- A misplaced strip shatters the map's trust. **[Ch11]**
- Rushed shelving leaves expired strips among saleable (**INV-4 / INV-5**); unplaced heap items exist in record but on no shelf (**INV-10**). **[Ch11]**

**Business Rules**
**INV-9** (FEFO placement/rotation), **CON-4** (look-alike separation), **INV-5** (segregate expired/withdrawn), **INV-4** (no expired among saleable); Shelf Location, Stock Map, Inventory Holding; Context **B**.

**Artifacts Created**
Placed Inventory Holdings; an updated (tacit) Stock Map; a segregation of any expired found.

**Related Workflows**
Follows **WF-15**; enables **WF-18** Locate and **WF-25** Sell; interacts with **WF-19** Expiry Monitoring.

**Completion Criteria**
Every item is placed by the four rules, old rotated forward, look-alikes separated, map updated — nothing left findable only in a heap.

**Observed Pain**
Stock record and stock location are two different kinds of knowledge; only the first is captured. **[Ch11]** The map chains the shop to his body. **[Ch11]** The deliberate look-alike separations are recorded nowhere. **[Ch11]**

---

### WF-17 · Distributor Payments

**Purpose**
Pay distributor payables by their due dates, net of credit notes, so credit lines and reliability are preserved without over-committing cash. **[Ch7]**

**Trigger**
A payable falling due on the rolling calendar. **[Ch7]**

**Goal**
The due payable is settled (net of credits) and the payable standing updated.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributors (accounts).

**Preconditions**
Invoices verified (WF-12); credit notes reconciled (WF-14 / WF-21); a known due-date calendar. **[Ch7]**

**Inputs**
Payables and due dates; applicable credit notes; available cash. **[Ch7]**

**Outputs**
Settled payables; an updated Distributor Credit standing.

**Business Steps**
1. Track each distributor's due date. **[Ch7]**
2. Net pending credit notes against the payable. **[Ch9]**
3. Settle by the due date; update the payable standing. **[Ch7]**

**Decisions**
- Which payables to prioritise under cash constraints (**CON-6**). **[Ch7]**
- Whether credit notes are realised enough to net. **[Ch9]**

**Interruptions**
Counter demands; disputes.

**Exceptions**
- A promised credit note unrealised → paying full = loss. **[Ch9]**
- A missed due date strains the credit line (**CON-6**). **[Ch7]**

**Business Rules**
**CON-6** (payment due date bounds payable), **INV-22** (invoice reconciliation); Distributor Credit; Credit Note; Context **C**.

**Artifacts Created**
Payments to distributors; updated payable standing.

**Related Workflows**
Follows **WF-12 / WF-14**; part of **WF-06** Monthly Settlement.

**Completion Criteria**
The due payable is settled net of credits and the standing updated.

**Observed Pain**
The rolling accounts-payable calendar of four distributors lives in his head. **[Ch7]** An unchased credit means paying full and losing. **[Ch9]**

---

## Group C — Inventory Integrity

### WF-18 · Locate Medicines

**Purpose**
Retrieve the exact item(s) a demand requires, quickly, from unlabeled physical locations held in memory — the "magic" the customer never sees. **[Ch11]**

**Trigger**
A demand at the counter (a request, a multi-item prescription) requiring physical retrieval. **[Ch11]**

**Goal**
The correct item(s) are in hand for dispensing or selling.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The customer, as unknowing witness. **[Ch11]**

**Preconditions**
Stock placed and mapped (WF-16); the Stock Map intact in memory. **[Ch11]**

**Inputs**
The demand (items/strengths); the mental Stock Map; the physical shelves/drawers/fridge. **[Ch11]**

**Outputs**
The retrieved item(s), or a discovered stockout (→ WF-29).

**Business Steps**
1. Route-plan retrieval of multiple items from unmarked locations. **[Ch11]**
2. Reach the remembered place and confirm the picked strip is the right product/strength. **[Ch11]**
3. If not found, resolve as a stockout. **[Ch19]**

**Decisions**
- Whether the shelf is truly empty or the record/map is wrong (a false stockout). **[Ch11, Ch19]**
- Which of several deep-stacked layers holds the item. **[Ch11]**

**Interruptions**
A misplaced strip turning retrieval into a frantic search; the waiting queue. **[Ch11]**

**Exceptions**
- A misplaced strip (map trust broken). **[Ch11]**
- A false stockout — the record says none while a carton holds it (**INV-10**). **[Ch19]**
- A look-alike picked by mistake (**CON-4**). **[Ch11]**

**Business Rules**
Stock Map, Shelf Location, Inventory Holding; **INV-10** (record vs physical); **CON-4** (look-alike separation aids the correct pick); Context **B**.

**Artifacts Created**
None created — a supporting retrieval capability, not an artifact-producing transaction; may surface a stockout to **WF-29** or a placement error to **WF-22**.

**Related Workflows**
Follows **WF-16**; precedes **WF-25 / WF-27**; escalates to **WF-29** Stockout and **WF-22** Stock Adjustment.

**Completion Criteria**
The correct item is in hand, or its absence is confirmed and routed to stockout handling.

**Observed Pain**
The 40-second retrieval "miracle" depends entirely on one memory. **[Ch11]** A misplaced strip shatters trust. **[Ch11]** The map is irreplaceable and chains the shop to his body. **[Ch11]**

---

### WF-19 · Expiry Monitoring

**Purpose**
Continuously guard the expiry border on stock held — catch short-dated lots before they die, keep expired out of saleable stock, and keep batch records answerable. **[Ch8, Ch22]**

**Trigger**
Ongoing — every restock, every sale-pick, and a recurring sweep of the shelves; the return tray fills "all month." **[Ch8, Ch22]**

**Goal**
For a cycle: short-dated lots are identified and positioned/flagged, and no expired stock sits among saleable holdings.

**Primary Actor**
Pharmacist.

**Supporting Actors**
None.

**Preconditions**
Stock placed with batch/expiry captured (WF-13 / WF-16). **[Ch8]**

**Inputs**
Strips' batch/expiry; the (fallible) expiry list; the shelves (including dark backs); short-dated stock. **[Ch8, Ch22]**

**Outputs**
Short-dated lots flagged for push or return; expired stock segregated; a maintained mental map of "burning fuses."

**Business Steps**
1. Read batch/expiry on strips in and out; do the months-to-expiry arithmetic. **[Ch8]**
2. Hunt dying strips at the backs of deep shelves. **[Ch22]**
3. Set aside near-expiry into the return tray. **[Ch22]**
4. Keep the truly expired absolutely separate. **[Ch22]**

**Decisions**
- Reach behind a short-dated strip to give a trusting customer a longer-dated one — the sanctioned exception to FEFO dispense-order (**POL-2**). **[Ch8]**
- Keep the short-dated to push/return; sort each strip into return / last-days-sell / dead. **[Ch8, Ch22]**

**Interruptions**
Customers mid-verification; a boxless returned strip (→ WF-33). **[Ch8]**

**Exceptions**
- The expiry list misses mis-keyed dates. **[Ch22]**
- Rotation failed and a strip sank to the back and died. **[Ch8, Ch22]**
- An expired strip among saleable = a finding on its face (**INV-4**). **[Ch8]**

**Business Rules**
**INV-4** (no expired dispensed/held), **INV-5 / CON-9** (segregation/disposal), **INV-9** (FEFO placement), **POL-2** (short-dated dispense-order exception), **INV-13** (return window); Return Eligibility and Batch Selection domain services; Contexts **B**, **D**.

**Artifacts Created**
Flagged short-dated lots; segregated expired stock; entries toward a Return Consignment.

**Related Workflows**
Continuous alongside **WF-16** and **WF-25**; feeds **WF-20** Expiry Return Processing and **WF-37** Expired-Stock Disposal; enables **WF-24** Recall.

**Completion Criteria**
Per cycle: short-dated identified and positioned/flagged; expired segregated; no expired among saleable.

**Observed Pain**
Expiry is a slow, patient thief guarded on both sides, unthanked, demanded fresh on every strip. **[Ch8]** The expiry list is only as true as tired late-night entries. **[Ch8]** The melancholy of medicine dying unused where people ration. **[Ch22]**

---

### WF-20 · Expiry Return Processing

**Purpose**
Recover value from near-expiry saleable stock by preparing it for return within each supplier's window, before the clock closes the door. **[Ch22]**

**Trigger**
Near-expiry lots identified (WF-19) approaching but still inside their return windows. **[Ch22]**

**Goal**
Eligible lots are sorted by distributor, listed with purchase references and expected credit, and readied for dispatch.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Distributor terms (per-company); the van boy (for dispatch later).

**Preconditions**
Near-expiry lots flagged; per-company returnability and windows known; purchase references available. **[Ch22]**

**Inputs**
The return tray of near-expiry strips; per-company return windows/terms; purchase references. **[Ch22]**

**Outputs**
A prepared Return Consignment per distributor (Return Lines within windows, expected credit); a set-aside of non-returnable/dead stock for disposal.

**Business Steps**
1. Pull and confirm lots still within window. **[Ch22]**
2. Sort each strip into return / last-days-sell / dead. **[Ch22]**
3. Sort returns by distributor and list with purchase references and expected credit. **[Ch22]**
4. Keep truly expired separate for disposal. **[Ch22]**

**Decisions**
- Pull-and-return before the window closes. **[Ch22]**
- Know per-company returnability before stocking; which stock is non-returnable and must simply be eaten. **[Ch22]**

**Interruptions**
The window closing on forgotten strips; non-returnable-company stock. **[Ch22]**

**Exceptions**
- A strip sank to the back and missed its window. **[Ch22]**
- A company that takes no returns (dead loss); expired-before-return (**CON-9** disposal). **[Ch22]**

**Business Rules**
**INV-13** (returnable only within window), Return Eligibility domain service, **CON-9** (expired disposal/segregation), **INV-5**; Return Consignment, Return Line entities; Context **D**.

**Artifacts Created**
Return Consignment(s) prepared with Return Lines; a disposal set-aside for expired/non-returnable.

**Related Workflows**
Follows **WF-19**; precedes **WF-21** Dispatch & Credit Recovery; routes non-returnable/dead stock to **WF-37** Expired-Stock Disposal; feeds **WF-06** Monthly Settlement.

**Completion Criteria**
Eligible lots sorted, listed with references and expected credit, and readied for dispatch within their windows.

**Observed Pain**
The truest, least flattering accounting he does — what the clock took and what he couldn't save. **[Ch22]** Per-company windows live in his head. **[Ch22]** The best outcome is only to lose less. **[Ch22]**

---

### WF-21 · Distributor Return Dispatch & Credit Recovery

**Purpose**
Send prepared returns to the distributor and pursue the promised credit through dispute to money actually adjusted. **[Ch22, Ch9]**

**Trigger**
A prepared Return Consignment ready to dispatch (WF-20). **[Ch22]**

**Goal**
The return is accepted and a Credit Note is realised against the payable (or the loss is recorded).

**Primary Actor**
Pharmacist.

**Supporting Actors**
Van boy (carries returns); distributor (inspects/disputes). **[Ch22]**

**Preconditions**
A Return Consignment prepared with references (WF-20). **[Ch22]**

**Inputs**
The Return Consignment; purchase references; the distributor's return terms. **[Ch22]**

**Outputs**
An accepted return yielding a Credit Note applied to the payable, or a recorded dispute/loss.

**Business Steps**
1. Hand the return to the van boy with its list. **[Ch22]**
2. Follow the return through the distributor's inspection. **[Ch22]**
3. Chase each promised credit note from promise to adjusted account. **[Ch9, Ch22]**

**Decisions**
- How hard and how often to chase a disputed credit. **[Ch9]**
- Whether to accept a distributor's contested count/condition. **[Ch22]**

**Interruptions**
The distributor disputing count/condition. **[Ch22]**

**Exceptions**
- A return disputed on count/condition. **[Ch22]**
- A promised credit note never lands → loss. **[Ch9]**
- The returned batch must stay traceable to its purchase. **[Ch22]**

**Business Rules**
**INV-13** (window), **INV-22** (returns/credit reconcile with stock/purchases), **CON-6** (adjust payable); Return Consignment, Credit Note; Contexts **D**, **C**.

**Artifacts Created**
Dispatched Return Consignment; Credit Note (pending → applied); recorded losses.

**Related Workflows**
Follows **WF-20**; parallels **WF-14** (discrepancy credit chase); feeds **WF-17** and **WF-06**.

**Completion Criteria**
The return is accepted and its Credit Note realised against the payable, or the loss explicitly recorded.

**Observed Pain**
A return sent is not money until a chased, disputed credit note lands. **[Ch22]** Recovering a fraction, and fighting for it. **[Ch22]** The same argument every cycle. **[Ch9]**

---

### WF-22 · Stock Adjustment

**Purpose**
Correct the divergence between recorded and physical stock the moment it is discovered, so the record returns to being the sole source of truth. **[Ch5, Ch16, Ch19]**

**Trigger**
A discovered divergence — a false stockout, a found heap item, a loose-sale drift, a miscount. **[Ch11, Ch16, Ch19]**

**Goal**
The record is corrected to physical reality and the cause noted.

**Primary Actor**
Pharmacist.

**Supporting Actors**
None.

**Preconditions**
A divergence detected during locating, selling, receiving, or auditing.

**Inputs**
The physical count/condition; the recorded figure; the likely cause (unentered goods, cut strip, misplacement). **[Ch11, Ch16]**

**Outputs**
A corrected Inventory Holding record; a noted cause; possibly a re-shelving action.

**Business Steps**
1. Confirm the true physical quantity/condition. **[Ch11]**
2. Correct the record to match. **[Ch16]**
3. Note the cause (received-but-unentered, loose/cut, misplacement, breakage). **[Ch16]**
4. Re-shelve or segregate as needed. **[Ch11]**

**Decisions**
- Treat any known divergence as a defect to resolve, never rely on (**INV-10**). **[Ch16]**
- Whether the cause needs a broader fix (→ WF-23). **[Ch11]**

**Interruptions**
The counter; the sheer volume of small drifts.

**Exceptions**
- Loose/cut units carry no batch identity (**INV-7**) and inherently drift. **[Ch4, Ch16]**
- False stockouts recur from prior bad entries. **[Ch19]**

**Business Rules**
**INV-10** (reconciliation duty — physical is the truth), **INV-6 / INV-7** (traceability / loose exception); Stock Reconciliation domain service; Inventory Holding; Context **B**.

**Artifacts Created**
Corrected Inventory Holding records; cause notes.

**Related Workflows**
Surfaced by **WF-18**, **WF-25**, **WF-13**; escalates to **WF-23** Inventory Audit; supports **WF-24** Recall accuracy.

**Completion Criteria**
The record matches physical reality and the cause is noted.

**Observed Pain**
Recorded stock is "lying" from unentered goods and cut strips. **[Ch2, Ch16]** The drift is constant and self-funded to fix. **[Ch16]** A lying record is worse than a missing one. **[Ch16]**

---

### WF-23 · Inventory Audit

**Purpose**
Systematically verify physical stock against records across the shop (or a section), catching drift, expired strays, and untraceable stock before an inspector does. **[Ch11, Ch23]**

**Trigger**
A periodic check, a suspected systemic drift, or pre-inspection readiness. **[Ch23]**

**Goal**
A section's physical stock is reconciled to record, expired/short-dated caught, and traceability confirmed.

**Primary Actor**
Pharmacist.

**Supporting Actors**
A trusted hand, if any.

**Preconditions**
Stock placed/mapped; records exist to check against.

**Inputs**
The physical shelves/drawers/fridge; recorded holdings; batch/expiry data. **[Ch11]**

**Outputs**
Reconciled records; caught expired/short-dated; identified untraceable/loose stock; adjustments (→ WF-22).

**Business Steps**
1. Walk a section counting physical stock. **[Ch11]**
2. Compare to record; read batch/expiry. **[Ch11, Ch8]**
3. Segregate any expired found; flag untraceable/loose stock. **[Ch8]**
4. Adjust records to reality. **[Ch11]**

**Decisions**
- Which sections to prioritise. **[Ch11]**
- How to treat untraceable loose stock (an unresolved tension, Domain OQ-9). **[Ch8]**
- Whether drift needs a process change (→ WF-05). **[Ch11]**

**Interruptions**
The counter; the shop that grants no unbroken hour. **[Ch6, Ch11]**

**Exceptions**
- Expired strips found among saleable (**INV-4** finding). **[Ch11]**
- Loose/cut stock with no batch (**INV-7**); stock in record but on no shelf (heap/annexe) (**INV-10**). **[Ch11]**

**Business Rules**
**INV-10** (reconciliation), **INV-4 / INV-5** (expiry segregation), **INV-6 / INV-7** (traceability); Stock Reconciliation domain service; Contexts **B**, **G**.

**Artifacts Created**
Reconciled records; adjustments (WF-22); segregated expired stock.

**Related Workflows**
Consumes **WF-22**; routes any expired found to **WF-37** Expired-Stock Disposal; supports **WF-24** Recall and **WF-35** Inspector readiness; informed by **WF-19**.

**Completion Criteria**
The audited section's physical stock reconciles to record, expired caught, traceability confirmed.

**Observed Pain**
Physical-vs-recorded drift is "the finding waiting to happen." **[Ch23]** The audit competes with a counter that never pauses. **[Ch6, Ch11]** The whole shop's truth lives behind his eyes. **[Ch11]**

---

### WF-24 · Recall Handling

**Purpose**
When a specific batch is declared unsafe, withdraw every on-hand unit from saleable stock and trace where units went — answering "do I have it, did I sell it, and to whom?" **[Ch8]**

**Trigger**
A recall notice naming a batch number, arriving from the company or the authority (via association/message/distributor). **[Ch8]**

**Goal**
All on-hand units of the batch are withdrawn and segregated, and dispensed units traced as far as records allow.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The company/regulatory authority (issuer); distributor/association (channel); affected customers (traced). **[Ch8]**

**Preconditions**
Batch records captured at receipt/sale (WF-13 / WF-25); traceability intact (**INV-6**). **[Ch8]**

**Inputs**
The recall notice (a batch number); batch records (Invoice Lines, Sale Lines); on-hand holdings. **[Ch8]**

**Outputs**
Withdrawn and segregated units of the batch; a trace of received and dispensed units; notified customers where traceable.

**Business Steps**
1. Identify whether the batch was ever received (via Invoice Lines). **[Ch8]**
2. Pull every on-hand unit of that batch from saleable stock and segregate it. **[Ch8]**
3. Trace dispensed units to customers where records allow. **[Ch8]**
4. Hold pending the issuer's direction. **[Ch8]**

**Decisions**
- How far tracing is possible given loose/cut sales severed identity (**INV-7**). **[Ch8]**
- Which customers to reach. **[Ch8]**

**Interruptions**
The recall arrives mid-ordinary-day, "on a cold afternoon." **[Ch8]**

**Exceptions**
- Poor batch records → cannot answer the only question that matters. **[Ch8]**
- Loose-cut units untraceable (**INV-7**, Domain OQ-9); a wrong batch shelved earlier breaks the trace. **[Ch8, Ch9]**

**Business Rules**
**INV-20** (withdraw & trace all on-hand units), **INV-5** (segregate recalled), **INV-6** (traceability enables it); Recall entity; Recall Impact Tracing domain service; Contexts **B**, **G**.

**Artifacts Created**
Segregated recalled stock; a trace across Invoice Lines and Sale Lines; customer notifications.

**Related Workflows**
Depends on **WF-13 / WF-25** traceability and **WF-19 / WF-23** batch accuracy; escalates to **WF-33** (customer return of recalled units) and **WF-35** (inspection).

**Completion Criteria**
All on-hand units of the batch withdrawn and segregated, and dispensed units traced as far as records allow.

**Observed Pain**
The recall tests all his careful hours in one cold moment. **[Ch8]** If batch records are poor he can only "pray his way through." **[Ch8]** Loose/cut sales and any careless entry break the thread. **[Ch8]**

---

### WF-36 · Cold-Chain Integrity Verification & Excursion Disposition

**Purpose**
Establish that cold-chain stock has stayed within its temperature range throughout custody, and decide the disposition of any stock exposed to an excursion — because the damage is invisible and an excursion renders the affected stock non-dispensable regardless of appearance. **[Ch2, Ch3, Ch6]**

**Trigger**
Any point where cold-chain integrity must be established or is in doubt — the start-of-day fridge check, a borderline-warm arrival, a power/inverter failure, a cold item re-entering custody, or a journey handover. **[Ch2, Ch3, Ch6, Ch18]**

**Goal**
Cold-chain integrity is confirmed for the stock in question, or an excursion is identified and the affected stock is dispositioned (segregated as non-dispensable and routed to a claim or disposal).

**Primary Actor**
Pharmacist.

**Supporting Actors**
The distributor (for a warm-arrival claim); the delivery runner (in transit). **[Ch6, Ch18]**

**Preconditions**
Cold-chain stock in or entering custody; the Cold Store and its temperature reading available. **[Ch3]**

**Inputs**
The Cold Store temperature reading; the physical vials (visual/seal check); the known Temperature Range; the circumstances (overnight, arrival, transit). **[Ch2, Ch3]**

**Outputs**
Confirmed cold-chain integrity, OR excursion-flagged stock segregated as non-dispensable and routed to a distributor claim (**WF-14**) or disposal (**WF-37**).

**Business Steps**
1. Read the Cold Store temperature (twice) and check a vial and seal. **[Ch3]**
2. Judge whether the temperature range held through the period in question. **[Ch2, Ch3]**
3. On a suspected excursion, segregate the affected stock as non-dispensable. **[Ch3]**
4. Route the segregated stock to a distributor claim or to disposal. **[Ch6]**

**Decisions**
- Cold chain outranks even a waiting customer. **[Ch3]**
- A safe current reading does not prove the night held — the display shows only "now." **[Ch3]**
- An excursion renders stock non-dispensable regardless of appearance, because the eye mostly cannot catch damaged insulin (**INV-8**). **[Ch3]**

**Interruptions**
A customer waiting during the fridge check; an arrival or transit happening amid counter work. **[Ch3, Ch6]**

**Exceptions**
- Overnight power/inverter failure with no temperature history to prove integrity. **[Ch2]**
- A borderline-warm arrival; cold chain surrendered on a home-delivery journey; a fridge found out of range. **[Ch6, Ch18]**

**Business Rules**
**INV-8** (cold-chain range throughout custody; excursion → non-dispensable), **INV-5** (segregate non-dispensable); Cold Store entity; Temperature Range and Temperature Reading value objects; Context **B** (Core).

**Artifacts Created**
A confirmed-integrity state, or excursion-flagged segregated stock (an Inventory Holding held as non-dispensable/segregated per the Domain, not a new entity), feeding a claim or disposal.

**Related Workflows**
Invoked within **WF-01** (opening check), **WF-10** (arrival), **WF-28 / WF-34** (handover/transit); routes excursed stock to **WF-14** (distributor claim) or **WF-37** (disposal); relies on the Cold Store maintained across **WF-16**.

**Completion Criteria**
Cold-chain integrity is confirmed for the stock in question, or the excursion is identified and the affected stock segregated and routed.

**Observed Pain**
The record knows how many vials, never whether they are still good. **[Ch2]** There is no record of overnight temperature history. **[Ch2]** The eye-check gives false reassurance; the fridge check "looks like a man getting a cold drink" yet is the most important act of the day. **[Ch3]**

---

### WF-37 · Expired-Stock Disposal

**Purpose**
Carry truly-expired (and non-returnable dead) stock from segregation to lawful disposal, keeping it provably separate from saleable stock until destroyed — closing the terminal end of the expiry border. **[Ch22, Ch23]**

**Trigger**
Stock that is expired, or non-returnable and past use, accumulating in the separated set (from **WF-19 / WF-20 / WF-23**, or excursed stock from **WF-36**). **[Ch22]**

**Goal**
The expired stock is lawfully disposed of, and its separation and disposal are producible as evidence.

**Primary Actor**
Pharmacist.

**Supporting Actors**
A lawful disposal channel.

**Preconditions**
Expired/dead stock segregated from saleable holdings (WF-19 / WF-20 / WF-23); knowledge of what is non-returnable. **[Ch22]**

**Inputs**
The separated expired/dead stock; the record of what it was (for write-off). **[Ch22]**

**Outputs**
Lawfully disposed expired stock; a write-off recorded; producible disposal evidence.

**Business Steps**
1. Keep the truly expired absolutely separate from saleable stock until disposal. **[Ch22]**
2. Confirm nothing returnable remains in the set. **[Ch22]**
3. Dispose of it lawfully; record the write-off. **[Ch22]**
4. Retain the separation and disposal as producible evidence. **[Ch23]**

**Decisions**
- Keep the expired apart from saleable stock, always, until disposal. **[Ch22]**
- Which stock is dead (non-returnable, past use) and must be written off. **[Ch22]**

**Interruptions**
The counter; the melancholy of the task done last and alone. **[Ch22]**

**Exceptions**
- An expired strip found among saleable stock — a finding on its face (**INV-4**). **[Ch22]**
- Non-returnable-company stock that must simply be eaten; disposal deferred, leaving expired stock lingering (compliance exposure). **[Ch22]**

**Business Rules**
**CON-9** (expired disposed lawfully, segregated until disposal, never returned to saleable), **INV-4** (no expired among saleable), **INV-5** (segregation); Contexts **D**, **G**, **B**.

**Artifacts Created**
Lawfully disposed stock; a write-off (a business loss recognition, not a Domain entity); producible disposal/separation evidence. *(The frozen Domain governs disposal via CON-9 but models no Disposal entity; these outputs are rule-governed states.)*

**Related Workflows**
Follows **WF-19 / WF-20 / WF-23** (segregation) and **WF-36** (excursed stock); its evidence is demanded at **WF-35** (inspection).

**Completion Criteria**
The expired stock is lawfully disposed and its separation/disposal producible as evidence.

**Observed Pain**
The melancholy of handling every failed bet, done last and alone. **[Ch22]** Medicine dying unused where people ration. **[Ch22]** Expired among saleable is a clear inspection finding. **[Ch22, Ch23]**

---

## Group D — Dispensing & Commerce (Outbound)

### WF-25 · Sell Medicines (Counter Sale)

**Purpose**
Turn an ordinary counter demand into a correct, recorded, counselled hand-over — tying the four knots (stock, cash, tax, traceability) on every sale. **[Ch4, Ch16]**

**Trigger**
A customer at the counter requesting medicine (a name, an empty strip, a symptom). **[Ch4]**

**Goal**
The right medicine is dispensed to the right person, counselled, correctly priced, recorded as a Sale, and settled.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The Customer; the Patient (if different); the waiting queue.

**Preconditions**
Stock located (WF-18); item identifiable/priced (WF-15); for a prescription-bound (non-scheduled) item, the prescription verified in **WF-26**. A scheduled/H1 item is **not** dispensed here — it is owned by **WF-27**.

**Inputs**
The demand; the item and its BatchLot; MRP-at-batch; payment (cash/UPI/credit). **[Ch4, Ch16]**

**Outputs**
A Sale (Bill) with Sale Lines; a Payment (or Credit Entry if udhar); counsel given; stock reduced.

**Business Steps**
1. Identify the exact medicine (read a worn strip; confirm strength — never guess). **[Ch4]**
2. Screen for duplication/interaction and who it is for. **[Ch4, Ch13]**
3. Select the correct saleable BatchLot (FEFO default); price at ≤ MRP-at-batch. **[Ch8, Ch10]**
4. Counsel (dose, food relation, cautions, finish the course). **[Ch13]**
5. Make a proper bill tying the four knots; take settlement; hand over. **[Ch16]**

**Decisions**
- Refuse to guess a worn strength; refuse prescription-only without a prescription (**INV-1**). **[Ch4]**
- Reach behind a short-dated strip for a trusting customer (**POL-2**); cut a strip for a poor customer despite identity loss (**INV-7**). **[Ch8, Ch4]**
- Make the bill even when refused — "it's for me"; bohni in cash, not credit (**POL-1**). **[Ch16, Ch3]**

**Interruptions**
The ten-second UPI customer; a flushed feverish child; the queue three-deep; a phone ringing. **[Ch4, Ch5, Ch12]**

**Exceptions**
- "Bill nahi chahiye" / kaccha-slip pressure (**CON-3**, **INV-11**). **[Ch16]**
- A close-but-wrong item grabbed under pressure. **[Ch16]**
- A loose/cut sale severs traceability (**INV-7**); a customer refuses info needed for safety/record (**CON-2**). **[Ch15, Ch16]**

**Business Rules**
**INV-11** (four knots), **INV-3** (price ≤ MRP), **INV-6 / INV-7** (traceability/loose), **INV-1** (prescription-only), **INV-9 / POL-2** (FEFO/exception), **CON-3** (sale ↔ dispense), **CON-8** (counselling), **POL-1** (bohni cash); Duplication/Interaction Guard and Batch Selection services; Sale, Sale Line, Payment; Contexts **A**, **E**.

**Artifacts Created**
Sale (Bill); Sale Lines; Payment (or Credit Entry).

**Related Workflows**
Consumes **WF-18 / WF-15**; invokes **WF-26** (prescription verification for non-scheduled prescription items), **WF-29** (if out), **WF-32** (if credit), **WF-31** (queue); a scheduled/H1 demand is handed to **WF-27** instead of completing here; precedes **WF-03** (cash) and **WF-33** (returns).

**Completion Criteria**
Right medicine to the right person, counselled, priced ≤ MRP, recorded as a Sale, and settled.

**Observed Pain**
"Caution leaves no receipt" — every careful refusal/verification is invisible. **[Ch4]** The record captures a strip sold, not the warning, refusal, or context. **[Ch4]** The shortcut buys 27 seconds now and sells slow chaos later. **[Ch16]**

---

### WF-26 · Prescription Intake & Verification

**Purpose**
Read, verify, and authorise a prescription — deciphering it correctly and confirming it is genuine and current — before any prescription-bound medicine is dispensed. **[Ch13]**

**Trigger**
A customer presenting a prescription (paper/photo) for dispensing. **[Ch13]**

**Goal**
The prescription is read unambiguously, confirmed genuine/current, and either authorises the dispense or is refused.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The Prescriber's clinic (consulted on ambiguity); the Patient/Customer. **[Ch13]**

**Preconditions**
A presented prescription; knowledge of prescriber patterns and strengths made. **[Ch13]**

**Inputs**
The prescription (legible/illegible, genuine/forged); doctor's name/speciality/diagnosis clues; strengths available. **[Ch13]**

**Outputs**
An authorised, read prescription (validity confirmed) OR a gentle refusal; a substitution proposal if needed.

**Business Steps**
1. Decipher the handwriting from converging clues; cross-check an ambiguous strength against strengths made. **[Ch13]**
2. Verify the prescription is genuine and current. **[Ch13]**
3. Phone the clinic when a reading could genuinely go two ways. **[Ch13]**
4. Offer a same-molecule substitute openly if needed; retain/file where required. **[Ch13]**

**Decisions**
- Phone the clinic rather than guess (**CON-7**). **[Ch13]**
- Refuse a scheduled med without a valid prescription (**INV-1**); refuse gently a forged/reused/exhausted prescription (**INV-15**). **[Ch13]**
- Substitute only same molecule/strength/form, with consent (**INV-17**, **POL-7**). **[Ch13]**

**Interruptions**
Another customer mid-reading; the man demanding a scheduled drug with no prescription; a forged prescription requiring gentle refusal. **[Ch13]**

**Exceptions**
- An illegible strength that could go two ways (**CON-7**). **[Ch13]**
- A stale/reused prescription (**INV-15**); a forged prescription (refuse); a patient fearing a different box (substitution refused). **[Ch13]**

**Business Rules**
**INV-1** (no prescription-only dispense without a valid current prescription), **INV-15** (validity), **INV-17** (substitution equivalence), **INV-21** (retention), **CON-7** (never guess), **POL-7** (disclosed substitution); Dispense Authorisation and Substitution Equivalence services; Prescription, Prescriber, Retained Prescription; Contexts **A**, **G**.

**Artifacts Created**
A verified/retained Prescription; a substitution proposal.

**Related Workflows**
Precedes **WF-25** (prescription sale) and **WF-27** (scheduled); feeds **WF-28** (chronic).

**Completion Criteria**
The prescription is read unambiguously, confirmed genuine/current, and authorises the dispense or is refused.

**Observed Pain**
He is the last reader between a hurried pen and a trusting hand. **[Ch13]** "The other shop gives it without this drama." **[Ch13]** His best work leaves no trace until it is too late. **[Ch13]**

---

### WF-27 · Dispense Scheduled Medicines

**Purpose**
Dispense a scheduled (H1) medicine lawfully — under a valid prescription, with the contemporaneous register entry and retained prescription that make it defensible. **[Ch13]**

**Trigger**
A demand for a scheduled/H1 medicine (with or without a prescription). **[Ch13]**

**Goal**
The scheduled medicine is dispensed under a valid prescription with a contemporaneous register entry and retained prescription — or refused.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Prescriber (authoriser); Patient.

**Preconditions**
Prescription verified (WF-26); the medicine in stock (WF-18); the register at hand. **[Ch13]**

**Inputs**
The verified prescription; the scheduled medicine + BatchLot; register details (patient/drug/qty/prescriber/date). **[Ch13]**

**Outputs**
A Dispense recorded as a Sale; a contemporaneous Scheduled Sale Register Entry; a retained prescription.

**Business Steps**
1. Confirm the prescription authorises this scheduled item now. **[Ch13]**
2. Make the register entry then and there — never "later." **[Ch13]**
3. Dispense the correct batch; counsel; record the Sale; retain/file the prescription. **[Ch13]**

**Decisions**
- Make the register entry now, never postpone. **[Ch13]**
- Refuse the scheduled medicine without a valid prescription even to an insistent/angry customer (**INV-1**), losing him to the lax shop. **[Ch13, Ch23]**
- Resolve any ambiguity with the prescriber (**CON-7**). **[Ch13]**

**Interruptions**
The queue pressing during the unhurried register entry; the man demanding it without a prescription. **[Ch12, Ch13]**

**Exceptions**
- Pressure to skip the register under crowding (**INV-2** breach risk). **[Ch12]**
- A refused customer taking it to a lax shop; a suspect prescription (refuse gently). **[Ch13, Ch15]**
- A false register name offered to satisfy a customer is a falsified record, never an acceptable substitute (**CON-2**). **[Ch15]**

**Business Rules**
**INV-1** (valid current prescription), **INV-2** (contemporaneous register entry), **INV-21** (retain prescription), **INV-18** (pharmacist supervision), **CON-7** (no guessing); Dispense Authorisation service; Scheduled Sale Register Entry; Contexts **A**, **G**.

**Artifacts Created**
Dispense; Sale (Bill); Scheduled Sale Register Entry; Retained Prescription.

**Related Workflows**
Follows **WF-26**; the **owning workflow for scheduled/H1 dispensing** (WF-25 covers non-scheduled sales and hands scheduled demands here); feeds **WF-24** traceability and **WF-35** inspection.

**Completion Criteria**
Dispensed under a valid prescription with contemporaneous register entry and retained prescription — or refused.

**Observed Pain**
Impatience is the greatest pressure toward skipping the register. **[Ch12]** Proudest and most afraid at once — the truest exercise of training, yet the last checkpoint. **[Ch13]** The record's absence until it is too late. **[Ch13]**

---

### WF-28 · Chronic Patient Refill & Adherence Check

**Purpose**
Refill a chronic patient's ongoing regimen safely while reading the continuous story of their care — adherence, cold-chain, change-signals — that no single transaction captures. **[Ch14]**

**Trigger**
A chronic patient (or proxy) coming for a repeat refill. **[Ch14]**

**Goal**
The correct regimen medicine is dispensed with cold-chain and counsel, adherence read, and any change-signal acted on.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The Patient; a proxy/family (e.g., the daughter with the glucose notebook); the Prescriber (for referral). **[Ch14]**

**Preconditions**
An ongoing Regimen; a current prescription for repeat items (**INV-15**); cold-chain stock and pouch ready. **[Ch14]**

**Inputs**
The patient's regimen/devices; refill-timing history; any change-signals (glucose notebook, rising readings); a current prescription. **[Ch14]**

**Outputs**
The dispensed refill (cold-chain handled); an adherence reading; a referral if signalled; a maintained care thread.

**Business Steps**
1. Run the insulin ritual — confirm current prescription + identity + type/strength/device/expiry/condition. **[Ch14]**
2. Glance at change-signals; do the refill-timing arithmetic for adherence. **[Ch14]**
3. Hand over cold-chain with repeated cautions ("home first, bank later"); watch which way the patient turns. **[Ch14]**
4. Counsel the cheaper equivalent honestly for a poor patient. **[Ch14]**

**Decisions**
- Treat "same insulin" as history, not authorisation. **[Ch14]**
- Push a stubborn patient toward the doctor on rising readings; protect the product on the journey home; counsel affordability honestly. **[Ch14]**

**Interruptions**
The queue pressing during the unhurried insulin ritual; a rising-readings signal needing action now. **[Ch14]**

**Exceptions**
- "Same as always" no longer correct/current (**INV-15**). **[Ch14]**
- A well-feeling patient stopping a tablet unsafely; the home fridge failing (**INV-8** beyond custody); an "active customer" who has actually died. **[Ch14]**

**Business Rules**
**INV-8** (cold-chain), **INV-15** (current prescription for repeats), **INV-1 / INV-2** (if a scheduled item is in the regimen), **POL-3** (adherence inference); Adherence Inference service; Regimen, Refill Rhythm, Proxy Handover; Contexts **H**, **A**.

**Artifacts Created**
A Sale/Dispense of the refill; an updated (tacit) adherence reading; a referral note.

**Related Workflows**
Uses **WF-26** (prescription currency); invokes **WF-36** for cold-chain integrity of the dispensed insulin; a form of **WF-25 / WF-27**; feeds **WF-04** Daily Review (adherence follow-ups); may trigger **WF-34** Home Delivery.

**Completion Criteria**
Correct regimen medicine dispensed with cold-chain and counsel, adherence read, any change-signal acted on.

**Observed Pain**
He is a standing watcher of health no one named; the thread of care lives in one memory and is inherited by no one. **[Ch14]** The grief of the graveyard of faded regulars, accounts closed alone from a gap in refills. **[Ch14]**

---

### WF-29 · Handle Stockout at Counter

**Purpose**
Manage the failure of an empty shelf against a customer's need — judge urgency, find an alternative, and protect the shop's basic promise. **[Ch19]**

**Trigger**
A customer's need meeting an empty (or falsely empty) shelf. **[Ch19]**

**Goal**
The need is met by an alternative/borrow, converted into a tracked "by morning" promise, or honestly declined.

**Primary Actor**
Pharmacist.

**Supporting Actors**
Fellow pharmacists (borrowing); the Prescriber (substitution permission); the customer. **[Ch19]**

**Preconditions**
An item requested but not available; the ability to judge urgency and alternatives. **[Ch19]**

**Inputs**
The unmet demand; urgency; alternate brands (same molecule); the borrow/lend network; a callback number. **[Ch19]**

**Outputs**
A met need (substitute/borrow), a tracked callback promise, or an honest referral elsewhere; a "ran out today" note for reorder.

**Business Steps**
1. Instantly judge the stockout's urgency. **[Ch19]**
2. Check whether the shelf is truly empty or the record is lying (false stockout). **[Ch19]**
3. Offer an honest equivalent brand where the doctor allows; phone a peer to borrow an urgent strip. **[Ch19]**
4. Convert "not now" into "by morning" + a callback; note the item to raise its reorder level. **[Ch19]**

**Decisions**
- Fight hard for urgent meds, let minor ones go. **[Ch19]**
- Borrow from a competitor for a patient's urgent need; substitute honestly where permitted; convert failure into a kept promise. **[Ch19]**

**Interruptions**
A false stockout; a market-wide shortage no one can fill. **[Ch19]**

**Exceptions**
- A false stockout loses a sale on medicine he actually had (**INV-10**). **[Ch19]**
- Substitution not permitted by the prescription (**INV-17**); a market-wide shortage absorbed at the counter. **[Ch19]**

**Business Rules**
**INV-10** (false stockout = record defect), **INV-17 / POL-7** (substitution equivalence/consent), **POL-8** (borrow, traceable); Supplier Selection service (reorder); Contexts **B**, **A**.

**Artifacts Created**
A "ran out today" reorder note; a callback promise; a borrow record (→ WF-30).

**Related Workflows**
Surfaced by **WF-18**; may invoke **WF-30** Borrowing; feeds **WF-04 / WF-07** reorder.

**Completion Criteria**
The need is met, promised-and-tracked, or honestly declined; the reorder signal captured.

**Observed Pain**
"Nahi hai" tastes like failure and breaks the shop's basic promise. **[Ch19]** Every stockout is a deposit into a competitor's reputation. **[Ch19]** The bitterest are false ones born of his own broken records. **[Ch19]**

---

### WF-30 · Inter-Pharmacy Borrowing / Lending

**Purpose**
Meet an urgent stockout by borrowing a strip from a peer pharmacy (or lending one), on mutual trust, while keeping the movement traceable. **[Ch19]**

**Trigger**
An urgent need unmet by own stock (from WF-29), or a peer's request to borrow. **[Ch19]**

**Goal**
The urgent item is obtained or lent and the movement remains traceable across both shops.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The peer pharmacist. **[Ch19]**

**Preconditions**
An urgent need; a trusted peer with the stock; a way to keep the movement traceable. **[Ch19]**

**Inputs**
The urgent item; the peer network (phone + trust); the borrow/lend tally. **[Ch19]**

**Outputs**
The borrowed/lent strip in the right hands; a traceable movement across both books.

**Business Steps**
1. Phone a peer likely to have it. **[Ch19]**
2. Fetch or send the strip. **[Ch19]**
3. Keep the borrow/lend tally; ensure the movement stays traceable (especially scheduled stock). **[Ch19]**

**Decisions**
- Whom to ask; whether the movement can stay traceable (especially for scheduled stock); when to reciprocate. **[Ch19]**

**Interruptions**
The urgency itself; a peer also out of stock.

**Exceptions**
- Borrowed/lent scheduled stock that must stay traceable across both shops' books (Domain OQ-7 / OQ-12 defer exact treatment). **[Ch19]**
- A peer also out of stock. **[Ch19]**

**Business Rules**
**POL-8** (borrow from a peer, provided the movement remains traceable), **INV-6** (traceability); peer-pharmacy actor and reciprocal movement deferred in Domain (OQ-12); Context **B**.

**Artifacts Created**
A traceable borrow/lend movement; the running tally.

**Related Workflows**
Invoked by **WF-29**; its accounting cadence noted in **WF-06**.

**Completion Criteria**
The urgent item is obtained or lent and the movement remains traceable across both shops.

**Observed Pain**
An entire systemless network runs on nothing but mutual trust. **[Ch19]** Keeping borrowed/lent stock traceable across two sets of books, by memory. **[Ch19]**

---

### WF-31 · Manage Counter Queue & Impatient Customers

**Purpose**
Hold safety and fairness at the counter while several customers wait — triaging by risk, managing tempers, and never letting impatience force a shortcut. **[Ch5, Ch12]**

**Trigger**
More than one demand present at once; a queue forming; simultaneous channels (counter, landline, phone). **[Ch5, Ch12]**

**Goal**
Each waiting demand is served in a fair, safe order without any safety/compliance step skipped.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The waiting customers; repeat phone callers. **[Ch12]**

**Preconditions**
Multiple concurrent demands; finite attention and one pair of hands. **[Ch5, Ch12]**

**Inputs**
The state of each waiting person (ten-second man / shy customer / slow elderly / jumper); incoming calls; the risk of each task. **[Ch12]**

**Outputs**
Each demand served in a safe, fair order; tempers managed; no safety step skipped.

**Business Steps**
1. Triage the concurrent demands by damage/risk, not volume. **[Ch5, Ch12]**
2. Serve the careful task in front without shortcut. **[Ch12]**
3. Give small "I see you" acknowledgements to the queue; fold a queue-jumper back in without shaming. **[Ch12]**
4. Give a burst of speed where safe to repay the queue. **[Ch12]**

**Decisions**
- Triage by risk, not loudness; no shortcut on the scheduled item despite the queue. **[Ch12]**
- Let an angry jumper leave rather than match his heat; protect the shy customer's dignity. **[Ch12]**

**Interruptions**
The queue itself is the interruption; a thrice-calling customer; a jumper loudly quitting. **[Ch12]**

**Exceptions**
- Pressure to skip the register/verification under crowding (**INV-2 / INV-1** risk). **[Ch12]**
- A repeat caller reading silence as neglect; a customer lost to carefulness. **[Ch12, Ch15]**

**Business Rules**
**INV-1 / INV-2** (no shortcut on prescription/register under pressure), **CON-3** (proper record even in a rush), **CON-8** (counsel despite haste); Contexts **A**, **E**; cross-cuts every counter workflow.

**Artifacts Created**
None created (a management activity); protects the integrity of **WF-25 / WF-27** artifacts.

**Related Workflows**
Cross-cuts **WF-25**, **WF-27**, **WF-28**, **WF-32**; interacts with staffing reality (Domain OQ-4).

**Completion Criteria**
Each waiting demand served in a fair, safe order with no safety/compliance step skipped.

**Observed Pain**
Managing impatience is a second job of pure emotional labour, draining a finite daily reserve, appearing in no record. **[Ch12]** Being resented for carefulness ~50× a day. **[Ch12]** Customers believe a faster (un-careful) version of him exists. **[Ch12]**

---

### WF-32 · Customer Credit (Udhar)

**Purpose**
Extend informal deferred payment to trusted customers when illness cannot wait for payday, while protecting capital and keeping the credit a proper recorded sale. **[Ch17]**

**Trigger**
A customer needing medicine now but unable to pay in full now. **[Ch17]**

**Goal**
The medicine is dispensed as a proper Sale, the credit recorded against the customer, and eventually settled or written off.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The customer/family; the festival settling custom. **[Ch17]**

**Preconditions**
A proper Sale is made (not a mere scribble); a creditworthiness judgement; a Credit Account (or its creation). **[Ch17]**

**Inputs**
The customer's face + history; the amount owed; the running balance; the udhar ledger. **[Ch17]**

**Outputs**
A Credit Entry against a proper Sale; an updated balance; later a settlement or Bad Debt.

**Business Steps**
1. Judge creditworthiness from face + history in seconds. **[Ch17]**
2. Dispense as a proper billed Sale (four knots), then record the credit entry before the rush swallows it. **[Ch17]**
3. Slip in a light "settle it sometime" reminder; reconcile the udhar ledger against real bills. **[Ch17]**
4. Decide which broken debts to forgive. **[Ch17]**

**Decisions**
- Extend credit because illness cannot wait; reminder-not-demand, wrapped in "sometime." **[Ch17]**
- Trust or refuse a stranger in a breath; forgive a broken family's debt; bohni never on credit (**POL-1**). **[Ch17, Ch3]**

**Interruptions**
The rush that swallows the un-written credit entry; a new face asking on almost no information. **[Ch17]**

**Exceptions**
- A rush-credit unwritten anywhere → simply evaporates. **[Ch17]**
- The udhar sale that never became a proper bill (**INV-19** breach); a balance that becomes Bad Debt; being cheated (thins kindness for the next). **[Ch17]**

**Business Rules**
**INV-19** (credit entry ↔ proper Sale), **POL-4** (extension judged on relationship/history/need; dignified reminders), **POL-1** (bohni cash), **INV-11** (four knots still apply); Credit Account, Credit Entry, Bad Debt; Contexts **F**, **E**.

**Artifacts Created**
A proper Sale (Bill); a Credit Entry; an updated Credit Account balance; Bad Debt write-offs.

**Related Workflows**
A settlement path within **WF-25**; reconciled in **WF-06** Monthly Settlement; interacts with **WF-34** (doorstep udhar).

**Completion Criteria**
Medicine dispensed as a proper Sale, credit recorded against the customer, later settled or written off.

**Observed Pain**
Udhar is capital already paid to the distributor, walking the neighbourhood on trust in a legally-void notebook. **[Ch17]** The shame of asking to be paid. **[Ch17]** The shadow-ledger never meets the real records. **[Ch17]**

---

### WF-33 · Customer Returns

**Purpose**
Handle medicine a customer brings back, deciding safely whether it can re-enter saleable stock — never re-shelving anything whose identity or condition cannot be confirmed. **[Ch8]**

**Trigger**
A customer returning dispensed medicine (changed mind, changed prescription), often a boxless strip. **[Ch8]**

**Goal**
The return is resolved — re-shelved after verification, or segregated/disposed — and money/stock adjusted.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The returning customer. **[Ch8]**

**Preconditions**
A prior Sale (referenced where known); the returned unit in hand. **[Ch8]**

**Inputs**
The returned strip (often boxless); its batch/condition; the original Sale (where known). **[Ch8]**

**Outputs**
A Customer Return resolved — a restored Inventory Holding, or a segregated/disposed unit; a refund/adjustment.

**Business Steps**
1. Verify the strip is one he actually stocked (batch against records). **[Ch8]**
2. Check physical condition (not kept hot/damp; intact/unswollen). **[Ch8]**
3. Decide re-shelf vs segregate; if re-shelved, place it to sell next and soon. **[Ch8]**
4. Adjust money and stock. **[Ch8]**

**Decisions**
- Accept a boxless returned strip only after verifying batch + condition. **[Ch8]**
- Never toss it back blindly among fresh stock; a unit whose identity cannot be confirmed cannot return to saleable stock (**CON-10**). **[Ch8]**

**Interruptions**
The return arriving mid-verification of other stock; the queue. **[Ch8]**

**Exceptions**
- A boxless strip with lost printed info (identity degraded, **CON-10**). **[Ch8]**
- A strip kept in a hot car/damp shelf (condition failed); a returned recalled unit (→ WF-24). **[Ch8]**

**Business Rules**
**CON-10** (re-verify identity + condition before re-entering saleable stock; unconfirmable/boxless → segregate/dispose), **INV-4 / INV-5** (segregation), **INV-6** (traceability); Customer Return entity; Contexts **B**, **E**.

**Artifacts Created**
A Customer Return; a restored or segregated Inventory Holding; a refund/adjustment.

**Related Workflows**
Distinct from **WF-20 / WF-21** (distributor returns); may feed **WF-24** (recalled units); adjusts via **WF-22**.

**Completion Criteria**
The return is re-shelved after verification or segregated/disposed, and money/stock adjusted.

**Observed Pain**
A returned strip's history is no longer fully known, re-entering stock to be sold to the next trusting person. **[Ch8]** The guarded re-acceptance is invisible craft. **[Ch8]** A boxless strip has already lost some of its identity. **[Ch8]**

---

### WF-34 · Home Delivery

**Purpose**
Extend dispensing beyond the counter to a patient who cannot come — performing every dispensing duty blind, at a distance, through other hands. **[Ch18]**

**Trigger**
A phone/photo order, or a patient who cannot reach the shop. **[Ch18]**

**Goal**
The correct medicine reaches the correct patient with cold-chain and instructions intact, and settlement returns.

**Primary Actor**
Pharmacist.

**Supporting Actors**
The delivery boy/proxy runner; the patient/family; a night caller. **[Ch18]**

**Preconditions**
An order taken and verified without paper; prescription duties still owed; cold-chain packable. **[Ch18]**

**Inputs**
The phone/photo order; the delivery bag + bill; cold pouch + conditioned pack; instructions; the runner. **[Ch18]**

**Outputs**
A Delivery fulfilling a Dispense; a Sale; doorstep settlement (cash/credit); medicine in the correct patient's hand.

**Business Steps**
1. Double-verify the blind order (repeat name, confirm strength, ask for a box photo). **[Ch18]**
2. Assemble and double-check the bag with no patient present to catch errors. **[Ch18]**
3. Pack the cold chain for an uncontrolled journey; brief the runner (which flat, which cautions, collect payment). **[Ch18]**
4. Require the medicine be placed into the patient's own hand; reconcile cash returned vs deliveries sent. **[Ch18]**

**Decisions**
- Double-verify a voice order; carry insulin himself rather than trust a boy. **[Ch18]**
- Err toward the doctor/hospital on a night emergency; put medicine into the patient's hand, not a neighbour's. **[Ch18]**

**Interruptions**
A phone order mid-shop; a frightened night-emergency call; deliveries running alongside a counter that never pauses. **[Ch18]**

**Exceptions**
- A voice order misheard (no paper to verify). **[Ch18]**
- Cold chain ends the moment the bag leaves (**INV-8** beyond custody); doorstep udhar reconciled only on a boy's scrap; spoken counsel lost between counter and doorstep. **[Ch18]**

**Business Rules**
**INV-8** (cold-chain in transit), **INV-1 / INV-2** (prescription/register still apply at distance), **INV-11** (bill), **CON-1** (customer ≠ patient); Proxy Handover; Delivery entity; Contexts **I**, **A**, **E**, **F**.

**Artifacts Created**
A Delivery; a Sale (Bill); a doorstep Payment or Credit Entry.

**Related Workflows**
Extends **WF-25 / WF-27 / WF-28** off-counter; invokes **WF-36** for cold-chain integrity before dispatch; settles via **WF-03 / WF-32**; depends on **WF-19** (cold stock).

**Completion Criteria**
Correct medicine to the correct patient with cold-chain and instructions intact, and settlement returned.

**Observed Pain**
Care performed blind, control surrendered at his own doorstep. **[Ch18]** The cold chain ends when the bag leaves, with no journey record. **[Ch18]** His presence itself is a medicine the bag cannot hold. **[Ch18]**

---

## Group E — Compliance

### WF-35 · Drug Inspector Visit

**Purpose**
Withstand an unannounced examination of the shop's lawful operation — producing every required record and demonstrating compliance across all duties at once — to protect the licence and the name. **[Ch23]**

**Trigger**
A Drug Inspector stepping into the shop, unannounced, on any working day. **[Ch23]**

**Goal**
The inspection concludes with records produced; storage, registers, prescriptions, cold-chain, and expiry demonstrated; and any findings received and understood.

**Primary Actor**
Pharmacist (owns the readiness and the response). *(The Drug Inspector owns the examination itself.)*

**Supporting Actors**
The Drug Inspector (examiner); the association behind the shared cautionary stories. **[Ch23]**

**Preconditions**
Continuous daily readiness — file in order, register current, expired segregated, cold-chain checked, licences displayed and renewed. **[Ch23]**

**Inputs**
The request to see any duty; the invoice file; the scheduled register; retained prescriptions; the cold chain; separated expired stock; the licence. **[Ch23]**

**Outputs**
Produced records and demonstrated compliance; the Inspector's findings; the licence and name preserved, or a finding to address.

**Business Steps**
1. Receive the Inspector; produce the requested register/invoices/prescriptions on demand. **[Ch23]**
2. Show storage, cold chain, and separated expired stock. **[Ch23]**
3. Show licences current; answer the "can this be questioned?" of each duty. **[Ch23]**

**Decisions**
- Keep every rule from belief, backed by fear on tired days. **[Ch23]**
- Run the shop always ready to be seen; protect the name above merely avoiding the penalty. **[Ch23]**

**Interruptions**
The inspection interrupts the whole ordinary day; the chronic "can this be questioned?" runs under every act. **[Ch23]**

**Exceptions**
- An honest gap found on the wrong day (stock drift, a missed register entry, an unprovable overnight cold chain) read as offence, not imperfection. **[Ch23]**
- A paper that cannot be produced; expired stock found among saleable. **[Ch23]**

**Business Rules**
**INV-2** (register), **INV-21** (retained prescriptions), **INV-22** (invoices), **INV-4 / INV-5** (expiry), **INV-8** (cold chain), **INV-18** (supervision/licence), **INV-10** (stock-vs-record); Licence and Inspection entities; personal, non-transferable accountability (Domain: Pharmacist entity); Context **G** (cross-cutting).

**Artifacts Created**
Produced records (registers, retained prescriptions, invoices); the Inspection occurrence and its findings.

**Related Workflows**
The convergence point of **WF-02**, **WF-19**, **WF-23**, **WF-24**, **WF-27**, and **WF-37** (disposal evidence); demands the readiness built by every compliance-bearing workflow.

**Completion Criteria**
The inspection concludes — records produced, duties demonstrated, findings (if any) received and understood.

**Observed Pain**
The deepest, most chronic dread — a low pressure beneath everything. **[Ch23]** The fear of the honest man who knows honesty is not enough. **[Ch23]** The asymmetry — decades of work unbuildable in an afternoon; at root, the fear of shaming his father's framed name. **[Ch23]**

---

## Workflow chains (references maintained)

These summarise the principal sequences; each workflow's *Related Workflows* section holds the authoritative links.

- **Procurement chain:** WF-04/WF-05 → **WF-07** (with **WF-08**, **WF-09**) → **WF-10** → **WF-13** → **WF-11** → **WF-12** → **WF-14** → **WF-15** → **WF-16** → **WF-17** → WF-06.
- **Dispensing chain (counter):** **WF-18** → (**WF-26** → **WF-27** for scheduled) → **WF-25** → settlement (**WF-32** if credit) → WF-03; **WF-31** cross-cuts throughout; **WF-29**/**WF-30** on stockout.
- **Chronic-care chain:** **WF-26** → **WF-28** → (**WF-34** if off-counter) → WF-04 (adherence follow-up).
- **Returns & value chain:** **WF-19** → **WF-20** → **WF-21** → WF-06 (distributor side); **WF-33** (customer side, distinct).
- **Integrity chain:** **WF-19**/**WF-22**/**WF-23** underpin **WF-24** (recall) and **WF-35** (inspection); **WF-36** (cold-chain verification & excursion disposition) and **WF-37** (expired-stock disposal) close the cold-chain and expiry-terminal duties, feeding **WF-14** (claims) and **WF-35** (evidence).
- **Day chain:** **WF-01** → [all trading workflows] → **WF-02** → **WF-03** → **WF-04** → WF-05 → WF-06.

## Workflows deliberately not separated (recorded, not invented)

To keep workflows atomic yet honest to the research, these observed realities are folded into the workflows noted rather than split out or invented:
- **Emotional labour / queue temper-management** — folded into **WF-31** (its own management workflow) and cross-cuts every counter workflow. **[Ch12]**
- **Bounded free medical advice** — a decision within **WF-25 / WF-29**, kept short of practising medicine. **[Ch5, Ch15]**
- **Extracting information from a reluctant customer / privacy management** — decisions and exceptions within **WF-25 / WF-26 / WF-27**. **[Ch15]**
- **New-brand / new-product onboarding** — the hedged first order sits in **WF-07**; teaching its identity/price sits in **WF-15**. **[Ch10, Ch20]**
- **Tax computation, multi-branch operation, exact schedule taxonomy, loose-unit traceability** — out of scope of *observed workflow* and deferred by the frozen Domain (§10: OQ-5, OQ-10, OQ-1, OQ-9); referenced where they touch a workflow, not modelled here.

---

*End of Workflow Library. This document describes only how work flows through the pharmacy. It contains no screens, interfaces, APIs, data design, or implementation, and proposes no solutions — by design, so it can drive Information Architecture, UX, Technical Architecture, Automation, and Robotics without pre-empting them. Every workflow is traceable to the cited research and references the frozen Domain Design as its rule source; where the research is silent or a cited input was unavailable, that is recorded rather than invented.*

