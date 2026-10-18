# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: tests\layout.spec.ts >> desktop billing detail controls do not need their own scrollbars
- Location: tests\layout.spec.ts:264:1

# Error details

```
Error: expect(received).toBeGreaterThan(expected)

Expected: > 148.225
Received:   122.859375
```

# Page snapshot

```yaml
- generic [ref=e3]:
  - complementary [ref=e4]:
    - generic [ref=e5]:
      - generic [ref=e6]: Rx
      - generic [ref=e7]:
        - generic [ref=e8]: RxPharma
        - generic [ref=e9]: Pharmacy OS
    - navigation [ref=e10]:
      - generic [ref=e11]:
        - button "Dashboard" [ref=e12] [cursor=pointer]
        - button "Sales" [ref=e20] [cursor=pointer]
        - button "Bills" [ref=e26] [cursor=pointer]
        - button "Open / Close" [ref=e32] [cursor=pointer]
      - generic [ref=e37]:
        - heading "Buy & Stock" [level=6] [ref=e38]
        - button "Receiving" [ref=e39] [cursor=pointer]
        - button "Buying" [ref=e46] [cursor=pointer]
        - button "Distributors" [ref=e52] [cursor=pointer]
        - button "Returns" [ref=e59] [cursor=pointer]
        - button "Compliance" [ref=e65] [cursor=pointer]
      - generic [ref=e70]:
        - heading "People & Money" [level=6] [ref=e71]
        - button "Customers" [ref=e72] [cursor=pointer]
        - button "Doctors" [ref=e78] [cursor=pointer]
        - button "Udhaar" [ref=e85] [cursor=pointer]
        - button "Deliveries" [ref=e91] [cursor=pointer]
        - button "Reports" [ref=e98] [cursor=pointer]
    - button "Settings" [ref=e104] [cursor=pointer]
    - generic [ref=e110]:
      - generic [ref=e111]: P
      - generic [ref=e112]:
        - generic [ref=e113]: Priya
        - generic [ref=e114]: Pharmacist
  - generic [ref=e115]:
    - banner [ref=e116]:
      - generic [ref=e117]: Sunrise Medical & General Stores
      - button "▲ Attention 3" [ref=e119] [cursor=pointer]:
        - generic [ref=e120]: ▲
        - text: Attention
        - generic [ref=e121]: "3"
    - main [ref=e122]:
      - generic [ref=e123]:
        - generic "Counters" [ref=e124]:
          - button "Counter 1 ₹9.36" [ref=e125] [cursor=pointer]:
            - generic [ref=e126]: Counter 1
            - generic [ref=e127]: ₹9.36
          - button "Counter 2 ₹642.62" [ref=e128] [cursor=pointer]:
            - generic [ref=e129]: Counter 2
            - generic [ref=e130]: ₹642.62
          - button "Counter 3 ₹213.52" [ref=e131] [cursor=pointer]:
            - generic [ref=e132]: Counter 3
            - generic [ref=e133]: ₹213.52
          - button "Counter 4 ₹30.56" [ref=e134] [cursor=pointer]:
            - generic [ref=e135]: Counter 4
            - generic [ref=e136]: ₹30.56
          - button "Counter 5 ₹87.28" [ref=e137] [cursor=pointer]:
            - generic [ref=e138]: Counter 5
            - generic [ref=e139]: ₹87.28
          - button "Counter 6 ₹1074.93" [ref=e140] [cursor=pointer]:
            - generic [ref=e141]: Counter 6
            - generic [ref=e142]: ₹1074.93
          - button "Counter 7 ₹0.00" [ref=e143] [cursor=pointer]:
            - generic [ref=e144]: Counter 7
            - generic [ref=e145]: ₹0.00
          - button "Counter 8 + open" [ref=e146] [cursor=pointer]:
            - generic [ref=e147]: Counter 8
            - generic [ref=e148]: + open
          - button "Counter 9 + open" [ref=e149] [cursor=pointer]:
            - generic [ref=e150]: Counter 9
            - generic [ref=e151]: + open
          - button "Counter 10 + open" [ref=e152] [cursor=pointer]:
            - generic [ref=e153]: Counter 10
            - generic [ref=e154]: + open
        - generic [ref=e156]:
          - generic [ref=e157]:
            - generic [ref=e158]: "7"
            - generic [ref=e159]: Counter
          - textbox "Order name or note" [ref=e164]:
            - /placeholder: name or note
          - combobox "Find medicine" [active] [ref=e169]
          - textbox "Say or type a request" [ref=e172]:
            - /placeholder: say it — “dolo 650 ten strips 2411”
          - generic [ref=e173]:
            - button "Print" [disabled] [ref=e174]
            - group [ref=e179]:
              - generic "Bill options" [ref=e180] [cursor=pointer]
        - generic [ref=e183]:
          - generic [ref=e184]:
            - heading "Counter 7" [level=3] [ref=e185]
            - status
            - generic [ref=e186]: 0 lines
          - table "Medicines on this bill" [ref=e188]:
            - rowgroup [ref=e189]:
              - row [ref=e190]:
                - columnheader "#" [ref=e191]
                - columnheader "Product" [ref=e192]
                - columnheader "Batch" [ref=e193]
                - columnheader "Exp" [ref=e194]
                - columnheader "Pack" [ref=e195]
                - columnheader "Rate" [ref=e196]
                - columnheader "MRP" [ref=e197]
                - columnheader "Qty" [ref=e198]
                - columnheader "Disc" [ref=e199]
                - columnheader "Amount" [ref=e200]
            - rowgroup [ref=e201]:
              - row [ref=e202]:
                - cell "1" [ref=e203]
                - cell "Find a medicine above and add it to this bill." [ref=e204]
        - generic [ref=e206]:
          - generic [ref=e207]:
            - generic [ref=e208]:
              - text: Camera
              - generic "Open the RxPharma app on a paired phone to scan here." [ref=e209]: No phone connected
              - generic [ref=e212]:
                - button "Scan strip" [disabled] [ref=e213]
                - button "Start" [ref=e217] [cursor=pointer]
            - paragraph [ref=e220]: Camera is off.
          - generic [ref=e221]:
            - generic [ref=e222]:
              - text: Medicine
              - generic [ref=e223]: None
            - generic [ref=e224]:
              - generic [ref=e225]:
                - generic [ref=e226]: Total stock
                - generic [ref=e227]: —
              - generic [ref=e228]:
                - generic [ref=e229]: Shelf
                - generic [ref=e230]: —
              - generic "Buy price for 1 full pack, before GST." [ref=e231]:
                - generic [ref=e232]: Buy price
                - generic [ref=e233]: —
              - generic [ref=e234]:
                - generic [ref=e235]: Pack
                - generic [ref=e236]: —
              - generic [ref=e237]:
                - generic [ref=e238]: Schedule
                - generic [ref=e239]: —
              - generic "Whole-pack invoice cost including GST cannot be calculated until GST is recorded. No tax rate or tax-credit scheme is assumed." [ref=e240]:
                - generic [ref=e241]: Cost with GST
                - generic [ref=e242]: —
          - generic [ref=e243]:
            - generic [ref=e244]: Bill total
            - generic [ref=e245]:
              - generic [ref=e246]:
                - generic [ref=e247]: MRP total
                - generic [ref=e248]: ₹0.00
              - generic [ref=e249]:
                - generic "Does not add another discount to medicines with a separate discount." [ref=e250]: Discount
                - generic [ref=e251]:
                  - group "Discount type" [ref=e252]:
                    - button "Discount in rupees" [pressed] [ref=e253] [cursor=pointer]: ₹
                    - button "Discount in percent" [ref=e254] [cursor=pointer]: "%"
                  - textbox "Bill discount" [ref=e255]: "0"
                  - generic "Total discount" [ref=e256]: −₹0.00
              - generic [ref=e257]:
                - generic [ref=e258]: Adjust amount
                - generic [ref=e259]:
                  - generic [aria-hidden] [ref=e260]: −₹
                  - textbox "Adjust amount" [ref=e261]: "0"
              - generic [ref=e262]:
                - generic [ref=e263]: To pay
                - generic [ref=e264]: ₹0.00
            - generic "Payment type" [ref=e265]:
              - button "Paid" [ref=e266] [cursor=pointer]
              - button "Udhaar" [ref=e267] [cursor=pointer]
```

# Test source

```ts
  212 |   await page.getByRole("button", { name: "Manage senders", exact: true }).click();
  213 |   await expect(page.locator(".mail__connect")).toBeVisible();
  214 |   await expect(page.locator(".mail__senders")).toBeVisible();
  215 |   for (const viewport of [{ width: 1024, height: 600 }, { width: 390, height: 844 }]) {
  216 |     await page.setViewportSize(viewport);
  217 |     await expectSingleScreen(page);
  218 |     const sizes = await page.evaluate(() => [".mail", ".mail__sources", ".mail__box", ".mail__tablewrap"].map((selector) => {
  219 |       const element = document.querySelector(selector)!;
  220 |       return { selector, height: element.clientHeight, scroll: element.scrollHeight - element.clientHeight };
  221 |     }));
  222 |     expect(sizes[0].scroll, "Receiving panel clips content").toBeLessThanOrEqual(1);
  223 |     expect(sizes[3].height).toBeGreaterThan(80);
  224 |     expect(sizes[3].scroll).toBeGreaterThan(100);
  225 |   }
  226 | });
  227 | 
  228 | test("compact Sales tabs keep the bill and panels stationary", async ({ page }) => {
  229 |   await page.setViewportSize({ width: 390, height: 844 });
  230 |   await openScreen(page, "billing");
  231 |   const panels = await page.locator(".billing__details").boundingBox();
  232 |   for (const panel of ["Totals", "Product", "Camera"]) {
  233 |     await page.getByRole("tab", { name: panel, exact: true }).click();
  234 |     await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", panel.toLowerCase());
  235 |     await expectSingleScreen(page);
  236 |     expect((await page.locator(".billing__details").boundingBox())!.y).toBe(panels!.y);
  237 |     expect((await page.locator(".billing__gridscroll").boundingBox())!.height).toBeGreaterThan(64);
  238 |   }
  239 |   await page.getByRole("tab", { name: "Totals", exact: true }).click();
  240 |   const payment = await page.locator(".billing__settle").boundingBox();
  241 |   expect(payment!.y + payment!.height).toBeLessThan(844);
  242 | });
  243 | 
  244 | test("compact Sales keyboard shortcuts reveal their controls", async ({ page }) => {
  245 |   await page.setViewportSize({ width: 820, height: 600 });
  246 |   await openScreen(page, "billing");
  247 |   await page.getByRole("tab", { name: "Product", exact: true }).click();
  248 |   await page.keyboard.press("F4");
  249 |   await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  250 |   await expect(page.getByRole("textbox", { name: "Bill discount", exact: true })).toBeFocused();
  251 |   await page.getByRole("tab", { name: "Camera", exact: true }).click();
  252 |   await page.keyboard.press("F6");
  253 |   await expect(page.getByRole("button", { name: "Paid", exact: true })).toHaveAttribute("aria-pressed", "true");
  254 |   await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  255 |   await page.getByRole("tab", { name: "Product", exact: true }).click();
  256 |   await page.keyboard.press("F8");
  257 |   await expect(page.getByRole("button", { name: "Udhaar", exact: true })).toHaveAttribute("aria-pressed", "true");
  258 |   await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  259 |   await page.keyboard.press("F2");
  260 |   await expect(page.getByRole("combobox", { name: "Find medicine", exact: true })).toBeFocused();
  261 |   await expectSingleScreen(page);
  262 | });
  263 | 
  264 | test("desktop billing detail controls do not need their own scrollbars", async ({ page }) => {
  265 |   await openScreen(page, "billing");
  266 |   await expect(page.locator(".cam__foot")).toHaveCount(0);
  267 |   await expect(page.locator(".cam__ctl").getByRole("button", { name: "Scan strip", exact: true })).toBeVisible();
  268 |   for (const viewport of [{ width: 1366, height: 768 }, { width: 1554, height: 716 }, { width: 1150, height: 662 }]) {
  269 |     await page.setViewportSize(viewport);
  270 |     await settledLayout(page);
  271 |     for (const selector of [".billing__productgrid", ".billing__totalbody"]) {
  272 |       const overflow = await page.locator(selector).evaluate(element => element.scrollHeight - element.clientHeight);
  273 |       expect(overflow, `${selector} at ${viewport.width}x${viewport.height}`).toBeLessThanOrEqual(1);
  274 |     }
  275 |     const medicineFields = await page.locator(".billing__productgrid > div").evaluateAll(fields => fields.map(field => ({
  276 |       labelTop: field.querySelector("small")!.getBoundingClientRect().top,
  277 |       valueTop: field.querySelector("b")!.getBoundingClientRect().top,
  278 |       labelOverflow: field.querySelector("small")!.scrollWidth - field.querySelector("small")!.clientWidth,
  279 |       children: field.children.length,
  280 |     })));
  281 |     expect(medicineFields).toHaveLength(6);
  282 |     for (const row of [medicineFields.slice(0, 3), medicineFields.slice(3)]) {
  283 |       expect(Math.max(...row.map(field => field.labelTop)) - Math.min(...row.map(field => field.labelTop))).toBeLessThanOrEqual(1);
  284 |       expect(Math.max(...row.map(field => field.valueTop)) - Math.min(...row.map(field => field.valueTop))).toBeLessThanOrEqual(1);
  285 |       expect(row.every(field => field.children === 2)).toBeTruthy();
  286 |       expect(row.every(field => field.labelOverflow <= 1)).toBeTruthy();
  287 |     }
  288 |     const panels = await page.evaluate(() => {
  289 |       const camera = document.querySelector(".billing__campanel")!.getBoundingClientRect();
  290 |       const medicine = document.querySelector(".billing__productpanel")!.getBoundingClientRect();
  291 |       const totals = document.querySelector(".billing__totals")!.getBoundingClientRect();
  292 |       const label = document.querySelector(".billing__billdisc > label")!.getBoundingClientRect();
  293 |       const controls = document.querySelector(".billing__billdisc > div")!.getBoundingClientRect();
  294 |       return { camera: camera.width, medicine: medicine.width, totals: totals.width,
  295 |         labelRight: label.right, controlsLeft: controls.left,
  296 |         totalsOverflowX: document.querySelector(".billing__totalbody")!.scrollWidth - document.querySelector(".billing__totalbody")!.clientWidth,
  297 |         previewHeight: document.querySelector(".cam__view")!.getBoundingClientRect().height,
  298 |         cameraHeight: camera.height,
  299 |         panelBottoms: [camera.bottom, medicine.bottom, totals.bottom],
  300 |         detailsBottom: document.querySelector(".billing__details")!.getBoundingClientRect().bottom,
  301 |         headerBottoms: [".billing__campanel", ".billing__productpanel", ".billing__totals"].map(selector =>
  302 |           document.querySelector(`${selector} > header`)!.getBoundingClientRect().bottom),
  303 |         payableBackground: getComputedStyle(document.querySelector(".billing__net")!).backgroundColor,
  304 |         payableHeight: document.querySelector(".billing__net")!.getBoundingClientRect().height };
  305 |     });
  306 |     const panelWidth = panels.camera + panels.medicine + panels.totals;
  307 |     expect(panels.camera / panelWidth).toBeCloseTo(0.3, 2);
  308 |     expect(panels.medicine / panelWidth).toBeCloseTo(0.3, 2);
  309 |     expect(panels.totals / panelWidth).toBeCloseTo(0.4, 2);
  310 |     expect(panels.labelRight).toBeLessThanOrEqual(panels.controlsLeft);
  311 |     expect(panels.totalsOverflowX).toBeLessThanOrEqual(1);
> 312 |     expect(panels.previewHeight).toBeGreaterThan(panels.cameraHeight * 0.7);
      |                                  ^ Error: expect(received).toBeGreaterThan(expected)
  313 |     for (const bottom of panels.panelBottoms) expect(Math.abs(bottom - panels.detailsBottom)).toBeLessThanOrEqual(1);
  314 |     expect(Math.max(...panels.headerBottoms) - Math.min(...panels.headerBottoms)).toBeLessThanOrEqual(1);
  315 |     expect(panels.payableBackground).not.toBe("rgba(0, 0, 0, 0)");
  316 |     expect(panels.payableHeight).toBeLessThanOrEqual(36);
  317 |     await expectSingleScreen(page);
  318 |   }
  319 | });
  320 | 
  321 | test("counter medicines and readable totals stay balanced", async ({ page }) => {
  322 |   await page.route("**/query", async (route) => {
  323 |     if (route.request().postDataJSON().name !== "sale.getSale") { await route.continue(); return; }
  324 |     const response = await route.fetch();
  325 |     const body = await response.json();
  326 |     body.data.lines = Array.from({ length: 8 }, (_, index) => ({
  327 |       lineId: `layout-medicine-${index}`, medId: "prod-dolo", medName: "Dolo 650", batchId: "batch-dolo-b",
  328 |       qty: 10, displayQty: 1, saleUnit: "strip", price: 3050, mrp: 3050, packSize: 10,
  329 |       lineDiscount: 0, lineTotal: 3050, scheduled: false,
  330 |     }));
  331 |     await route.fulfill({ json: body });
  332 |   });
  333 |   await openScreen(page, "billing");
  334 |   await expect(page.locator(".billing__grid tbody tr")).toHaveCount(8);
  335 |   for (const viewport of [
  336 |     { width: 1366, height: 768, rows: 5 }, { width: 1554, height: 716, rows: 5 },
  337 |     { width: 1150, height: 662, rows: 5 }, { width: 1024, height: 600, rows: 4 },
  338 |     { width: 390, height: 844, rows: 4 },
  339 |   ]) {
  340 |     await page.setViewportSize(viewport);
  341 |     await settledLayout(page);
  342 |     const sizes = await page.evaluate(() => {
  343 |       const table = document.querySelector(".billing__gridscroll")!;
  344 |       table.scrollTop = 0;
  345 |       const bounds = table.getBoundingClientRect();
  346 |       const headerBottom = document.querySelector(".billing__grid thead")!.getBoundingClientRect().bottom;
  347 |       const visibleRows = [...table.querySelectorAll("tbody tr")].filter((row) => {
  348 |         const rowBounds = row.getBoundingClientRect();
  349 |         return rowBounds.top >= headerBottom - 1 && rowBounds.bottom <= bounds.top + table.clientHeight + 1;
  350 |       }).length;
  351 |       return { visibleRows, medicines: document.querySelector(".billing__gridwrap")!.clientHeight,
  352 |         details: document.querySelector(".billing__details")!.clientHeight,
  353 |         payableFont: parseFloat(getComputedStyle(document.querySelector(".billing__net b")!).fontSize),
  354 |         discountWidth: document.querySelector("#bill-discount")!.getBoundingClientRect().width };
  355 |     });
  356 |     expect(sizes.medicines, `medicine-table priority at ${viewport.width}x${viewport.height}`).toBeGreaterThan(sizes.details);
  357 |     if (viewport.width > 864) expect(sizes.details, "support panels stay compact").toBeLessThanOrEqual(192);
  358 |     expect(sizes.visibleRows, `fully visible medicines at ${viewport.width}x${viewport.height}`).toBeGreaterThanOrEqual(viewport.rows);
  359 |     expect(sizes.payableFont, "payable amount stays legible").toBeGreaterThanOrEqual(20);
  360 |     expect(sizes.payableFont, "payable amount does not dominate the panel").toBeLessThanOrEqual(22);
  361 |     expect(sizes.discountWidth, "discount entry retains a usable width").toBeGreaterThanOrEqual(72);
  362 |     await expectSingleScreen(page);
  363 |   }
  364 | });
  365 | 
  366 | test("bill medicine arrows move selection and scroll only the bill", async ({ page }) => {
  367 |   const lines = Array.from({ length: 8 }, (_, index) => ({
  368 |     lineId: `keyboard-line-${index}`, medId: `keyboard-product-${index}`, medName: `Medicine ${index + 1}`,
  369 |     batchId: null, qty: 10, displayQty: 1, saleUnit: "strip", price: 10000, mrp: 10000, packSize: 10,
  370 |     lineDiscount: 0, discountMode: "inherit", discountValue: 0, lineTotal: 10000, scheduled: false,
  371 |   }));
  372 |   await page.route("**/query", async (route) => {
  373 |     const query = route.request().postDataJSON();
  374 |     let data: unknown;
  375 |     if (query.name === "sale.getCounters") data = [{ saleId: "keyboard-sale", counter: 1, status: "open", itemCount: 80, total: 80000 }];
  376 |     else if (query.name === "sale.getSale") data = { saleId: "keyboard-sale", counter: 1, status: "open", lines,
  377 |       billDiscountMode: "amount", billDiscountValue: 0, gross: 80000, total: 80000,
  378 |       itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 };
  379 |     else if (query.name === "inventory.getProduct") {
  380 |       const line = lines.find((line) => line.medId === query.params.id)!;
  381 |       data = { productId: line.medId, brand: line.medName, molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
  382 |     } else if (query.name === "inventory.getProductBatches") data = [];
  383 |     else if (query.name === "search.resolve") data = { exact: [], substitute: null };
  384 |     else { await route.continue(); return; }
  385 |     await route.fulfill({ json: { data } });
  386 |   });
  387 |   await page.setViewportSize({ width: 1150, height: 662 });
  388 |   await openScreen(page, "billing");
  389 |   const rows = page.locator(".billing__grid tbody tr");
  390 |   await expect(rows).toHaveCount(8);
  391 |   const panelTop = (await page.locator(".billing__details").boundingBox())!.y;
  392 |   const search = page.getByRole("combobox", { name: "Find medicine", exact: true });
  393 |   await search.focus();
  394 |   await page.keyboard.press("ArrowDown");
  395 |   await expect(rows.first()).toBeFocused();
  396 |   await page.keyboard.press("ArrowUp");
  397 |   await expect(rows.first()).toHaveAttribute("aria-selected", "true");
  398 |   await page.keyboard.press("ArrowDown");
  399 |   await expect(rows.nth(1)).toBeFocused();
  400 |   await expect(rows.nth(1)).toHaveAttribute("aria-selected", "true");
  401 |   await expect(page.locator(".billing__productpanel > header")).toContainText("Medicine 2");
  402 |   for (let index = 0; index < 8; index++) await page.keyboard.press("ArrowDown");
  403 |   await expect(rows.last()).toBeFocused();
  404 |   await expect(rows.last()).toHaveAttribute("aria-selected", "true");
  405 |   const scroll = await page.locator(".billing__gridscroll").evaluate((element) => ({
  406 |     top: element.scrollTop, bottom: element.getBoundingClientRect().top + element.clientHeight,
  407 |   }));
  408 |   expect(scroll.top).toBeGreaterThan(0);
  409 |   const last = (await rows.last().boundingBox())!;
  410 |   expect(last.y + last.height).toBeLessThanOrEqual(scroll.bottom + 1);
  411 |   expect((await page.locator(".billing__details").boundingBox())!.y).toBe(panelTop);
  412 |   for (let index = 0; index < 8; index++) await page.keyboard.press("ArrowUp");
```