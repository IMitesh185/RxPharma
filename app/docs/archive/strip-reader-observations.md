# Strip reader observations

## 2026-10-12 — Marvella LP: "This strip is not on this bill" although the batch is printed on the box

**What happened.** Receiving the Kamal Medico bill S-/233396 (seven lines, one of them MARVELLA LP TAB,
batch `MAP2603`, MRP ₹171.00, expiry 05/2029). Scanning the Marvella box from the phone twice returned
`not_on_bill` ("this batch is not on this bill").

**What the photos were.** The back of the carton. The printed block is a two-column table: the labels
(Batch No., Mfg. Date, Expiry Date, M.R.P.) are in the left column and their values (`MAP2603`, `JUN.2026`,
`MAY 2029`, `171.00`, `₹ 17.10`) are in a column to the right. The left of the carton holds a nutrition table
(`100.00`, `28mg`, `76.92`, ...). The brand name is not on this side.

**What the reader produced** (proposals stored in `rcv_scans`):

| Scan | batchNo read | mrp read | exp read | medicine |
|------|--------------|----------|----------|----------|
| 1 | `28mg` | 6 (₹0.06) | none | not identified |
| 2 | `100` | 1710 (₹17.10) | none | not identified |

Re-running the same OCR on the saved photo gave a third wrong batch (`JUN`) with no expiry or MRP, so the
result also changes from run to run. The right values were present in the OCR text (`MAP2603`,
`JUN.2026`, `MAY`, `171.00`) but detached from their labels.

**Why.** `read_strip` (`rxpharma/contexts/receiving/strip.py`) finds each field with a regular expression
that expects the value immediately after its label in the OCR text (`Batch No. : MAP2603`). The OCR returns
text boxes in no reliable reading order, so when labels and values are in separate columns the label is
followed by unrelated text, and the first plausible token after it is taken: a nutrition-table figure or the
next label's value. With no medicine identified (no brand name on this side) the batch is the only evidence,
so `propose` in `scans.py` finds no candidate and answers `not_on_bill`.

Two smaller points seen in the same photo: the carton prints both `171.00` and `₹ 17.10` (strip price and
per-tablet price), and the MRP pattern can take either.

**Workaround.** Photograph only the printed batch / mfg / expiry / MRP block, close up, so each label sits
next to its value. Including the front of the pack (brand name) also lets the medicine be identified.

**Possible fix (not done).** Use the box positions from the OCR (`OcrBox` has x/y) to pair each label with
the value to its right on the same row, and only fall back to the text pattern when no such pairing is
found. The two saved photos can be used as a test: expected batch `MAP2603`, expiry `05/29`, MRP 17100.

**Evidence.** Photos: `app/backend/scans_in/01a130c1-1d10-736a-95e3-c0fb90f8917b/`
(`0e519eed-b48b-4196-abf8-28361a12f560.jpg`, `79ea5419-ce3a-4d76-94aa-50c13de81e3c.jpg`).
