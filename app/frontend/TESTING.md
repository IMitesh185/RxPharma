# Frontend Verification

Use Node.js 24.x and install dependencies with `npm ci` from this directory.
The component runner uses Node's built-in test runner, `tsx`, JSDOM and React
Testing Library. Its loader hook ignores CSS only during tests.

```text
npm run typecheck
npm test
npm run build
npm run test:layout
```

The tests cover uncertain scans, explicit label verification, scheduled-medicine
fields, late camera responses, Print/F10 gating, receiving close/reload/resume,
unconfirmed edits and navigation. OCR, camera hardware and network responses are
controlled fixtures; passing these tests does not measure real strip accuracy.

## Phone Scanner (station) Tests

- `useStation.test.tsx`: the screen reports its mode on change and every 20 s,
  goes idle on unmount; each phone result is handed over exactly once (by seq and
  scanId), acknowledged only after the callback succeeds, polled every 3 s without
  the live channel; the "Phone scanner connected / No phone connected" badge.
- `CounterPhone.test.tsx`: a phone strip read follows the same rules as the
  camera: confident goes on the bill, check/ambiguous/unmatched wait in the same
  resolution dialog; with no open bill the counter stays idle.
- `ReceiveCheckMat.test.tsx`: the mat grid shows each slot state; Confirm,
  Discard and Rescan slot; anything below `match` needs the batch/line chosen.
- `PhonesPanelStation.test.tsx`: station name goes to pairing, mat print links.
- `StationIpc.test.tsx`: request shapes of the station endpoints.

`ReceivingResume.test.tsx` is slow (minutes) on some machines; this is independent
of the station tests.

For interactive checks, run `npm run dev -- --host 127.0.0.1` with the backend
running on localhost port 8765. Use a separate test database for workflows that
change stock or bills. Never reseed an operational database for UI tests.

## Single-Screen Layout Contract

Every route must fit inside the available viewport. The document, `.content`, and
the route root must have neither horizontal nor vertical overflow. Hiding overflow
without keeping controls reachable is not a fix.

- Keep headers, task controls, billing totals, payment actions and the footer in
	their allocated screen area. Routine desktop billing panels must not need scrolling.
- Allow long tables, lists, expanded settings and exceptional scan details to
	scroll only within their own bounded containers. Keep the final row reachable.
- Use `min-height: 0`, `min-width: 0` and bounded grid/flex tracks throughout the
	ancestor chain. Never restore page-level scrolling or content-driven minimum
	screen heights as a responsive workaround.
- On compact Sales layouts, Totals, Product and Camera share the same fixed-height
	area through tabs. F4 reveals Totals and focuses Discount; F6/F8 reveal Totals
	and select payment. F2 returns to medicine search. Pending scans still block F10.
- Up/Down traverses bill medicine rows without wrapping at either end. Clicking a
	row focuses it; Up/Down from an empty medicine search returns to the selected
	bill row. Keep that row visible below the table header by scrolling only the
	bill container, never the page. Input-field arrows retain their normal behavior.
- In medicine search, Up/Down highlights an available result while focus stays in
	the search field. Enter adds that highlighted medicine; Escape dismisses the
	results. A new query clears the old selection so stale results cannot be added.
- Delete removes a focused bill row and focuses the next row, or returns to search
	if the bill is empty. Delete inside an input only edits text. H1 register guards
	still apply. The F-key legend is removed; feedback appears in the bill header.
- Preserve readable fixed type sizes; do not shrink fonts with the viewport to fit.
- Keep the medicine table and totals balanced: at least four full medicine rows,
	with the medicine table no shorter than the supporting detail panels. Do not
	crowd totals to gain a fifth row. Preserve a 20-22px payable amount, clearly aligned
	label/value rows, and a distinct rupees/percent selector and discount entry field.
- Medicine details have exactly six cells, each with one label and one value on
	shared baselines. Keep unit/tax explanations in hover detail, not repeated sublines.
	Show a dash for an unrecorded GST-inclusive cost; do not assume a tax rate.
- The idle camera has no bottom scan/hint row. Capture remains in its header;
	warnings and manual resolution appear only when a scan needs attention.

## Bill Adjustments

`Adjust amount` is a persisted rupee deduction, separate from discounts, defaulting
to zero. It reduces the payable total after discounts and any legacy rounding.
Changing the input updates the total without leaving the field; Print/F10 waits for
the save. Clearing it restores zero. Negative or excessive deductions are rejected,
as are later edits that would make the adjustment exceed the remaining bill.

This is a manual monetary adjustment only. It does not restock returned goods,
issue a GST credit note, or replace the returns workflow.

## Browser Checks

Run layout tests against the localhost frontend and a populated, isolated backend
database. They use installed Microsoft Edge and one worker. Both servers must be
running first; the tests do not start servers or seed the operational database.
`RXPHARMA_LAYOUT_URL` can point to another frontend port, and
`RXPHARMA_TEST_BROWSER` can select another installed Playwright browser channel.

Tests measure both horizontal and vertical overflow at 1366x768, 1024x600 and
390x844, plus desktop panel fit at 1554x716. Inspect actual CSS viewport dimensions,
not just browser window size. Scrollbar-free pages alone do not prove usable panels.

Physical camera recognition, printer output, power-loss recovery and LAN
certificate trust still require deployment tests. See the backend security guide
for HTTPS and passcode setup.

## Bill Printing Setup

Settings is directly above the pharmacist profile in the left panel. Enter the
pharmacy identity, then configure Bill Printing. The initial pre-printed layout
is a 210 x 148 mm starting template, not a measurement of the shop's stationery.
Measure one complete sheet, including its feed length, and set the width, height,
margin, table area and field positions. Geometry is in millimetres; fonts are in
points. Fields can be dragged, moved with arrows or positioned numerically.

An uploaded stationery guide is visible only in the editor and preview. It is
never printed. Pre-printed mode omits the pharmacy branding and prints variable
bill data; column headings can be configured independently. Enable Allow Plain
Paper explicitly to make the complete-bill option available. Enabling it does
not change the default paper unless the default is also selected and saved.

Use Test print to calibrate the printer without saving a sale or moving stock.
In Electron, select an installed Windows printer or leave the system dialog
enabled. The shell requests exact paper dimensions, 100% scale and no margins.
The printer driver must support the matching paper form and printable area.
In a browser print dialog, use the matching paper size, actual size/100%, no
margins and no browser headers/footers. Verify row alignment, the final total,
multiple sheets and tractor-feed advancement on the real printer. Preview zoom
does not alter print size. Software checks cannot certify physical alignment.

Counter Print first saves the sale and assigns a permanent financial-year bill
number such as RX26-27-000001, then opens the saved bill preview. Bill options also
offers Save bill only and optional customer address/doctor details. A missing
printer or unconfigured layout does not undo a saved bill. Use Bills to search by
number, customer or date and print again. Each print request has separate status
history; it never settles the sale again or changes stock, register or udhaar.
"Sent to printer" means submission, not confirmation that paper emerged.

Saved bill contents, amounts and pharmacy identity are frozen at settlement;
each print request also freezes its layout. Explicit new reprints may use the
current configured layout. Bills saved before pharmacy setup have no frozen
plain-paper header and must use their pre-printed stationery. Historical sales
created before this feature are retained but are not retroactively numbered or
fabricated into print snapshots. No automatic bill deletion was introduced.
Use verified database backups for retention; this is not a legal or GST compliance
certification, and the current bill renderer does not invent missing tax data.

## Focused Printing Checks

Run these from the frontend directory against the isolated review backend:

```text
npm run test:layout -- --grep "printing settings opt in|saved bills search"
npm run typecheck
npm run build
node --test ../desktop/tests/printing.test.cjs
../desktop/node_modules/.bin/electron ../desktop/tests/printing-runtime.cjs
```

The Electron smoke check expects the built UI at the backend's `/app/` route and
requires `ELECTRON_RUN_AS_NODE` to be unset. It reads settings and renders sample
bills, replacing the Windows print call with a stub. It does not settle a bill,
start workers or send anything to a real printer. The backend printing tests
cover immutable numbering, opt-in defaults, layout validation, pagination,
reprints, stock/udhaar invariants and restart/projection rebuild persistence.