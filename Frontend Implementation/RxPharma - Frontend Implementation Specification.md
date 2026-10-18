 # RxPharma — Frontend Implementation Specification

**Phase 19 · Production Frontend Design**

**Status:** Canonical implementation specification. Frontend engineers build the UI directly from this. It **implements** the frozen design — it invents nothing. **No code, no pseudocode — specification only.**

**Implements (frozen):** [Product Philosophy](../Product%20Philosophy/) · [Information Architecture](../Information%20Architecture/RxPharma%20-%20Information%20Architecture.md) (W1–W11, U1–U3, Standing Awareness) · [UX Flow Library](../UX%20Flow%20Design/RxPharma%20-%20UX%20Flow%20Library.md) · [Wireframe Library](../Wireframe%20Design/RxPharma%20-%20Wireframe%20Library.md) · [Screens](../RxPharma%20Screens/index.html) & validated prototype [RxPharma App V2](../RxPharma%20App%20V2/index.html) · [API Contract](../API%20Contracts/RxPharma%20-%20API%20&%20Contract%20Specification.md) (commands/queries/events/DTOs/auth) · [Backend Implementation](../Backend%20Implementation/RxPharma%20-%20Backend%20Implementation%20Specification.md) · [ADRs](../Engineering%20Design/RxPharma%20-%20Architecture%20Decision%20Records.md) (ADR‑002 Tauri, ADR‑003 pure core, ADR‑008 CQRS, ADR‑015 HAL).

---

## 1. The Frontend Execution Model

The UI is a **TypeScript web app rendered inside the Tauri webview** (ADR‑002). It is a **thin, deterministic view over the Rust core** and holds **no business logic** — it never computes price, FEFO, tax, ageing, readiness, or a balance; it **renders DTOs** the core returns and **sends commands** the core validates (ADR‑003, API §0).

**One boundary — the IPC bus.** The UI talks to the core **only** through the Tauri IPC command/query surface (Repository Design §1: `ui → app` via the frozen contract). There is no other backend, no network service, no direct DB access. Every call is **in‑process and local** (ADR‑001), so the UI is fully operable offline.

**Unidirectional data flow.**
- **Read:** screen mounts → issues **queries** (API §5) → receives **DTOs** (API §11.4) with `asOfHlc` → builds a **view model** → renders.
- **Write:** user intent → **command** (API §4 envelope with client `correlation`) → core validates in one transaction → returns success (with result computed from events) or a **`DomainRejection{code, rule}`** → UI re‑queries affected read models and/or reacts to pushed events → re‑renders.
- **Live:** the UI **subscribes to committed events** (Notifications/awareness, projection changes) and re‑renders the Standing Awareness and any open screen fed by that projection.

**The UI never asserts truth.** It shows what the core last returned, tagged with freshness (`asOfHlc`); it shows *pending* egress (print, courier, sync) honestly; it never fabricates a value the core did not give (NN‑5). A scanner/printer/network failure **never blocks** a workflow — a hand path is always present (DP‑14).

```mermaid
flowchart LR
  subgraph UI["UI (Tauri webview · TypeScript)"]
    SCR["Screen"] --> VM["View Model"] --> VIEW["Render"]
    VIEW -- intent --> CMD["Command envelope (+correlation)"]
    SUB["Event subscription"] --> AWARE["Standing Awareness + live projections"]
  end
  CMD -- IPC --> CORE["Rust core (Command Bus)"]
  SCR -- "Query (IPC)" --> COREQ["Rust core (Query Bus)"]
  COREQ -- "DTO + asOfHlc" --> VM
  CORE -- "result | DomainRejection" --> VIEW
  CORE -- "committed events" --> SUB
```

---

## 2. Application Shell & Routing

**Window management.** A single **desktop Tauri window** (no multi‑window in v1). Minimum working size **1280×800**; the shell is desktop‑first, high‑density. The window title carries the store name; the OS titlebar is native. No browser chrome.

**Shell layout (frozen from the prototype).** A CSS grid `--rail-w (244px) · 1fr`:
- **Left Nav Rail** — brand, grouped nav items (with consequence dots), user/role foot.
- **Main column** — **Topbar** (Find‑Anything searchbar with `⌘K`, store chip, **Shield/Readiness**, Quick‑add, **Notifications bell**, **Parked** layers) over a scrollable **Content** region.
- **Overlay layer** — `scrim`, right **Drawer**, centre **Modal**, **Toasts** (all stacked, Esc‑dismissable).

**Routing.** Hash router (`#/route?k=v`) resolving a **route name → screen**. Routes are **deep‑linkable and back/forward navigable**. A `ROUTE_NAV` map highlights the owning nav item for sub‑routes. Unknown route → an honest *not‑found* card with a route‑home action.

**Route → Workspace map (frozen).**

| Nav item | Route(s) | Workspace (IA) |
|---|---|---|
| Dashboard | `dashboard`, `open`, `close`, `reconcile`, `review`, `standback`, `readiness` | Standing Awareness home + W1, W10, W11, W9 |
| Billing | `billing`, `sale`, `sales`, `returns` | W2 Counter |
| Orders | `orders` | W4 Ordering & Schemes |
| Receiving | `receiving` | W3 Receiving |
| Stock | `stock`, `audit`, `medicine` | W3 Putting‑away / Inventory |
| Expiry | `expiry`, `expiryReturn`, `returnDispatch`, `disposal`, `recallDispatch` | W6 Expiry & Returns |
| Customers | `customers`, `customer` | W7 Udhar |
| Deliveries | `deliveries`, `delivery` | W8 Home Delivery |
| Payments | `payments`, `distributor`, `settlement`, `invoice` | W5 Paying Distributors |
| Settings | `settings` | Administration |

> **Nav‑owner note.** `sale`/`sales` highlight **Billing (W2)** per IA W2 (the counter owns the sale); this supersedes the prototype's `ROUTE_NAV` quirk that highlighted Dashboard. Every other sub‑route highlights its table‑listed owner.

---

## 3. Navigation & the Workspace Model

The UI mirrors the **cognitive model**: the pharmacist thinks in **tasks and objects, never modules** (IA §1.1). Navigation surfaces **eleven workspaces** (W1–W11), **three universal capabilities** available from anywhere without leaving the task, and one **ever‑present Standing Awareness** layer.

**The three universal capabilities (overlays, never destinations).**
- **U1 · Find‑Anything** — `⌘K`/`Ctrl+K` (or the topbar searchbar) opens a **command overlay** that resolves the query into an object and answers in one line: *have it · where · which batch/freshness · lawful price · for whom last · from which distributor*. **Bindings:** a **medicine name / scanned strip** resolves via `search.resolve` (→ `MedView[]` + substitute proposal); a **batch/lot** pivots via `search.provenance`; a **person or bill** opens via its **id‑resolved** lookup (`customer.get` / `sale.getSale`). **Dependency flag:** free‑text **person/bill** search (e.g., "Mrs. Mehta") has **no query in the frozen API §11.2** (`srch_people_index` exists in Database §14 but is not exposed as a query); until that query is added to the contract, U1 resolves people/bills only from a scanned/selected id and **never invents** the query. It **overlays** and returns to the task; it never navigates away (IA §2.2).
- **U2 · Where‑Did‑This‑Come‑From** — a **provenance pivot** on any strip/lot/bill (`search.provenance`): *origin invoice → distributor → scheme → buyers → recall exposure*, always carrying the reason for the pivot.
- **U3 · Park‑and‑Resume** — from anywhere, set the current thought aside safely and resume any parked one **exactly where it stopped, showing what was already verified**. Parked work lives in the topbar **Parked** popover.

**Standing Awareness (the twelfth layer).** Thin and quiet in every workspace, loud only when a fact becomes actionable (IA §2.3): **cold‑chain integrity · today's promises & set‑asides · money due (in/out) · lots burning this month · unfinished statutory duties · parked tasks · missed calls/delivery threads.** It is rendered as: the **Shield** (readiness state, red on excursion/un‑withdrawn recall), the **Notifications bell** (`notifications.getAwareness`, ranked), and the **Parked** badge. Chrome is **recomputed from live state** on every render and on every pushed event.

---

## 4. Theme, Design Tokens & Responsive Behaviour

**Theme.** A single **warm‑paper light theme** — calm, high‑density, hairline borders, soft elevation, **tabular numerals** everywhere money or counts appear. No dark theme in v1 (token‑ready for later).

**Design tokens (frozen — the CSS custom properties are the contract).**

| Group | Tokens |
|---|---|
| **Surfaces** | `--bg #f4f1ea` · `--bg-rail #efece3` · `--surface #fff` · `--surface-2 #faf8f3` · `--surface-3 #f3f0e8` · `--overlay rgba(28,25,20,.42)` |
| **Lines** | `--line #e6e1d5` · `--line-2 #dcd6c7` · `--line-strong #cfc8b6` |
| **Ink** | `--ink #211f1a` · `--ink-2 #6a655b` · `--ink-3 #9a9488` · `--ink-inv #fbfaf6` |
| **Brand + status** | `--brand #2f6b58` / `--brand-2` / `--brand-weak` · `--amber #9a6a12` / `-weak` · `--red #b03a2c` / `-weak` · `--green #2c7a52` / `-weak` · `--blue` / `--violet` (+ weak) |
| **Elevation** | `--sh-1` (hairline) · `--sh-2` (popover) · `--sh-3` (modal) |
| **Radius** | `--r-sm 7` · `--r 10` · `--r-lg 14` · `--r-xl 18` |
| **Layout / type** | `--rail-w 244px` · base **13px** / line‑1.5 · `--font` system stack · `--mono` for ids/batch/money |

**Semantic status mapping (frozen meaning, not decoration).** `red` = blocking/unsafe (excursion, recall, register‑required, integrity fail); `amber` = attention/pending (short‑dated, roll low, due soon, discrepancy); `green` = safe/ready; `brand` = primary action; `blue`/`violet` = informational categories. Colour is **never** the sole signal — always paired with text/icon (a11y).

**Responsive behaviour.** Desktop‑first fixed shell. Below a `1180px` width the rail **collapses to icons**; the content grid reflows two‑column → one‑column; tables gain horizontal scroll with sticky first column. Touch targets ≥ 40px on touch‑capable devices. No mobile layout in v1 (out of scope, ADR).

**Accessibility baseline.** Full keyboard operability (§6 FP‑8); visible focus rings on every interactive element; ARIA roles for rail (`navigation`), overlays (`dialog` + focus trap), toasts (`status`/`alert`); contrast ≥ WCAG AA on ink‑on‑surface; motion‑reduced variants respect `prefers-reduced-motion`; every icon‑only button has a `title`/`aria-label`.

---

## 5. State Management, Caching, Offline & Synchronization

**Client state has three tiers.**
1. **Server‑owned read models (query cache).** DTOs returned by queries, keyed by `(query, params)`, tagged with `asOfHlc`. This cache **mirrors backend projections**; it is **never truth** and is **invalidated by events** (a committed event that touches a projection invalidates the dependent query keys) — identical in spirit to the backend's event‑invalidated caches (Backend §3 BP‑7). A cache miss or staleness re‑queries.
2. **Ephemeral view state.** Per‑screen UI state (open drawer, active step, form buffer, selected row, scroll). Owned by the screen; discarded on unmount **except** counter carts, which are **parked** (persisted server‑side via events, U3) so they survive reload/crash.
3. **Session state.** The authenticated `actor`/`role` (from `auth.login` → `SessionOpened`), the store profile, feature flags, device registry snapshot. Device‑local, **not synced**.

**Writes.** Commands carry a client‑minted **`correlation`** (idempotency, API §8.2). The UI shows an **in‑flight** state, then reconciles to the **confirmed** result (result is computed from produced events, so the UI trusts it). The UI **does not do optimistic mutation of truth** for consequential writes (settle, disposition, accept) — it awaits confirmation and shows a fast, non‑blocking pending indicator; trivial, reversible UI toggles may render optimistically.

**Offline (default, not a mode).** All IPC is local, so **every screen works with no network** (ADR‑001). Only genuinely remote actions degrade: WhatsApp reminders, off‑site sync, distributor egress, cloud‑OCR assist — each shows a **queued** state (held in the outbox by the core) and never blocks. A global **connectivity chip** reflects link state for those egress features only.

**Synchronization & conflict.** Sync is a background core concern (Backend §6). The UI **surfaces**, never resolves: a **sync status** (idle/shipping/pulling), and — when the core folds a cross‑device conflict into a **drift** row (Database §10) — a **reconciliation card** that asks the human to resolve (quantity/balance drift), **never a silent overwrite** (PB‑4). HLC ordering and merge are the core's job; the UI shows the outcome and any drift honestly.

---

## 6. Cross‑Cutting Frontend Patterns (global — referenced per screen)

Every screen inherits these. Per‑screen sections specify only deviations.

- **FP‑1 · Loading.** Content‑shaped **skeletons** (never a bare spinner over truth); queries < 100 ms target render without a skeleton (C‑5). A slow query shows a skeleton after 150 ms, never a layout jump. The shell renders immediately; regions fill independently.
- **FP‑2 · Empty.** Honest, **actionable** empty states ("Nothing parked", "No dues today — the calendar is clear"), never a blank panel; each offers the natural next act.
- **FP‑3 · Error.** Two kinds (Backend §3 BP‑5). A **`DomainRejection`** renders the frozen **rule message** inline at the point of action (e.g., `PRICE_ABOVE_MRP` → "Price exceeds this batch's MRP") — it is a *rule that fired*, not a crash, and never a stack trace. An **InfraError** degrades gracefully with a retry affordance and a toast; the workflow is preserved. Error copy is calm and specific (Product Philosophy).
- **FP‑4 · Recovery.** Retries **reuse the `correlation`** (idempotent, API §8.2) — a double‑submit or a reconnect never double‑posts. Interrupted work **resumes from the parked/last‑verified point** (U3, receiving line, close sweep). On reload/crash, carts and drafts **reappear from events** (Database §13.5).
- **FP‑5 · Validation.** **Parse‑at‑the‑boundary**, mirroring the core's value objects (Backend §3 BP‑1): `Money`/`Mrp` (paise int), `Quantity` (≥0), `Phone` (valid or explicit **no‑phone**, null ≠ empty), `BatchNumber`, `BusinessDate` (ISO‑8601). The UI blocks a malformed submit locally with an inline message **and** always honours the core's authoritative rejection. The UI never invents rules the core doesn't enforce.
- **FP‑6 · Offline.** Per §5 — local‑first; only remote egress shows a **queued** chip; nothing on the serving path awaits a link.
- **FP‑7 · Conflict.** Per §5 — drift surfaced as a human‑resolve card; never silent loss.
- **FP‑8 · Keyboard.** `⌘K`/`Ctrl+K` Find (U1); `Esc` closes the top overlay; `Enter` confirms the primary action of the focused form/step; arrow keys move table/list selection; `⌘P` triggers the screen's print/enqueue where applicable; `⌘Enter` commits a settle/accept (guarded, pharmacist). Every screen is **fully operable without a mouse**; the tab order follows reading order; shortcuts are shown in tooltips/`kbd` chips.
- **FP‑9 · Barcode.** Two inputs (ADR‑018): **HID keyboard‑wedge** (captured globally when a scan pattern is detected, routed to the active identify/verify field) and **camera** (`rxing`). A decode resolves via `search.resolve` to Product + batch + MRP. A **loose/cut/ambiguous** code is **flagged for confirmation, never guessed**; a bad decode falls back to hand‑key. At receiving, **if a scanned batch ≠ the labelled product, shelving is blocked until reconciled** (NN‑6).
- **FP‑10 · Printer.** Printing is **enqueue‑and‑forget** (`print.enqueue` → `PrintJobQueued`); it **never blocks** a sale or receipt (DP‑14). Device state is shown (`printer ✓ · roll ⚠ low (fallback ready)`); on `DEVICE_UNAVAILABLE` the job **queues for retry** and a **hand‑write/hand‑key fallback** is offered. Any document is **re‑printable** from its retained record (`print.reprint`). A **Print‑queue** surface (§8.15) exposes jobs and printers via `print.getQueue` / `print.getJob` / `print.getPrinters` and lets a stuck job be cancelled (`print.cancel`) — never on the sale path.
- **FP‑11 · Hardware.** Devices are addressed through the core's HAL ports (ADR‑015); the UI shows **status pills** (scanner, label/thermal printer, cold‑chain sensor) and a Settings device registry (`hardware.getDevices/getHealth`). A **degraded or missing device never blocks** — the fallback path is always present.
- **FP‑12 · Notifications & Standing Awareness.** The Shield, bell, and Parked badge are **recomputed from live state/events** every render. Notifications are **quiet‑until‑actionable** (IA §2.3), **ranked by consequence** (`notifications.getAwareness`), acknowledged via `notifications.acknowledge`. The Shield turns **red** on an open excursion or un‑withdrawn recall and links to W9. The **Outbound queue** (reminders, courier/WhatsApp threads) is viewed via `notifications.getQueue` (→ `OutboundView[]`, queued/sent state per FP‑6) and a reminder is raised via `notifications.sendReminder` — surfaced from the bell (Notifications drawer) and W7/W8. Privacy is structural — one customer's udhar is **never** shown to bystanders.
- **FP‑13 · Permissions.** The `actor`/`role` is **session‑bound, never client‑asserted** (API §8.3). Roles: **staff · pharmacist · admin** (API §8.1). Role‑gated actions render **disabled with a reason** (or hidden for admin‑only surfaces): settle, dispense, confirm‑substitute, accept‑goods, disposition, recall, cash reconcile, register capture ⇒ **pharmacist**; user/device/backup/config/sync ⇒ **admin**. The UI enforces at render **and** always defers to the core's `PERMISSION_DENIED`/`UNAUTHENTICATED`.
- **FP‑14 · Command/Query binding.** Every command uses the frozen envelope (API §4) with `correlation`; every query uses API §5 and renders with `asOfHlc`. Retries are idempotent (FP‑4). The UI maps 1 user action → 1 command (never a fan‑out of writes).
- **FP‑15 · Telemetry & logging.** UI logs **interaction telemetry** (screen views, action latency, error codes, device fallbacks) as **structured, non‑PII** events (Backend §3 BP‑6) surfaced to the core's `tracing`; **no secrets, no patient identifiers** in logs. The event store — not UI logs — is the audit record.

---

## 7. Component Library

Reusable components (each: **Responsibilities · Inputs · Outputs/Events · State ownership · Dependencies · Accessibility · Reuse · Performance budget**). All are **presentational or interaction** components; none holds business logic.

| Component | Responsibilities | Inputs | Outputs/Events | State owner | Deps | A11y | Reuse | Perf budget |
|---|---|---|---|---|---|---|---|---|
| **AppShell** | Grid, rail, topbar, overlay host | session, store, nav model | route intents | shell | Router, tokens | landmark roles | 1 (root) | mount < 50 ms |
| **NavRail / NavItem** | Workspace nav + consequence dot | nav model, active route, dots | `nav(routeId)` | none | icons | `nav`, `aria-current` | all screens | < 5 ms/render |
| **Topbar** | Search, store chip, shield, quick‑add, bell, parked | awareness counts, readiness | open overlays | none | popovers | buttons labelled | 1 | < 8 ms |
| **ShieldButton** | Readiness state, red on excursion/recall | readiness DTO | `route(readiness)` | none | `readiness.status` | text + colour | 1 | live |
| **SearchOverlay (U1)** | Resolve medicine/batch/scan → object (person/bill by id) | query text, scan | `pick(object)`, `pivot` | overlay | `search.resolve`, `search.provenance`, `customer.get`/`sale.getSale`, barcode | dialog, focus trap, arrow nav | global | first result < 100 ms |
| **ParkedPopover (U3)** | List/resume parked work | `sale.getParked` | `resume(id)` | none | store | list semantics | global | < 10 ms |
| **NotificationsPopover** | Ranked awareness, acknowledge | `getAwareness` | `acknowledge`, `route` | none | events | `status` region | global | live |
| **ProvenancePivot (U2)** | Origin→distributor→buyers→recall | `search.provenance` | `route`, `close` | overlay | query | dialog | any strip/bill | fold < 150 ms |
| **Drawer / Modal / Scrim** | Contextual side/centre surfaces | spec, params | `close`, action intents | overlay stack | focus trap | `dialog`, Esc, trap | all screens | open < 120 ms |
| **Toast** | Transient confirm/degrade notice | message, tone | auto‑dismiss | toast host | — | `status`/`alert` | global | — |
| **Card / ListRow** | Grouped content, list items | title, sub, body, actions | row/action intents | none | — | headings, list | pervasive | virtualise > 100 rows |
| **DataTable** | Dense, sortable, cursor‑paged | columns, rows DTO, sort, cursor | `sort`, `page`, `rowOpen` | table | queries | `grid`, header scope, keyboard | Stock/Payments/Reports | 60 fps scroll; page ≤ 50 |
| **Stepper (Counter spine)** | Identify→clear→batch→counsel→record→settle | sale VM, step | `advance`, `park` | screen | sale queries/cmds | ordered steps, status | W2 | step switch < 30 ms |
| **IdentifyBar** | Type/scan/speak entry | mode | `resolve(query|scan)` | screen | U1, barcode | input labelled | W2/W3 | — |
| **FormRow / Field** | Labelled input + inline validation | value, validator, error | `change`, `commit` | parent | value objects | label assoc, error `aria` | all forms | — |
| **MoneyText** | Render paise int → ₹, tabular | `Money` (paise) | — | none | — | tabular nums | pervasive | — |
| **BatchChip / DevicePill / Pill / Dot / Badge** | Batch id+expiry; device status; status token | value, tone | optional pivot | none | — | text + colour | pervasive | — |
| **KpiCard / PatternCard / Spark** | Dashboard/review KPIs + trend | value, delta, series | `route(decision)` | none | reports | described trend | Dashboard/W11 | render < 8 ms |

**Reuse strategy.** One shell, one overlay stack, one table, one form system, one money renderer — screens compose these; **no screen defines a bespoke primitive** where a shared one exists. Components are **pure of domain rules**; all consequence comes from the DTOs and rejection codes the core supplies.

---

## 8. Per‑Screen Specification

> Each screen lists **Purpose · Entry/Exit · Navigation · Commands · Queries · View Model · View State · screen‑specific States · Validation · Barcode/Printer/Hardware · Notifications · Permissions · Acceptance.** Uniform **Loading/Empty/Error/Recovery/Offline/Conflict/Keyboard** behaviour is per §6 (FP‑1…FP‑15) unless a deviation is noted. Commands/queries are the frozen API §11 names; DTOs are API §11.4.

### 8.1 Dashboard (Standing Awareness home)
- **Purpose.** The day at a glance — the peripheral vision made central: readiness, dues (in/out), lots burning this month, promises/set‑asides, parked work, patterns.
- **Entry/Exit.** Entry: launch default, logo, `dashboard` nav. Exit: any KPI/pattern routes to its owning workspace carrying the reason.
- **Navigation.** Cards deep‑link: cold → W1/W9, dues‑in → W7, dues‑out → W5, expiring → W6, parked → W2, patterns → W4/W2.
- **Queries.** `readiness.status`, `notifications.getAwareness`, `udhar.getReceivables`, `payments.getDue`, `inventory.getExpiring`, `sale.getParked`, `report.salesSplit`.
- **Commands.** none (read‑only home); `notifications.acknowledge` from cards.
- **View Model.** `{ readiness, awareness[], duesIn, duesOut, expiringLots[], parked[], patterns[] }`.
- **View State.** selected time lens (today/week); collapsed sections persisted per session.
- **States.** Empty = "A calm day — nothing is asking for you." Loading per FP‑1 (KPI skeletons).
- **Notifications.** This screen **is** the awareness surface; ranked, quiet‑until‑actionable.
- **Permissions.** All roles read; action links respect FP‑13.
- **Acceptance.** Zero searches to know the day; every actionable fact one click from its workspace; red shield reproduces the cold/recall state.

### 8.2 W1 · Opening the Shop  (`open`)
- **Purpose.** Reach a **verified‑safe open** — cold chain confirmed, float set, duties/promises loaded — in fixed order despite a waiting customer (IA W1).
- **Entry/Exit.** Entry: first login of day, dashboard cold dot, shield. Exit: **Open & safe** → dashboard/counter; unresolved excursion **blocks completion**.
- **Navigation.** Excursion opens cold‑chain disposition **inline** (W9, WF‑36); the rest may **park** to serve a shutter customer (U3) and resume.
- **Queries.** `inventory.getColdState`, `readiness.status`, `inventory.getExpiring`.
- **Commands.** `coldchain.confirmIntact` **or** `coldchain.disposition`; `cash.setFloat`; `shop.open`; `readiness.buildReceipt(phase:"open")`.
- **View Model.** `{ coldState (intact|excursion|no-record), overnightTrace?, floatExpected, floatCounted?, todayPromises[], duesToday, dyingThisMonth[] }`.
- **View State.** open sequence step; float count buffer; excursion‑resolution sub‑flow.
- **States.** *Excursion* → red blocking banner: "Open blocked — resolve the excursion first"; affected stock marked **non‑dispensable before it can reach the counter**. *No overnight record* → honest "no record", never fabricated. Recovery: parked open resumes at last step.
- **Validation.** Float amount `Money`≥0; disposition mode required before open when excursion present (`NO_EXCURSION` guards inverse).
- **Hardware.** Cold‑chain sensor pill; silent sensor → "no record".
- **Notifications.** Seeds W2 (set‑asides→ready promises), W9 (readiness receipt).
- **Permissions.** `shop.open`, `cash.setFloat`, `coldchain.*`, `readiness.buildReceipt` ⇒ **pharmacist**.
- **Acceptance.** WF‑01 + WF‑36: open cannot complete over an unresolved excursion; leaves a dated readiness receipt; cold check never deferred even with a customer at the shutter.

### 8.3 W2 · The Counter  (`billing` / `sale`)
- **Purpose.** Safe, correct, lawful, **dignified** service of the person in front of him — the counter that **morphs by need** (OTC, prescription, scheduled, chronic refill, stockout, return, credit) without ever "switching modules" (IA W2).
- **The spine (stepper).** **Identify → clear for safety → select batch → counsel → record → settle** — completing a step reveals the next; request‑type sets each step's depth.
- **Entry/Exit.** Entry: `billing` nav, quick‑add, resume from Parked, a dashboard promise. Exit: **Settled** (four knots) → receipt; **recorded refusal**; or **parked** (nothing lost).
- **Navigation (pivots carry their reason).** person → patient regimen/udhar; strip → **U2** provenance/recall; scheduled item → register capture (and back); stockout → **W4** pre‑filled order seed; return → original Sale.
- **Queries.** `search.resolve` (identify, U1), `inventory.findSaleableBatch` (FEFO default), `sale.getActive`, `sale.getParked`, `customer.get`, `patient.getRegimen`, `patient.getAdherence`, `register.getOpenEntries`.
- **Commands.** `sale.start`, `sale.addLine`, `sale.proposeSubstitute`, `sale.confirmSubstitute` (ph), `sale.selectBatch` (ph, manual FEFO override), `sale.counsel`, `sale.park`, `sale.resume`, `sale.settle` (ph, **four knots**), `sale.void` (ph), `return.accept` (ph), `udhar.extend`/`udhar.record` (credit sale), `print.enqueue` (bill).
- **View Model.** `SaleView { saleId, customer?, patient?, lines[SaleLineView{medId, medName, batchId, qty, price(Money), mrp(Mrp)}], method?, scheduled, total(Money), udharBalance? }` + `{ safetySignals[], counselPoints[], substituteProposal?, registerCapture? }`.
- **View State.** active step; line editor buffer; substitution panel; register‑capture panel; settlement method selection; the **person situation panel** (regimen/udhar) that opens with the person.
- **Progressive panels (by request‑type).** *Scheduled* → **inline, unskippable register capture** (patient, drug, qty, prescriber, date) + retained‑Rx link. *Chronic refill* → refill rhythm + adherence change‑signal + affordability equivalents. *Stockout* → substitution → peer‑borrow → "by morning" callback (each a proposal). *Return* → original Sale + guarded re‑verification. *Blind phone/photo* → doubled verification (repeat name, confirm strength, box photo) → hands to W8.
- **States.** *In‑flight settle* → non‑blocking pending on the settle button; result (bill id, total, udharBalance) from produced events. *Rejections* inline: `NOTHING_TO_SETTLE`, `PRICE_ABOVE_MRP`, `REGISTER_REQUIRED`, `NOT_EQUIVALENT`, `ILLEGAL_TRANSITION`. *Refusal* is a **completed, recorded** outcome, never a silent non‑event. Recovery: a scanner/printer failure never blocks — hand‑key path; the sale **parks** on interruption and resumes untouched.
- **Validation.** `qty`≥0; `price ≤ MRP` (of the specific batch — the core enforces, UI mirrors); **Customer ≠ Patient** allowed and expected; scheduled ⇒ register capture required before settle; no‑phone customer honoured (null, never fabricated name — NN‑5).
- **Barcode (FP‑9).** Scan/type/speak identify bar; loose strip → confirm, never guess; scan resolves product+batch+MRP+schedule flag as **one indivisible answer**.
- **Printer (FP‑10).** Settle enqueues the bill; printer down → queue + retry, sale still completes; **the bill is the receipt**, re‑printable.
- **Hardware.** Scanner + thermal printer pills; degraded → fallback.
- **Notifications.** Settle seeds W7 (udhar), W9 (register/readiness), recall thread (batch↔buyer), next‑refill nudge.
- **Permissions.** add/park/resume/counsel/start ⇒ staff; **settle, confirm‑substitute, select‑batch, void, return.accept, register capture ⇒ pharmacist**.
- **Acceptance (frozen scenarios).** O‑1 four‑knots settle is atomic (stock, money, register?, udhar? all‑or‑none); O‑6 Crocin→Dolo **proposal** (never auto‑substitute); O‑16 no‑phone honoured; a half‑rung sale parks and resumes with **what was already verified** shown; a scheduled sale cannot settle without its register entry.

### 8.4 W2 · Returns  (`returns`)
- **Purpose.** Accept a customer return safely — re‑verify batch/condition before any re‑entry (WF‑33, CON‑10).
- **Queries.** `sale.getSale` (original), `inventory.getHolding`.
- **Commands.** `return.accept` (ph; `restock:bool`).
- **View Model.** `{ originalSale, returnLines[], restockDecision, condition }`.
- **States.** Rejection `INVALID_AMOUNT`; disputed condition carried, not conceded.
- **Validation.** Return ties to an original Sale where known; guarded re‑verification of batch/condition; restock only if intact.
- **Permissions.** pharmacist.
- **Acceptance.** No blind re‑entry; condition re‑verified; ties to the original Sale.

### 8.5 W3 · Receiving & Putting Away  (`receiving`, steps: verify → label → shelve)
- **Purpose.** The one gate where a shipment's honesty is decided — three‑way match, batches captured, stock entered, placed by first‑expiry, priced to batch MRP (IA W3).
- **Entry/Exit.** Entry: `receiving` nav, an inbound van, a W4 order arriving. Exit: **received, reconciled, entered, placed, priced**; or accepted‑with‑exceptions.
- **Navigation.** Discrepancy → CN chase inline (→W5); free‑goods → W4 scheme; batch → U2.
- **Queries.** `receiving.getInbound`, `receiving.getOpenReceipts`, `receiving.getReceipt`, `receiving.getInvoice`, `receiving.getDiscrepancies`, `order.get` (ordered vs received).
- **Commands.** `receiving.importInvoice` (OCR proposal), `receiving.openReceipt`, `receiving.verifyLine`, `receiving.raiseDiscrepancy`, `receiving.expectCreditNote`, `receiving.acceptGoods` (ph), `inventory.place`, `inventory.label`.
- **View Model.** `{ invoice(DraftInvoice{lines[],confidence[]}), orderedLines[], threeWayMatch[], shortDated[], coldArrival, discrepancies[], placementPlan[] }`.
- **View State.** current verify line (e.g., "line 9 / 14 · 8 done"); OCR‑vs‑typed field; label batch; shelve step.
- **States.** *OCR low confidence* → field flagged for **human** entry, never a silent import (WF‑10). *Discrepancy* → resolve/CN chase inline. Recovery: **park at the last verified line**, resume exactly there. *Portal logout/weak signal* → offline‑first draft, resumable.
- **Validation.** batch/exp/mrp/qty coherent (`VALIDATION_FAILED`); accept blocked if lines unverified; **no dangling batch→invoice** (soft FK, O‑17); price to **batch MRP**.
- **Barcode (FP‑9, critical).** Scan batch on each line; **if scanned batch ≠ labelled product, shelving is blocked until reconciled** (NN‑6).
- **Printer (FP‑10).** Label/barcode printing with **hand‑write fallback** when the roll is low/absent; "printer ✓ · roll ⚠ low (fallback ready)".
- **Hardware.** Scanner + label‑printer pills.
- **Notifications.** Entered stock **immediately corrects availability** (W2/U1); batches seed U2; payable/CN seed W5.
- **Permissions.** import/open/verify/discrepancy/expect‑CN/place/label ⇒ staff; **acceptGoods ⇒ pharmacist**.
- **Acceptance.** WF‑10…16: OCR never a silent import (O‑8); discrepancy stays in the chain and seeds a payable (O‑5); mismatched batch blocked; resumes at last verified line.

### 8.6 W3 · Stock / Putting Away / Audit / Medicine  (`stock`, `audit`, `medicine`)
- **Purpose.** The living inventory truth — holdings, expiry horizon, cold state, reconciliation, and the medicine object (identity, provenance, buyers).
- **Queries.** `inventory.getHolding`, `inventory.getExpiring`, `inventory.getColdState`, `inventory.getProduct`, `search.resolve`, `recall.getBuyers`.
- **Commands.** `inventory.adjust` (ph), `inventory.reconcile` (ph, drift), `inventory.segregate` (ph), `inventory.catalogueProduct` (ph).
- **View Model.** `HoldingView`, `BatchView[] (BatchStatus enum)`, `ColdStateView`, `ProductView` + `{ drift?, segregationReason? }`.
- **View State.** filter (status/window), sort (expiry asc), selected batch; audit count buffer.
- **States.** Drift → reconciliation card (human‑resolve, never silent). `ILLEGAL_TRANSITION`/`INVALID_AMOUNT` inline.
- **Validation.** adjust `qty`≥0; catalogue identity unique; segregate reason required.
- **Barcode.** Scan to open a batch/medicine (U1). **U2** provenance pivot on any batch.
- **Permissions.** reads all; **adjust/reconcile/segregate/catalogue ⇒ pharmacist**.
- **Acceptance.** Availability is physical‑truth‑aware (never a bare screen number); FEFO surfaces first‑expiry; segregated/expired/recalled excluded from saleable.

### 8.7 W4 · Ordering & Schemes  (`orders`)
- **Purpose.** The day's most consequential thinking — what to buy/how deep, from whom, and is the scheme real — made less lonely, with arithmetic offloaded (IA W4).
- **Queries.** `order.getIncoming`, `order.get`, `distributor.getMaster`, `distributor.get`, `scheme.getActive`, `inventory.getExpiring` (avoid re‑buying short‑dated), `payments.getDue` (bias supplier).
- **Commands.** `order.compose`, `order.place` (ph), `scheme.evaluate`, `scheme.accept` (ph), `scheme.decline` (ph), `distributor.upsert` (admin).
- **View Model.** `{ reorderProposal[reconciled + shelf overlay], demandSignals[], supplierComparison[5 vars], schemeValuation{landedCostPerSellableStrip, expiryRisk}, thresholds[] }`.
- **View State.** per‑item depth; supplier allocation; scheme panel; per‑channel expression (app/phone/paper) with **read‑back** for voice.
- **States.** *Too‑sweet scheme* → **short‑dated‑bait** flag. *App logout mid‑order* → offline draft, resumable.
- **Validation.** `order.place` `VALIDATION_FAILED`; scheme accept qty required.
- **Notifications.** Order seeds W3 (expected arrival); scheme seeds free‑goods verification; payable seeds W5.
- **Permissions.** compose/evaluate ⇒ staff; **place/accept/decline ⇒ pharmacist**; distributor master ⇒ admin.
- **Acceptance.** Reorder reconciled to physical reality (not a corrupted list); landed cost computed, never by hand; decline short‑dated bait; PO verifiable by Receiving.

### 8.8 W5 · Paying the Distributors  (`payments`, `distributor`, `settlement`, `invoice`)
- **Purpose.** Settle each distributor at the **true net** (after CNs, disputed returns, scheme adjustments), on time — the brief's five‑pages‑in‑one (IA W5).
- **Queries.** `payments.getDue`, `payments.getTrueNet`, `payments.getPendingCreditNotes`, `distributor.get`, `order.getIncoming`, `receiving.getInvoice`.
- **Commands.** `payments.schedule` (ph), `payments.record` (ph), `payments.applyCreditNote` (ph), `payments.reconcileStatement` (ph).
- **View Model.** `{ payablesCalendar[], trueNet(Money) decomposed{outstandingInvoices, pending/receivedCNs, inFlightReturns, schemeAdjustments}, recentOrders[], paymentHistory[] }`.
- **View State.** selected distributor; CN chase panel; payment amount buffer.
- **States.** A CN that never landed → **chase surfaced before payment**; disputed return carried as a known reduction, never silently paid in full. `INVALID_AMOUNT`/`NOT_FOUND` inline.
- **Validation.** payment `Money`>0; reconcile requires statement ref.
- **Notifications.** Payment seeds W10 reconciliation and W9 readiness.
- **Permissions.** all payment actions ⇒ **pharmacist**.
- **Acceptance.** Six facts on one surface (invoices, terms, returned stock, pending schemes, recent orders, history); true net decomposed; O‑5 CN seeds payable.

### 8.9 W6 · Expiry & Returns  (`expiry`, `expiryReturn`, `returnDispatch`, `disposal`, `recallDispatch`)
- **Purpose.** Guard the goods‑out expiry border — catch dying lots before the window closes, sort into three fates, dispatch returns and chase to money, destroy expired provably (IA W6).
- **Queries.** `inventory.getExpiring` (burning‑fuses list), `recall.getBuyers`, `recall.getExposure`, `distributor.get` (windows/returnability).
- **Commands.** `inventory.prepareReturn` (ph, INV‑13 window), `inventory.dispatchReturn` (ph), `inventory.dispose` (ph, expired only), `recall.withdraw` (ph, named batch).
- **View Model.** `{ dyingLots[{lot, expiry, window, returnability, expectedCredit, fate}], consignmentBuild[], disposalRecord, recallExposure }`.
- **View State.** three‑fate sort (return/sell‑last‑days/destroy); consignment by distributor; disposal segregation.
- **States.** *Window closed* → loss made **visible**, not silent. *Non‑returnable* → write‑off surfaced. *Uncertain recorded date* → **physical‑check prompt**, never asserted.
- **Validation.** dispose expired‑only (`ILLEGAL_TRANSITION`); prepare within window; recall withdraw named batch only (`RECALL_NOT_FOUND`, batch‑scoped).
- **Barcode.** Scan to confirm lot identity; U2 provenance.
- **Notifications.** Returns seed W5 CN; disposal closes the lot; loss pattern seeds W4/W11.
- **Permissions.** all ⇒ **pharmacist**.
- **Acceptance.** Proactive burning‑fuses list (no shelf‑hunt); windows/returnability surfaced from memory‑free state; recall is **batch‑scoped**, never over‑wide.

### 8.10 W7 · Customers & Udhar  (`customers`, `customer`)
- **Purpose.** Turn a legally‑void shadow notebook into a proper reconciled receivable **without stripping the humanity** — capture credit at the moment as a billed sale, show ageing, remind with dignity, forgive consciously (IA W7).
- **Queries.** `udhar.getReceivables` (OverdueUdharSpec, ageing sort), `customer.get`, `patient.getRegimen`, `patient.getAdherence`, `notifications.getQueue` (reminder threads).
- **Commands.** `customer.upsert`, `patient.link`, `udhar.extend`, `udhar.record`, `udhar.remind` (**skip if phone=null**), `notifications.sendReminder` (general/refill nudge), `udhar.settle` (ph), `udhar.markBadDebt` (ph).
- **View Model.** `{ ReceivableView[]{customer, balance(Money), ageing}, CustomerView{phone: string|null}, entries↔Sales, adherence }`.
- **View State.** selected customer; reminder composer; settlement buffer.
- **States.** *No‑phone customer* → reminder **skipped honestly**, never a fabricated contact (O‑16). *Stranger asking credit* → judgement **surfaced, never auto‑refused** (PB‑19). Privacy: **one customer's debt is never shown to bystanders** (structural).
- **Validation.** `NO_ACCOUNT`/`VALIDATION_FAILED`; `Phone` valid‑or‑null (null = verified no‑phone).
- **Notifications.** Capture seeds W10 reconciliation; reminders are private, timed, dignity‑preserving.
- **Permissions.** upsert/link/extend/record/remind ⇒ staff; **settle/markBadDebt ⇒ pharmacist**.
- **Acceptance.** Every credit ties to a proper Sale; balances honest; a scheduled‑on‑credit item **still enforces its register** (never yields to credit).

### 8.11 W8 · Home Delivery  (`deliveries`, `delivery`)
- **Purpose.** Perform the counter's duties at a distance, blind — verification, cold chain, identity (patient's own hand), counsel, settlement (IA W8).
- **Queries.** delivery views (today/one), `patient.getRegimen`, `customer.get`, `notifications.getQueue` (delivery threads).
- **Commands.** `delivery.schedule`, `delivery.dispatch`, `delivery.recordProxyHandover` (ph), `delivery.settle` (ph; +`UdharExtended?`), `notifications.sendReminder` (delivery update).
- **View Model.** `{ order(doubly‑verified), coldRequirement, recipientRule(patientOwnHand), counsel, proxyBriefing, expectedSettlement }`.
- **View State.** verification checklist; packing/journey; handover; settlement.
- **States.** *Scheduled by voice* → **refused** (law doesn't soften at distance). *Cold item* → "refrigerate at once" travels. *Proxy can't reach patient* → **do not leave with a neighbour**. Deliveries are a **separate resumable queue** beside W2.
- **Validation.** `VALIDATION_FAILED`/`NOT_FOUND`; proxy ≠ patient; doubled verification required before commit.
- **Permissions.** schedule/dispatch ⇒ staff; **proxy handover/settle ⇒ pharmacist**.
- **Acceptance.** Blind order doubly verified; cold‑chain packed/tracked; delivered to the right hand; settlement reconciled (seeds W10).

### 8.12 W9 · Compliance & Readiness  (`readiness`, recall/cold/inspection sub‑flows)
- **Purpose.** Keep the shop **continuously inspection‑ready** and answer the two shop‑ending moments — the recall and the inspection — with cold‑chain integrity provable (IA W9).
- **Queries.** `readiness.status`, `compliance.getRegister`, `compliance.getRetainedRx`, `compliance.getLicence`, `recall.getExposure`, `recall.getBuyers`, `inventory.getColdState`.
- **Commands.** `readiness.buildReceipt`, `compliance.produce` (ph, read‑only), `licence.checkStatus`, `recall.issue` (ph), `recall.computeExposure` (ph), `recall.withdraw` (ph), `coldchain.confirmIntact`/`coldchain.disposition` (ph).
- **View Model.** `ReadinessView{coldOk, registersCurrent, invoicesFiled, retainedRx, expiredSegregated, stockReconciled, licenceValid}` + `ExposureView`, `BuyerView[]`.
- **View State.** readiness panel; recall trace (hold/sold/to‑whom); inspection producible‑artifact walk; excursion disposition.
- **States.** Readiness **green or gaps explicit** (never hidden/fabricated — NN‑5). Recall = cold‑moment trace assembled by the core, not by hand. `UNKNOWN_ARTIFACT`/`NO_EXCURSION` inline. Shield reflects this state app‑wide.
- **Validation.** `compliance.produce` is **read‑only** (produces artifacts, mutates nothing); recall batch‑scoped.
- **Permissions.** produce/readiness/recall/coldchain ⇒ **pharmacist**; licence check ⇒ staff.
- **Acceptance.** Every artifact producible **from where it was made** without a hunt; recall fully traced (O‑2 open‑gate honoured); excursion → non‑dispensable before the counter.

### 8.13 W10 · Closing & Reconciling  (`close`, `reconcile`)
- **Purpose.** Close to a verifiably honest, safe resting state — cash reconciled across all streams, duties closed, threads parked forward (IA W10).
- **Queries.** `report.dayBook`, `report.salesSplit`, `readiness.status`, `payments.getDue`.
- **Commands.** `cash.count` (ph), `cash.reconcile` (ph), `shop.close` (ph).
- **View Model.** `{ reconciliation{expected, counted, variance, likelySource}, openDuties[], safeToLeave[cold, segregation, security], streams[cash/upi/udhar/delivery] }`.
- **View State.** count buffer per stream; variance drill; close/park‑forward decisions.
- **States.** *Irreconcilable variance* → carried as a **flagged defect**, never forced to zero (INV‑16). *Duty that can't close* → **parked explicitly**, surfaced at open. Recovery: interrupted close resumes.
- **Validation.** counts `Money`≥0 (`INVALID_AMOUNT`).
- **Notifications.** Seeds tomorrow's W1 (parked, promises, segregation, readiness).
- **Permissions.** all ⇒ **pharmacist**.
- **Acceptance.** Drawer reconciled across all streams; variance located or honestly flagged; safe‑to‑leave verified; tomorrow pre‑loaded.

### 8.14 W11 · Standing Back (Review & Planning)  (`review`, `standback`)
- **Purpose.** Read the patterns the fractured day hides — demand rhythm, dead‑stock/expiry loss, adherence lapses, capital exposure — as **reads that inform decisions owned elsewhere**, never auto‑decisions (IA W11).
- **Queries.** `report.dayBook`, `report.gst`, `report.receivables`, `report.payables`, `report.expiry`, `report.schemeMargin`, `report.adherence`, `report.salesSplit`.
- **Commands.** none (a read layer); patterns route to W4/W2/W6 carrying the read as the reason.
- **View Model.** `{ patterns[{signal, basis, sparkline, decisionTarget}] }` (KPI = Σ detail, O‑18).
- **View State.** time range; selected pattern drill.
- **States.** Never a raw spreadsheet — always a pattern with a drill (IA W11).
- **Permissions.** read (role‑appropriate); actions land in the owning workspace.
- **Acceptance.** Every KPI reconciles to its detail (O‑18); each pattern hands off to the deciding workspace with context.

### 8.15 Settings & Administration  (`settings`)
- **Purpose.** Authentication, users/roles, device registry, **print queue**, backup/restore, config, sync, integrity — the admin surface (Backend §8.15, §8.13).
- **Queries.** `admin.getUsers`, `admin.getBackups`, `admin.getIntegrityStatus`, `admin.getConfig`, `hardware.getDevices`, `hardware.getHealth`, `compliance.getLicence`, `print.getQueue`, `print.getJob`, `print.getPrinters`.
- **Commands.** `auth.login`/`auth.logout`; `admin.upsertUser`, `admin.setRole`, `admin.registerDevice`, `admin.backupNow`, `admin.restore`, `admin.runIntegrityCheck`, `admin.setConfig`, `admin.setSync`; `hardware.probe`/`register`/`setActive`/`test`; `print.reprint`, `print.cancel`.
- **View Model.** `{ users[], devices[DeviceView + health], printQueue[], backups[], integrityStatus, config, syncEnabled, licence }`.
- **View State.** section; device test result; restore confirmation (destructive — explicit confirm).
- **States.** *Integrity mismatch* → **fails closed** with a loud readiness banner. *Restore* → from a **verified snapshot only**, guarded confirm (INTEGRITY_FAILURE surfaced). Login rejection `UNAUTHENTICATED`; role change `PERMISSION_DENIED`.
- **Hardware (FP‑11).** Full device registry (probe/register/set‑active/test) with health pills.
- **Permissions.** login pre‑session (any); **all admin actions ⇒ admin**; actor is **session‑bound, never client‑asserted**.
- **Acceptance.** Sync‑off = identical single‑PC behaviour; integrity mismatch fails closed; restore only from a verified snapshot; devices degrade to fallbacks; the print queue lists jobs/printers and cancels a stuck job without touching the sale path.

### 8.16 Universal overlays  (U1 · U2 · U3)
- **U1 Find‑Anything** (`⌘K`). Purpose: resolve query → object + one‑line answer. **Queries:** medicine/scan → `search.resolve`; batch → `search.provenance`; person/bill → id‑resolved `customer.get` / `sale.getSale` (free‑text person/bill search is **not** backed by a frozen query — §3 dependency flag). Barcode input (FP‑9); returns to the task; never navigates away. Acceptance: Crocin→Dolo proposal appears; first result < 100 ms; overlays, never routes.
- **U2 Provenance** (pivot). Query `search.provenance`; renders origin invoice → distributor → scheme → buyers → recall exposure; carries the pivot reason; available on any strip/lot/bill.
- **U3 Park‑and‑Resume** (topbar Parked). Commands `sale.park`/`sale.resume`; starting a new walk‑in **parks the previous sale — nothing lost**; a resumed task shows **what was already verified**. Acceptance: several concurrent parked sales with **no cross‑contamination** (IA Part 7).

---

## 9. Application Concerns (consolidated checklist)

| Concern | Specification |
|---|---|
| **Routing** | Hash router; deep‑linkable `#/route?params`; `ROUTE_NAV` nav‑highlight; back/forward; not‑found card (§2). |
| **Navigation** | 11 workspaces + U1/U2/U3 overlays + Standing Awareness; task/object mental model, not modules (§3). |
| **Window management** | Single desktop Tauri window; min 1280×800; native titlebar with store name; no multi‑window v1 (§2). |
| **Shell** | Rail · Topbar · Content · Overlay stack (Drawer/Modal/Toast/Scrim) (§2). |
| **Theme / tokens** | Warm‑paper light theme; frozen CSS custom properties; semantic status colour + text pairing (§4). |
| **Responsive** | Desktop‑first; rail collapses < 1180px; tables scroll with sticky column; reduced‑motion honoured (§4). |
| **State management** | Three tiers: server read‑model cache · ephemeral view state · session; unidirectional flow (§1, §5). |
| **Caching** | Query cache keyed by `(query, params)` + `asOfHlc`; **event‑invalidated**; never truth (§5, FP‑1/12). |
| **Offline cache** | Local‑first; all IPC local; only remote egress shows queued state; nothing on serving path awaits a link (§5, FP‑6). |
| **Synchronization** | Background core concern; UI surfaces sync status + **drift for human resolution**, never silent overwrite (§5, FP‑7). |
| **Telemetry** | Structured, non‑PII interaction telemetry to core `tracing`: views, latency, error codes, device fallbacks (FP‑15). |
| **Logging** | No secrets, no patient identifiers; event store is the audit record, not UI logs (FP‑15). |
| **Error recovery** | Idempotent retry by `correlation`; resume parked/last‑verified; carts/drafts reappear from events (FP‑3/4). |
| **Feature flags** | Read from core config (`admin.getConfig`) + build features (Backend §3 BP‑9): sync on/off, cloud‑OCR assist, camera‑barcode. Disabled = feature absent, not broken (FP‑13). |

---

## 10. Definition of Done (frontend)

A screen is Done when: it renders **only** from DTOs + reacts to events (no business logic in the UI); every action maps to exactly one frozen command with a `correlation`; every read uses a frozen query and shows `asOfHlc`; loading/empty/error/recovery states exist per §6; `DomainRejection` codes render as inline rule messages; validation mirrors the value objects and always defers to the core; it is **fully keyboard operable** and meets the a11y baseline (§4); barcode/printer/hardware paths degrade to fallbacks and **never block** (FP‑9/10/11); it works **fully offline** and surfaces only remote egress as queued; permissions are role‑gated at render and defer to the core; the Standing Awareness (Shield/bell/Parked) is live; performance budgets hold (first result < 100 ms, 60 fps scroll, settle interaction < 200 ms end‑to‑end on the 4 GB reference PC); and the pharmacist scenario suite (O‑1…O‑18) passes through the UI — with **no frozen artifact contradicted**.

---

## 11. Consistency Verification (against every frozen artifact)

| Frozen artifact | Verified consistent |
|---|---|
| **Information Architecture** | Shell and navigation implement W1–W11 + U1/U2/U3 + Standing Awareness exactly; task/object model; drill‑down levels and cross‑links (carry‑the‑reason) preserved. |
| **UX Flow Library** | Every screen realises its workflows (WF‑01…WF‑37) — the counter spine, receiving gate, expiry three‑fate sort, dignity‑preserving udhar, blind delivery, readiness/recall. |
| **Wireframe Library / Prototype (V2)** | Design tokens, rail+topbar+content+overlay shell, hash router, `ROUTE_NAV`, ⌘K Find, Parked, Shield, device/print fallbacks taken directly from the validated prototype. |
| **API Contract** | Screens bind only to frozen commands (§11.1), queries (§11.2), and DTOs (§11.4); envelope + `correlation` + `asOfHlc`; rejection codes rendered as rules; roles per §8.1; session‑bound actor per §8.3. |
| **Backend Implementation** | UI is a thin view over in‑process CQRS; one action → one command; event‑invalidated read cache; offline‑first; idempotent retry; drift surfaced; print/courier/sync as queued egress. |
| **ADRs** | ADR‑002 (Tauri webview UI) · ADR‑003 (no business logic in UI) · ADR‑008 (CQRS at the IPC boundary) · ADR‑015 (hardware via HAL ports, fallbacks) · ADR‑018 (barcode HID+camera, never guess) · ADR‑001 (offline‑first). |
| **Product Philosophy / Design Principles** | Quiet‑until‑actionable awareness; recorded (never silent) refusals; honesty over fabrication (NN‑5); speed to the mechanical, the safety pause held; dignity and privacy structural. |
| **Correction‑Board scenarios** | O‑1 (atomic four‑knots settle), O‑6 (substitution proposal), O‑8 (OCR proposal), O‑16 (no‑phone), O‑17 (no dangling invoice), O‑18 (KPI = Σ detail) each mapped to screen acceptance. |

**Result:** consistent — no frozen artifact is modified or contradicted.

---

*End of Frontend Implementation Specification. This implements the frozen design exactly: a thin, deterministic TypeScript view inside Tauri over an event‑sourced Rust core, the eleven workspaces with Find‑Anything, Provenance, and Park‑and‑Resume always at hand, a warm‑paper high‑density shell, offline‑first reads and idempotent commands, honest loading/empty/error/recovery states, and hardware that degrades to fallbacks and never blocks the floor — engineers build directly from it, and nothing here invents design.*
