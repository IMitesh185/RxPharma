# Module 14 · Hardware (HAL substrate)

**Context:** Hardware Abstraction Layer substrate · **Serves:** OCR, Barcode, Printing, Inventory (cold‑chain), Billing (future robot arm) · **Milestone:** M0 (ports + stubs) · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
Provide the **ports & adapters substrate** so the domain speaks intents, never drivers (ADR‑015). Owns the port trait definitions, the device registry, capability probing, graceful degradation, and the **future robot‑arm** no‑op port (ADR‑021). This is what makes hardware variety survivable and the arm a drop‑in.

### 2. Responsibilities
- Define ports: `BarcodeReader`, `DocumentPrinter`, `OcrEngine`, `ColdChainSensor`, `MessagingCourier`, `DispenseActuator`, `Clock`, `IdGen`, `Rng`.
- Discover, probe, and register devices; expose capabilities; provide stub adapters (M0) and graceful fallback.
- Emit device‑health events feeding Standing Awareness; host the composition‑root wiring (DI).

### 3. Owned entities
None (infrastructure) — owns the **device registry** and port/adapter wiring.

### 4. Screens
No destination — **device setup** lives in Administration/Settings (Module 15): pair/probe scanner, printer, sensor; show health. Device‑down states surface in Standing Awareness.

### 5. State machines
- **Device:** `Unconfigured → Configured → (Connected ⇄ Degraded) → Disconnected`. `Degraded` keeps a fallback path (e.g., manual entry, PDF‑to‑disk).

### 6. Events
**Publishes:** `DeviceConnected`, `DeviceDegraded`, `DeviceDisconnected`. **Consumes:** setup commands from Administration.

### 7. Commands
`hardware.probe` · `hardware.register(device)` · `hardware.setActive(port, adapter)` · `hardware.test(port)`. Ports are injected at the composition root, not constructed in `/core` (Standards §6).

### 8. Queries
`hardware.getDevices()` · `hardware.getCapabilities(port)` · `hardware.getHealth()`.

### 9. Database tables
`devices` (`port`,`adapter`,`vendor`,`status`,`caps`) · `device_config` — operational, not audit‑critical. Secrets (e.g., courier tokens) live in the **OS keychain**, never here (ADR‑022).

### 10. Dependencies
Kernel; consumed by **all** subsystem modules (OCR/Barcode/Printing) and by Inventory (sensor) and Billing (future actuator). It is the lowest layer; it depends on nothing but the OS.

### 11. External interfaces
OS device APIs (USB/HID, serial, camera, system print, sensor); the WhatsApp courier and sync relay are also reached via ports defined here. The **robot arm** is a future adapter of `DispenseActuator` consuming `BatchPickRequested` (ADR‑021).

**Phones as scanners (ADR‑024/025).** A phone is a paired device, not a driver: it pairs once by scanning a QR on a shop PC, carries a revocable device key limited to scanner work, reads strips on the phone itself and sends the reading stamped with the bill it was taken for. The shop server only matches and records; a person confirms. Pairing, revoking and the shop‑network listener live in Settings (Module 15); see `app/backend/SECURITY.md` for the network and trust details.

**The phone as a scanner for a PC screen — stations, mat, measurement (ADR‑026).**
- *Station.* A PC screen (the Counter, or a receiving bill) reports what it is doing (`PUT /station/{id}/state`, every change + a 20 s heartbeat; idle after 90 s). The phone is bound to one station when it pairs and asks `GET /station/current`; **the server decides what a scan is for from that mode** — the phone never says. A Counter scan answers the cashier (same path and confidence rules as the PC camera); a receiving scan is recorded as a proposal on the screen's bill. Results are queued per station until the screen acknowledges them, each scan id once (resends return the stored answer), and the screen is nudged over the `station:<id>` change topic. A phone can follow only its own station.
- *Where reading happens.* Unchanged from ADR‑024: the phone reads strips on‑device and sends text (the PC does only catalogue and shelf/bill matching); a phone that cannot read sends the photo and **this PC's reader** reads it (`COUNTER` priority for sales, `RECEIVING` for bills, `MAT` for mat slots). One matching pipeline, one database, nothing stored on the phone beyond its outbox.
- *Candidate lists, not the whole catalogue.* Receiving matches against the bill's lines; Counter against the shelf batches of the identified medicine.
- *Marker mat (receiving).* A printed sheet with four ArUco corner markers (DICT_4X4_50; ids 0–3 for `a4-6`, 4–7 for `a3-20`) and numbered slots — A4 landscape, 6 slots (2×3, ~138×47 mm) for production, A3 landscape, 20 slots (5×4, 80×57 mm) for testing. One photo → markers → one homography → each slot cut from the **full‑resolution** photo → read at `MAT` priority → recorded as a scan on the bill, proposed, never accepted. "Rescan slot n" re‑reads just that slot (its earlier unconfirmed scan is discarded). Three markers are tolerated with a warning; fewer is refused with what was seen. Design point: ~6 strips per photo (≈13 px/mm at 12 MP, 2 mm print ≈ 26–30 px tall); the reader needs ≥ 20 px, so 12–20 strips per photo are *tested*, not assumed — the PC warns when text is too small.
- *Glare.* The phone torch sits on the lens axis (worst angle for foil) and at ~40 cm adds little over room light, so torch **off / on / on + crossed polariser film** are three measured settings, not a default. A side‑lit tray is deferred until the first measurements.
- *Measure first.* A phone in trial mode logs how each strip was taken (phone model, camera capability profile, strategy A/B/C, torch, exposure/ISO, resolution, strips per photo, slot, attempt, light) beside the trial; strips are judged against the strip itself; `/strip/experiment` and `python -m rxpharma.tools.experiment_report` compare every way of capturing (phone settings, PC webcam, a camera gun later) against the bar: **right batch ≥ 99 %, nothing wrong accepted without a person, second aim on < 10 % of strips** (≥ 100 judged strips before a verdict is given); time per strip is reported.
- *Out of scope:* iPhone, finding strips placed anywhere, bottles and glass‑moulded print, the side‑lit tray.

**PC roles and minimums.** Measured: the reader needs ~0.6 GB at its peak per phone photo (two at once ~1.3 GB); the backend ~0.1 GB; the RxPharma window 0.3–0.5 GB. The reader runs only on 64‑bit Windows.

| Role | Minimum | Notes |
|---|---|---|
| Shop server (holds the database) | 64‑bit Windows 10/11, 4 GB | 8 GB if it also reads photos (webcam, camera gun, phones that cannot read, scanned bills). Cable to the router, UPS, never sleeps. |
| Client counter PC | 64‑bit Windows 10/11 | 2 GB only as a client that never reads (camera reading switched off; use a phone at that counter) — to be confirmed on real hardware. |
| Phone | Android with a rear camera that focuses at 10–15 cm | Reads strips itself; tested first on an OPPO F23 5G (Android 15). |

### 12. Business rules
The domain never imports a driver (ADR‑015). Time, RNG, and IDs are **injected ports** — `SystemTime::now`/`Uuid::new` are banned in `/core` (Standards §6.3). A missing device **degrades gracefully** to a manual/fallback path, never a blocked workflow. The robot arm actuates only **human‑confirmed** decisions (ADR‑016/021).

### 13. Validation rules
A registered adapter must satisfy its port's capability contract; `setActive` validates capability match; probe results validated before registration. Ports are coarse and intent‑shaped (no device specifics leak).

### 14. Edge cases
No device present → stub/fallback (manual, PDF, "no record"). Device unplugged mid‑use → `Degraded`, fallback engaged, awareness raised. Unknown vendor → generic adapter or manual. Sensor silent → honest "no record" (Inventory). Future arm added → new adapter, **zero domain change**.

### 15. Performance requirements
Per C‑5. Probing is async and off the hot path; port calls add negligible overhead; a degraded device must fail fast to its fallback (no hangs at the counter).

### 16. Offline behaviour
Per C‑6 — **fully offline**; all local devices work without a network. Network‑bound ports (courier, sync) are the only ones that require a link, and always behind a queue.

### 17. Recovery behaviour
Per C‑7. The device registry is rebuildable; on restart, adapters re‑probe and reconnect; in‑flight device operations fall back rather than hang.

### 18. Testing requirements
Unit (registry, capability matching, degradation logic). Integration (stub adapters drive every consumer from M0; real‑adapter smoke). Architecture test (no driver import in `/core`; `now()`/`Uuid::new` banned in core). Offline (all local ports). Recovery (re‑probe on restart). Robot‑arm no‑op (consumes `BatchPickRequested`, changes no domain code).

### 19. Acceptance criteria
Every subsystem runs on stub adapters from M0; the domain never references a driver, clock, or RNG directly; a missing/unplugged device degrades to a fallback, never a blocked workflow; the future robot arm is a drop‑in `DispenseActuator` adapter with **zero** domain change; DoD per C‑8.
