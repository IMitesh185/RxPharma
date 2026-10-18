# Phone scanner: the marker mat and the measuring protocol

The phone scans for a PC screen. On the **Counter** you point at one strip; on a **receiving bill**
you can lay up to six strips (one per bill line) on a printed *mat* and photograph them together.
The PC does all the reading and matching and keeps the only copy of the database; a person
confirms every strip against the bill.

## 1. Print the mat

| Mat | Paper | Strips | Slot size | Use |
|---|---|---|---|---|
| `a4-6` | A4 landscape (297 × 210 mm) | 6 (2 × 3) | ~138 × 47 mm | production receiving |
| `a3-20` | A3 landscape (420 × 297 mm) | 20 (5 × 4) | 80 × 57 mm | testing 12–20 strips per photo (short strips only) |

Get the file from **Settings → Phones → Print mat**, from the PC at
`/station/mat-layouts/a4-6.pdf` (or `a3-20.pdf`, `.png`), or on the command line:

```
cd app\backend
.venv\Scripts\python -m rxpharma.tools.print_mat a4-6 mat-a4.pdf
```

Print rules (the marker positions are what the PC measures against):

1. Print at **100 % / "Actual size"**. Not "Fit to page", not "Shrink oversized pages".
2. Check the printed **100 mm bar** with a ruler: 100 mm ± 1 mm. If not, fix the printer scale and reprint.
3. Matt paper, no lamination glare. Keep the four corner squares clean and flat.
4. Stick it to a board or tape the corners so it does not curl; a bent sheet is flagged ("looks bent").

## 2. Using it on a receiving bill

1. On the PC open the receiving bill (the screen tells the phone it is on a bill).
2. On the phone choose **Mat**. The preview says *Detected n/4 markers*.
3. Lay **one strip per box, print facing up**, in any orientation, fully inside its box. Number the strips
   in bill-line order if you like; the PC matches each strip to a line by what is printed on it, not by
   position.
4. Hold the phone **flat above the sheet**, whole sheet in frame, all four corner squares visible.
   Rough distance: A4 about 35–40 cm; A3 about 55 cm. The phone shows *Ready* when the print size is
   enough (text at least 20 px tall; 30 px is comfortable) and the tilt is small.
5. Shoot. Slots show **pending → matched / check / not on bill / unread / empty** as the PC reads
   them (about 1–3 s per strip on a normal PC, longer on a slow one).
6. On the PC (ReceiveCheck → *Mat scan*) confirm each strip. **Nothing is added to stock by the phone.**
7. A bad slot: choose **Rescan slot n** on the phone and shoot again; only that slot is re-read and
   its earlier unconfirmed scan is discarded.

If the PC cannot see all four markers it refuses with what it saw; three markers are accepted with a
warning. If *Too far* appears, move closer or put fewer strips on the sheet.

## 3. The measuring protocol (decide with data, not opinions)

Goal: find out which way of capturing is good enough to replace the camera gun, per phone.

**Set up.** Phone in *Trial mode* (it logs how each strip was taken). One person judges each strip
against the *actual strip* (not the invoice) on the PC capture page (`/capture` → *Phone scans to
judge*). Use real strips of mixed foil types: shiny, matt, curved, damaged print.

**Conditions to run** (at least **100 judged strips per row**; vary one thing at a time):

| Strips per photo | Torch | Notes |
|---|---|---|
| 1 (Counter) | off / on / on + polariser | baseline; also run the PC webcam (`/capture`) |
| 6 (`a4-6`) | off / on / on + polariser | the production target |
| 12 and 20 (`a3-20`) | best torch setting from above | only to find where it breaks |

*Polariser:* a sheet of linear polariser film over the torch and a second piece over the lens,
turned 90° to the first. Choose **Torch: on + polariser** in the app so it is recorded.
Repeat in each of your real lights (daylight / tube / LED / dim) with the *Light* selector.

**Judge** every strip Right / Wrong with the reason (glare, blur, covered, framing, misread, other).

**Read the result:**

```
cd app\backend
.venv\Scripts\python -m rxpharma.tools.experiment_report --csv experiment.csv
```

or open `/capture` → *Experiment report*. A way of capturing **passes** only when all of these hold with
at least 100 judged strips:

- right batch ≥ **99 %**;
- **0** strips wrong *and* accepted without a person looking (a "match"/"confident" that was wrong);
- a **second aim** (rescan) on fewer than **10 %** of strips.

Time per strip is shown for comparison but is not a pass/fail gate. Compare the phone rows with the
PC-webcam rows now and with the camera gun later (log it with `source: gun`).

## 4. Why it is built this way

- One straightening step for the whole photo, and each slot is cut from the **full-resolution** image.
- The PC matches against a **short candidate list** (the bill's lines; on the Counter, the medicine's
  shelf batches), never the whole catalogue.
- The phone torch is on the lens axis, which is the worst angle for foil, so it is measured, not assumed.
- Strips per photo trade size for speed: ~6 per photo gives ≈ 13 px/mm on a 12 MP photo (2 mm print ≈ 26 px);
  20 per photo falls to ≈ 7 px/mm, below what the reader needs, unless the phone has a 48/50 MP still mode.
