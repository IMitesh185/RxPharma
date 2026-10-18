# RxPharma — Domain Design Specification

**Status:** Canonical. Intended to remain stable as the permanent foundation for later Workflow, Information Architecture, UX, and Technical work.
**Discipline:** Domain-Driven Design — *business domain only*. No interface, no architecture, no data design, no events, no state machines, no solutions.
**Sources of truth (only):** *Living as Pharmacist* (Ch1-23) and *Ethnographic Extraction* (Ch1-23). See §10 for a note on cited inputs that were not available.
**Traceability:** bracketed references such as **[Ch14]** point to the chapter(s) from which a statement is derived. Nothing here is asserted without research support; where research is silent, it is recorded in §10 rather than invented.

---

## Table of Contents

1. Ubiquitous Language
2. Core / Supporting / Generic Domains
3. Business Entities
4. Value Objects
5. Aggregates
6. Relationships
7. Business Rules (Invariants & Constraints)
8. Domain Services
9. Domain Boundaries (Bounded Contexts)
10. Open Questions & Recorded Assumptions

---

## 1. Ubiquitous Language

The canonical dictionary of RxPharma. Each term has one **canonical** meaning. Where the community uses several words, the accepted **synonyms** are noted; **forbidden/discouraged** terms are words that introduce ambiguity and must not be used as the primary term. "When to use" states the precise business situation the term names.

### 1.1 Terminology discipline (the confusions that must never occur)

These distinctions are load-bearing. Collapsing any of them corrupts the domain.

| Must never be conflated | Because |
|---|---|
| **Customer** vs **Patient** | The buyer is frequently not the person who will take the medicine (proxy purchase, home delivery). Identity, consent, and clinical relevance attach to the **Patient**; payment and presence attach to the **Customer**. **[Ch4, Ch15, Ch18]** |
| **Bill** vs **Invoice** | A **Bill** is issued *by* the pharmacy *to* a Customer for a Sale. An **Invoice** is issued *by* a Distributor *to* the pharmacy for a Purchase. Opposite directions of trade. **[Ch7, Ch16]** |
| **Dispense** vs **Sale** | **Dispense** is the clinical act (verify, select the right batch, counsel, hand over). **Sale** is the economic/record artifact. A Sale can be recorded without a proper Dispense, and that is precisely a defect. **[Ch13, Ch16]** |
| **Udhar (Customer Credit)** vs **Distributor Credit** | **Udhar** is money the *Customer* owes the pharmacy (a receivable). **Distributor Credit** is money the pharmacy owes the *Distributor* (a payable). Opposite sides of the ledger. **[Ch17, Ch20]** |
| **Product** vs **Stock** | **Product** is a catalogue identity (brand + strength + form + pack). **Stock / Inventory Holding** is physical quantity of a specific **BatchLot** at a location. One Product spans many lots and locations. **[Ch8, Ch11]** |
| **MRP** vs **Price** | **MRP** is a *lawful ceiling* printed on the pack; it is not the transaction price and it varies per BatchLot. **[Ch10]** |
| **Batch** vs **Strip / Pack** | A **Batch (Lot)** is a production run bearing one expiry and one MRP. A **Strip/Pack** is a physical unit that belongs to a batch. **[Ch8]** |
| **Expiry Return** vs **Customer Return** | An **Expiry Return** goes *from* the pharmacy *to* a Distributor for credit within a window. A **Customer Return** comes *from* a Customer *back to* the pharmacy. **[Ch8, Ch22]** |
| **Expired** vs **Short-dated** | **Expired** means past its expiry date — unsaleable and unlawful to hold among saleable stock. **Short-dated** means near expiry — saleable but a "burning fuse." **[Ch8, Ch22]** |

### 1.2 Canonical dictionary

| Canonical term | Definition | Accepted synonyms | Forbidden / discouraged | When to use |
|---|---|---|---|---|
| **Pharmacy** | The licensed retail establishment that lawfully holds and dispenses medicines to a community. | Medical store, chemist shop | "outlet", "POS" | The establishment as a whole. **[Ch1]** |
| **Pharmacist** | The registered person under whose licence and supervision dispensing lawfully occurs; personally accountable. | Registered Pharmacist | "operator", "user" | The accountable professional. **[Ch1, Ch23]** |
| **Licence** | The authorisation, in the Pharmacist's name, permitting the premises to dispense. | Registration, Drug Licence | "permit" (loose) | Lawful authority to operate. **[Ch23]** |
| **Product** | A specific saleable medicine identified by Brand + Strength + Dosage Form + Pack Size. | Medicine, item, drug | "SKU", "article" | Catalogue identity. **[Ch1, Ch10]** |
| **Molecule** | The active pharmaceutical ingredient(s) a Product contains. | Composition, salt, generic | "chemical" (loose) | The clinical substance; basis of substitution. **[Ch13]** |
| **Brand** | A Manufacturer's trade name for a Product built on a Molecule. | — | — | Distinguishing branded equivalents. **[Ch13]** |
| **Strength** | Active-ingredient amount per unit (e.g., 5 mg, 20 mg, IU). | Dose strength | "power" | Whenever strength is decisive (usually). **[Ch1, Ch4]** |
| **Dosage Form** | The physical form (tablet, capsule, syrup, injection, drops, dispersible, sustained-release). | Form | — | When form affects interchangeability. **[Ch13]** |
| **Pack / Pack Size** | The Manufacturer's packaged quantity (strip of 15, 100 ml, etc.). | Pack | — | Counting and pricing. **[Ch6, Ch10]** |
| **Strip** | A foil unit bearing printed batch, expiry, and MRP. | Blister | — | The physical dispensing unit for tablets/capsules. **[Ch8]** |
| **Loose / Cutting** | Selling fewer units than a full strip by cutting it; dispensed units lose batch/expiry identity. | Cut strip, khuli goli | "loose sale" (as if harmless) | Sub-pack dispensing and its identity loss. **[Ch4, Ch8]** |
| **BatchLot** | A single production lot of a Product, identified by Batch Number, carrying its own manufacture date, expiry, and MRP. | Batch, lot | "consignment" (that is a receipt) | Expiry, recall, return, pricing. **[Ch8, Ch10]** |
| **Expiry Date** | The date after which a BatchLot must not be dispensed. | Expiry | "best before" | The governing clock of stock. **[Ch8]** |
| **MRP** | Maximum Retail Price printed on a pack; the lawful ceiling. Belongs to a BatchLot. | Printed price, ceiling | "price", "rate" | The lawful maximum only. **[Ch10]** |
| **Purchase Rate** | The price the pharmacy pays a Distributor per unit. | Cost, landing rate | "MRP" | Procurement economics. **[Ch7]** |
| **Schedule Class** | The regulatory classification of a Product (OTC, prescription-only, H1/scheduled, cold-chain flag, etc.). | Schedule | "category" (loose) | Determining prescription/register duties. **[Ch13]** |
| **Prescription** | A Prescriber's written authorisation to dispense specified Products to a Patient. | Rx, parchi | "chit", "note" (loose) | Authorisation of a dispense. **[Ch13]** |
| **Prescriber** | The registered medical practitioner who issues a Prescription. | Doctor | "referrer" | The external clinical author. **[Ch13]** |
| **Patient** | The person for whom a medicine is intended. | — | Never "Customer" | Clinical relevance & consent. **[Ch14]** |
| **Customer** | The person transacting or ordering; may be the Patient or a proxy. | Buyer | Never "Patient" | Payment, presence, credit. **[Ch4, Ch18]** |
| **Chronic Patient** | A Patient with an ongoing Regimen recurring over time. | Regular patient | — | Long-term care relationships. **[Ch14]** |
| **Regimen** | The ongoing set of medicines, strengths, and instructions a Chronic Patient depends on. | — | "plan" (loose) | Continuity of care. **[Ch14]** |
| **Refill Rhythm** | The expected cadence of a Chronic Patient's repeat purchases. | Refill cycle | — | Basis for adherence inference. **[Ch4, Ch14]** |
| **Adherence** | The degree to which a Patient actually takes medicine as prescribed. | Compliance | — | Reading care from refill timing. **[Ch14]** |
| **Dosage Instruction** | Timing, frequency, food relation, duration, cautions for taking a medicine ("BF"/"AF"). | Directions, sig | — | Counselling. **[Ch13]** |
| **Counselling** | The spoken guidance accompanying a dispense. | Advice | "upsell" | The "spoken half" of dispensing. **[Ch13]** |
| **Substitution** | Dispensing a different Brand of the same Molecule/Strength/Form as prescribed. | Brand substitution | "swap" (silent) | Equivalent-brand dispensing with consent. **[Ch13, Ch19]** |
| **Dispense** | The clinical act of providing the correct medicine to a Patient with verification and counsel. | Hand over | "sell" (for the clinical act) | The safety-bearing act. **[Ch13]** |
| **Sale / Bill** | The recorded economic act of dispensing to a Customer. | Bill, pukka bill | "invoice" | Commerce & record. **[Ch16]** |
| **Kaccha Bill** | A rough slip stating a price without proper stock/tax recording. | Estimate | "bill" | Naming a non-record slip. **[Ch16]** |
| **Bohni** | The first Sale of the day; by custom taken in cash, not credit. | Boni, first sale | — | The auspicious first transaction. **[Ch3, Ch4]** |
| **Udhar** | Informal Customer credit: medicine dispensed now, paid later; recorded in a personal ledger. | Customer credit | "loan" | Deferred customer payment. **[Ch17]** |
| **Bad Debt** | Udhar that will not be recovered. | Write-off | — | Uncollectible receivable. **[Ch17]** |
| **Distributor** | The supplier from whom the pharmacy buys stock, usually on credit. | Stockist | "vendor", "wholesaler" (as canonical) | Procurement source. **[Ch6, Ch20]** |
| **Manufacturer** | The producer of a Product; origin of MRP and batches; a source of recalls together with the regulatory authority. | Company | — | Product origin. **[Ch8, Ch21]** |
| **Medical Representative** | A Manufacturer's agent who promotes Products and conveys Schemes. | MR, rep | — | Promotion & scheme conveyance. **[Ch5, Ch21]** |
| **Purchase Order** | The pharmacy's request to a Distributor to supply Products. | Order | "indent" (loose) | Ordering. **[Ch20]** |
| **Purchase Invoice** | The Distributor's billed document for a supplied consignment; carries batches, rates, tax, payment due date. | Invoice | "bill" | The purchase record & statutory paper. **[Ch7]** |
| **Goods Receipt** | The physical arrival of ordered goods, verified against Invoice and Order before acceptance. | Consignment receipt | "GRN" (jargon) | Receiving & acceptance. **[Ch6]** |
| **Discrepancy** | A mismatch found at receipt: short supply, wrong batch, unordered substitute, missing scheme quantity, breakage. | Short/damage claim | — | Receipt exceptions. **[Ch6, Ch9]** |
| **Credit Note** | A Distributor adjustment acknowledging value owed back to the pharmacy. | CN | — | Resolving discrepancies/returns. **[Ch9, Ch22]** |
| **Scheme** | A supplier offer granting free goods or a better rate for buying a quantity. | Offer, deal | "discount" (loose) | Margin/expiry-risk decisions. **[Ch21]** |
| **Expiry Return** | Sending near-expiry stock to the source for partial credit within a window. | Return, saleable return | "customer return" | Value recovery from near-expiry stock. **[Ch22]** |
| **Return Window** | The period *before* expiry within which a BatchLot may be returned for credit. | Return period | — | Timing of returns. **[Ch22]** |
| **Cold Chain** | The requirement that certain Products remain within a temperature range at all times in custody. | Cold storage | "fridge items" (loose) | Temperature-sensitive stock. **[Ch2, Ch18]** |
| **Register (Scheduled / H1)** | The statutory record of scheduled-medicine dispenses (patient, drug, quantity, prescriber, date). | Scheduled register | "logbook" (loose) | Controlled-dispensing record. **[Ch13]** |
| **Retained Prescription** | A prescription kept on file as evidence of a lawful dispense. | Filed Rx | — | Producible compliance evidence. **[Ch13, Ch23]** |
| **Recall** | A directive that a specific Batch be withdrawn and traced. | Batch recall | — | Withdrawing dangerous stock. **[Ch8]** |
| **Cash Float** | The opening small-denomination cash needed to transact and to anchor reconciliation. | Change, opening float | — | Start-of-day cash basis. **[Ch3]** |
| **Daily Cash Reconciliation** | Agreement of cash against opening float plus recorded takings. | Cash tally | — | Start/end-of-day cash truth. **[Ch16]** |
| **FEFO** | First-Expiry-First-Out: the earliest-expiring saleable lot is rotated to the front to be offered first (a placement/rotation discipline; dispense order follows by default, subject to POL-2). | — | "FIFO" (wrong here) | Shelf discipline. **[Ch8, Ch11]** |
| **Look-alike / Sound-alike** | Products whose names or packaging invite mis-selection. | LASA | — | Deliberate shelf separation. **[Ch11]** |
| **Stock Map** | The Pharmacist's tacit knowledge of where every Product physically sits. | Shelf map | — | Retrieval; a core tacit asset. **[Ch11]** |
| **Inventory Holding** | The physical on-hand quantity of a BatchLot at a location. | Stock Item, Stock | "Product" (that is catalogue identity) | The physical holding, distinct from catalogue identity. **[Ch11]** |
| **Home Delivery** | A Dispense fulfilled away from the counter, carried to a Patient who cannot come. | Delivery | "courier" (loose) | Off-counter fulfilment. **[Ch18]** |
| **Proxy Handover** | Receipt of medicine by someone other than the Patient (a proxy/runner) on the Patient's behalf. | — | conflating proxy with Patient | When the receiver is not the Patient. **[Ch18]** |
| **Drug Inspector** | The state officer empowered to verify compliance and act on findings. | Inspector | — | External regulatory authority. **[Ch23]** |

---

## 2. Core / Supporting / Generic Domains

Classification of the domain by strategic importance. **Core** is where correctness most differentiates RxPharma and where the domain is hardest; **Supporting** is necessary but not differentiating; **Generic** is standard everywhere and carries no domain advantage.

### 2.1 Core Domains

| Core subdomain | What it is | Why it is Core |
|---|---|---|
| **Dispensing & Clinical Safety** | Turning a demand (prescription, request, worn strip, phone order) into the correct, authorised, counselled hand-over of the right medicine at the right strength for the right patient. | This is the reason the establishment exists and the seat of irreducible risk. The Pharmacist is the *last checkpoint* between a hurried pen and a trusting hand; correctness here cannot be delegated or approximated. **[Ch1, Ch4, Ch13]** |
| **Inventory & Batch Integrity (incl. Cold Chain & Expiry)** | Knowing, per BatchLot, what is physically held, in what condition, at what location, with what expiry and temperature history, and keeping that truth reconciled. | The domain's central difficulty is that damage is invisible (cold-chain, near-expiry) and identity is fragile (loose units, batch traceability). Getting this wrong harms patients, breaks recall, and destroys value silently. **[Ch2, Ch6, Ch8, Ch11, Ch22]** |

> **Cross-cutting concern (not a subdomain).** The continuous **reconciliation of the five truths** — physical, recorded, regulatory, monetary, and clinical — in agreement despite constant drift is the distinctive hardship of the whole corpus and the deepest source of both risk and value. It is **cross-cutting** across the Core subdomains above (and the Supporting ones), **not a subdomain of its own**; the Pharmacist performs it by memory, which is why the truths drift and must be continually re-aligned. *("Five truths" is an analytical framing of this specification, not a research-native term; the "four knots" of INV-11 is research-native — see Ch16.)* **[Ch5, Ch7, Ch16, Ch23]**

### 2.2 Supporting Domains

| Supporting subdomain | Why Supporting (necessary, not differentiating) |
|---|---|
| **Procurement & Supplier Relations** (orders, invoices, receipts, discrepancies, schemes, distributor credit) | Essential to keep shelves stocked and margins alive, but the logic is comparable across pharmacies; it enables the Core rather than differentiating it. **[Ch6, Ch7, Ch9, Ch20, Ch21]** |
| **Returns & Value Recovery** | Necessary to limit expiry loss, but a support activity around the Core inventory truth. **[Ch22]** |
| **Customer Credit (Udhar)** | Central to community trust and cash flow, but a relationship/receivable practice supporting the Core, not the reason the Pharmacy exists. **[Ch17]** |
| **Patient Relationship & Adherence** | Deeply valuable (loyalty, safety signals), but supports the Core dispensing/safety work; much of it is tacit relationship-keeping. **[Ch14]** |
| **Pricing at the Ceiling (MRP discipline)** | Must be correct, but is a rule-bound support to Commerce and Inventory. **[Ch10]** |

### 2.3 Generic Domains

| Generic subdomain | Why Generic |
|---|---|
| **Cash Handling & Daily Reconciliation** | Standard retail cash practice; carries no pharmacy-specific advantage, though it must be correct. **[Ch3, Ch16]** |
| **Taxation** | Governed by external tax rules identical across retailers. **[Ch7, Ch16]** |
| **Licensing & Statutory Record-Keeping (as paperwork)** | The *obligation* is Core-adjacent (compliance), but the clerical form of keeping licences and filing papers is generic administrative practice. **[Ch23]** |
| **Contact / Identity capture** | Ordinary name/phone capture; generic, and in this domain frequently partial anyway. **[Ch15]** |

> **Boundary note:** *Regulatory & Compliance* straddles Core and Supporting. The *demonstrability* of lawful dispensing (registers, retained prescriptions, batch traceability, cold-chain defensibility) is **Core** because it is inseparable from clinical safety and the Pharmacist's accountable name **[Ch23]**; the clerical mechanics of filing are Generic. This document treats the *duty* as Core and the *clerical form* as Generic.

---

## 3. Business Entities

An **Entity** has identity and continuity over time. For each: Purpose, Identity, Responsibilities, Lifetime, Relationships, Business importance. (Lifetime is described narratively; it is not a state machine.)

### 3.1 Establishment & Accountability

**Pharmacy (Establishment)**
- **Purpose:** The lawful locus of holding and dispensing medicine to a community.
- **Identity:** The licensed premises.
- **Responsibilities:** Hold stock under proper conditions; be the place where dispensing, records, and compliance obligations reside.
- **Lifetime:** Exists from licensing for as long as the licence is maintained; the enduring backdrop for all other entities.
- **Relationships:** Operates under a Licence; supervised by a Pharmacist; holds Inventory; subject to Inspection. **[Ch1, Ch23]**
- **Business importance:** The whole domain is scoped to this establishment.

**Pharmacist (Registered)**
- **Purpose:** The accountable professional under whose supervision dispensing lawfully occurs.
- **Identity:** Professional registration.
- **Responsibilities:** Verification, authorisation judgement, counselling, and personal accountability for every obligation; the de-facto system of record. **[Ch1, Ch5, Ch23]**
- **Lifetime:** Bound to the establishment for as long as they hold and supervise the licence.
- **Relationships:** Holds Licence; supervises Sales/Dispenses; faces the Drug Inspector.
- **Business importance:** Highest — accountability is personal and non-transferable (DC-11). **[Ch23]**

**Licence / Registration**
- **Purpose:** The authorisation permitting the premises to dispense, in the Pharmacist's name.
- **Identity:** Licence number.
- **Responsibilities:** Evidence lawful authority; carry validity and renewals.
- **Lifetime:** From grant, through renewals, while maintained; its loss ends lawful operation.
- **Relationships:** Held by Pharmacist; governs Pharmacy; examined at Inspection.
- **Business importance:** Foundational; a serious finding against it can end the establishment. **[Ch23]**

### 3.2 Catalogue

**Product (Medicine)**
- **Purpose:** The catalogue identity of a saleable medicine.
- **Identity:** Brand + Strength + Dosage Form + Pack Size (or an assigned product code).
- **Responsibilities:** Carry molecule, strength, form, pack, and Schedule Class; anchor substitution equivalence.
- **Lifetime:** While the Pharmacy stocks or may stock it; may be superseded by packaging/brand changes.
- **Relationships:** Composed of Molecule(s); classified by Schedule Class; produced as BatchLots; promoted via Schemes. **[Ch10, Ch13]**
- **Business importance:** Core reference for safety and stock.

**Molecule**
- **Purpose:** The clinical substance underlying brands.
- **Identity:** Composition name (and strength context).
- **Responsibilities:** Anchor clinical equivalence and duplication risk (e.g., two brands sharing paracetamol). **[Ch4]**
- **Lifetime:** Effectively permanent reference.
- **Relationships:** Realised by many Products/Brands.
- **Business importance:** Core to substitution and duplication safety.

**Manufacturer**
- **Purpose:** Producer of Products; origin of MRP, batches, and schemes; a source of recall directives together with the regulatory authority.
- **Identity:** Company identity.
- **Responsibilities:** Source of batch/expiry/MRP truth; originates recall directives together with the regulatory authority.
- **Lifetime:** Long-lived reference.
- **Relationships:** Makes Products; offers Schemes; may originate Recalls (as may the regulatory authority). **[Ch21, Ch8]**
- **Business importance:** Supporting reference.

### 3.3 Inventory & Batch

**BatchLot**
- **Purpose:** A production lot as the unit of expiry, recall, return, and lawful price.
- **Identity:** Product + Batch Number.
- **Responsibilities:** Carry manufacture/expiry dates and MRP-at-batch; link to its source Invoice for traceability.
- **Lifetime:** Meaningful from receipt while any unit is held or must remain traceable (recall/return); commercially ends when fully dispensed, returned, or disposed, though its record retains audit relevance. **[Ch8, Ch22]**
- **Relationships:** Belongs to a Product; supplied via an Invoice Line; held as Inventory Holdings; dispensed via Sale Lines; targeted by Recall; returned via Return lines.
- **Business importance:** Core — the atom of safety, price, and value recovery.

**Inventory Holding**
- **Purpose:** The physical on-hand quantity of a BatchLot at a location. *(Also called: Stock Item, Stock.)*
- **Identity:** BatchLot + Shelf Location.
- **Responsibilities:** Represent real quantity, condition, and saleability; be the physical truth that recorded stock must match.
- **Lifetime:** From placement of received goods until depleted, withdrawn, or disposed.
- **Relationships:** Of a BatchLot; at a Shelf Location or in the Cold Store. **[Ch11]**
- **Business importance:** Core — the physical truth in the reconciliation.

**Shelf Location**
- **Purpose:** Where a holding physically sits.
- **Identity:** A place within the premises (largely tacit — the Stock Map).
- **Responsibilities:** Support retrieval and safe separation (look-alike, cold, expired-segregation).
- **Lifetime:** Persistent, but its knowledge lives in the Pharmacist (DC-2). **[Ch11]**
- **Relationships:** Holds Inventory Holdings.
- **Business importance:** Core tacit asset; its fragility (memory-bound) is a central risk.

**Cold Store (Refrigerator)**
- **Purpose:** Custody of cold-chain Products within a temperature range.
- **Identity:** The store unit.
- **Responsibilities:** Maintain temperature; its integrity determines dispensability of cold-chain stock.
- **Lifetime:** Persistent facility.
- **Relationships:** Holds cold-chain Inventory Holdings. **[Ch2, Ch3]**
- **Business importance:** Core — invisible-damage risk concentrates here.

**Recall**
- **Purpose:** A directive to withdraw and trace a specific Batch.
- **Identity:** Recall notice.
- **Responsibilities:** Compel removal of the batch from saleable stock and tracing forward/back.
- **Lifetime:** From notice until the batch is accounted for.
- **Relationships:** Targets a BatchLot; reaches Invoice Lines and Sale Lines. **[Ch8]**
- **Business importance:** Core safety obligation.

### 3.4 Procurement & Returns

**Distributor**
- **Purpose:** Source of stock, usually on credit.
- **Identity:** Supplier identity.
- **Responsibilities:** Fulfil orders; issue invoices, credit notes; convey schemes; carry payment terms and delivery rhythm.
- **Lifetime:** Ongoing trading relationship.
- **Relationships:** Receives Purchase Orders; issues Invoices; conveys Schemes; owed Distributor Credit. **[Ch6, Ch20]**
- **Business importance:** Supporting; multiple and non-interchangeable.

**Medical Representative**
- **Purpose:** Manufacturer's promoter and scheme conveyor.
- **Identity:** Person representing a Manufacturer.
- **Responsibilities:** Promote products; convey and explain schemes; report prescriber uptake (to be discounted).
- **Lifetime:** Ongoing contact.
- **Relationships:** Represents a Manufacturer; conveys Schemes. **[Ch5, Ch21]**
- **Business importance:** Supporting influence on stocking bets.

**Purchase Order**
- **Purpose:** A request to supply specified Products.
- **Identity:** Order id.
- **Responsibilities:** Express forecasted need per distributor within cutoffs and thresholds.
- **Lifetime:** From placement until fulfilled/invoiced.
- **Relationships:** To a Distributor; billed as a Purchase Invoice. **[Ch20]**
- **Business importance:** Supporting.

**Purchase Invoice**
- **Purpose:** The Distributor's billed record of a consignment; statutory purchase paper.
- **Identity:** Invoice number.
- **Responsibilities:** Carry supplied batches, rates, tax, scheme values, and a payment due date; be filed and producible; reconcile with goods and with the supplier's declaration.
- **Lifetime:** From issue; retained for its statutory life.
- **Relationships:** From a Distributor; verified by a Goods Receipt; source of BatchLots; basis of Distributor Credit. **[Ch7, Ch9]**
- **Business importance:** Supporting, with Core compliance weight (traceability).

**Invoice Line** *(part of the Purchase Invoice; near-entity)*
- **Purpose:** One supplied item within a Purchase Invoice.
- **Identity:** Within its Purchase Invoice.
- **Responsibilities:** Bind a Product + BatchLot + quantity + purchase rate + tax + any scheme value; preserve the traceability of each received lot to its purchase.
- **Lifetime:** With its Purchase Invoice.
- **Relationships:** Supplies a BatchLot; part-of a Purchase Invoice; reached by a Recall. **[Ch7, Ch8]**
- **Business importance:** Supporting, with Core compliance weight — the atom of purchase traceability.

**Goods Receipt**
- **Purpose:** The verified physical arrival of ordered goods.
- **Identity:** A receipt occurrence.
- **Responsibilities:** Confirm goods against Invoice and Order; record Discrepancies before acceptance; acceptance = liability.
- **Lifetime:** The receiving occasion; its recorded exceptions persist until resolved.
- **Relationships:** Verifies an Invoice; raises Discrepancies. **[Ch6]**
- **Business importance:** Supporting; the gate where value and traceability are protected.

**Discrepancy**
- **Purpose:** A recorded mismatch at receipt.
- **Identity:** Within a Goods Receipt.
- **Responsibilities:** Name the exception (short/wrong-batch/substitute/missing-scheme/breakage) and its evidence; drive pursuit of a Credit Note.
- **Lifetime:** From detection until resolved (credited or written off).
- **Relationships:** Of a Goods Receipt; resolved by a Credit Note. **[Ch6, Ch9]**
- **Business importance:** Supporting; guards margin and record accuracy.

**Credit Note**
- **Purpose:** A Distributor value adjustment.
- **Identity:** Note id.
- **Responsibilities:** Acknowledge value owed back to the pharmacy; adjust the payable.
- **Lifetime:** From issue until applied against the account.
- **Relationships:** Resolves Discrepancies and Returns; adjusts Distributor Credit. **[Ch9, Ch22]**
- **Business importance:** Supporting; the instrument that recovers claimed value.

**Scheme**
- **Purpose:** A supplier offer granting free goods or better rate for buying quantity.
- **Identity:** Scheme id/terms.
- **Responsibilities:** Define buy/free quantities or rate and validity; carry the expiry risk of scheme stock.
- **Lifetime:** For its validity period; its consequences persist in stock.
- **Relationships:** Offered by Manufacturer/Distributor; applies to a Product. **[Ch21]**
- **Business importance:** Supporting; where thin margin lives and where over-buying risk hides.

**Return Consignment (Expiry Return)**
- **Purpose:** Near-expiry stock sent back for partial credit within a window.
- **Identity:** Return id.
- **Responsibilities:** List returned batches within their windows with purchase references; carry expected credit.
- **Lifetime:** From preparation until credited or disputed.
- **Relationships:** To a Distributor; of BatchLots; yields a Credit Note. **[Ch22]**
- **Business importance:** Supporting value recovery.

**Return Line** *(part of the Return Consignment aggregate; near-entity)*
- **Purpose:** One returned lot within a Return Consignment.
- **Identity:** Within its Return Consignment.
- **Responsibilities:** Bind a BatchLot + quantity + purchase reference + expected credit; assert the lot is within its Return Window.
- **Lifetime:** With its Return Consignment.
- **Relationships:** References a BatchLot; part-of a Return Consignment. **[Ch22]**
- **Business importance:** Supporting; the atom of a value-recovery claim.

### 3.5 Dispensing, Commerce & Compliance

**Dispense (Dispensing Act)**
- **Purpose:** The clinical act of providing the correct medicine to a Patient — verify, select the correct BatchLot, counsel, and hand over. It is distinct from the Sale, which is its economic/record shadow.
- **Identity:** A dispensing act (occurrence), tied to its authorising context and the medicine handed over.
- **Responsibilities:** Bind the verified selection, the Counselling given, the dispensed BatchLot(s), and the authorising Prescription (where required) to the medicine received by the Patient; it is the fact whose absence makes a bare Sale a defect (CON-3).
- **Lifetime:** The act of handing over; its record persists with the corresponding Sale for traceability and compliance.
- **Relationships:** Recorded as a Sale (economic shadow, typically one-to-one); authorised by a Prescription when the Product's Schedule Class requires it; dispenses specific BatchLot(s); carries Counselling; registered by a Scheduled Sale Register Entry when scheduled.
- **Business importance:** Core — the central act of the Core Domain; the Sale is its economic record, not a substitute for it.

**Prescriber (Doctor)**
- **Purpose:** External author of Prescriptions.
- **Identity:** Practitioner registration.
- **Responsibilities:** Author authorisations; be consultable on ambiguity.
- **Lifetime:** External, ongoing.
- **Relationships:** Issues Prescriptions. **[Ch13]**
- **Business importance:** Core clinical input.

**Prescription**
- **Purpose:** Authorisation to dispense specified Products to a Patient.
- **Identity:** A prescription instance.
- **Responsibilities:** Specify prescriber, patient, items, and validity; authorise dispensing while current; be retained where required.
- **Lifetime:** From issue while current/valid; lapses when superseded or exhausted; retained copies persist for compliance.
- **Relationships:** Issued by a Prescriber; for a Patient; authorises Sales; retained as evidence. **[Ch13, Ch14]**
- **Business importance:** Core — the seat of authorisation.

**Patient**
- **Purpose:** The person a medicine is for.
- **Identity:** Patient identity, frequently partial (DC-1).
- **Responsibilities:** Be the locus of clinical relevance, regimen, and adherence.
- **Lifetime:** As long as the relationship or record persists; may end silently (a refill rhythm that stops). **[Ch14]**
- **Relationships:** Subject of Prescriptions; beneficiary of Sales; may hold a Regimen.
- **Business importance:** Core — safety attaches here.

**Regimen**
- **Purpose:** The ongoing set of medicines, strengths, and instructions a Chronic Patient depends on over time.
- **Identity:** The continuing regimen of a Patient.
- **Responsibilities:** Carry the current medicines/strengths/instructions and their drift over the years; be the baseline against which Refill Rhythm and Adherence are read.
- **Lifetime:** As long as the Patient's ongoing care persists; evolves as Prescriptions change; may end silently when a refill rhythm stops. **[Ch14]**
- **Relationships:** Held by a Patient; shaped by successive Prescriptions; read via Refill Rhythm for Adherence.
- **Business importance:** Core to the Patient relationship — the continuity of care no single transaction captures.

**Customer**
- **Purpose:** The transacting party.
- **Identity:** Customer identity, often partial or a proxy.
- **Responsibilities:** Pay (cash/UPI/credit); receive goods; may hold a Credit Account.
- **Lifetime:** From first transaction; may be anonymous and momentary or a decades-long regular.
- **Relationships:** Makes Sales; may be the Patient or a proxy; may hold Udhar. **[Ch4, Ch17]**
- **Business importance:** Supporting commerce; distinct from Patient.

**Sale (Bill)**
- **Purpose:** The recorded economic act of dispensing.
- **Identity:** Bill number.
- **Responsibilities:** Reduce stock, record money, capture tax, and preserve batch traceability (the "four knots"); reference the authorising Prescription and, if scheduled, the Register entry.
- **Lifetime:** The transaction record; retained for reconciliation and compliance.
- **Relationships:** Made by a Customer for a Patient; composed of Sale Lines; settled by Payments; may record a Scheduled Sale Register Entry. **[Ch16]**
- **Business importance:** Core-adjacent — the knot that keeps four truths consistent.

**Sale Line** *(part of the Sale aggregate; near-entity)*
- **Purpose:** One dispensed item within a Sale.
- **Identity:** Within its Sale.
- **Responsibilities:** Bind a Product + BatchLot + quantity + unit price (≤ MRP-at-batch).
- **Lifetime:** With its Sale.
- **Relationships:** Dispenses from a BatchLot. **[Ch16, Ch10]**
- **Business importance:** Carries traceability and price-ceiling truth.

**Payment**
- **Purpose:** Settlement of a Sale.
- **Identity:** Within its Sale.
- **Responsibilities:** Record method (cash/UPI/credit) and amount; a credit payment creates a Credit Entry.
- **Lifetime:** With the Sale (or deferred, as udhar).
- **Relationships:** Settles a Sale; may create a Credit Entry. **[Ch16, Ch17]**
- **Business importance:** Supporting monetary truth.

**Customer Return**
- **Purpose:** A Customer bringing dispensed medicine back to the Pharmacy (changed mind, changed prescription), reversing part or all of a prior Sale. Distinct from an Expiry Return, which goes to a Distributor.
- **Identity:** A return occurrence, referencing the original Sale where known.
- **Responsibilities:** Record what is brought back and its condition; determine whether the unit may re-enter saleable Inventory Holdings (CON-10) or must be segregated/disposed; a unit whose BatchLot identity cannot be confirmed (e.g., boxless/loose) cannot return to saleable stock.
- **Lifetime:** The return occasion; its effect on stock and money persists in the records.
- **Relationships:** Reverses a Sale; concerns a BatchLot; may restore an Inventory Holding or route stock to segregation. **[Ch8]**
- **Business importance:** Supporting, with Core inventory-integrity weight — the guarded re-entry point for returned stock.

**Scheduled Sale Register Entry**
- **Purpose:** The statutory record of a scheduled dispense.
- **Identity:** A register entry.
- **Responsibilities:** Record patient, drug, quantity, prescriber, date, prescription reference contemporaneously.
- **Lifetime:** Created with the dispense; retained for its statutory life.
- **Relationships:** Records a scheduled Sale; references a Prescription. **[Ch13]**
- **Business importance:** Core compliance artifact.

**Credit Account (Udhar)**
- **Purpose:** A Customer's running informal receivable.
- **Identity:** The Customer.
- **Responsibilities:** Accumulate credit entries and settlements; carry the outstanding balance and (informal) terms.
- **Lifetime:** While the relationship carries any balance; may end in settlement or Bad Debt.
- **Relationships:** Held by a Customer; accumulates Credit Entries. **[Ch17]**
- **Business importance:** Supporting; ties up capital and trust.

**Credit Entry**
- **Purpose:** A single debit (dispense on credit) or settlement.
- **Identity:** Within a Credit Account.
- **Responsibilities:** Correspond to a proper Sale; move the balance.
- **Lifetime:** From incurrence until settled or written off.
- **Relationships:** Of a Credit Account; references a Sale. **[Ch17]**
- **Business importance:** Supporting receivable detail.

**Daily Cash Reconciliation (Cash Drawer for a day)**
- **Purpose:** The day's cash truth.
- **Identity:** The business day.
- **Responsibilities:** Hold opening float; agree closing cash against float plus recorded takings; expose variance.
- **Lifetime:** One business day.
- **Relationships:** Anchored by opening float; reconciled against Sales/Payments. **[Ch3, Ch16]**
- **Business importance:** Generic-but-essential monetary control.

**Inspection**
- **Purpose:** External verification of compliance.
- **Identity:** An inspection occurrence.
- **Responsibilities:** Examine registers, retained prescriptions, invoices, storage, stock-vs-record; produce findings.
- **Lifetime:** The occasion; findings persist.
- **Relationships:** Conducted by a Drug Inspector; examines the Pharmacy. **[Ch23]**
- **Business importance:** Core compliance pressure that shapes daily conduct.

**Delivery (Home Delivery)**
- **Purpose:** A Dispense fulfilled away from the counter — carried to a Patient who cannot come, often for those least able to reach the Pharmacy.
- **Identity:** A delivery occurrence for a given order.
- **Responsibilities:** Carry the dispensed medicine (and its cold chain) to the correct Patient; obtain the doorstep settlement (cash/credit); place scheduled/cold items into the correct Patient's possession with their instructions; preserve every dispensing duty despite the order being taken and handed over away from the counter.
- **Lifetime:** From the order being accepted for delivery until the medicine is received and settled.
- **Relationships:** Fulfils a Dispense; recorded by a Sale; for a Patient; may be carried by a proxy/runner; may create a Credit Entry at the doorstep. **[Ch18]**
- **Business importance:** Core-adjacent — the reach of dispensing beyond the counter, where verification, cold chain, and identity assurance are performed blind.

---

## 4. Value Objects

A **Value Object** has no identity of its own, is immutable, and is defined entirely by its attributes; two with equal attributes are interchangeable. Each entry states *why it is a value, not an entity*.

| Value Object | Definition | Why a Value Object (not an Entity) |
|---|---|---|
| **Money (INR)** | An amount of currency. | Defined solely by amount; ₹50 is ₹50 — no identity or lifecycle. |
| **MRP** | Printed lawful price ceiling of a pack. | A stamped attribute of a BatchLot; interchangeable when equal; no independent existence. **[Ch10]** |
| **Purchase Rate / Sale Rate / Landed Cost** | Prices in procurement/commerce. | Pure amounts; meaningful only as attributes of lines/decisions. **[Ch7, Ch21]** |
| **Quantity** | A count with a unit (tablet/strip/pack/ml/vial). | Defined by value+unit; no identity. |
| **Strength** | Active-ingredient amount per unit. | A descriptive measure of a Product; interchangeable when equal. **[Ch1]** |
| **Dosage Form** | Physical form. | A classifying value; no lifecycle. |
| **Pack Size** | Units per pack. | A measure; no identity. |
| **Batch Number** | Manufacturer lot identifier. | A label; it *identifies* a BatchLot but is itself an immutable value (the identity lives in the BatchLot entity). **[Ch8]** |
| **Manufacture Date / Expiry Date** | Lot dates. | Immutable date values attached to a BatchLot. **[Ch8]** |
| **Schedule Class** | Regulatory classification. | A classifying value of a Product. **[Ch13]** |
| **Dosage Instruction** | Timing/frequency/food/duration/cautions. | Described by its content; interchangeable when identical. **[Ch13]** |
| **Validity Period** | Window in which a Prescription is current. | A pure interval; no identity. **[Ch13]** |
| **Temperature Range** | Permitted min/max for a cold-chain Product. | A specification value (e.g., 2-8 °C). **[Ch2]** |
| **Temperature Reading** | An observed temperature at a time. | A measured value; interchangeable when equal. **[Ch3]** |
| **Return Window** | Duration before expiry permitting return. | A pure duration/rule value. **[Ch22]** |
| **Payment Method** | Cash / UPI / Credit. | A categorical value. **[Ch4, Ch16]** |
| **Credit Terms / Payment Due Date** | Timing of a payable/receivable. | Interval/date values. **[Ch7, Ch20]** |
| **Reorder Policy (thin/deep)** | Chosen stocking depth for a Product. | A policy value derived from rhythm/lead-time/shelf-life; no identity. **[Ch20]** |
| **Refill Rhythm** | The expected cadence of a Chronic Patient's repeat purchases, against which actual refills are read. | A derived cadence value; no identity of its own. **[Ch14]** |
| **Adherence** | The degree to which a Patient actually takes medicine as prescribed, inferred from Refill Rhythm. | A derived, interpretive measure; no identity. **[Ch14]** |
| **Contact Identity** | A name and/or phone. | Descriptive attributes of a Customer/Patient; frequently partial (DC-1). **[Ch15]** |
| **Address / Location descriptor** | Where a delivery goes / a shelf sits. | A descriptive value. **[Ch11, Ch18]** |

> **Deliberate modelling choice:** **Batch Number**, **Expiry**, and **MRP** are *values*, but the **BatchLot** that carries them is an **entity**, because a lot has continuity (it is received, held, dispensed, recalled, returned) and must be tracked over time. The values describe it; the entity is tracked. **[Ch8, Ch22]**

---

## 5. Aggregates

An **Aggregate** is a cluster of domain objects treated as one unit for the purpose of consistency: the set of facts that must change together to remain valid. The **root** is the only member the rest of the domain refers to. Boundaries below are **transactional/consistency** boundaries in the *business* sense (what must be true together), not storage or technical statements.

| Aggregate | Root | Members | What must be consistent together (transactional boundary) | Consistency-boundary reasoning |
|---|---|---|---|---|
| **Product** | Product | Molecule link, Schedule Class, Pack Size | A Product's clinical identity and classification. | Substitution and prescription duties depend on these being coherent as one identity. **[Ch13]** |
| **BatchLot** | BatchLot | Batch Number, Manufacture/Expiry, MRP-at-batch, source-invoice link | The lot's dates, lawful ceiling, and origin. | Expiry, recall, return, and price are inseparable facts of one lot; none is valid without the others. **[Ch8, Ch10]** |
| **Inventory Holding** | Inventory Holding | Quantity, condition, location, saleable flag | The physical quantity, condition, and saleability of a lot at a place. | Physical truth must be internally coherent (e.g., expired ⇒ not saleable ⇒ segregated). **[Ch8, Ch11, Ch22]** |
| **Sale (Bill)** | Sale | Sale Lines, Payments, type, scheduled-register link | Stock reduction, money, tax, and traceability of one dispensing act (the "four knots"). | These four truths are meaningless unless they move together in a single transaction. **[Ch16]** |
| **Prescription** | Prescription | Prescribed items, validity (Prescriber and Patient referenced by identity, not owned) | The authorisation and its exact scope/currency. | A dispense's legality depends on the authorisation being one consistent, current fact; the Prescriber and Patient are independent entities the Prescription references (per §6), not members. **[Ch13]** |
| **Goods Receipt** | Goods Receipt | Discrepancies, invoice/order references, acceptance | What arrived, what was wrong, and the act of acceptance. | Liability is accepted as one consistent judgement; exceptions must be fixed to the same act. **[Ch6]** |
| **Credit Account (Udhar)** | Credit Account | Credit Entries, balance, terms | A Customer's balance as the sum of its entries. | The receivable is only correct if the balance and its constituent entries agree. **[Ch17]** |
| **Return Consignment** | Return Consignment | Return Lines, windows, expected credit | Which lots are returned, within window, and the credit owed. | Value recovery is one coherent claim per consignment. **[Ch22]** |
| **Daily Cash Reconciliation** | Cash Drawer (day) | Opening float, recorded takings, closing cash, variance | The day's cash truth. | Cash integrity is a single daily closure that must balance. **[Ch16]** |
| **Licence** | Licence | Holder, premises, validity, renewals | Lawful authority as one coherent fact in the Pharmacist's name. | Authority is indivisible; partial validity is no validity. **[Ch23]** |

**Cross-aggregate note.** Aggregates deliberately reference one another **by identity only** (e.g., a Sale Line refers to a BatchLot; a Credit Entry refers to a Sale). This mirrors the business reality that these are separate facts changing on their own rhythms — physical stock, authorisation, money, and supplier claims each move independently and are reconciled, not fused. **[Ch5, Ch16, Ch22]**

---

## 6. Relationships

Each relationship is stated with **multiplicity**, **ownership** (which side the other depends on / part-of vs. reference), **lifecycle dependency** (does one cease to matter without the other), and **business reasoning**.

### 6.1 Relationship register

| Relationship | Multiplicity | Ownership | Lifecycle dependency | Business reasoning |
|---|---|---|---|---|
| Product — Molecule | many-to-many | reference | independent | Brands realise molecules; substitution & duplication safety depend on it. **[Ch4, Ch13]** |
| Product — Schedule Class | many-to-one | reference | independent | Classification drives prescription/register duties. **[Ch13]** |
| Product — BatchLot | one-to-many | Product owns the identity space; BatchLot references Product | BatchLot meaningless without its Product | Expiry/recall/price live at the lot. **[Ch8]** |
| BatchLot — Inventory Holding | one-to-many | Holding references BatchLot | Holding depends on BatchLot | Physical quantity is always *of a lot*. **[Ch11]** |
| Inventory Holding — Shelf Location / Cold Store | many-to-one | Holding references Location | Holding depends on a place | Retrieval and safe separation. **[Ch3, Ch11]** |
| Distributor — Purchase Order | one-to-many | Order references Distributor | Order depends on Distributor | Sourcing per supplier. **[Ch20]** |
| Purchase Order — Purchase Invoice | one-to-one (typical) | Invoice references Order | Invoice follows Order | The order is billed as an invoice. **[Ch7]** |
| Purchase Invoice — Invoice Line — BatchLot | one-to-many; line references BatchLot | lines are part-of Invoice | lines depend on Invoice | Traceability of each received lot to its purchase. **[Ch7, Ch8]** |
| Purchase Invoice — Goods Receipt | one-to-one | Receipt references Invoice | Receipt verifies a specific Invoice | Acceptance is against a specific billed consignment. **[Ch6]** |
| Goods Receipt — Discrepancy | one-to-many | Discrepancy part-of Receipt | Discrepancy depends on Receipt | Exceptions belong to the receiving act. **[Ch6, Ch9]** |
| Discrepancy — Credit Note | many-to-one (or one-to-one) | Credit Note references Discrepancy | Note resolves a claim | Value recovery. **[Ch9]** |
| Manufacturer/Distributor — Scheme — Product | scheme references product & source | reference | scheme validity independent | Margin/expiry decisions. **[Ch21]** |
| Prescriber — Prescription | one-to-many | Prescription references Prescriber | Prescription depends on Prescriber | Authorship of authorisation. **[Ch13]** |
| Patient — Prescription | one-to-many | Prescription references Patient | Prescription is for a Patient | Clinical relevance. **[Ch13]** |
| Prescription — Sale | one-to-many (a script may be dispensed over visits) | Sale references Prescription | Sale (if scheduled/prescription-only) depends on a current Prescription | Authorisation of the dispense. **[Ch13, Ch14]** |
| Customer — Sale | one-to-many | Sale references Customer | Sale records who transacted | Commerce & credit. **[Ch16]** |
| Patient — Sale (beneficiary) | one-to-many | Sale references Patient | may be the Customer or a proxy | Safety vs. payment separation. **[Ch4, Ch18]** |
| Patient — Regimen | one-to-zero-or-one | Regimen references Patient | Regimen depends on the Patient | Continuity of care over years. **[Ch14]** |
| Sale — Sale Line — BatchLot | one-to-many; line references BatchLot | lines part-of Sale | lines depend on Sale | Traceability + price ceiling per dispensed lot. **[Ch10, Ch16]** |
| Sale — Payment | one-to-many | Payment part-of Sale | Payment depends on Sale | Settlement, incl. deferred (udhar). **[Ch16, Ch17]** |
| Sale — Scheduled Sale Register Entry | one-to-zero-or-one | Entry references Sale | Entry exists only for scheduled dispenses | Statutory record. **[Ch13]** |
| Customer — Credit Account — Credit Entry | one-to-zero-or-one; one-to-many | Entries part-of Account | Entries depend on Account | Receivable tracking; most Customers hold no Credit Account. **[Ch17]** |
| Credit Entry — Sale | many-to-one | Entry references Sale | credit corresponds to a real Sale | No credit outside a proper Sale. **[Ch17]** |
| Customer Return — Sale | many-to-one | Return references the reversed Sale | a Customer Return reverses a prior Sale | Guarded re-entry of returned stock (CON-10). **[Ch8]** |
| BatchLot — Return Line — Return Consignment | many; lines part-of Consignment | lines reference BatchLot | return within window | Value recovery. **[Ch22]** |
| Return Consignment — Credit Note | one-to-zero-or-one | Note references Consignment | credit follows accepted return | Recovery realised. **[Ch22]** |
| Recall — BatchLot | one-to-one (per notice/batch) | Recall references BatchLot | recall acts on a lot | Withdraw & trace. **[Ch8]** |
| Pharmacist — Licence — Pharmacy | one-to-one; one-to-one | Licence held by Pharmacist, governs Pharmacy | Pharmacy's lawful operation depends on Licence | Accountable authority. **[Ch23]** |
| Drug Inspector — Inspection — Pharmacy | one-to-many; examines | Inspection references both | inspection is an external occasion | Compliance verification. **[Ch23]** |
| Dispense — Sale | one-to-one (typical) | Sale records the Dispense | Sale is the economic shadow of the Dispense | A Sale without a Dispense (or vice versa) is a defect, CON-3. **[Ch13, Ch16]** |
| Dispense — Prescription | many-to-one (when required) | Dispense references Prescription | scheduled/prescription-only Dispense depends on a current Prescription | Authorisation of the clinical act. **[Ch13]** |
| Delivery — Dispense — Patient | one-to-one; to one | Delivery fulfils a Dispense for a Patient | delivery exists only to fulfil a Dispense | Off-counter reach of dispensing. **[Ch18]** |

### 6.2 Conceptual relationship map

> This is a **conceptual map of business relationships and multiplicity only**. It is **not** a data schema, storage model, or technical artifact.

```mermaid
erDiagram
    MANUFACTURER ||--o{ PRODUCT : manufactures
    MOLECULE }o--o{ PRODUCT : "is composition of"
    SCHEDULECLASS ||--o{ PRODUCT : classifies
    PRODUCT ||--o{ BATCHLOT : "produced as"
    BATCHLOT ||--o{ INVENTORYHOLDING : "held as"
    SHELFLOCATION ||--o{ INVENTORYHOLDING : "located at"
    COLDSTORE ||--o{ INVENTORYHOLDING : "cold-stores"
    RECALL ||--|| BATCHLOT : targets

    DISTRIBUTOR ||--o{ PURCHASEORDER : receives
    PURCHASEORDER ||--|| PURCHASEINVOICE : "billed as"
    PURCHASEINVOICE ||--o{ INVOICELINE : contains
    INVOICELINE ||--|| BATCHLOT : supplies
    PURCHASEINVOICE ||--|| GOODSRECEIPT : "verified by"
    GOODSRECEIPT ||--o{ DISCREPANCY : raises
    DISCREPANCY ||--o| CREDITNOTE : "resolved by"
    MANUFACTURER ||--o{ SCHEME : offers
    DISTRIBUTOR ||--o{ SCHEME : offers
    SCHEME ||--|| PRODUCT : "applies to"

    PRESCRIBER ||--o{ PRESCRIPTION : issues
    PATIENT ||--o{ PRESCRIPTION : "subject of"
    PRESCRIPTION ||--o{ SALE : authorises
    CUSTOMER ||--o{ SALE : makes
    PATIENT ||--o{ SALE : "beneficiary of"
    PATIENT ||--o| REGIMEN : holds
    SALE ||--o{ SALELINE : contains
    SALELINE ||--|| BATCHLOT : "dispenses from"
    SALE ||--o{ PAYMENT : "settled by"
    SALE ||--o| REGISTERENTRY : "records if scheduled"
    SALE ||--o{ CUSTOMERRETURN : "reversed by"
    CUSTOMER ||--o| CREDITACCOUNT : "may hold"
    CREDITACCOUNT ||--o{ CREDITENTRY : accumulates
    CREDITENTRY ||--|| SALE : "corresponds to"

    BATCHLOT ||--o{ RETURNLINE : "returned via"
    RETURNCONSIGNMENT ||--o{ RETURNLINE : contains
    RETURNCONSIGNMENT ||--o| CREDITNOTE : yields

    PHARMACIST ||--|| LICENCE : holds
    PHARMACY ||--|| LICENCE : "operates under"
    PHARMACY ||--o{ INVENTORYHOLDING : stocks
    DRUGINSPECTOR ||--o{ INSPECTION : conducts
    INSPECTION ||--|| PHARMACY : examines
```

---

## 7. Business Rules (Invariants & Constraints)

**Invariants** must *never* be violated in any valid state of the domain. **Constraints** bound what is permissible. Both are derived from research and traced. (Softer, contextual judgements are listed separately as Policies; they guide decisions but admit discretion.)

### 7.1 Invariants (must never be violated)

> **Reconciliation duties vs. state guarantees.** Most invariants below guarantee a state that always holds within an aggregate. Two — **INV-10** (stock) and **INV-16** (cash) — are **reconciliation duties**: per **DC-2**, recorded-vs-physical stock and the cash drawer routinely *drift*, so these state the ever-present *obligation to reconcile the drift and treat any divergence as a defect*, not a guarantee of momentary equality. They are cross-aggregate and cannot be enforced within a single aggregate.

| ID | Invariant | Evidence |
|---|---|---|
| **INV-1** | A Product whose Schedule Class requires a prescription MUST NOT be dispensed without a valid, current Prescription. | [Ch13, Ch15] |
| **INV-2** | Every dispense of a scheduled (H1) Product MUST have a contemporaneous Scheduled Sale Register Entry (patient, drug, quantity, prescriber, date). | [Ch1, Ch13] |
| **INV-3** | A Sale Line unit price MUST NOT exceed the MRP printed on the specific BatchLot dispensed. | [Ch10] |
| **INV-4** | An expired BatchLot MUST NOT be dispensed, nor held among saleable Inventory Holdings. | [Ch8, Ch22] |
| **INV-5** | Expired, withdrawn, or recalled stock MUST be segregated from saleable stock. | [Ch8, Ch22] |
| **INV-6** | Every dispensed quantity **in intact manufacturer packs** MUST be attributable to a BatchLot traceable to a Purchase Invoice. | [Ch8, Ch16] |
| **INV-7** | Dispensing loose/cut units is a **sanctioned practice** that severs batch/expiry identity; such units consequently fall **outside** INV-6's traceability guarantee. This is a recognised exception, not a violation (see OQ-9). | [Ch4, Ch8] |
| **INV-8** | A cold-chain Product MUST remain within its Temperature Range throughout custody; any excursion renders the affected stock non-dispensable regardless of appearance. | [Ch2, Ch6, Ch18] |
| **INV-9** | On restock, saleable lots of one Product MUST be rotated so the earliest-expiring lot is positioned to be offered first, and newer-dated stock MUST NOT be shelved so as to bury older-dated stock (FEFO placement/rotation discipline). Dispense order follows this placement **by default**; giving a longer-dated lot to a customer unlikely to consume a short-dated one in time is the sanctioned exception of POL-2, not a violation. | [Ch8, Ch11] |
| **INV-10** *(reconciliation duty)* | Recorded stock MUST be reconciled to physical stock as the sole source of truth; any known divergence MUST be treated as a defect and resolved, never relied upon. Momentary equality is **not** guaranteed — drift is the normal condition being reconciled (DC-2). | [Ch5, Ch7, Ch11, Ch16] |
| **INV-11** | Every dispense MUST be recorded as a Sale that simultaneously reduces stock, records money, captures tax, and preserves batch traceability **for units dispensed in intact manufacturer packs** (the "four knots"; loose/cut units are the sanctioned exception of INV-7). | [Ch16] |
| **INV-12** | A consignment MUST NOT be accepted (signed) until verified against Invoice and Order; the signature constitutes acceptance of liability for every line. | [Ch6] |
| **INV-13** | A BatchLot is returnable for credit only within its Return Window (before expiry) under that supplier's terms. | [Ch22] |
| **INV-14** | MRP is a property of the BatchLot, not the Product; different lots of one Product may carry different lawful ceilings simultaneously. | [Ch10] |
| **INV-15** | A Prescription confers authority only while current/valid; a superseded or exhausted prescription authorises nothing. | [Ch13, Ch14] |
| **INV-16** *(reconciliation duty)* | The day's cash MUST be reconciled against opening float plus recorded takings, and the opening float MUST be known; any variance MUST be treated as a defect to investigate, not an accepted state. A balanced drawer is a duty, not a guarantee. | [Ch3, Ch16] |
| **INV-17** | A Substitution MUST share the same Molecule, Strength, and Dosage Form as the prescribed Brand. | [Ch13, Ch19] |
| **INV-18** | Dispensing MUST occur under the supervision of the registered Pharmacist bound to the Pharmacy's Licence. | [Ch1, Ch23] |
| **INV-19** | A Credit Entry (udhar) MUST correspond to a proper Sale — dispensed medicine with payment outstanding. | [Ch16, Ch17] |
| **INV-20** | When a Recall targets a BatchLot, all on-hand units of that lot MUST be withdrawn from saleable stock and traced. | [Ch8] |
| **INV-21** | A retained Prescription MUST be filed and producible for any dispense requiring retention. | [Ch13, Ch23] |
| **INV-22** | A Purchase Invoice MUST be filed and producible, and its recorded values MUST reconcile with goods received and the supplier's declaration. | [Ch7, Ch9] |

### 7.2 Constraints (bounding rules)

| ID | Constraint | Evidence |
|---|---|---|
| **CON-1** | A Customer may be, but need not be, the Patient; clinical relevance and consent attach to the Patient, never assumed from the Customer. | [Ch4, Ch15, Ch18] |
| **CON-2** | Identity of a Customer/Patient may be partial or absent; the domain must remain valid with incomplete identity, and a falsified identity is never an acceptable substitute for a true record. | [Ch15] |
| **CON-3** | A recorded Sale that is not backed by a proper Dispense (or vice versa) is a defect, not a valid state. | [Ch13, Ch16] |
| **CON-4** | Look-alike/sound-alike Products must be kept distinguishable in storage arrangement. | [Ch11] |
| **CON-5** | Scheme free-goods count as value only insofar as they can be sold before expiry; unsold scheme stock past its window is loss, not margin. | [Ch21, Ch22] |
| **CON-6** | Distributor Credit carries a payment due date that bounds the pharmacy's payable standing. | [Ch7, Ch20] |
| **CON-7** | A Prescription reading or an ambiguous strength must be resolved against corroborating evidence or the Prescriber — never guessed. | [Ch1, Ch13] |
| **CON-8** | Every Dispense MUST be accompanied by the Counselling appropriate to the medicine (timing/food relation, cautions, course completion), independent of the Prescription's legibility. | [Ch13] |
| **CON-9** | Expired stock MUST be disposed of lawfully, kept segregated from saleable stock until disposal, and never returned to saleable holdings. | [Ch8, Ch22] |
| **CON-10** | A Customer-returned unit MUST NOT re-enter saleable Inventory Holdings until its BatchLot identity and physical condition are re-verified; a unit whose identity cannot be confirmed (e.g., boxless or loose) MUST NOT be returned to saleable stock and MUST be segregated or disposed. | [Ch8] |
| **CON-11** | Scheme free-goods MUST be received, batch-verified, recorded in stock, and accounted for tax like any purchased stock; they are never off-book extras, and their BatchLots carry the same expiry and traceability duties. | [Ch21] |

### 7.3 Policies (contextual judgement — admit discretion)

| ID | Policy | Evidence |
|---|---|---|
| **POL-1** | Bohni (first Sale of the day) is taken in cash, not credit. | [Ch3, Ch4] |
| **POL-2** | Short-dated lots are positioned to be dispensed first; as the sanctioned exception to the FEFO dispense-order default (INV-9), a longer-dated lot may be given to a customer unlikely to use a short-dated one in time. | [Ch8] |
| **POL-3** | Non-adherence is inferred from the gap between expected and actual Refill Rhythm. | [Ch4, Ch14] |
| **POL-4** | Extension of udhar is judged on relationship, history, and need; reminders preserve dignity. | [Ch17] |
| **POL-5** | Per-item supplier selection weighs rate, delivery speed, scheme, outstanding payable, reliability, and order threshold. | [Ch20, Ch21] |
| **POL-6** | Reorder depth (thin/deep) is set by selling rhythm, replacement lead time, and shelf life. | [Ch20] |
| **POL-7** | Substitution is disclosed and the Patient chooses; never a silent swap. | [Ch13] |
| **POL-8** | An urgent stockout may be met by borrowing from a peer pharmacy, provided the movement remains traceable. | [Ch19] |

---

## 8. Domain Services

A **domain service** here is a piece of genuine *business knowledge* that does not belong to any single entity or aggregate because it reasons *across* several. These are described as domain capabilities only — **not** application services, and **not** solutions or processes. (Where research does not clearly support a service, it is omitted.)

| Domain Service | Domain question it answers | Concepts it spans | Evidence |
|---|---|---|---|
| **Dispense Authorisation** | "Does a valid, current authorisation exist for *this* dispense to *this* patient?" | Prescription, Schedule Class, Patient, Register duty | [Ch13, Ch15] |
| **Substitution Equivalence** | "Is Brand B an acceptable substitute for prescribed Brand A?" | Product, Molecule, Strength, Dosage Form | [Ch13, Ch19] |
| **Batch Selection (FEFO)** | "Which saleable lot should satisfy this dispense first?" | Inventory Holdings, Expiry, saleability | [Ch8] |
| **Duplication / Interaction Guard** | "Does this request duplicate an active ingredient already taken (e.g., two paracetamols)?" | Molecule, current Regimen/other purchases | [Ch4, Ch13] |
| **Adherence Inference** | "Is this patient stretching or skipping their medicine?" | Patient, Regimen, Refill Rhythm, Sales history | [Ch4, Ch14] |
| **Stock Reconciliation** | "Do physical and recorded stock (and cash) agree, and where do they diverge?" | Inventory Holdings, Sales, Goods Receipts, Cash | [Ch5, Ch16] |
| **Scheme Valuation** | "What is the true landed value of a scheme given expiry risk and real demand?" | Scheme, Purchase Rate, Expiry, selling rhythm | [Ch21] |
| **Supplier Selection** | "From which distributor should this item be ordered?" | Distributor attributes, Scheme, payable, threshold | [Ch20, Ch21] |
| **Recall Impact Tracing** | "Do we hold, or did we dispense, units of a recalled batch, and to whom?" | Recall, BatchLot, Invoice Lines, Sale Lines | [Ch8] |
| **Return Eligibility** | "Which lots are within their return window and worth returning?" | BatchLot, Expiry, Return Window, supplier terms | [Ch22] |

> **Explicitly not domain services:** anything about presenting, storing, notifying, scheduling, or integrating. Those are outside the business domain and outside this document's scope.

---

## 9. Domain Boundaries (Bounded Contexts)

The pharmacy is partitioned into **bounded contexts**: areas within which the Ubiquitous Language has one precise meaning. The same word can mean different things in different contexts; naming those shifts prevents the model from blurring. These are *conceptual* partitions of the business domain — **not** modules, services, or any technical boundary.

### 9.1 The contexts

**A. Dispensing & Clinical Safety**
- **Purpose:** Safely turn demand into an authorised, counselled hand-over.
- **Owns:** Prescription (as authorisation), Dispense, Substitution, Counselling, Dosage Instruction, the duplication/interaction guard.
- **Language shift:** "Product" here means *a clinical choice for a patient* (molecule/strength/form), not a stock line. "Customer" is secondary; the **Patient** is primary.
- **Why separate:** It is the seat of irreducible clinical risk and the Pharmacist's last-checkpoint judgement. **[Ch13]**

**B. Inventory & Cold-Chain Integrity**
- **Purpose:** Keep the physical truth of stock — quantity, batch, expiry, condition, location, temperature.
- **Owns:** BatchLot, Inventory Holding, Shelf Location, Cold Store, FEFO, expiry segregation, Stock Map.
- **Language shift:** "Product" here means *physical lots on shelves*, not a clinical choice. "Return" means moving stock out.
- **Why separate:** Damage is invisible and identity is fragile here; this is where value silently lives or dies. **[Ch8, Ch11, Ch22]**

**C. Procurement & Supplier Relations**
- **Purpose:** Source stock and manage the distributor relationship end-to-end (orders, invoices, receipts, discrepancies, schemes, distributor credit).
- **Owns:** Distributor, Purchase Order, Purchase Invoice, Goods Receipt, Discrepancy, Credit Note, Scheme, Medical Representative, distributor payable.
- **Language shift:** "Credit" here means the pharmacy's **payable** to a distributor — the opposite of udhar. "Invoice" is inbound.
- **Why separate:** Its counterparties, incentives, and economics are supplier-facing and distinct from customer-facing commerce. **[Ch6, Ch7, Ch20, Ch21]**

**D. Returns & Value Recovery**
- **Purpose:** Recover value from near-expiry stock and dispose of dead stock lawfully.
- **Owns:** Return Consignment, Return Window, expired-stock segregation/disposal.
- **Language shift:** "Return" here is outbound-to-distributor within a window (never a customer return).
- **Why separate:** It has its own time-bound rules and disputes, sitting between Inventory and Procurement. **[Ch22]**

**E. Commerce & Settlement**
- **Purpose:** Record the economic exchange and keep monetary truth.
- **Owns:** Sale (Bill), Sale Line pricing (MRP ceiling), Payment, Daily Cash Reconciliation, tax capture.
- **Language shift:** "Customer" is primary here (payer), "Patient" is secondary. "Bill" is outbound.
- **Why separate:** Money and record integrity ("four knots") have their own consistency needs distinct from clinical judgement. **[Ch16]**

**F. Customer Credit (Udhar)**
- **Purpose:** Manage informal deferred customer payment and the relationships around it.
- **Owns:** Credit Account, Credit Entry, Bad Debt, the dignity-preserving reminder practice.
- **Language shift:** "Credit" here means a customer **receivable** — opposite of Procurement's payable.
- **Why separate:** It is relationship-governed, legally informal, and capital-sensitive; conflating it with either supplier credit or ordinary settlement corrupts the ledger. **[Ch17]**

**G. Regulatory & Compliance**
- **Purpose:** Make lawful operation demonstrable and withstand inspection.
- **Owns:** Licence, Scheduled Sale Register Entry, Retained Prescription, Recall handling, Inspection, Schedule Class duties, cold-chain defensibility.
- **Language shift:** "Prescription" here means *retained evidence*; "Register" means the statutory record; the Pharmacist's **name** is the object at stake.
- **Why separate:** Its audience is the State, its stakes are the licence and the name, and it cuts across every other context as an obligation. **[Ch23]**

**H. Patient Relationship & Adherence**
- **Purpose:** Sustain the long-term care relationship and read safety signals over time.
- **Owns:** Patient, Chronic Patient, Regimen, Refill Rhythm, Adherence inference.
- **Language shift:** "Patient" here is a *continuing person over years*, not a single transaction's beneficiary.
- **Why separate:** It operates on a multi-year timescale and holds tacit knowledge that no transaction captures. **[Ch14]**

**I. Fulfilment Reach**
- **Purpose:** Extend dispensing beyond the counter — home delivery and proxy handover — to Patients who cannot come.
- **Owns:** Delivery (Home Delivery), Proxy Handover, blind (voice/photo) order verification, cold-chain custody in transit, doorstep settlement.
- **Language shift:** "Customer" here is often a proxy/runner, not the Patient; the order is taken and the goods handed over away from the counter, so verification and identity assurance are performed blind.
- **Why separate:** It performs the same dispensing duties as Context A but at a distance and through other hands, where cold chain is surrendered and identity is hardest to assure. **[Ch18]**

### 9.2 How the contexts relate (conceptual, not integration)

- **Dispensing (A)** consults **Regulatory (G)** for authorisation/register duties, **Inventory (B)** for the correct batch, and **Patient (H)** for regimen/duplication signals; it produces facts that **Commerce (E)** records.
- **Commerce (E)** depends on **Inventory (B)** (what is dispensed, at which MRP-batch) and may defer settlement into **Udhar (F)**.
- **Fulfilment Reach (I)** carries a Dispense from **A** to a Patient off-counter; it still depends on **Regulatory (G)**, **Inventory (B)** (cold chain), and **Commerce (E)** / **Udhar (F)** for settlement.
- **Procurement (C)** replenishes **Inventory (B)**; its economics feed stocking judgement; unresolved supplier claims flow to **Returns (D)** and back to **Procurement (C)** as credit.
- **Regulatory (G)** owns the compliance records (Register, Retained Prescription, Licence, Recall handling) **and** is cross-cutting: beyond keeping those records it *demands demonstrability* of lawful conduct from **A, B, D, E**.
- **The Pharmacist** is the single human who spans all contexts and performs the reconciliation between them; in the research this spanning is done by memory, which is why the contexts drift and must be continually re-aligned. **[Ch5, Ch7, Ch11, Ch16, Ch23]**

### 9.3 Shared-meaning cautions (context map)

| Term | Meaning in one context | Meaning in another |
|---|---|---|
| **Product** | Clinical choice (Dispensing A) | Physical lots on shelves (Inventory B) |
| **Credit** | Customer receivable / udhar (F) | Pharmacy payable to distributor (C) |
| **Return** | Outbound to distributor within window (D) | *(customer-return is a different, minor notion — must not be conflated)* |
| **Prescription** | Live authorisation (A) | Retained evidence (G) |
| **Customer / Patient** | Payer-primary (Commerce E) | Person-primary over years (Patient H) / clinical subject (Dispensing A) |
| **Handover** | Face-to-face at the counter (Dispensing A) | Off-counter, possibly via a proxy/runner (Fulfilment I) |

---

## 10. Open Questions & Recorded Assumptions

Recorded rather than invented. Each item marks where research is silent or where a cited input was unavailable.

### 10.1 Cited inputs that were not available
- The prompt cites **Product Philosophy**, **Design Principles**, and **Problem Catalogue** as inputs. **These artifacts are not present in the workspace** (only the 23 narrative chapters and 23 ethnographic extractions exist). This specification is therefore derived **solely** from those 46 research files. Any doctrine those three documents may contain is **not** reflected here and should be reconciled when they exist. *(Assumption: their absence, not their emptiness.)*

### 10.2 Domain questions research does not settle
- **OQ-1 — Precise Schedule taxonomy.** The corpus distinguishes OTC, prescription-only, and scheduled/"H1", and cold-chain items, but does not enumerate the exact statutory schedule classes, their register formats, or retention periods. *Assumption:* a Schedule Class value exists with at least {OTC, prescription-only, scheduled-with-register, cold-chain-flag}; exact taxonomy deferred. **[Ch13, Ch23]**
- **OQ-2 — Return Window durations.** Windows are "before expiry" and "vary by company," but exact durations/terms per manufacturer are unspecified. *Assumption:* Return Window is a per-supplier/per-product value, not a global constant. **[Ch22]**
- **OQ-3 — Temperature Range specifics.** Cold-chain is central but exact ranges per product (e.g., 2-8 °C) are illustrative, not exhaustively specified. *Assumption:* Temperature Range is a per-Product specification. **[Ch2]**
- **OQ-4 — Ownership vs. staffing.** The research is a single owner-pharmacist's account; whether multiple pharmacists, assistants, or non-pharmacist staff participate (and their permitted roles) is not fully defined. *Assumption:* one accountable registered Pharmacist supervises; other hands may exist but dispensing accountability remains personal. **[Ch12, Ch16, Ch23]**
- **OQ-5 — Tax model.** Tax must be "captured" and reconcile with suppliers, but the specific tax structure is out of the research's depth (and out of this domain's core). *Deferred to a Generic subdomain.* **[Ch7, Ch16]**
- **OQ-6 — Customer vs. Patient identity resolution.** How a proxy Customer is linked to the true Patient (and whether it is linked at all) is frequently unresolved in reality; the domain must tolerate the link being absent. *Assumption:* the Patient link on a Sale is optional and often partial. **[Ch4, Ch15, Ch18]**
- **OQ-7 — Inter-shop borrowing accounting.** Borrowing stock from peer pharmacies is real but its exact reconciliation/traceability treatment is not detailed. *Assumption:* borrowed movements must remain traceable; precise treatment deferred. **[Ch19]**
- **OQ-8 — Scheme structures.** Schemes appear as quantity-for-free-goods and rate offers; the full space of scheme types is not exhaustively enumerated. *Assumption:* Scheme covers at least {quantity→free-goods, rate discount}; others deferred. **[Ch21]**
- **OQ-9 — Loose/cut-unit handling.** The research states identity is severed; it does not define how (or whether) such dispenses are made lawfully traceable. *Recorded as an unresolved tension, not resolved here.* **[Ch4, Ch8]**
- **OQ-10 — Single establishment.** The research is a single-shop account; this specification models one Pharmacy and does not address multi-branch operation. *Assumption:* one establishment; multi-branch deferred. **[Ch1]**
- **OQ-11 — Prescription Item granularity.** A Prescription's contents are modelled as "items"; elevating a distinct **Prescription Item** concept (parallel to Sale Line / Invoice Line) is deferred to avoid added complexity until a consuming need is confirmed. **[Ch13]**
- **OQ-12 — Peer Pharmacy actor.** Inter-shop borrowing (POL-8) implies a peer-pharmacy actor and a reciprocal stock movement; modelling it as a distinct actor/relationship is deferred to avoid added complexity. **[Ch19]**

### 10.3 Copy-edit note
- None outstanding.

---

*End of specification. This document defines the RxPharma business domain only — its language, strategic classification, entities, value objects, aggregates, relationships, invariants, domain services, and bounded contexts. It deliberately contains no interface, workflow, event model, architecture, data design, or solution. Every substantive claim is traceable to the cited research; where research is silent, it is recorded in §10.*
