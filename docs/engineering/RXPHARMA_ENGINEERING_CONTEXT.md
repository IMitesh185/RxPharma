# RxPharma Engineering Context

**Authority:** This is the repository's engineering index for future AI-assisted work.

**Verified snapshot:** 2026-12-02, against the current working tree.

**Roadmap status:** Stage 1 and Stage 2 are complete. The next stage is Stage 3 - Pharmacist Intent
Catalogue, only when explicitly requested.

**Runtime root:** `app/`

**Required status labels:** **Implemented.**, **Partially implemented.**, **Missing.**, **Unknown / not verified.**

> The working tree contained many pre-existing modified and untracked application files when this
> investigation began. This document describes that working tree, not only the last Git commit.
> Existing shop database contents were not inspected; architecture and behavior were verified from
> source, manifests, and tests.

## 1. Project overview

RxPharma is an offline-first Indian retail-pharmacy application. Its executable application is split
into:

1. An Electron desktop shell that owns process lifecycle, native printing, and desktop permissions.
2. A React/TypeScript renderer that presents pharmacy workflows.
3. A local Python/FastAPI backend that owns all business decisions.
4. A local SQLite database whose append-only event store is the authoritative business record.
5. An optional Android companion used for pairing, prescription photos, and push-to-talk transcript
   relay.

The current application is already a broad pharmacy operating system. The proposed intelligence
layer must expose these existing capabilities through ordinary language; it must not replace or
duplicate them.

### Intelligence-roadmap constraints

These are requirements for future work, not claims about completed implementation:

- Target deployment: Windows desktop with 4 GB RAM and intermittent internet.
- Development hardware is not representative deployment hardware.
- Text and voice must converge on one approved intent/capability pipeline.
- Existing backend services and the existing database remain authoritative.
- An LLM, if later configured, may interpret language only. It must not issue SQL, calculate
  financial values, or call unrestricted operations.
- Core application operation must not require AI, internet access, or a model download.
- Audio or customer information must not be sent to cloud services silently.
- Do not add autonomous agents, fine-tuning, a separate AI database, RAG infrastructure, or broad
  application migrations.
- CCTV, facial recognition, ambient surveillance, delivery-partner intelligence, predictive
  analytics, and replacement POS functionality are outside the intelligence scope.
- Do not claim 4 GB performance validation until representative hardware is available.

### Repository boundaries

- `app/` is the verified runtime implementation.
- Root-level product, domain, design, workflow, and historical analysis folders are supporting
  material, not runtime authority.
- `VOICE_REBUILD_PLAN.md` is a historical progress/decision log. It contains superseded statements
  and is not the current architecture index.
- Root folders such as `RxPharma App/`, `RxPharma App V2/`, screen exports, and ZIP files were not
  treated as runtime sources.

## 2. Verified technology stack

| Layer | Verified technology | Evidence | Status |
|---|---|---|---|
| Desktop | Electron `43.7.9`, CommonJS main/preload, electron-builder/NSIS | `app/desktop/package.json` | **Implemented.** |
| Frontend | React `18.3`, TypeScript `5.6`, Vite `5.4`, lucide-react, qrcode | `app/frontend/package.json` | **Implemented.** |
| Backend | Python `>=3.12`, FastAPI, Uvicorn, Pydantic 2, SQLAlchemy 2 | `app/backend/pyproject.toml`, `requirements.txt` | **Implemented.** |
| Database | SQLite through SQLAlchemy, WAL, event store plus projections | `kernel/db.py`, `kernel/event_store.py` | **Implemented.** |
| Bill import | PDF, CSV, XLS/XLSX readers; optional RapidOCR for image-only PDFs | backend requirements and `contexts/mailbox/` | **Implemented.** for text/tabular files; **Partially implemented.** for scanned PDFs because OCR is optional |
| Desktop packaging | Bundled Python `3.12.8`, staged backend and built frontend, x64 per-user NSIS | `app/desktop/scripts/stage.cjs`, `package.json` | **Implemented.** in source; clean-machine installation is **Unknown / not verified.** in this investigation |
| Android companion | Kotlin, Jetpack Compose, API 26 minimum/API 37 target, CameraX, WorkManager, ZXing, OkHttp | `app/android/app/build.gradle.kts` | **Implemented.** in source |
| AI/LLM | No LLM SDK, model runtime, vector database, or RAG dependency found | manifests and runtime composition root | **Missing.** by design at Stage 1 |

## 3. Application architecture

### 3.1 Process and startup sequence

1. Electron starts from `app/desktop/main.js`.
2. It chooses port `8765` unless `RXPHARMA_PORT` overrides it.
3. In development it runs `app/backend/.venv/Scripts/python.exe -m rxpharma.api.main`; a packaged
   build runs the bundled Python under `resources/python`.
4. Electron passes:
   - `RXPHARMA_DB=sqlite:///<data-dir>/rxpharma.db`
   - `RXPHARMA_BILLS_DIR=<data-dir>/bills_in`
   - the selected backend port.
5. Packaged data uses Electron's per-user `userData` directory. Development data defaults to
   `app/backend/`.
6. `rxpharma.api.main` imports the FastAPI application, whose composition root constructs the
   database, buses, projectors, domain contexts, adapters, device registry, and operational
   services.
7. Database startup performs `create_all`, additive missing-column migration, event-store trigger
   installation, incremental integrity verification, and stale-projection rebuilds.
8. Backend main starts background loops for printing, expiry, messages, mailbox fetch, and integrity;
   starts the optional bill reader; starts the optional LAN listener; then runs Uvicorn.
9. Electron polls `/health`, creates the window, restricts permissions, and loads `/app/`.
10. FastAPI serves `app/frontend/dist` at `/app` only when that build directory exists. Vite port
    `5173` is the separate frontend development path.

### 3.2 Request and business-execution flow

```text
React screen
  -> app/frontend/src/ipc.ts
  -> POST /command or POST /query on localhost FastAPI
  -> Pydantic Command/Query envelope
  -> CommandBus or QueryBus
  -> registered context handler
  -> aggregate fold and domain validation
  -> one SQLite transaction:
       append immutable events
       update writing context's projections
       store idempotent command result
  -> post-commit projections in other contexts
  -> optional live change notice
  -> typed DTO returned to React
```

Business writes do not originate in Electron or React. The frontend contains presentation and
interaction logic; business calculations are in backend handlers, aggregates, and queries.

### 3.3 CQRS and event sourcing

- `CommandBus` serializes SQLite writers with an in-process re-entrant lock.
- A command correlation ID is an idempotency key stored in `sys_command_log`.
- A command retries aggregate conflicts and transient SQLite lock conflicts.
- Handlers load aggregate streams, decide, and emit `NewEvent` objects.
- Events and the writing context's projections commit atomically.
- Other contexts react after commit through `ProjectionRegistry`.
- Query handlers read projections or reconstruct results from events and return an `asOfHlc`
  watermark.
- Server-sent events at `/events` notify clients to refetch; they are change notices, not business
  state.

### 3.4 Runtime trust boundaries

- Loopback requests are trusted as local desktop traffic and do not require login.
- Network access is disabled by default.
- When enabled, a second HTTPS listener uses a generated certificate and optional mDNS discovery.
- Remote station users authenticate with a shop passcode and an in-memory bearer token.
- Paired devices use hashed device keys and scopes. Scanner-scope devices are restricted to an
  allowlist.
- Pairing must start from a shop PC; pairing codes are one-use and short-lived.
- Electron grants only audio media permission and only to the local RxPharma origin.

## 4. Frontend structure

### 4.1 Entry, navigation, and data access

- `app/frontend/src/main.tsx` mounts React.
- `app/frontend/src/App.tsx` implements hash-based routing.
- `app/frontend/src/shell/Shell.tsx` owns the rail, operator/owner presence, notifications, and
  route navigation.
- `app/frontend/src/ipc.ts` is the shared HTTP/SSE client. Business screens use `sendCommand` and
  `runQuery`; direct backend calls are limited to operational endpoints such as mailbox, devices,
  printing, station state, prescriptions, and live events.
- Screens primarily use local React state and periodic refetches. Selected workflows also subscribe
  to SSE change notices.

### 4.2 Screen registry

| Route or subflow | Main file | Backend capabilities | Status |
|---|---|---|---|
| Dashboard | `screens/Dashboard.tsx` | day book, payables, suggestions, deliveries, customer requests, receivables | **Implemented.** |
| Sales counter | `screens/Counter.tsx` | sales, customer lookup/history, inventory, prescriptions, Udhaar, customer requests | **Implemented.** |
| Saved bills | `screens/Bills.tsx`, `components/BillPrintDialog.tsx` | saved bills, print history, reprint | **Implemented.** |
| Receiving | `screens/Receiving.tsx`, `ImportInvoice.tsx`, `MailImport.tsx`, `BillCheck.tsx` | mailbox/import, receipts, line verification, discrepancies, stock acceptance | **Implemented.** |
| Buying | `screens/Buying.tsx` | recommendations, supplier comparison, customer requests, purchase orders | **Implemented.** |
| Distributors | `screens/Distributors.tsx` | supplier directory, invoices, payables, bill settlement, credit notes | **Implemented.** |
| Customers | `screens/Customers.tsx` | customer master, household, repeat review, balances | **Implemented.** |
| Udhaar | `screens/Udhar.tsx` | receivables, repayments, reminders, write-off, owner review | **Implemented.** |
| Inventory trail/returns/compliance | `screens/Trail.tsx`, `Returns.tsx`, `Compliance.tsx` | evidence, returns, expiry, recall, registers | **Implemented.** |
| Delivery | `screens/Delivery.tsx` | delivery lifecycle and customer requests | **Implemented.** |
| Doctors/reports/settings | `screens/Doctors.tsx`, `Reports.tsx`, `Settings.tsx` | doctor master, reports, printing/shop/network settings | **Implemented.** |
| Day readiness | `screens/Day.tsx` | readiness and close/open summaries | **Implemented.** but not present in the current main rail |

`BillCheck`, `ImportInvoice`, and `MailImport` are receiving subflows rather than top-level rail
routes.

## 5. Backend structure

### 5.1 Composition root

`app/backend/rxpharma/api/__init__.py` is the composition root. It creates and wires:

- `Database`, `EventStore`, `CommandBus`, `QueryBus`, `ProjectionRegistry`.
- Clock, ID generation, integrity guard, latency tracker, and change feed.
- Domain contexts: admin, receiving, inventory, ledger, search, doctors, customer, compliance,
  billing, printing, notifications, procurement, payments, messaging, delivery, mailbox,
  reporting, prescriptions, and voice.
- Print, message, expiry, mailbox, OCR/reader, station, LAN, device, token, and voice-inbox
  services.

### 5.2 Domain ownership

| Context | Owns | Important outputs |
|---|---|---|
| Billing | Sale aggregate, pricing, settlement, saved bills | `SaleSettled`, `StockDecremented`, optional `UdharExtended` |
| Customer | Customer identity, household, receivables, credit review | customer search/list/history and authoritative Udhaar views |
| Receiving | Purchase invoice, goods receipt, line verification, discrepancy | `BatchLotReceived`, `BatchMarkedSaleable`, `GoodsAccepted` |
| Inventory | Product, batch-lot identity, physical holding and availability | FEFO batch reads, on-hand, expiry, recall, return |
| Procurement | Distributor master, purchase orders, customer requests, schemes | pending/incoming/arrived orders and buying suggestions |
| Payments | Supplier gross, credit notes, payments, per-bill status | true-net and due balances |
| Ledger/Search | Cross-workflow evidence and read/search projections | provenance, name resolution, movement history |
| Printing/Messaging | Offline outboxes and settings | print output/history and queued message jobs |
| Compliance/Reporting | Day state, statutory register, reports | readiness, day book, GST, sales and account reports |
| Prescriptions/Doctors/Delivery | Supporting pharmacy workflows | prescription ledger, doctor master, delivery state |
| Voice | Spoken-request outcome measurements | correction/not-found metrics; no audio |

### 5.3 Background work

| Worker | Trigger/interval | Behavior | Status |
|---|---|---|---|
| Print drain | 0.5 s | Drains print outbox through `FilePrinter` | **Partially implemented.**; file adapter is a stand-in |
| Expiry sweep | 60 s | Marks saleable lots short-dated/expired idempotently | **Implemented.** |
| Message drain | 1 s | Drains queued jobs through `FileCourier` | **Partially implemented.**; no real WhatsApp adapter |
| Mail fetch | 30 s | Fetches approved-sender bill attachments over read-only IMAP | **Implemented.** when configured |
| Integrity sweep | first after 15 min, then daily | Rechecks event log, waits while counter is busy, fails writes closed | **Implemented.** |
| OCR reader | separate process when available | Reads scanned bills; disabled when package/resources are unavailable | **Partially implemented.** and optional |
| LAN listener | configuration-driven | Separate HTTPS Uvicorn listener plus best-effort mDNS | **Implemented.** |

## 6. Database and data ownership

### 6.1 Connection and durability

`kernel/db.py` applies these settings to every SQLite connection:

- `journal_mode=WAL`
- `synchronous=NORMAL`
- `foreign_keys=ON`
- `busy_timeout=5000`

One command is one SQLAlchemy unit-of-work transaction.

### 6.2 Authoritative record

`sys_event_store` is the authoritative business-fact log. Each row contains aggregate type/id,
sequence, event type, canonical JSON payload, hybrid logical clock, wall time, correlation,
causation, actor, device, schema version, and SHA-256 checksum.

Storage-level triggers reject update and delete operations on the event table. Aggregate sequence is
unique, and integrity verification fails writes closed after a checksum mismatch.

### 6.3 Projections and operational state

- Domain read models are rebuildable projections with checkpoints and projector versions.
- `sys_command_log` stores idempotent command results.
- Operational state that is intentionally not event-sourced includes shop passcode hash, live device
  registry/key hashes, network enablement, station links, and sealed mailbox credentials.
- The bill-number sequence is transactional mutable state; saved bill documents are projected from
  `SaleSettled`.
- Credentials and raw secrets are intentionally absent from events.

### 6.4 Migration strategy

- Startup calls SQLAlchemy `create_all`.
- `Database.add_missing_columns` adds model columns absent from an existing table.
- Missing non-null columns receive a simple default.
- Existing columns are never dropped, renamed, or type-changed.
- No Alembic or numbered schema migration framework was found.

This is adequate for additive evolution only. Any future non-additive schema change needs an
explicit migration design rather than extending `add_missing_columns`.

### 6.5 Table registry

| Ownership group | Tables |
|---|---|
| Kernel/system | `sys_event_store`, `sys_command_log`, `sys_projection_checkpoints`, `sys_integrity_checkpoint`, `sys_access`, `sys_devices`, `sys_network`, `sys_station_links` |
| Admin | `adm_ping`, `adm_shop_state`, `adm_cctv_refs` |
| Billing/printing | `bil_sales`, `bil_sale_lines`, `bil_number_sequence`, `bil_saved_bills`, `prn_print_jobs`, `prn_output_requests`, `prn_settings` |
| Customer | `cust_udhar`, `cust_household_members`, `cust_credit_reviews` |
| Receiving | `rcv_purchase_invoices`, `rcv_invoice_lines`, `rcv_goods_receipts`, `rcv_discrepancies`, `rcv_discrepancy_outcomes`, `rcv_line_amendments` |
| Inventory/search/ledger | `inv_products`, `inv_batchlots`, `inv_holdings`, `inv_cold_state`, `inv_cold_readings`, `inv_heard_names`, `inv_recalls`, `inv_recall_exposure`, `inv_returns`, `srch_med`, `srch_batch`, `srch_batch_buyer`, `ldg_purchase_lines`, `ldg_movements`, `ldg_name_aliases` |
| Procurement/payments | `proc_distributors`, `proc_purchase_orders`, `proc_schemes`, `proc_customer_orders`, `proc_recommendations`, `pay_distributors`, `pay_credit_notes`, `pay_payments`, `pay_bill_status` |
| Other domain/operations | `cmp_cash_reconciliations`, `cmp_readiness_receipts`, `cmp_licences`, `cmp_inspections`, `cmp_scheduled_register`, `doc_doctors`, `dlv_deliveries`, `rx_prescriptions`, `rx_records`, `rx_items`, `rx_fills`, `msg_outbox`, `mail_config`, `mail_inbound`, `mail_column_maps`, `vc_outcomes` |

The only SQLAlchemy `ForeignKey` found in the domain models is
`inv_batchlots.source_invoice_id -> rcv_purchase_invoices.invoice_id`. Most other relationships use
logical identifiers and event payloads, enforced by handlers and workflow guards rather than
database foreign keys.

### 6.6 Core financial and quantity rules

- Money is integer paise.
- Stock is stored in base units; receiving converts billed packs to base units once using product
  pack size.
- A billing line uses per-pack MRP and calculates paise as
  `round(base_quantity * pack_price / pack_size)`.
- Item discount, bill discount, round-off, and adjustment are calculated centrally in Billing.
- A settlement appends the sale, stock decrements, register closure when required, and Udhaar charge
  when applicable in one transaction.
- Udhaar balance is charges minus repayments and write-offs. Ageing and household repayment
  allocation consume oldest charges first.
- Supplier gross increases from the full accepted invoice amount. Only applied credit notes reduce
  true-net; recorded payments reduce due.

## 7. Existing business capabilities

| Capability | Verified implementation | Status |
|---|---|---|
| Customer master and lookup | Primary customers and household members; substring name/phone search; exact normalized-name resolution during settlement | **Implemented.** |
| Customer outstanding Udhaar | Event-derived running balance, ageing buckets, household/member views, repayments, write-off, reminders, review queue | **Implemented.** |
| Customer purchase history | Searches settled sale facts by customer/household, bill, product, molecule, manufacturer, doctor, date, and clues | **Implemented.** |
| Billing and transactions | Draft/park/resume/void/settle, batch selection, discounts, round-off, adjustment, saved bill, return flow | **Implemented.** |
| Inventory availability | Product resolution, saleable batches, FEFO default, on-hand, reservations, incoming POs, open requests, substitutes | **Implemented.** |
| Receiving | Invoice import, product binding, receipt, human verification, discrepancy, credit-note expectation, stock acceptance | **Implemented.** |
| Purchase orders | Draft/place/place-now, incoming and placed views, supplier comparison and deterministic recommendation logic | **Implemented.** with a coarse fulfilment limitation |
| Customer requested orders | Open, ordered, arrived/reserved, collected/cancelled; arrival notification and sale closure | **Implemented.** |
| Distributor payables | Accepted invoice gross, bill-level paid/unpaid, cheque reversal penalty, credit notes, statement variance, due dates | **Implemented.** |
| Printing | Saved documents, previews, Electron native print bridge, print history/outbox | **Implemented.** for Electron native printing; backend `FilePrinter` remains a stand-in |
| Mailbox bill intake | Approved-sender read-only IMAP, DPAPI-sealed app password, manual drop-zone fallback | **Implemented.** when configured |
| WhatsApp messaging | Offline queue and privacy/consent rules | **Partially implemented.**; current adapter writes local text files |
| Voice medicine requests | Push-to-talk transcript, deterministic parsing, explicit confirmation, correction metrics | **Partially implemented.** |
| General natural-language intelligence | No shared intent registry, entity-resolution orchestration, conversation context, or optional LLM adapter | **Missing.** |

## 8. Important workflow execution paths

### 8.1 Customer identification and lookup

**Frontend:** `Counter.tsx` or `Customers.tsx`

**Call:** `customer.searchWithHousehold { q }`

**Backend path:**

1. `CustomerSearchHouseholdQuery` reads `cust_udhar` and `cust_household_members`.
2. It matches lowercase substrings in primary/member name or phone.
3. It enriches results with doctor, balance, ageing, account policy, and matched member.
4. It returns up to 25 results; multiple matches remain multiple results.

**Important rule:** The backend does not guess between same-name customers. The future intelligence
layer must preserve the candidate set and request clarification.

**Gap:** No capability currently accepts an arbitrary natural-language question and orchestrates
lookup plus answer generation.

### 8.2 Outstanding balance / Udhaar

**Write path from a sale:**

1. `sale.settle` folds the sale and validates status, lines, MRP, scheduled-register requirements,
   customer/household permission, and owner approval policy.
2. Billing calculates the authoritative total.
3. One command transaction appends `SaleSettled`, `StockDecremented` events, optional register
   closure, and `UdharExtended`.
4. `CustomerProjector` stores the event-carried authoritative balance in `cust_udhar`.

**Other writes:** `udhar.extend`, `udhar.settle`, and `udhar.markBadDebt`.

**Reads:**

- `customer.get { id }` returns one customer's balance.
- `customer.getReceivables` returns only positive balances with FIFO ageing.
- `customer.getFamilyDetails` returns household total and per-member reconstructed balances.

**Future intelligence use:** Resolve one unambiguous customer ID first, then call an approved query.
Do not recalculate the balance in the intelligence layer.

### 8.3 Customer purchase history

**Frontend:** Sales customer/history panels and Customers repeat-order review.

**Call:** `customer.searchPurchaseHistory { customerId?, memberName?, q? }`

**Backend path:**

1. Builds product and batch-to-product lookup data.
2. Scans immutable `SaleSettled` events newest first.
3. Applies customer/household/member filtering.
4. Enriches line facts with product, bill, prescriber, return, and current-stock information.
5. Returns at most 40 candidates for pharmacist verification.

`customer.getRepeatPreviews` separately creates reviewable repeat-purchase references. It does not
auto-place an order.

### 8.4 Billing and transaction settlement

**Frontend:** `Counter.tsx`

**Commands:** `sale.start`, line and pricing commands, `sale.setCustomer`, then `sale.settle`.

**Backend path:**

1. Sale aggregate folds its event stream.
2. Product and batch queries validate identity, saleability, expiry, and pack conversion.
3. Billing pricing computes line totals and discounts.
4. Settlement writes the four related knots atomically: bill, stock, statutory register when
   applicable, and customer Udhaar when selected.
5. Cross-context projectors update inventory, customer, saved bill, print, reporting, search,
   compliance, prescriptions, and request state.

### 8.5 Order lifecycle and pending orders

**Purchase order path:**

1. `order.getSuggestions` composes inventory, recent sales, customer demand, incoming orders,
   supplier history, schemes, and minimum-order rules.
2. Pharmacist chooses quantities and supplier.
3. `order.placeNow` appends draft and placed facts in one command.
4. `order.getPlaced` and `order.getIncoming` expose pending POs.
5. A later `GoodsAccepted` marks the oldest placed PO for that distributor `received`.

**Customer request path:**

1. `custorder.place` records an open customer or shortbook request.
2. Buying may close it with outcome `ordered`.
3. Receiving acceptance matches awaiting requests to newly accepted batches and emits
   `CustomerOrderArrived`, reserving stock and optionally queueing a notice.
4. A matching settled sale closes open/ordered/arrived requests as `collected`.

**Limitation:** Purchase-order fulfilment is distributor-level and closes the oldest placed PO for
that distributor; it does not reconcile accepted invoice lines to a specific PO line by line.

### 8.6 Inventory availability

**Frontend:** deterministic Counter command `check <medicine>` and stock/buying views.

**Call:** `inventory.checkAvailability { medId? | q? }`

**Backend path:**

1. Resolve a product deterministically; ambiguous results remain candidates.
2. Read batch-lot plus holding projections.
3. Sum positive saleable on-hand.
4. Subtract arrived customer reservations to produce usable on-hand.
5. Add placed PO lines as incoming units.
6. Add open/ordered customer requests.
7. Offer exact-molecule/strength/form in-stock substitutes only when usable stock is empty.

FEFO selects the earliest-expiry positive lot by default. The counter may explicitly choose another
batch. A sale can take stock negative; the sale remains valid and `inventory.getCountFlags` requests
a physical count.

### 8.7 Receiving to stock and supplier payable

1. `receiving.importInvoice` records immutable invoice details and attempts deterministic product
   binding.
2. A pharmacist opens a receipt and verifies every line; zero quantity is the explicit shortfall
   representation.
3. `receiving.acceptGoods` refuses unchecked, stale, recounted, pending-scan, or unbound lines.
4. It emits one batch lot per actual batch, converts packs to base units, marks checked goods
   saleable, records customer arrivals, and emits `GoodsAccepted`.
5. Inventory projections create stock and preserve source invoice provenance.
6. Payments projection adds the full billed amount to distributor gross.
7. Expected credit notes remain pending and do not reduce payable until received and applied.

### 8.8 Distributor/supplier payables

**Frontend:** `Dashboard.tsx` and `Distributors.tsx`

**Reads:** `payments.getDue`, `distributor.getDirectory`, `distributor.getAccount`.

**Backend path:**

1. Payments folds `GoodsAccepted`, credit-note, payment, return, and bill-status events.
2. `payments.getDue` returns event-derived gross, applied credit, paid, true-net, due, and pending
   claims.
3. Distributor queries compose Payments with accepted Receiving invoices and distributor terms.
4. Bill due dates are derived from invoice date plus parsed credit days.
5. `payments.settleBills` marks explicitly selected accepted bills paid; it does not force FIFO.
6. `payments.reopenBill` reverses a paid bill and can accrue a penalty.

## 9. Existing voice-related functionality

Detailed Stage 2 findings, candidate trade-offs, and source references are maintained in
[VOICE_CAPTURE_ARCHITECTURE.md](../intelligence/VOICE_CAPTURE_ARCHITECTURE.md).

### 9.1 Desktop voice

- `useSpeech.ts` uses Chromium's `SpeechRecognition`/`webkitSpeechRecognition`.
- Interaction is push-to-talk, not continuous listening.
- A pointer hold, F9 hold, or focused-window headset media button starts/stops one utterance.
- Electron grants only microphone permission to the RxPharma backend origin.
- The browser recognition service owns microphone capture and endpointing; RxPharma receives text
  and does not receive a `MediaStream` or PCM frames.
- A missing or unusable recognition engine hides the microphone; text input remains operational.
- The code does not record or retain raw audio.
- Although the hook defines Hindi, Marathi, and English tags, current desktop components expose no
  selector and always initialize recognition as `en-IN`.
- Route unmount aborts recognition and removes listeners. Window blur only releases the headset
  shortcut; it does not stop recognition. Minimize/background behavior is not handled.
- Desktop recognition is not guaranteed offline. The actual speech service used by Electron/Windows
  and whether it sends audio to a provider are **Unknown / not verified.**

### 9.2 Android voice relay

- Android uses `SpeechRecognizer` with Hindi, Marathi, and English selections.
- It asks the service to prefer an offline pack but explicitly handles network-required failure.
- It sends the best transcript and up to five alternate transcripts to `/voice/heard`.
- The backend holds transcript-only items in memory for at most two minutes and allows one take.
- The PC receives a live notice, calls `/voice/next`, and presents the same confirmation UI.
- The phone UI discloses that the phone's speech service may use the internet.

### 9.3 Shared interpretation and safeguards

- Spoken and typed medicine requests both call `inventory.interpretSpoken`.
- Typed exact matches may proceed directly; spoken input always displays "heard -> understood" and
  waits for confirmation.
- Ambiguous product or batch matches remain choices; no match is not invented.
- Spoken outcomes are stored in `vc_outcomes` for correction/not-found/time metrics; no audio or
  customer record is stored there.
- Counter also contains a small deterministic command parser for:
  - showing current total,
  - removing the last line,
  - cancelling a draft,
  - showing batch choices,
  - changing quantity,
  - checking medicine availability.

### 9.4 Voice gaps

| Requirement | Current status |
|---|---|
| App-controlled default Windows microphone | Browser speech API requests microphone access, but provider-owned capture is not application-managed capture: **Missing.** |
| Wake word | **Missing.** |
| Voice activity detection | **Missing.** |
| Explicit conversation mode | **Missing.** |
| Guaranteed offline desktop STT | **Missing.** |
| Hindi/Marathi desktop selection | Tags exist but no current selector/caller uses them: **Missing.** |
| Blur/minimize/device-change lifecycle | Blur releases only the headset shortcut; no minimize or device-change policy exists: **Partially implemented.** |
| General shared pharmacist intent pipeline | **Missing.** |
| Text fallback | **Implemented.** |
| Ephemeral raw audio | No application audio persistence found: **Implemented.**; provider-side handling is **Unknown / not verified.** |

## 10. API and service registry

### 10.1 HTTP endpoints

| Area | Endpoints | Purpose |
|---|---|---|
| Core | `GET /health`, `POST /command`, `POST /query` | health/version handshake and CQRS boundary |
| Access | `POST /auth/login`, `POST /auth/logout` | remote station passcode sessions |
| Frontend | `/app/*` | built React static application |
| Live changes | `GET /events` | SSE/long-poll change notices |
| Printing | `POST /printing/preview`, `GET /printing/output/{job_id}` | render and retrieve print output |
| Mailbox | `POST /mailbox/fetch`, `POST /mailbox/bring-in/{fetch_id}`, `GET/POST /mailbox/columns/{fetch_id}` | operational bill intake |
| LAN/devices | `GET/POST /network`, `POST /network/firewall`, `POST /devices/pairing`, `POST /pair`, `GET /me`, `GET /devices`, `POST /devices/{id}/revoke` | network enablement and device trust |
| Station | `PUT /station/{station}/state`, `GET /stations`, `GET /station/current` | bind phone activity to the current PC workflow |
| Voice | `POST /voice/heard`, `GET /voice/next` | transcript-only phone relay |
| Prescriptions | `POST /prescriptions`, `GET /prescriptions/{id}/photo` | paired-phone photo attachment and local retrieval |

### 10.2 Important command/query capabilities

| Context | Commands | Queries |
|---|---|---|
| Customer/Udhaar | `customer.upsert`, household member commands, `udhar.extend`, `udhar.settle`, `udhar.markBadDebt`, `udhar.remind`, approval/review commands | `customer.get`, `customer.list`, `customer.searchWithHousehold`, `customer.searchPurchaseHistory`, `customer.getReceivables`, `customer.getFamilyDetails`, `customer.getRepeatPreviews`, `udhar.getReviewQueue` |
| Billing | `sale.start`, line/discount/batch/customer commands, `sale.park`, `sale.resume`, `sale.void`, `sale.settle`, return commands | `sale.getActive`, `sale.getParked`, `sale.getSale`, `sale.getCounters`, returnability queries |
| Inventory | catalogue/place/label/adjust, expiry/recall/return commands | product/batch reads, FEFO, allocation, availability, low/expiry/count flags, spoken interpretation |
| Receiving | import/open/bind/verify/discrepancy/accept/amend commands | inbound, open receipts, receipt/invoice, discrepancies, supply history, suppliers |
| Procurement | distributor, purchase-order, scheme, customer-order, recommendation commands | incoming/placed orders, customer request states, distributor directory/account, suggestions, top-ups, suppliers |
| Payments | schedule/record, settle/reopen bills, receive/apply credit note, reconcile statement | due, true-net, credit notes, bill settlement state |
| Operations | shop state/backup, printing, mailbox, prescription, delivery, voice outcome commands | settings, notifications, reports, readiness, message jobs, voice metrics |

The exact executable registry is defined by each context's `register` function and assembled in
`api/__init__.py`. Future intelligence capabilities should wrap these names in an explicit approved
capability registry rather than exposing the buses directly to an LLM.

## 11. Important source-file registry

| Relative path | Purpose and relevant symbols | Data/dependencies and related workflow | Status |
|---|---|---|---|
| `docs/engineering/RXPHARMA_ENGINEERING_CONTEXT.md` | This master index | Must change with architecture/source/API/schema changes | **Implemented.** |
| `docs/intelligence/VOICE_CAPTURE_ARCHITECTURE.md` | Stage 2 source-verified desktop capture/STT assessment, lifecycle findings, candidate trade-offs, and incremental direction | Links Electron/frontend/backend voice sources and external platform documentation; no runtime data | **Implemented.** |
| `app/desktop/main.js` | Electron lifecycle, backend spawn, health wait, window, native print, permissions, headset button | Python backend, Electron session/window/printing; all desktop startup | **Implemented.** |
| `app/desktop/preload.js` | Narrow renderer bridges for backend URL, print, and voice toggle | Exposes no general Node API | **Implemented.** |
| `app/desktop/scripts/stage.cjs` | Stages pinned embedded Python, runtime backend, and frontend build | Internet needed while staging; excludes data/tests/OCR | **Implemented.** |
| `app/frontend/src/main.tsx` | React entry | `App`, global styles | **Implemented.** |
| `app/frontend/src/App.tsx` | Hash route selection and screen composition | All top-level screens | **Implemented.** |
| `app/frontend/src/shell/Shell.tsx` | Navigation, shop/operator state, notifications | admin and printing settings queries | **Implemented.** |
| `app/frontend/src/ipc.ts` | Shared command/query, operational HTTP, SSE client | FastAPI localhost boundary | **Implemented.** |
| `app/frontend/src/screens/Counter.tsx` | Primary selling workflow and limited deterministic voice commands | Billing, customer, inventory, prescription, request services | **Implemented.** |
| `app/frontend/src/screens/Customers.tsx` | Customer directory, household, repeat review | Customer/doctor/order/sale services | **Implemented.** |
| `app/frontend/src/screens/Udhar.tsx` | Receivables, repayment, reminder, write-off, reviews | Customer, messaging, Udhaar services | **Implemented.** |
| `app/frontend/src/screens/Receiving.tsx` and receiving subflows | Invoice/mail intake, verification, discrepancies, acceptance | Receiving, inventory, mailbox | **Implemented.** |
| `app/frontend/src/screens/Buying.tsx` | Buying recommendations, supplier selection, PO placement | Procurement, inventory, receiving, reports | **Implemented.** |
| `app/frontend/src/screens/Distributors.tsx` | Supplier bill/payable account management | Procurement, payments, receiving | **Implemented.** |
| `app/frontend/src/hooks/useSpeech.ts` | Desktop one-utterance Web Speech wrapper | Provider-owned capture/STT, browser recognition engine, and Electron audio permission; no raw application audio | **Partially implemented.** |
| `app/frontend/src/hooks/usePhoneVoice.ts` | Pulls paired-phone transcripts after SSE notice | `/voice/next`, `/events` | **Implemented.** |
| `app/frontend/src/components/RequestLine.tsx` | Shared typed/spoken medicine request confirmation | speech hooks, `inventory.interpretSpoken`, voice metrics | **Implemented.** for counter requests only |
| `app/backend/rxpharma/api/main.py` | Uvicorn entry and background thread startup | composition container, LAN, reader | **Implemented.** |
| `app/backend/rxpharma/api/__init__.py` | FastAPI composition root, middleware, core endpoints | all contexts, adapters, database | **Implemented.** |
| `app/backend/rxpharma/kernel/db.py` | Engine, WAL pragmas, transactions, additive migrations | SQLAlchemy/SQLite | **Implemented.** |
| `app/backend/rxpharma/kernel/event_store.py` | Append-only events, checksum, sequence conflict, immutable triggers | `sys_event_store` | **Implemented.** |
| `app/backend/rxpharma/kernel/buses.py` | Command/query dispatch, idempotency, single writer, retries | event store, projections, command log | **Implemented.** |
| `app/backend/rxpharma/kernel/projection.py` | In-transaction/cross-context projection and rebuild framework | event store and checkpoints | **Implemented.** |
| `app/backend/rxpharma/kernel/access.py` | Passcode hashing, tokens, lockout, local/remote detection | `sys_access`; remote auth | **Implemented.** |
| `app/backend/rxpharma/api/devices_api.py` | LAN enablement, pairing, listing, revocation | device registry, TLS/LAN, admin audit | **Implemented.** |
| `app/backend/rxpharma/contexts/billing/aggregate.py` | Pure sale fold | sale event stream | **Implemented.** |
| `app/backend/rxpharma/contexts/billing/handlers.py` | Pricing and sale command/query behavior | customer, inventory, prescriptions, procurement | **Implemented.** |
| `app/backend/rxpharma/contexts/customer/projectors.py` | Customer read models, search, repeat and history queries | customer projections plus sale events | **Implemented.** |
| `app/backend/rxpharma/contexts/customer/udhar.py` | Udhaar folds, ageing, commands, receivable/family queries | customer and customer_udhar streams | **Implemented.** |
| `app/backend/rxpharma/contexts/receiving/handlers.py` | Invoice/receipt/discrepancy/accept boundary | inventory, ledger, procurement, payments | **Implemented.** |
| `app/backend/rxpharma/contexts/inventory/handlers.py` | Product/batch/availability/expiry queries and commands | inventory projections, procurement, receiving | **Implemented.** |
| `app/backend/rxpharma/contexts/procurement/__init__.py` | Distributor, PO, customer request, schemes, buying recommendations | receiving, inventory, reporting, payments | **Implemented.** |
| `app/backend/rxpharma/contexts/payments/__init__.py` | Supplier ledger, bill settlement and credit-note state | `GoodsAccepted` and payment events | **Implemented.** |
| `app/backend/rxpharma/contexts/mailbox/` | IMAP, DPAPI, parsing, column mapping, optional OCR worker | approved senders and local bill drop-zone | **Implemented.** with optional OCR |
| `app/backend/rxpharma/contexts/printing/` | settings, rendering, print requests/outboxes | Electron bridge plus file adapter | **Partially implemented.** at adapter layer |
| `app/backend/rxpharma/contexts/messaging/__init__.py` | consent-aware offline message outbox | local file courier | **Partially implemented.** |
| `app/backend/rxpharma/api/voice_api.py` | Validates and relays paired-phone transcripts | in-memory `VoiceInbox` | **Implemented.** |
| `app/backend/rxpharma/contexts/voice/__init__.py` | Records transcript outcome metrics | `vc_outcomes`; no audio | **Implemented.** |
| `app/android/app/src/main/java/com/rxpharma/scanner/` | Android pairing, station, prescription, and voice companion | Android speech/camera/network APIs | **Implemented.** in source |
| `app/backend/tests/` | Backend domain, API, event, concurrency, workflow tests | pytest | **Implemented.** |
| `app/frontend/tests/` | Component and Playwright layout tests | Node test runner, Testing Library, Playwright | **Implemented.** |
| `app/desktop/tests/` | Runtime, voice permission, print and installer tests | Node test runner | **Implemented.** |
| `app/android/app/src/test/` | Android JVM tests for shop API/outbox/station/voice | Gradle/JUnit | **Implemented.** |

## 12. Dependencies, configuration, deployment, and tests

### 12.1 Required runtime dependencies

- Backend default dependencies are in `app/backend/requirements.txt`.
- Scanned-PDF OCR is isolated in `requirements-ocr.txt` and is not staged into the default
  installer.
- No application-managed capture, wake-word, VAD, or local-STT dependency is currently present.
  Stage 2 evaluated candidates but approved and installed none; see
  `docs/intelligence/VOICE_CAPTURE_ARCHITECTURE.md`.
- Frontend and desktop dependencies are separate npm projects.
- The desktop installer stages runtime dependencies and removes pip/setuptools/wheel.
- No dependency installation was performed during this investigation.

### 12.2 Environment configuration

| Variable | Purpose/default |
|---|---|
| `RXPHARMA_DB` | SQLite URL; defaults to `sqlite:///rxpharma.db` |
| `RXPHARMA_PORT` | loopback API port, default `8765` |
| `RXPHARMA_HOST` | loopback host, default `127.0.0.1`; non-local binding requires TLS |
| `RXPHARMA_TLS_CERT`, `RXPHARMA_TLS_KEY`, `RXPHARMA_TLS_DIR` | TLS configuration |
| `RXPHARMA_LAN_PORT`, `RXPHARMA_MDNS` | optional LAN listener/discovery |
| `RXPHARMA_BILLS_DIR` | bill drop-zone |
| `RXPHARMA_PRINT_DIR`, `RXPHARMA_MSG_DIR`, `RXPHARMA_RX_DIR` | local output/prescription directories |
| `RXPHARMA_READER` | `auto`, `worker`, `local`, or `off` |
| `RXPHARMA_READER_MIN_RAM_GB`, `RXPHARMA_READER_MIN_FREE_MB` | reader admission thresholds, not application performance claims |
| `RXPHARMA_NODE` | HLC node identifier |
| `RXPHARMA_PYTHON` | development/diagnostic override for backend Python |

### 12.3 External integration status

| Integration | Status |
|---|---|
| SQLite local database | **Implemented.** |
| Electron native printer | **Implemented.** |
| Backend device printer adapter | **Partially implemented.** (`FilePrinter`) |
| WhatsApp courier | **Partially implemented.** (`FileCourier`, no cloud API) |
| Read-only IMAP bill intake | **Implemented.** when configured |
| Windows DPAPI for mailbox/TLS secrets | **Implemented.** on Windows |
| LAN HTTPS, certificate pinning, pairing, mDNS | **Implemented.** |
| Optional RapidOCR scanned-bill reader | **Partially implemented.** and not in default install |
| Application-managed desktop microphone capture | **Missing.** |
| Local wake-word, VAD, and STT engines | **Missing.**; no dependency or model selected |
| LLM/AI service | **Missing.** |

### 12.4 Test locations and repository-defined commands

| Layer | Location | Defined command |
|---|---|---|
| Backend | `app/backend/tests/` | from `app/backend`: `python -m pytest` |
| Frontend components | `app/frontend/tests/*.test.tsx` | from `app/frontend`: `npm test` |
| Frontend types/build | `app/frontend/` | `npm run typecheck`, `npm run build` |
| Frontend layout | `app/frontend/tests/layout.spec.ts` | `npm run test:layout` |
| Desktop | `app/desktop/tests/` | from `app/desktop`: `npm test` |
| Android | `app/android/app/src/test/` | from `app/android`: `gradlew.bat :app:testDebugUnitTest` |

The current working tree also contains untracked backend acceptance tests
`test_phase1_intelligence.py` and `test_pharmacy_workflows_e2e.py`; they exercise current business
capabilities but are not an implemented natural-language intelligence layer.

No application tests or deployment benchmarks were run for this documentation-only Stage 1 task.

## 13. Known limitations and unresolved questions

1. **No general intelligence layer:** There is no approved intent registry, structured intent DTO,
   language/entity orchestrator, short-lived conversational context, or AI adapter.
2. **No direct "name -> Udhaar answer" capability:** The required result is available by composing
   customer lookup with authoritative customer queries, but that orchestration does not yet exist.
3. **Desktop speech and capture uncertainty:** Electron Web Speech availability, offline behavior,
   and provider privacy behavior are not guaranteed or centrally configured. The provider owns
   capture; application-managed raw audio is absent. Window blur does not stop recognition, and
   minimize/device-change behavior is unverified. See
   `docs/intelligence/VOICE_CAPTURE_ARCHITECTURE.md`.
4. **No wake word/VAD/conversation mode:** Existing voice is explicit push-to-talk. Stage 2
   identified candidate categories but did not select or install an engine.
5. **Voice scope and language are narrow:** The shared typed/spoken parser primarily serves medicine
   requests at the counter, plus a few hard-coded English commands. Desktop recognition currently
   initializes as `en-IN`; Hindi, Marathi, and Hinglish desktop behavior is unverified.
6. **Messaging adapter is not WhatsApp:** Messages are currently written to local files.
7. **Backend print adapter is a file stand-in:** Electron native printing is separate and functional,
   but the backend HAL adapter is not a real device adapter.
8. **PO receipt matching is coarse:** `GoodsAccepted` marks the oldest placed PO for a distributor
   received; there is no exact PO/invoice line reconciliation.
9. **Migration mechanism is additive only:** Column removal, rename, type change, and table rebuild
   are unsupported without new migration work.
10. **Most domain relations are logical:** Only batch source invoice has a DB foreign key. Other
    integrity depends on command handlers and event/projector correctness.
11. **Local operator identity is not authenticated:** Loopback is the trust boundary; owner/staff
    state is application state, not a separate local login/role credential.
12. **Historical CCTV metadata exists:** Admin code records timestamp/channel references. It must not
    be expanded as part of the intelligence roadmap, whose scope explicitly excludes surveillance.
13. **Legacy public allowlist residue:** Access middleware still lists `GET /capture` as public even
    though no current route is mounted.
14. **Representative deployment validation is absent:** No 4 GB benchmark or deployment validation
    was performed or inferred.
15. **Clean installation is unverified here:** Packaging source and tests exist, but this
    investigation did not install on a clean Windows machine.
16. **Existing database data was not read:** Schema and behavior were verified from code; customer,
    stock, and financial contents remain unexamined.
17. **Worktree baseline is unsettled:** Many source and test files were modified before Stage 1, and
    two acceptance tests were untracked. A future task should not assume this document represents a
    clean commit until the owner establishes that baseline.
18. **Legacy repository copies are unresolved:** Root-level old app/screen/export folders may be
    historical; they were deliberately excluded from runtime investigation.

## 14. Rules for maintaining this document

Every subsequent engineering task must:

1. Read this file before repository exploration.
2. Inspect only the files relevant to the assigned task and their immediate dependencies.
3. Treat current executable source and tests as evidence; mark uncertainty rather than copying
   claims from historical plans.
4. Update the relevant architecture, workflow, API/service, schema, dependency, limitation, and
   source-file entries whenever they change.
5. Append every newly created source file to the source-file registry with purpose, relevant
   symbols, data read/written, dependencies, capability, and implementation status.
6. Update registry entries for renamed or deleted files.
7. Use only the four required status labels.
8. Keep business values authoritative in backend capabilities; never document an intelligence-layer
   calculation as a substitute.
9. Do not place credentials, customer data, database contents, or raw audio in this document.
10. Do not create another general repository audit that duplicates this index. Feature-specific
    documents may link here and contain only their feature decisions.
11. Record material unknowns and deployment evidence explicitly, including the hardware on which a
    claim was verified.
12. Preserve the stage boundary: the next roadmap stage is **Stage 3 - Pharmacist Intent Catalogue**,
    and it begins only when explicitly requested.
