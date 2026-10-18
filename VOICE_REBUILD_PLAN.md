# RxPharma voice rebuild: plan and progress tracker

This file is the single source of truth for the rebuild. It is updated whenever a task starts, finishes or changes.
If a session is lost, read this file first, then continue from **Current status**.

Legend: `[ ]` not started, `[~]` in progress, `[x]` done, `[!]` blocked or needs a decision, `[-]` dropped.
Sizes: S under a day, M 1-3 days, L more than 3 days.

---

## Current status

### Update 2026-10-18, 17:30 (a session was cut off mid-work and this one took over; it is the newest and overrides the older notes below where they differ)

The project **is under git now** (`main`, commits `b250090` to `48640b3`), so the overwrite problem below can be recovered from. Work done since the notes below were written:

- **Done and committed:** Phase 5 (provisional sales: provisional lot per bill line, tagged unverified in the batch picker, re-pointing on amendment, the "check it first" note when a printed bill includes an unchecked line, review list), P2 (confirm-columns panel, mapping saved per distributor), P4 (same batch from two bills offered once; a sale spills across lots), P5 (column-migration helper, GSTIN in the duplicate check), P6 (`BillCheck` screen replaces the camera-era receiving screen), P3 (new "Stock trail" screen: batch evidence, offer history, new names on bills, sold-before-checking, sale-return evidence with prescriptions), P10 (Android: strip reader, mat and OCR modules removed; prescription capture added), P11 (master distributor names).
- **Phase 4.6 and 4.7 done (P13 went ahead, under git):** the scan, strip, mat, presence, trial and reader paths, the camera endpoints (`/strip/*`, `/capture`, `/receiving/*`) and their tests are gone; the counter and receiving camera UI is gone (6.8 done). Old events stay replayable. A phone can now only attach prescription photos (`/prescriptions`, `/me`, `/health`, the allowed queries); it can no longer send commands. Two tests in `test_access_api.py` and `test_device_pairing.py` were rewritten for this; the camera-only tests were deleted.
- **1.5 done:** `rapidocr-onnxruntime` moved from `requirements.txt` to the optional `requirements-ocr.txt`. Without it a scanned PDF bill is left for a person to enter; everything else works. The code that reads scanned bills (`mailbox/ocr.py`, `reading*.py`) stays for that reason.
- **Test status (re-run after the above):** backend **403 passed, 1 skipped** (down from 473 because the camera tests were deleted on purpose); frontend typecheck clean, `npm test` **47/47**; desktop **9/9**. Android unit tests were **not run** (no Android toolchain on this PC).
- **Still open:** 1.3 installer (P1: electron-builder + embedded Python is not built), the voice work (6.1, 6.2, 6.4 to 6.6; blocked on P9, the engine choice and real recordings), Phase 7 (ordering), 8.2 and 8.3 (prescription fields and earlier fills, Q1), 9.2 (recall by batch), 10.3 (catalogue confirmation screen), Phase 12 (corpus, metrics, migration, shadow mode, docs), 4.3/P7 (what Hold does), 4.5/P8 (credit notes). `docs/phone-scanner-mat.md` and `docs/strip-reader-observations.md` describe retired work and should be archived or deleted (12.5).

### Older notes (written before the update above; the camera and "not under git" statements are out of date)

- **Last updated:** 2026-10-18 (afternoon, autonomous work while you were away; things needing you are in section 4a "Pending decisions")
- **WARNING, files overwritten by something outside this work.** At 12:56:07 on 2026-10-18 nine files were rewritten with older content in the same second: backend `mailbox/parser.py`, `mailbox/service.py`, `mailbox/__init__.py`, `kernel/ports.py`, `contracts/mailbox.py`, `tests/test_mailbox.py`; frontend `src/types.ts`, `src/screens/MailImport.tsx`, `src/styles/tokens.css`. VS Code Local History shows the same nine files changing together at 2026-10-09 18:46:44 and 2026-10-12 20:34:34 too, so this has happened before and is likely to happen again. Cause unknown (the folder is not under git; not caused by this work). **Fix needed on your side:** find what restores those files (a sync or backup tool, a scheduled restore, a "discard changes" action) and put the project under git so work can be recovered.
  - **Recovered:** all of it, by rebuilding. Backend Phase 2 work re-applied and extended; the frontend bill fields, warning box and CSS fallback restored; `frontend/src/types.ts` rebuilt from the backend contracts and the screens' usage (added `HeldBatch`, `SpokenResult`, `SpokenCandidate`, `StationResult`, `MatLayout`, `ScanView`, `PresenceView`, and the missing fields on `SaleView`, `SaleLineView`, `BatchRef`, `ReceiptView`, `InvoiceLineView`). `npm run typecheck` passes again. The rebuilt types follow today's backend, so they may differ slightly from the lost file where it had looser or extra types; typecheck and the build are clean, which is the check available.
  - `tests/test_mailbox.py` was reverted to an August version. It passes; anything an earlier session added to it is gone, so re-check that file if you remember extra mailbox tests.
- **Phase in progress:** the backend side of Phases 3, 4, 6 (voice parsing), 8 and 9 is built and tested; what is left in each needs a screen or a decision from you (section 4a). Phase 2 is done except the confirm-columns screen (P2). Phase 1: 1.3 and 1.8 done on the shell side, 1.5 waits on 4.6.
- **Next step:** your call on the pending decisions in section 4a. The ones that unblock the most are **P6** (receiving screen), **P3** (where evidence, offer history and prescriptions appear) and **P12** (provisional sales, Phase 5). Not started on purpose, because each is large or irreversible without your say: Phase 5 (P12), retiring the camera code (4.6/4.7, P13), the installer (P1), Android (P10).
- **Ordering note:** 1.5 (remove OCR from the default install) depends on 4.6 (retiring the scan paths), so it stays after it. Windows floor is Windows 10 (D16): 1.7 dropped.
- **Test status:** backend: **473 passed, 1 skipped, 0 failed** (before the last small additions, which were re-run on their own files and pass). Frontend: typecheck and build pass; `npm test` 79 pass, 2 fail (the same 2 `ReceivingResume` tests as before the overwrite, in the camera-era screen). Desktop: `npm test` 9/9, and the Electron 43 runtime test passes.
- **Code changes made so far:** `app/desktop` (Electron 43.7.9, `main.js` with bundled-Python lookup, tests); `app/frontend` (`vite.config.ts` target, CSS fallback, bill-warning box in `MailImport.tsx`, "Check all as billed" button in `ReceiveCheck.tsx`, `types.ts` rebuilt); `app/backend` (`requirements.txt` + xlrd; `kernel/ports.py`, `kernel/projection.py` (one-time backfill), `kernel/devices.py`, `mailbox/` (`parser.py`, new `tabular.py`, `__init__.py`, `service.py`), `contracts/mailbox.py`, `contracts/m2.py`, `receiving/` (`handlers.py`, `aggregate.py`, `projectors.py`, new `billcheck.py`), `inventory/` (`handlers.py`, `spoken.py`, new `indic.py`), new contexts `ledger/` and `prescriptions/`, new `api/prescriptions_api.py`; new tests `test_bill_import_medica.py`, `test_bill_columns.py`, `test_bill_import_pdf.py`, `test_ledger.py`, `test_bill_check.py`, `test_spoken_indic.py`, `test_prescriptions.py`, and `tests/data/`)

---

## 1. Goal

Replace the camera/OCR strip-reading design with a voice-assisted, bill-driven one.

- **Receiving:** no voice, no camera, no barcode printing. The distributor's bill is the expected list. The pharmacist eyeballs the strips, edits any line that differs, and marks it Verified.
- **Selling:** the pharmacist says or types the medicine name, then chooses the batch. Nothing is enforced.
- **Ledger:** evidence that, per product and batch, `received (all bills) - sold = on hand`, with the supporting bills.
- **Principle:** the app automates manual work. It never enforces a choice or decides on the pharmacist's behalf.

## 2. Decisions made (with date)

| # | Decision | Date |
|---|---|---|
| D1 | Receiving is per distributor. No voice. Pharmacist verifies by eye against the bill. No barcode printing or sticking. | 2026-10-18 |
| D2 | The batch ledger is pooled across distributors. The same batch can come from several distributors. We only need received, sold and remaining per batch. Batch numbers are unique per product. Goods never arrive without a paper bill. | 2026-10-18 |
| D3 | Discrepancy handling (Accept, Amend, Return, Hold) is the pharmacist's business decision. The app provides the options and records the choice. | 2026-10-18 |
| D4 | No enforcement while selling: no forced FEFO, no complaints about splitting loose tablets across batches, sales from an empty batch are allowed and flagged. FEFO is only a default sort. Loose sales are allowed for products that can be sold loose. | 2026-10-18 |
| D5 | H1/NRx sales: attach a prescription photo (taken on the phone) to the bill. The photo is stored only, no OCR. Structured fields are decided later (matched to the bill number). | 2026-10-18 |
| D6 | Sale returns: show evidence only (our bill, this customer's history, whether the batch was ever received). The pharmacist decides. | 2026-10-18 |
| D7 | Outside-stock purchases (retailer transfers, cash purchases) are deferred to the backlog. | 2026-10-18 |
| D8 | Provisional state: unverified bill lines are sellable and appear in the batch picker tagged **unverified**. The sale is recorded against the printed batch immediately and re-pointed if verification changes the batch. If a customer asks for a printed bill from an unverified line, ask the pharmacist to verify first. | 2026-10-18 |
| D9 | Costing for PnL is a weighted average per batch across all bills, using the net taxable amount per strip. | 2026-10-18 |
| D10 | Unresolved provisional lines are kept in a list. When everything else is verified, the pharmacist is asked to review them. | 2026-10-18 |
| D11 | Platform floor is **Windows 8.1**. The app must also run on Windows 10 and newer. | 2026-10-18 |
| D12 | Target machines: Windows 8.1 or newer, 2-4 GB RAM. Phone and headset (under 500 INR) are acceptable for voice. Language: Hindi and Marathi mostly, Hinglish rarely. | 2026-10-18 |
| D13 | Catalogue: build from public sources, and also build up over time from bills. Provision for both is required. | 2026-10-18 |
| D14 | Bill formats: CSV, XLS and PDF. Only 2-3 distributors send anything other than the Medica-style CSV, and those send PDF as well. Distributors use different billing software, so CSV columns differ. | 2026-10-18 |
| D15 | The red-underlined batch numbers on the printed bill mean nothing for us. Ignore them. | 2026-10-18 |
| D16 | **Supersedes D11's floor:** build for Windows 10 and newer. Windows 8.1 is no longer a target (no testing on it). The pharmacist must never install Python, pick a version or edit environment variables: the installer ships everything the app needs (bundled Python runtime, installed by the app's own setup, no PATH changes). | 2026-10-18 |
| D17 | Bill import must be **generic, not per-distributor**. There are 120+ distributors locally and 5,000-10,000 in Mumbai, so samples cannot be collected for each. Columns differ in order and name, but the attributes are the same (product, pack, batch, expiry, qty, free, rate, MRP, discount, GST, amount). The importer maps columns by header synonyms and by content, shows the mapping for confirmation the first time, and saves it per distributor. | 2026-10-18 |
| D18 | No scraped master catalogue. The master catalogue is **built from daily ordering and bills**: every product name seen with a distributor is accumulated. This also records, per distributor and product, the rate, discount and scheme over time, which feeds ordering analytics. | 2026-10-18 |

## 3. Facts verified in the repo and environment

- The backend (FastAPI, Python 3.12, event-sourced) already has: receiving (import invoice, receipt, verify line, discrepancy, credit note, accept), inventory (products, batches, spoken-request interpretation in `inventory/spoken.py`, returns, recall, cold chain), billing with an H1 register, mailbox bill importer (`mailbox/parser.py`, ranking CSV, then xlsx, then xls, then PDF).
- Spoken counter requests exist as **text** interpretation only (`inventory.interpretSpoken`, `inventory.matchSpokenBatch`). There is no real microphone recognition yet.
- The existing importer reads the sample Medica CSV correctly (7 lines, amounts add up to the invoice total). It cannot read `.xls`. It reads **no lines** from the sample PDF and picks the gross amount (2391.57) instead of the invoice total (2332.90).
- The CSV has 75 columns. The importer currently drops free qty, scheme amount, discount %, GST %, HSN, distributor product code (`PrCode`), and the net taxable amount.
- Real cost per strip is not the listed `Rate`. Example: FERTYL rate 71.79, but taxable amount 174.09 for 3 strips = 58.03 per strip (scheme 35.90 plus 3% cash discount).
- Camera and OCR code to retire: `receiving/scans.py`, `scan_handlers.py`, `strip.py`, `mat.py`, `mat_service.py`, `presence.py`, `trials.py`, `reader.py`, `mailbox/ocr.py`, `reading*.py`; frontend `StripCamera`, `ScanResolution`, `MatPanel`, `PhoneScannerBadge`; the Android `:ocr` module and mat code.
- The desktop shell uses `electron ^32`, which needs Windows 10 or newer. Electron 22 (Chromium 108, Node 16) is the last Electron release that runs on Windows 8.1.
- Python 3.12 runs on Windows 8.1 (not on 8.0). Windows 8.1 needs the Universal C Runtime update installed.
- The backend test suite passes at the start of this work (baseline).
- Desktop `main.js` uses the global `fetch` in the main process, which does not exist in Node 16.

## 4. Open questions and risks

| # | Item | Status |
|---|---|---|
| Q1 | Prescription structured fields (what is mandatory). Decide after the upload provision exists, with the pharmacist association's guidance. | Deferred |
| Q2 | Catalogue sources. | **Closed by D18**: no scraping; build from orders and bills. Public lists (NPPA ceiling prices) stay optional. |
| Q3 | Speech engine choice (on-phone Android recogniser vs a small offline PC engine) needs a measured spike on Hindi, Marathi, Indian English. | Open (task 6.1) |
| Q4 | Other distributors' layouts. | **Closed by D17**: generic header and content mapping, no per-distributor adapters (task 2.6). |
| Q5 | Meaning of the `MCode` column in the Medica CSV. In the sample it is the same as `PrCode` on 2 lines (10808, 1647), a different 7-8 digit number on 4 lines (e.g. 32034170) and blank on 1. It looks like a second product code (possibly a master or national code) but this is a guess. Not used. Ask the distributor if it matters. | Open, not needed |
| Q6 | Meaning of the `SchQtyAdjInAmt` column. | **Resolved**: it is the scheme quantity, in strips, given as a reduction in amount instead of free goods. 0.5 x Rate = scheme amount: 0.5 x 71.79 = 35.90 (FERTYL), 0.5 x 130.29 = 65.15 (MARVELLA LP). The printed PDF shows the same thing in its **DISC QTY** column, as the amount (35.90, 65.15) rather than as 0.5 strips; the PDF has no column named `SchQtyAdjInAmt`, `MCode` or `PrCode`, because those are internal codes that exist only in the data file. `SchRate` and `SchPer` are 0 on these lines. Confirmed by arithmetic: (215.37 - 35.90) x 0.97 (3% cash discount) = 174.09 taxable. Use as a cross-check; the net taxable amount already includes it. |
| R1 | Electron 22 no longer gets security fixes. | **Closed**: moved to Electron 43 (task 1.8). |
| R2 | Chromium 108 UI compatibility. | **Closed by D16** (Windows 10+); the `chrome108` build target is still in place and is safe, can be raised. |
| R3 | Voice raises wrong-product risk (look-alike names). Mitigation: parsed preview and explicit confirmation, never auto-commit. | Design rule |
| R4 | Excel or CSV round-trips can corrupt batch numbers (`12E3`, leading zeros). Read CSV as plain text. | Task 2.5 |

### 4a. Pending decisions (for you)

Work that needs your call is parked here and skipped, so nothing else waits on it. Each says what I will do by default if you just say "go".

| # | Decision | Why it matters | Default if you say go |
|---|---|---|---|
| P1 | **Installer tool** for the bundled-Python app (1.3). | Needed to hand the pharmacist one installer. The shell already finds the bundled Python and keeps data in the user profile. | electron-builder with an NSIS installer; a script assembles an embedded Python 3.12 and installs `requirements.txt` into it. Wait for 1.5 first so OCR packages are not shipped by default. |
| P2 | **Confirm-columns screen** (2.6). When a bill's columns are only guessed, how should the pharmacist confirm them? | The mapper flags a guess but cannot yet remember a confirmation. | A small panel in the bill preview: each guessed column shown with a dropdown of attributes, "Save for this distributor". Mapping stored per distributor by header fingerprint. |
| P3 | **Where the ledger, evidence and offer history appear** in the UI (Phase 3, 2.7, 10.3, 10.4). | The queries exist and are tested; nothing shows them. | Batch evidence as a side panel from a batch in Inventory; offer history as a table in the ordering screen; "new names seen on bills" as a list in Catalogue. |
| P4 | **Same batch from two bills at the counter.** Today it is two stock lots, so the batch picker shows the batch twice; D4 also wants a sale to span batches without complaint. | Changing batch identity or the counter is a core change. | Keep lots separate; in the batch picker merge lots of one batch number into one row (summing quantity) and draw from the earliest-expiring lot first. |
| P5 | **Vendor GSTIN in the duplicate check** (2.4b) needs a column in an existing table, and there is no migration step. | Without it, two distributors with the same bill number and date would be refused as duplicates. | Add a tiny migration helper that adds missing columns on startup, then use it. |
| P6 | **Receiving screen redesign** (4.1, 4.2 front end). The current screen is built around the camera. | The backend for "check all as billed" is done and has a button; the screen decides how the pharmacist works. | Replace the camera panels with a plain checklist: each bill line with Verified, edit, amend (with the reason), and the "Check all as billed" button; discrepancy outcomes as four buttons. |
| P7 | **What "Hold" does to stock** (4.3). | A held line could be kept out of sale (the `segregated` state exists) or only noted. | Only noted on the discrepancy; no stock change. |
| P8 | **Credit and debit notes** (4.5): who raises them for a rate amendment, and how they are matched to payments. | Amendments record the value change; the accounting around it is a business rule. | Show each amendment's value change next to the distributor's account and let the pharmacist tick "note raised". |
| P9 | **Voice: engine and corpus** (6.1, 12.1). Needs real Hindi and Marathi recordings and a measured test on the shop PC and the phone. | The Hindi/Marathi spellings and the transliteration are untested against real speech. | Run the spike with 50 recorded utterances from the pharmacist and staff, then fix the word lists from what fails. |
| P10 | **Android work** (11.x, and the phone side of 8.1). Removing the strip reader and mat modules and adding prescription capture needs the Android toolchain, which is not set up here. | The backend is ready for the phone. | Do 8.1's capture screen first (smallest), then remove the camera modules after 4.6. |
| P11 | **Distributor identity.** Names are compared on letters and digits, so `KAMAL MEDICO PVT. LTD.` and `KAMAL MEDICO PVT LTD` match for codes and history, but the bill itself still records the name as printed, so the same distributor can appear spelt two ways in the receiving lists. | Matching on the GSTIN or the registered email would be exact. | When a bill arrives from a sender in the distributor master, use the master's name for the invoice. |
| P12 | **Provisional sales (Phase 5, D8/D10).** Selling from an unverified bill line means stock lots must exist before the goods are checked, which changes how stock is created and how a later amendment re-points sales. | It touches the core of receiving, inventory and billing together, and a mistake here corrupts stock. | Create a provisional lot per bill line at import, tagged unverified, shown in the batch picker; verifying unchanged confirms it, amending re-points the sales by a compensating event. Needs your agreement on the shape before I build it. |
| P13 | **Retiring the camera code** (4.6, 4.7, then 1.5 and 6.8). Deleting the scan, strip, mat, presence and trial paths, their tests, and the OCR packages. | Irreversible, and the project has no version control and has been overwritten three times; removing code is the one thing I will not do unattended. | After the project is under git: remove in the order listed in the plan, keeping old events replayable, and run the full suite after each step. |

---

## 5. Task list

### Phase 0: Decisions and baseline
- [x] 0.1 Windows floor decided: 8.1 and newer (D11).
- [x] 0.2 Sample bills: Medica CSV, XLS and PDF received. Others are rare and always send PDF too (D14).
- [x] 0.3 Catalogue source decided in principle: public sources plus build-up from bills (D13). Legal check still open (Q2).
- [~] 0.4 Record a baseline on a 2 GB-class machine. (S)
  - Done on the dev PC (Windows 11, 15.6 GB RAM): backend tests **412 passed, 1 skipped in 91 s**; idle backend process about **110 MB** working set (startup healthy in under 40 s).
  - Still to do: repeat the memory and CPU check on a real 2 GB Windows 8.1 machine or VM.
- [x] 0.5 Create this tracking file.

### Phase 1: Platform floor and footprint (Windows 8.1 and newer, 2-4 GB RAM)
- [x] 1.1 Pin the desktop shell to Electron 22.x (works on Windows 8.1, 10 and 11). Done: `app/desktop/package.json` and lockfile now use exactly `22.3.27`. (M)
- [x] 1.2 Port `app/desktop/main.js` to Electron 22 / Node 16. Done: added a `nodeFetch` fallback (Node `http`) used when the global `fetch` is missing; the runtime test script no longer needs the global `fetch`. Verified: `node --test tests/printing.test.cjs` 4/4 pass, and `electron tests/printing-runtime.cjs` under Electron 22 passes against a running backend (built UI loads in Chromium 108, preload bridge works, both print layouts render). (M)
- [~] 1.3 Bundled Python (D16). **Done in the shell:** `main.js` now uses the Python shipped in the app (`resources/python/python.exe`) when it is there, runs the backend from `resources/backend` with that folder put on the path explicitly (an embedded Python ignores `PYTHONPATH`), and when installed keeps the database, bills and print output in the user's profile folder instead of the read-only install folder (`RXPHARMA_PYTHON` overrides; a source checkout still uses `.venv`). `desktop/tests/runtime.test.cjs` covers this (5 tests). Layout the installer must produce: `resources/{python, backend, frontend/dist}`. **Still to do (pending decision P1):** the installer itself and the script that assembles the embedded Python 3.12 with the backend dependencies. It waits on 1.5 so the installer is not weighed down by the OCR packages. (M)
- [x] 1.8 Electron upgraded 22.3.27 to **43.7.9** (exact pin; Windows 10+, Node 24, Chromium 150). `package.json` and lockfile updated; `nodeFetch` fallback and unused `Buffer` import removed from `main.js`; runtime test uses global `fetch`. Verified: `node --test tests/printing.test.cjs` 4/4 pass, and `electron tests/printing-runtime.cjs` passes against a live backend (built UI loads, preload bridge works, both print layouts render). Vite target left at `chrome108` (safe; can be raised later). Note: Electron 43 is the last release with 32-bit Windows builds; Electron 44 drops them. If any pharmacy PC runs 32-bit Windows 10, stay on 43.x. (M)
- [x] 1.4 Frontend build target set to `chrome108` in `app/frontend/vite.config.ts`. Audited CSS and JS for features newer than Chromium 108: only `color-mix()` (Chrome 111) was found, in `tokens.css`; a plain `rgba` fallback line was added before it. `:has()`, `@container` and `dvh` are all supported in 108. No newer JS APIs in source or in the built bundle. Typecheck and build pass. (M)
  - Note: `npm test` in `app/frontend` gives 79 pass, 2 fail. The 2 failures are in `tests/ReceivingResume.test.tsx` (cannot find a "Resume" button). My edits only touch CSS and the build target, which those tests do not use. They are in the camera-era receiving screen that Phase 4 replaces. To be re-checked then.
- [x] 1.5 Remove `rapidocr-onnxruntime` and the reading worker from the default install. Keep OCR only as an optional extra for scanned PDFs, if at all. Done: moved to `requirements-ocr.txt`; the reader reports itself unavailable when the package is absent. (M)
- [~] 1.6 Memory budget. Measured on the dev PC (Windows 11): the backend idles at about **113 MB** working set with 27 threads, against 110 MB at the start of this work, so the new read models and the ledger add almost nothing; the photo-reading worker holds 4 MB until it is asked to read (the OCR engine is only loaded then). Not yet measured: under a busy counter, or on a real 2 GB machine (the rest of 0.4). (S)
- [-] 1.7 Windows 8.1 acceptance test dropped (D16). Acceptance is now Windows 10/11, on a 2-4 GB machine, later.

### Phase 2: Bill import (CSV first)
- [x] 2.1 Read legacy `.xls` files. Done: `xlrd` added to `requirements.txt` and `_excel` in `mailbox/parser.py` now routes `.xls` through it. The sample `.xls` reads identically to the CSV. (S)
- [x] 2.2 Complete the Medica CSV adapter. Done: free qty, net taxable amount (net amount less printed GST), GST rate, HSN, distributor product code (`PrCode`), manufacturer, and both GSTINs are read and carried through `mailbox.recordParsed`, `mailbox.getBillLines` and `receiving.importInvoice` into the `InvoiceImported` event. Read models and the weighted-average cost use them from Phase 3. The scheme amount is not read directly; the net taxable amount already includes it (Q6 still open). (M)
  - **Bug fixed on the way:** the CSV prints expiry as a full date (`31/05/2028`), which the bring-in step could not read, so every CSV line reached receiving with a blank expiry. Expiry is now normalised to MM/YY (`_norm_exp`).
- [x] 2.3 Self-checks on import. Done: warnings, shown in the bill preview before "Check against the goods", for lines that do not add up to the invoice total (beyond rounding), and for lines missing a batch, expiry or MRP. They never block: the pharmacist decides. Quantity-total check is not done for CSV because the file does not print one. (S)
- [x] 2.4 Duplicate and wrong-buyer guards. Done: the duplicate check is now distributor + invoice number + **date**, so a new financial year reusing a number is not refused. A bill addressed to a GSTIN other than the shop's (Settings > pharmacy GSTIN) shows a warning. Vendor GSTIN is stored on the invoice but is not yet part of the duplicate check (no schema change available; see 2.4b). (S)
- [x] 2.4b Vendor GSTIN is part of the duplicate check; a small migration helper adds missing columns on startup (`test_migrations_and_identity.py`). (S)
- [x] 2.5 Batch numbers survive import. The CSV is already read as plain text. For spreadsheets, an all-digit batch stored as a number (505099) is no longer rendered as "505099.00" (`_clean_batch`). `12E3` and leading zeros are kept. (S)
- [~] 2.6 Generic column mapper (D17), replacing per-distributor adapters. (L)
  - **Done:** `mailbox/tabular.py`. Header synonyms per attribute (product, pack, manufacturer, batch, expiry, qty, free, rate, MRP, net amount, taxable, GST % and amounts incl. CGST/SGST/IGST split, HSN, product code, plus bill-header columns: invoice no and date, vendor, invoice amount, vendor and buyer GSTIN), ignoring case, spaces and punctuation. Exact-synonym matching with scores, so look-alikes (`SchRate`, `GrsAmt`) are never taken for `Rate` or the net amount. Any column order; title lines above the table are skipped (first 30 rows). Content fallback for an unlabelled expiry, product and quantity column; a guessed column lowers the confidence and adds a warning in the bill preview. The Medica CSV and XLS are the regression tests; `tests/test_bill_columns.py` covers Qty-first, other vocabulary, reversed order, title lines, look-alike columns, a guessed expiry, an unreadable file and the CGST/SGST split (8 cases).
  - **Still to do (pending decision P2):** save a confirmed mapping per distributor (header fingerprint) and a one-time "confirm columns" screen when confidence is low. Today a guess is only flagged, not confirmable. Also: more labels as real files arrive. Since the first version, the mapper also understands the header styles of Marg-like, Busy-like, Tally-like and abbreviated exports (7 styles in the tests), and the CSV reader accepts semicolon, tab and pipe separators and Windows-1252 text, not only UTF-8 with commas. A European decimal comma ("25,00") is not handled; Indian exports use a point.
  - Header synonym dictionary per attribute (product, pack, batch, expiry, qty, free, rate/PTR, MRP, discount, GST, HSN, amount, product code, manufacturer), case, spacing and punctuation insensitive.
  - Content-based fallback when headers are unknown: expiry looks like a date or MM/YY, batch is alphanumeric, MRP is the largest price column, qty is a small integer, and so on.
  - Handles any column order, and header rows that are not on line 1 or with title lines above them.
  - Confidence per column. If low or a required attribute is missing, show the mapping once for the pharmacist to confirm or fix; save it per distributor (header fingerprint) so later bills import without questions.
  - The existing Medica reader becomes the first saved profile and a regression test.
  - Test with synthetic files that shuffle the Medica columns, rename headers and put Qty or Medicine Name first.
- [x] 2.7 Distributor product code to catalogue product mapping, learned once and reused. Done in the ledger context (`contexts/ledger`): `ledger.resolveProductCode` learns a distributor's code for a product only from bill lines a person has checked (never from lines nobody confirmed, so a wrong name match cannot teach itself), compares distributors by letters and digits (so `KAMAL MEDICO PVT. LTD.` and `KAMAL MEDICO PVT LTD` are one), and `receiving.importInvoice` uses it first when binding a line. `ledger.getOfferHistory` records per distributor and product, bill by bill, the listed rate, MRP, free packs and net cost per pack (feeds D18 analytics, 10.4), and `ledger.getUnmatchedNames` lists names seen on bills that match no catalogue product (starts 10.3). No screen uses these yet (see P3). (M)
- [x] 2.8 PDF fallback. Done: a printed invoice's text layer is read into lines (HSN, name, pack, manufacturer, expiry, batch, qty, scheme, MRP, rate, taxable, GST) and agrees with the CSV of the same bill on every figure. The invoice total is the printed amount within a rupee of what the lines add up to (2333.00, not the 2391.57 gross). The DISC QTY column is read as the scheme amount, not a free quantity. The distributor is read from "GST LEGAL NAME". The invoice number and date are in a graphic box with no text in this PDF, so they are taken from the file name (`SI_S-_233396_12102026.pdf` gives `S-/233396`, 12/10/2026) and the preview says so. Missing rows or a wrong unit total raise a warning. The original PDF is already stored with the bill. Tests use the extracted rows (the file itself carries bank details). Limit: this reads the Medica-style printed layout; other PDF layouts need their own rows reader as samples arrive. A scanned PDF still goes to OCR as before. (M)
- [~] 2.9 Tests using the real sample files in `app/backend/tests/data`. `tests/test_bill_import_medica.py` (CSV and XLS of invoice S-/233396, batch-number and broken-file cases, bring-in to receiving, wrong-buyer warning, duplicate check across years), `tests/test_bill_columns.py` and `tests/test_bill_import_pdf.py` (the PDF's rows, checked against the CSV). Other distributors' real files are added when they arrive. (M)

### Phase 3: Ledger and costing
Backend done as a new read-side context (`contexts/ledger`, new tables only, nothing about receiving or selling changed). It fills itself from the shop's existing history the first time (new one-time backfill in `kernel/projection.py`). Queries: `ledger.getBatchLedger`, `ledger.getBatchEvidence`. 12 tests in `tests/test_ledger.py`. No screen shows it yet (P3).
- [x] 3.1 Pooled batch ledger: received minus sold plus adjustments minus withdrawn equals on hand, per product and batch, pooled across distributors (batch numbers compared on letters and digits), with the supporting bills, and a check that it agrees with the shelf record (`agreesWithShelf`). The stock lots are unchanged: the same batch received twice is still two lots at the counter, and the ledger reads them together (see P4 for the batch picker). (M)
- [x] 3.2 Per-batch pack size (from the stock record) and MRP (from the checked bill line) are on each ledger row. (S)
- [x] 3.3 Weighted-average cost per batch from net taxable amounts (D9): taxable value divided by billed plus free packs, weighted by the packs received on each bill. Falls back to the listed rate and says so (`costBasis`). Worked out when asked from the bill lines as they stand, so an amended bill is reflected at once. (M)
- [x] 3.4 Evidence per batch: every purchase bill line (distributor, invoice, packs, free, rate, taxable, GST, HSN), every sale (bill number, quantity, price), every adjustment and withdrawal, and the remaining quantity. (M)
- [x] 3.5 Open-strip tracking: each ledger row gives whole strips and loose units from the base-unit quantity, the same batch from two bills is one row in the picker, and a quantity is drawn from the earliest lot and spills into the next (`test_batch_merge.py`, `CounterSpill.test.tsx`). When the lots together are short the rest is sold anyway and the shelf is flagged for a count (D4). (M)

### Phase 4: Receiving without the camera
Backend done (new `receiving/billcheck.py`; 8 tests in `tests/test_bill_check.py`). One additive screen change: a "Check all as billed" button in the existing check screen. The rest of the screen is still the camera-era design (P6).
- [x] 4.1 Bill checklist screen (`BillCheck.tsx`): product, batch, expiry, pack, MRP and qty per line, with edit, amend and the four discrepancy outcomes (`BillCheck.test.tsx`). A separate per-distributor queue is not built; the receiving list is the existing one. (M)
- [~] 4.2 "Verify all as billed": done in the backend (`receiving.verifyAllAsBilled`) and as a button in the check screen. It takes every unchecked line exactly as billed, counting billed plus free packs; a line it cannot take (no batch, no expiry, no MRP, not matched to a medicine) is left for a person and the reason is shown. Lines already checked by hand are never overwritten. Per-line edit and marking the bill Verified already exist. (M)
- [~] 4.3 Discrepancy outcomes: `receiving.decideDiscrepancy` records Accept, Amend, Return or Hold and shows it with the discrepancy (accept and amend settle it; return and hold leave it open for the credit note or the supplier's answer; deciding again replaces the earlier decision). Nothing is enforced. Not done: the full list of discrepancy kinds as fixed options in the screen; what **Hold** does to stock (P7). (L)
- [x] 4.4 Amend as a recorded event: `receiving.amendLine` keeps the bill's original values, the new values, who changed them (from the signed-in user) and why, and the change in value (`receiving.getAmendments`). Before the goods are in stock any line field can be amended; after, only rate, taxable value and GST (cost corrections), because stock already exists. The bill's value and the batch cost follow the amendment at once. (M)
- [~] 4.5 Credit and debit note tracking for returns and amendments: each amendment records its value change (the figure a note would be raised for) and a credit note can already be expected against a discrepancy. Matching notes to amendments and to payments needs an accounting decision (P8). (M)
- [x] 4.6 Retire the scan, strip, mat, presence and trial paths. Keep old events replayable (tolerant projections). Done (backend and UI). (L)
- [x] 4.7 Remove or rewrite the camera tests. Done; `test_access_api.py` and `test_device_pairing.py` rewritten for the narrower phone scope, `test_reading_worker.py` keeps only the scanned-PDF reader tests. (M)

### Phase 5: Provisional sales (D8, D10)
- [x] 5.1 Unverified bill lines become sellable lots tagged **unverified**, visible in the batch picker. (M)
- [x] 5.2 Verifying a line unchanged confirms the sales already made. (S)
- [x] 5.3 Amending a batch re-points the sales recorded against that line (compensating event). (M)
- [x] 5.4 Printed bill from an unverified line prompts the pharmacist to verify first, without blocking. (S)
- [ ] 5.5 Flag sales when a line is returned or held. No automatic action. (S)
- [x] 5.6 Keep all provisional lines in a list. When all bills are verified, ask the pharmacist to review them (D10). Done (`ledger.getProvisional`, "Sold before checking" tab in the Stock trail screen). (S)

### Phase 6: Counter selling and voice
- [ ] 6.1 Spike: measure Hindi, Marathi and Indian-English recognition on real utterances, on-phone vs on-PC, within the 2 GB budget. Decide the engine. (M)
- [~] 6.2 Push-to-talk input (headset button or hotkey) feeding the existing `interpretSpoken`. Front end done (`hooks/useSpeech.ts`, `RequestLine.tsx`): hold the Talk button or F9, language Hindi, Marathi or English (remembered), the transcript goes to `inventory.interpretSpoken`. It uses the browser's speech engine when there is one. **Not verified on a real PC:** Electron exposes that engine but normally cannot use it (no speech-service key), so inside the installed app the mic may report "needs a connection" and the typed line is the fallback. A headset button is not wired. The engine decision stays with 6.1 and P9. (L)
- [~] 6.3 Marathi and Hindi number words and Devanagari (`inventory/indic.py`, 12 tests in `tests/test_spoken_indic.py`): Hindi and Marathi numbers to 30 and the tens, hundreds with "sau" ("chhe sau pachas" = 650, "chhe pachas" = 650), Devanagari digits, number words, units and "give" ("दे दो" is give, not two), and Devanagari brand names read by sound ("डोलो" = dolo). The order is product, strength, quantity, as before ("dolo 650", "dolo 2"). **The spellings are a starting set, not checked by a native speaker or against recordings**; they need the corpus in 12.1 (P9). (M)
- [x] 6.4 Parsed preview before commit, a clear "not found" path, extra confirmation for look-alike names. Done for spoken requests: "Heard ... / understood ..." with the plan (quantity, unit, batch), the H1 warning, Add or Cancel; a name scoring under 0.95 needs "Yes, this one" and Enter does not take it; "Nothing matches ... say it again or type it". A typed exact brand still goes on by itself. 7 tests in `RequestLineVoice.test.tsx`. (M)
- [~] 6.5 Search the whole catalogue, in-stock items ranked first. Among names within 0.05 of the best match, what is on the rack now comes first (`spoken.py`, 1 test). The typed search over the whole catalogue is not changed. (M)
- [ ] 6.6 Batch choice by voice using pack size, MRP, expiry or the last characters of the batch. (M)
- [~] 6.7 Sales from an empty batch (D4). Selling past zero already works and flags the batch for a count (`needsCount`). New: `inventory.getProductBatches` and `inventory.matchSpokenBatch` take `includeEmpty`, so a batch the record thinks is finished can be offered and found by voice; those batches are marked `empty`. The default picker is unchanged. The counter screen does not ask for them yet (P4). (S)
- [x] 6.8 Remove `StripCamera`, `ScanResolution` and the phone-scanner badge from the counter. Done. (M)

### Phase 7: Ordering
- [ ] 7.1 Voice order lines using the same parser, including the strength/quantity ambiguity. (M)
- [ ] 7.2 Orders for a specific customer: reserve stock on arrival and notify the customer. (M)

### Phase 8: Prescriptions (H1/NRx)
- [~] 8.1 Prescription photo bound to the bill (D5), stored as a photo only. Backend done: new `prescriptions` context, `POST /prescriptions` (a paired phone or the shop PC uploads a JPEG up to 4 MB against a sale id and/or bill number; the bill number is filled in when the sale settles), `prescription.get` by bill number or sale id, and `GET /prescriptions/{id}/photo` for a shop PC only (a phone can upload but not look; health information). A resend keeps the first photo and one record. 5 tests. Not done: the phone-side capture (Android, P10) and showing it in the bill screen (P3-style UI decision). (M)
- [ ] 8.2 Prescription table linked to the bill number. Fields decided later (Q1). Track earlier fills and quantity sold so far. (L)
- [ ] 8.3 Show earlier fills of the same prescription at billing. (M)

### Phase 9: Returns and recall
- [~] 9.1 Sale-return evidence (D6): `ledger.getSaleReturnEvidence` returns our bill (by bill number or sale id), whether the item is on it, whether that batch was ever received here and from whom, how much was sold, and what this customer bought of it before. It decides nothing. No screen yet (P3). (M)
- [ ] 9.2 Check and extend the existing recall by batch: customer list and messages. (M)

### Phase 10: Catalogue
- [-] 10.1 Legal review of scraping: dropped (D18).
- [ ] 10.2 Optional importer for public or licensed price lists (e.g. NPPA). Low priority. (M)
- [ ] 10.3 Master catalogue built from orders and imported bills (D18): every product name seen is added, with spelling variants, pack and manufacturer, and the pharmacist confirms new or near-duplicate names. (M)
- [~] 10.4 Distributor offer history: `ledger.getOfferHistory` (see 2.7). Built from bills; ordering (Phase 7) does not read it yet, and orders placed are not added to it (only received bills). (M)

### Phase 11: Android app
- [x] 11.1 Remove the strip reader, mat and OCR modules. Done in the Android project (not built or tested here: no Android toolchain). (L)
- [x] 11.2 Keep pairing. Add prescription photo capture. Done; the voice front-end waits on 6.1. (L)

### Phase 12: Testing, migration, rollout
- [ ] 12.1 Consented recorded-utterance corpus and a replay harness. Start early. (M)
- [ ] 12.2 Metrics: wrong-product-committed rate (target near zero), time per line, correction rate. (S)
- [ ] 12.3 Migrate existing stock and bills into the new ledger. Stock without a bill is marked opening stock. (L)
- [ ] 12.4 Shadow mode for 1-2 weeks alongside the current flow, then cutover. (M)
- [ ] 12.5 Update docs and architecture decision records. (S)

### Backlog (not planned now)
- [ ] B1 Outside-stock purchases (D7).
- [ ] B2 Distributor price and scheme comparison for ordering.
- [ ] B3 Optional 2D-code strip scanner for strips that carry one.

---

## 6. Suggested order

1. Phase 0, then Phase 1 (platform and footprint).
2. Phases 2, 3, 4, 5. This removes the receiving pain with no voice and no camera.
3. Spike 6.1, then the rest of Phase 6.
4. Phases 8 and 9, then 7.
5. Phases 10, 11, 12. Task 12.1 starts early because collecting the corpus takes time.

## 7. Change log

| Date | Change |
|---|---|
| 2026-10-18 | File created. Decisions D1-D15 recorded. Repo facts and risks recorded. No code changed. |
| 2026-10-18 | 0.4 baseline recorded (dev PC). 1.1 Electron pinned to 22.3.27. 1.2 `main.js` ported to Node 16 (`nodeFetch` fallback); desktop tests and the Electron 22 runtime test pass. Not yet tested on a real Windows 8.1 machine. |
| 2026-10-18 | 1.4 done: Chromium 108 build target, `color-mix` fallback. Frontend tests 79 pass, 2 fail (`ReceivingResume`, unrelated to my edits). 2.1 `.xls` import via xlrd, 2.5 batch-number fix, 2.9 Medica tests started (34 mailbox and Medica tests pass). |
| 2026-10-18 | **Overwrite incident and recovery.** Nine files were reverted at 12:56:07 (see Current status). Backend Phase 2 work re-applied: `.xls`, full CSV fields, import warnings, wrong-buyer warning, batch and expiry fixes, `FileBillParser(reader)`. 2.6 core done as a generic mapper (`tabular.py`, `test_bill_columns.py`). 1.8 done: Electron 43.7.9, runtime test passes. Frontend `types.ts` rebuilt, typecheck clean. Q6 explanation extended with the PDF's DISC QTY column. |
| 2026-10-18 | **Autonomous block (you were away).** 2.7, 2.8 done; Phase 3 backend (pooled ledger, weighted-average cost, evidence, learned product codes, offer history, unmatched names) with a one-time backfill for shops that already have history; 1.3 shell side (bundled Python lookup, user-profile data folder); Phase 4 backend (check all as billed, amend with original/actual/who/why, discrepancy decisions) and a button for the first; 6.3 Hindi/Marathi numbers and Devanagari; 6.7 empty batches on request; 8.1 prescription photo storage and API; 9.1 sale-return evidence; more header styles and separators for the generic importer; 1.6 idle memory measured. Pending decisions P1-P13 recorded in section 4a. Nothing deleted. |
| 2026-10-18 | Decisions D16-D18: Windows 10+ floor with bundled Python (1.3 decided, 1.7 dropped, 1.8 added); generic column mapper instead of per-distributor adapters (2.6 redesigned, Q4 closed); master catalogue built from orders and bills, no scraping (Q2 closed, 10.1 dropped, 10.3-10.4 rewritten). Q6 resolved by arithmetic on the sample (`SchQtyAdjInAmt` x Rate = scheme amount); Q5 still unknown but not needed. |
| 2026-10-18 | **Second take-over (17:42).** The cut-off session had left uncommitted voice work (push-to-talk, preview, stock-first ordering). Checked it, added the missing styles and `RequestLineVoice.test.tsx`, committed. Backend spoken tests 32 pass; frontend 59/59, typecheck and build clean. Voice inside Electron is unverified (see 6.2). |
| 2026-10-18 | **Take-over after a cut-off session (17:00 to 17:30).** Found P2, P4, P5, P6, P10, P11, Phase 5 and the camera UI retirement already committed but not in this file. Finished the backend camera retirement (4.6, 4.7), fixed the six tests that still called removed endpoints, removed a dead presence check from `acceptGoods`, moved OCR to an optional requirements file (1.5). Backend 403 passed, frontend 47/47, desktop 9/9. |
| 2026-10-18 | 2.2, 2.3, 2.4 done. CSV expiry bug fixed (full dates were read as blank). Invoice lines now carry free qty, taxable amount, GST, HSN, product code and manufacturer into the `InvoiceImported` event. Bill preview shows warnings. Duplicate check now includes the bill date. Added 2.4b. Backend 424 pass. |
