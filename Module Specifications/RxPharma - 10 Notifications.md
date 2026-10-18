# Module 10 · Notifications & Standing Awareness

**Context:** Standing Awareness (the twelfth, ever‑present layer) · **Workspaces:** inside all · **Milestones:** M1 (minimal) → M7 (complete) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Be the assistant's **peripheral vision** — the handful of facts that must stay true and visible no matter the task (cold chain, today's promises, money due in/out, burning fuses, open statutory duties, parked work). Thin and quiet, **loud only when a fact becomes actionable** (IA Part 6, PB‑10/PB‑18, DP‑4). Also drives the outbound courier (delivery/refill/udhar).

### 2. Responsibilities
- Maintain the **Standing Awareness projection** from live events; **rank by consequence**.
- Escalate a fact only when it turns actionable; never nag.
- Drive the WhatsApp courier for deliveries, refills, and **dignified private** udhar reminders (with Customers); honour opt‑in and no‑phone.
- Feed the topbar chrome (shield, bell, parked) and the dashboard awareness.

### 3. Owned entities
None — owns the **derived awareness projection** and the outbound message queue.

### 4. Screens
No destination — the **chrome + overlays**: topbar shield/bell/parked badges, Notifications popover, dashboard "Standing awareness" cards. Present in every workspace; a destination only via the fact's own workspace (e.g., cold‑chain → W9).

### 5. State machines
- **Awareness item:** `Latent → Surfaced → Actionable → Resolved` (resolution comes from the owning module's event).
- **Outbound message:** `Queued → Sent → (Delivered | Failed → Retry)`; `Skipped(no‑phone/opt‑out)`.

### 6. Events
**Publishes:** `AwarenessChanged`, `ReminderQueued`, `ReminderSent`. **Consumes:** essentially **all** domain events (cold chain, recall, register‑open, dues, promises, parked, expiry) to recompute awareness.

### 7. Commands
`notifications.acknowledge(item)` · `notifications.sendReminder(kind,target)` (delegates to Customers/courier). Awareness itself is derived, not commanded.

### 8. Queries
`notifications.getAwareness()` (ranked) · `notifications.getParked()` · `notifications.getQueue()`.

### 9. Database tables
`awareness` (derived; `cat`,`tone`,`text`,`route`,`actionable`) · `outbox_messages` (`kind`,`target`,`status`,`attempts`,`next_at`). Both are projections/queues, not audit‑critical truth.

### 10. Dependencies
Kernel (subscribes to the whole bus); **Customers** (reminder content, opt‑in, no‑phone); port: **WhatsApp courier** (13/HAL). Reads other modules' events, not tables.

### 11. External interfaces
WhatsApp Cloud API via `MessagingCourier` (opt‑in, one‑to‑one, offline‑queued); no‑phone → **skipped honestly** (O‑16, ADR‑019). In‑app awareness needs no network.

### 12. Business rules
Consequence‑ranked; **quiet until actionable** (never nag, DP‑4). The shield is red iff a real cold excursion **or** an un‑withdrawn recall exists (honest, not decorative). Reminders are **private, never public dunning** (PB‑16). No‑phone customers are never messaged.

### 13. Validation rules
An item only escalates when its owning fact is actionable; a reminder requires opt‑in and a phone; ranking is deterministic by consequence weight. No mutation of domain truth.

### 14. Edge cases
Cold excursion + recall both open → shield stays red until **both** resolve. No‑phone customer → in‑app/in‑person only. Opt‑out customer → no send. Courier offline → queue and retry with backoff. Duplicate awareness from repeated events → deduped. Resolved fact → item clears immediately.

### 15. Performance requirements
Per C‑5. Awareness recompute is incremental and off the hot path; `getAwareness` p95 < 50 ms (rendered in every workspace).

### 16. Offline behaviour
Per C‑6 — in‑app awareness **fully offline**; the courier **queues** and sends on reconnect (never on the serving path).

### 17. Recovery behaviour
Per C‑7. Awareness is a projection — rebuilt from events; the message queue is idempotent (no duplicate sends after restart).

### 18. Testing requirements
Unit (consequence ranking, shield logic, dedupe, opt‑in/no‑phone gates). Integration (event → awareness → clear on resolution; reminder queue → send). Scenario (**O‑16** no‑phone; shield honesty after recall/cold). Offline (queue + reconnect). Recovery (awareness rebuild; no double send).

### 19. Acceptance criteria
Awareness is quiet until a fact is actionable and clears when resolved; the shield reflects **real** cold/recall state honestly; reminders are private, opt‑in, and offline‑queued; no‑phone customers are never messaged; awareness rebuilds from events; DoD per C‑8.
