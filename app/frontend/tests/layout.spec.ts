import { expect, test, type Page } from "@playwright/test";

const appUrl = process.env.RXPHARMA_LAYOUT_URL || "http://127.0.0.1:5173";
test.use({ channel: process.env.RXPHARMA_TEST_BROWSER || "msedge" });

test("printing settings opt in to Plain Paper and keep responsive previews inside the page", async ({ page }) => {
  const response = await page.request.post("http://127.0.0.1:8765/query", { data: { name: "printing.getSettings", params: {} } });
  let settings = (await response.json()).data;
  settings.printing.plainPaperEnabled = false;
  settings.printing.defaultMode = "preprinted";
  await page.route("**/query", async route => {
    if (route.request().postDataJSON().name === "printing.getSettings") await route.fulfill({ json: { data: settings } });
    else await route.continue();
  });
  await page.route("**/command", async route => {
    const command = route.request().postDataJSON();
    expect(command.name).toBe("printing.saveSettings");
    settings = { ...command.payload, version: settings.version + 1, printing: { ...command.payload.printing, configured: true } };
    await route.fulfill({ json: { ok: true, result: settings } });
  });
  await page.setViewportSize({ width: 1150, height: 662 });
  await page.goto(`${appUrl}/#/settings`);
  await page.getByLabel("Pharmacy name", { exact: true }).fill("Printing Test Pharmacy");
  await page.getByRole("button", { name: "Save settings", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText("Settings saved.");
  await page.getByRole("tab", { name: "Bill Printing", exact: true }).click();
  await expect(page.getByLabel("Allow Plain Paper")).not.toBeChecked();
  await expect(page.getByLabel("Default paper").locator("option")).toHaveCount(1);
  const navigation = await page.locator(".rail__settings").boundingBox();
  const profile = await page.locator(".rail__foot").boundingBox();
  expect(Math.abs(navigation!.y + navigation!.height - profile!.y)).toBeLessThanOrEqual(1);
  await page.getByLabel("Allow Plain Paper").check();
  await page.getByRole("button", { name: "Plain Paper", exact: true }).click();
  await page.getByRole("button", { name: "Save settings", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText("Settings saved.");
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  const preview = page.frameLocator('iframe[title="Test bill preview"]');
  await expect(preview.locator('[data-field="pharmacyName"]')).toHaveText("Printing Test Pharmacy");
  for (const viewport of [{ width: 1150, height: 662 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await expectSingleScreen(page);
    await expect.poll(() => preview.locator(".sheet").evaluate(element => element.getBoundingClientRect().width <= innerWidth)).toBe(true);
    expect(await preview.locator(".field").evaluateAll(fields => fields.filter(field => field.scrollWidth > field.clientWidth + 2 || field.scrollHeight > field.clientHeight + 2).length)).toBe(0);
  }
  await page.getByRole("button", { name: "Close preview", exact: true }).click();
  await page.setViewportSize({ width: 1150, height: 662 });
  await page.getByLabel("Allow Plain Paper").uncheck();
  await expect(page.getByLabel("Default paper")).toHaveValue("preprinted");
  await page.getByRole("button", { name: "Move Customer name", exact: true }).press("ArrowRight");
  await expect(page.getByLabel("From left", { exact: true })).toHaveValue("27.5");
  page.once("dialog", dialog => dialog.dismiss());
  await page.getByRole("button", { name: "Bills", exact: true }).click();
  await expect(page).toHaveURL(/#\/settings$/);
  await expect(page.getByText("Unsaved changes", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Save settings", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText("Settings saved.");
});

const screens = [
  { route: "dashboard", query: "order.getIncoming" },
  { route: "billing", query: "sale.getCounters" },
  { route: "receiving", query: "receiving.getOpenReceipts" },
  { route: "buying", query: "order.getSuggestions" },
  { route: "distributors", query: "distributor.getDirectory" },
  { route: "customers", query: "customer.list" },
  { route: "doctors", query: "doctor.list" },
  { route: "day", query: "readiness.status" },
  { route: "compliance", query: "recall.getRecalls" },
  { route: "returns", query: "inventory.getReturns" },
  { route: "udhar", query: "customer.getReceivables" },
  { route: "delivery", query: "delivery.getAll" },
  { route: "reports", query: "report.dayBook" },
];

test("saved bills search and reprint the same number without settling again", async ({ page }) => {
  const api = "http://127.0.0.1:8765";
  const settings = (await (await page.request.post(`${api}/query`, { data: { name: "printing.getSettings", params: {} } })).json()).data;
  settings.pharmacy.name = "Printing Test Pharmacy";
  settings.printing.configured = true;
  settings.printing.plainPaperEnabled = false;
  settings.printing.defaultMode = "preprinted";
  const rendered = await (await page.request.post(`${api}/printing/preview`, { data: { settings, mode: "preprinted", guides: false } })).json();
  const bill = { saleId: "saved-bill-test", billNo: "TEST-000001", customerName: "Sample Customer", issuedAt: "2026-09-10T14:30:00", total: 44000 };
  const commands: string[] = [];
  const history: { jobId: string; at: string; mode: string; status: string; message: string }[] = [];
  await page.addInitScript(() => {
    let printed = 0;
    (window as unknown as { RXPHARMA_PRINTER: unknown }).RXPHARMA_PRINTER = {
      print: async () => ++printed === 1 ? { status: "failed", message: "Printer unavailable" } : { status: "submitted", message: "Sent to printer" },
    };
  });
  await page.route("**/query", async route => {
    const query = route.request().postDataJSON();
    const data = query.name === "printing.getSettings" ? settings : query.name === "printing.getBill" ? bill
      : query.name === "printing.listBills" ? [bill] : query.name === "printing.getHistory" ? history : [];
    await route.fulfill({ json: { data } });
  });
  await page.route("**/printing/preview", route => route.fulfill({ json: rendered }));
  await page.route("**/printing/output/*", route => route.fulfill({ json: { ...rendered, status: "ready" } }));
  await page.route("**/command", async route => {
    const command = route.request().postDataJSON();
    commands.push(command.name);
    expect(["printing.request", "printing.report"]).toContain(command.name);
    if (command.name === "printing.request") {
      expect(command.payload).toEqual({ saleId: bill.saleId, mode: "preprinted" });
      const jobId = `job-${history.length + 1}`;
      history.unshift({ jobId, at: bill.issuedAt, mode: "preprinted", status: "ready", message: "" });
      await route.fulfill({ json: { ok: true, result: { jobId, billNo: bill.billNo } } });
    } else {
      Object.assign(history.find(job => job.jobId === command.payload.jobId)!, command.payload);
      await route.fulfill({ json: { ok: true, result: {} } });
    }
  });
  await page.setViewportSize({ width: 1150, height: 662 });
  await page.goto(`${appUrl}/#/bills`);
  await page.getByLabel("Bill number / customer").fill(bill.billNo);
  await page.getByRole("button", { name: bill.billNo, exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Saved bill", exact: true });
  await expect(dialog.getByRole("heading")).toHaveText(bill.billNo);
  await expect(dialog.getByRole("combobox")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Print", exact: true }).click();
  await expect(dialog.getByRole("status").filter({ hasText: "Printer unavailable" })).toBeVisible();
  await dialog.getByRole("button", { name: "Print again", exact: true }).click();
  await expect(dialog.getByRole("status").filter({ hasText: "Sent to printer" })).toBeVisible();
  await expect(dialog.getByRole("heading")).toHaveText(bill.billNo);
  expect(commands).toEqual(["printing.request", "printing.report", "printing.request", "printing.report"]);
  await page.setViewportSize({ width: 390, height: 844 });
  await expectSingleScreen(page);
  await expect.poll(() => page.frameLocator('iframe[title="Saved bill preview"]').locator(".sheet").evaluate(element => element.getBoundingClientRect().width <= innerWidth)).toBe(true);
  await dialog.getByRole("button", { name: "Close bill", exact: true }).click();
  await expect(page.getByRole("button", { name: bill.billNo, exact: true })).toBeVisible();
});

async function settledLayout(page: Page) {
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => new Promise<void>((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
  }));
}

async function openScreen(page: Page, route: string) {
  const screen = screens.find((entry) => entry.route === route)!;
  const loaded = page.waitForResponse((response) => response.url().endsWith("/query")
    && response.request().postDataJSON()?.name === screen.query);
  await page.goto(`${appUrl}/#/${route}`);
  const response = await loaded;
  expect(response.status()).toBe(200);
  await settledLayout(page);
}

async function expectSingleScreen(page: Page) {
  const bounds = await page.evaluate(() => {
    const measure = (element: Element) => {
      const rect = element.getBoundingClientRect();
      return { x: Math.max(0, element.scrollWidth - element.clientWidth),
        y: Math.max(0, element.scrollHeight - element.clientHeight),
        top: rect.top, bottom: rect.bottom, right: rect.right };
    };
    const content = document.querySelector(".content")!;
    return { viewport: { width: innerWidth, height: innerHeight },
      document: measure(document.documentElement), content: measure(content),
      screen: measure(content.firstElementChild!), rootClass: content.firstElementChild!.className };
  });
  expect(bounds.document.x, "document horizontal overflow").toBeLessThanOrEqual(1);
  expect(bounds.document.y, "document vertical overflow").toBeLessThanOrEqual(1);
  expect(bounds.content.x, "page horizontal overflow").toBeLessThanOrEqual(1);
  expect(bounds.content.y, "page vertical overflow").toBeLessThanOrEqual(1);
  expect(bounds.screen.x, `${bounds.rootClass} clips horizontal content`).toBeLessThanOrEqual(1);
  expect(bounds.screen.y, `${bounds.rootClass} clips vertical content`).toBeLessThanOrEqual(1);
  expect(bounds.screen.bottom).toBeLessThanOrEqual(bounds.viewport.height + 1);
}

for (const viewport of [{ width: 1366, height: 768 }, { width: 1024, height: 600 }, { width: 390, height: 844 }]) {
  for (const screen of screens) {
    test(`${screen.route} fits ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await openScreen(page, screen.route);
      await expectSingleScreen(page);
    });
  }
}

test("long directories scroll inside their table without moving the page", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 600 });
  await openScreen(page, "customers");
  expect(await page.locator(".dir__tablewrap tbody tr").count(), "use the populated review database").toBeGreaterThan(10);
  const before = await page.locator(".dir__list > h3").boundingBox();
  const table = page.locator(".dir__tablewrap");
  await table.evaluate((element) => { element.scrollTop = element.scrollHeight; });
  const lastRow = await table.locator("tbody tr").last().boundingBox();
  const tableBounds = await table.boundingBox();
  expect(lastRow!.y + lastRow!.height).toBeLessThanOrEqual(tableBounds!.y + tableBounds!.height + 1);
  expect((await page.locator(".dir__list > h3").boundingBox())!.y).toBe(before!.y);
  await expectSingleScreen(page);
});

test("receiving settings and long queues stay inside their own scroll areas", async ({ page }) => {
  await page.route("**/query", async (route) => {
    const body = route.request().postDataJSON();
    if (body.name !== "mailbox.getInbound") { await route.continue(); return; }
    const bills = Array.from({ length: 80 }, (_, index) => ({
      fetchId: `layout-bill-${index}`, invoiceNo: `LAYOUT-${index}`, filename: "bill.csv", fmt: "csv",
      distributor: "Layout test distributor", totalItems: 20, billValue: 50000, parseStatus: "parsed",
      lineCount: 4, status: "fetched", sender: "", subject: "", size: 0, receivedAt: "2026-09-09",
    }));
    await route.fulfill({ json: { data: bills } });
  });
  await page.setViewportSize({ width: 1024, height: 600 });
  await openScreen(page, "receiving");
  await expect(page.locator(".mail__table tbody tr")).toHaveCount(80);
  await page.getByRole("button", { name: "Change", exact: true }).click();
  await page.getByRole("button", { name: "Manage senders", exact: true }).click();
  await expect(page.locator(".mail__connect")).toBeVisible();
  await expect(page.locator(".mail__senders")).toBeVisible();
  for (const viewport of [{ width: 1024, height: 600 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await expectSingleScreen(page);
    const sizes = await page.evaluate(() => [".mail", ".mail__sources", ".mail__box", ".mail__tablewrap"].map((selector) => {
      const element = document.querySelector(selector)!;
      return { selector, height: element.clientHeight, scroll: element.scrollHeight - element.clientHeight };
    }));
    expect(sizes[0].scroll, "Receiving panel clips content").toBeLessThanOrEqual(1);
    expect(sizes[3].height).toBeGreaterThan(80);
    expect(sizes[3].scroll).toBeGreaterThan(100);
  }
});

test("compact Sales tabs keep the bill and panels stationary", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openScreen(page, "billing");
  const panels = await page.locator(".billing__details").boundingBox();
  for (const panel of ["Totals", "Product", "Camera"]) {
    await page.getByRole("tab", { name: panel, exact: true }).click();
    await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", panel.toLowerCase());
    await expectSingleScreen(page);
    expect((await page.locator(".billing__details").boundingBox())!.y).toBe(panels!.y);
    expect((await page.locator(".billing__gridscroll").boundingBox())!.height).toBeGreaterThan(64);
  }
  await page.getByRole("tab", { name: "Totals", exact: true }).click();
  const payment = await page.locator(".billing__settle").boundingBox();
  expect(payment!.y + payment!.height).toBeLessThan(844);
});

test("compact Sales keyboard shortcuts reveal their controls", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 600 });
  await openScreen(page, "billing");
  await page.getByRole("tab", { name: "Product", exact: true }).click();
  await page.keyboard.press("F4");
  await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  await expect(page.getByRole("textbox", { name: "Bill discount", exact: true })).toBeFocused();
  await page.getByRole("tab", { name: "Camera", exact: true }).click();
  await page.keyboard.press("F6");
  await expect(page.getByRole("button", { name: "Paid", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  await page.getByRole("tab", { name: "Product", exact: true }).click();
  await page.keyboard.press("F8");
  await expect(page.getByRole("button", { name: "Udhaar", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".billing__details")).toHaveAttribute("data-panel", "totals");
  await page.keyboard.press("F2");
  await expect(page.getByRole("combobox", { name: "Find medicine", exact: true })).toBeFocused();
  await expectSingleScreen(page);
});

test("desktop billing detail controls do not need their own scrollbars", async ({ page }) => {
  await openScreen(page, "billing");
  await expect(page.locator(".cam__foot")).toHaveCount(0);
  await expect(page.locator(".cam__ctl").getByRole("button", { name: "Scan strip", exact: true })).toBeVisible();
  for (const viewport of [{ width: 1366, height: 768 }, { width: 1554, height: 716 }, { width: 1150, height: 662 }]) {
    await page.setViewportSize(viewport);
    await settledLayout(page);
    for (const selector of [".billing__productgrid", ".billing__totalbody"]) {
      const overflow = await page.locator(selector).evaluate(element => element.scrollHeight - element.clientHeight);
      expect(overflow, `${selector} at ${viewport.width}x${viewport.height}`).toBeLessThanOrEqual(1);
    }
    const medicineFields = await page.locator(".billing__productgrid > div").evaluateAll(fields => fields.map(field => ({
      labelTop: field.querySelector("small")!.getBoundingClientRect().top,
      valueTop: field.querySelector("b")!.getBoundingClientRect().top,
      labelOverflow: field.querySelector("small")!.scrollWidth - field.querySelector("small")!.clientWidth,
      children: field.children.length,
    })));
    expect(medicineFields).toHaveLength(6);
    for (const row of [medicineFields.slice(0, 3), medicineFields.slice(3)]) {
      expect(Math.max(...row.map(field => field.labelTop)) - Math.min(...row.map(field => field.labelTop))).toBeLessThanOrEqual(1);
      expect(Math.max(...row.map(field => field.valueTop)) - Math.min(...row.map(field => field.valueTop))).toBeLessThanOrEqual(1);
      expect(row.every(field => field.children === 2)).toBeTruthy();
      expect(row.every(field => field.labelOverflow <= 1)).toBeTruthy();
    }
    const panels = await page.evaluate(() => {
      const camera = document.querySelector(".billing__campanel")!.getBoundingClientRect();
      const medicine = document.querySelector(".billing__productpanel")!.getBoundingClientRect();
      const totals = document.querySelector(".billing__totals")!.getBoundingClientRect();
      const label = document.querySelector(".billing__billdisc > label")!.getBoundingClientRect();
      const controls = document.querySelector(".billing__billdisc > div")!.getBoundingClientRect();
      return { camera: camera.width, medicine: medicine.width, totals: totals.width,
        labelRight: label.right, controlsLeft: controls.left,
        totalsOverflowX: document.querySelector(".billing__totalbody")!.scrollWidth - document.querySelector(".billing__totalbody")!.clientWidth,
        previewHeight: document.querySelector(".cam__view")!.getBoundingClientRect().height,
        cameraHeight: camera.height,
        panelBottoms: [camera.bottom, medicine.bottom, totals.bottom],
        detailsBottom: document.querySelector(".billing__details")!.getBoundingClientRect().bottom,
        headerBottoms: [".billing__campanel", ".billing__productpanel", ".billing__totals"].map(selector =>
          document.querySelector(`${selector} > header`)!.getBoundingClientRect().bottom),
        payableBackground: getComputedStyle(document.querySelector(".billing__net")!).backgroundColor,
        payableHeight: document.querySelector(".billing__net")!.getBoundingClientRect().height };
    });
    const panelWidth = panels.camera + panels.medicine + panels.totals;
    expect(panels.camera / panelWidth).toBeCloseTo(0.3, 2);
    expect(panels.medicine / panelWidth).toBeCloseTo(0.3, 2);
    expect(panels.totals / panelWidth).toBeCloseTo(0.4, 2);
    expect(panels.labelRight).toBeLessThanOrEqual(panels.controlsLeft);
    expect(panels.totalsOverflowX).toBeLessThanOrEqual(1);
    expect(panels.previewHeight).toBeGreaterThan(panels.cameraHeight * 0.7);
    for (const bottom of panels.panelBottoms) expect(Math.abs(bottom - panels.detailsBottom)).toBeLessThanOrEqual(1);
    expect(Math.max(...panels.headerBottoms) - Math.min(...panels.headerBottoms)).toBeLessThanOrEqual(1);
    expect(panels.payableBackground).not.toBe("rgba(0, 0, 0, 0)");
    expect(panels.payableHeight).toBeLessThanOrEqual(36);
    await expectSingleScreen(page);
  }
});

test("counter medicines and readable totals stay balanced", async ({ page }) => {
  await page.route("**/query", async (route) => {
    if (route.request().postDataJSON().name !== "sale.getSale") { await route.continue(); return; }
    const response = await route.fetch();
    const body = await response.json();
    body.data.lines = Array.from({ length: 8 }, (_, index) => ({
      lineId: `layout-medicine-${index}`, medId: "prod-dolo", medName: "Dolo 650", batchId: "batch-dolo-b",
      qty: 10, displayQty: 1, saleUnit: "strip", price: 3050, mrp: 3050, packSize: 10,
      lineDiscount: 0, lineTotal: 3050, scheduled: false,
    }));
    await route.fulfill({ json: body });
  });
  await openScreen(page, "billing");
  await expect(page.locator(".billing__grid tbody tr")).toHaveCount(8);
  for (const viewport of [
    { width: 1366, height: 768, rows: 5 }, { width: 1554, height: 716, rows: 5 },
    { width: 1150, height: 662, rows: 5 }, { width: 1024, height: 600, rows: 4 },
    { width: 390, height: 844, rows: 4 },
  ]) {
    await page.setViewportSize(viewport);
    await settledLayout(page);
    const sizes = await page.evaluate(() => {
      const table = document.querySelector(".billing__gridscroll")!;
      table.scrollTop = 0;
      const bounds = table.getBoundingClientRect();
      const headerBottom = document.querySelector(".billing__grid thead")!.getBoundingClientRect().bottom;
      const visibleRows = [...table.querySelectorAll("tbody tr")].filter((row) => {
        const rowBounds = row.getBoundingClientRect();
        return rowBounds.top >= headerBottom - 1 && rowBounds.bottom <= bounds.top + table.clientHeight + 1;
      }).length;
      return { visibleRows, medicines: document.querySelector(".billing__gridwrap")!.clientHeight,
        details: document.querySelector(".billing__details")!.clientHeight,
        payableFont: parseFloat(getComputedStyle(document.querySelector(".billing__net b")!).fontSize),
        discountWidth: document.querySelector("#bill-discount")!.getBoundingClientRect().width };
    });
    expect(sizes.medicines, `medicine-table priority at ${viewport.width}x${viewport.height}`).toBeGreaterThan(sizes.details);
    if (viewport.width > 864) expect(sizes.details, "support panels stay compact").toBeLessThanOrEqual(192);
    expect(sizes.visibleRows, `fully visible medicines at ${viewport.width}x${viewport.height}`).toBeGreaterThanOrEqual(viewport.rows);
    expect(sizes.payableFont, "payable amount stays legible").toBeGreaterThanOrEqual(20);
    expect(sizes.payableFont, "payable amount does not dominate the panel").toBeLessThanOrEqual(22);
    expect(sizes.discountWidth, "discount entry retains a usable width").toBeGreaterThanOrEqual(72);
    await expectSingleScreen(page);
  }
});

test("bill medicine arrows move selection and scroll only the bill", async ({ page }) => {
  const lines = Array.from({ length: 8 }, (_, index) => ({
    lineId: `keyboard-line-${index}`, medId: `keyboard-product-${index}`, medName: `Medicine ${index + 1}`,
    batchId: null, qty: 10, displayQty: 1, saleUnit: "strip", price: 10000, mrp: 10000, packSize: 10,
    lineDiscount: 0, discountMode: "inherit", discountValue: 0, lineTotal: 10000, scheduled: false,
  }));
  await page.route("**/query", async (route) => {
    const query = route.request().postDataJSON();
    let data: unknown;
    if (query.name === "sale.getCounters") data = [{ saleId: "keyboard-sale", counter: 1, status: "open", itemCount: 80, total: 80000 }];
    else if (query.name === "sale.getSale") data = { saleId: "keyboard-sale", counter: 1, status: "open", lines,
      billDiscountMode: "amount", billDiscountValue: 0, gross: 80000, total: 80000,
      itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 };
    else if (query.name === "inventory.getProduct") {
      const line = lines.find((line) => line.medId === query.params.id)!;
      data = { productId: line.medId, brand: line.medName, molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
    } else if (query.name === "inventory.getProductBatches") data = [];
    else if (query.name === "search.resolve") data = { exact: [], substitute: null };
    else { await route.continue(); return; }
    await route.fulfill({ json: { data } });
  });
  await page.setViewportSize({ width: 1150, height: 662 });
  await openScreen(page, "billing");
  const rows = page.locator(".billing__grid tbody tr");
  await expect(rows).toHaveCount(8);
  const panelTop = (await page.locator(".billing__details").boundingBox())!.y;
  const search = page.getByRole("combobox", { name: "Find medicine", exact: true });
  await search.focus();
  await page.keyboard.press("ArrowDown");
  await expect(rows.first()).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(rows.first()).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowDown");
  await expect(rows.nth(1)).toBeFocused();
  await expect(rows.nth(1)).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".billing__productpanel > header")).toContainText("Medicine 2");
  for (let index = 0; index < 8; index++) await page.keyboard.press("ArrowDown");
  await expect(rows.last()).toBeFocused();
  await expect(rows.last()).toHaveAttribute("aria-selected", "true");
  const scroll = await page.locator(".billing__gridscroll").evaluate((element) => ({
    top: element.scrollTop, bottom: element.getBoundingClientRect().top + element.clientHeight,
  }));
  expect(scroll.top).toBeGreaterThan(0);
  const last = (await rows.last().boundingBox())!;
  expect(last.y + last.height).toBeLessThanOrEqual(scroll.bottom + 1);
  expect((await page.locator(".billing__details").boundingBox())!.y).toBe(panelTop);
  for (let index = 0; index < 8; index++) await page.keyboard.press("ArrowUp");
  await expect(rows.first()).toBeFocused();
  const header = (await page.locator(".billing__grid thead").boundingBox())!;
  expect((await rows.first().boundingBox())!.y).toBeGreaterThanOrEqual(header.y + header.height - 1);
  const quantity = page.getByRole("spinbutton", { name: "Quantity for Medicine 1", exact: true });
  await quantity.focus();
  await page.keyboard.press("ArrowDown");
  await expect(quantity).toBeFocused();
  await expect(quantity).toHaveValue("1");
  const discount = page.getByRole("textbox", { name: "Discount for Medicine 1", exact: true });
  await discount.focus();
  await page.keyboard.press("ArrowDown");
  await expect(discount).toBeFocused();
  await expect(rows.first()).toHaveAttribute("aria-selected", "true");
  await search.fill("unrelated search");
  await page.keyboard.press("ArrowDown");
  await expect(search).toBeFocused();
  await expect(rows.first()).toHaveAttribute("aria-selected", "true");
  await expectSingleScreen(page);
});

test("search arrows choose a medicine and Delete removes the selected bill row", async ({ page }) => {
  const products = Array.from({ length: 9 }, (_, index) => ({
    productId: `search-product-${index}`, brand: `Test medicine ${index + 1}`, molecule: "paracetamol", strength: "650mg",
    form: "tablet", schedule: "otc", packSize: 10, inStock: true, bestBatch: null,
  }));
  let lines: Record<string, unknown>[] = [];
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  await page.route("**/command", async (route) => {
    const command = route.request().postDataJSON();
    commands.push(command);
    if (command.name === "sale.addLine") {
      const product = products.find(product => product.productId === command.payload.medId)!;
      const lineId = `line-${product.productId}`;
      lines.push({ lineId, medId: product.productId, medName: product.brand, batchId: null,
        qty: 10, displayQty: 1, saleUnit: "strip", price: 10000, mrp: 10000, packSize: 10,
        lineDiscount: 0, discountMode: "inherit", discountValue: 0, lineTotal: 10000, scheduled: false });
      await route.fulfill({ json: { ok: true, result: { lineId } } });
    } else if (command.name === "sale.removeLine") {
      lines = lines.filter(line => line.lineId !== command.payload.lineId);
      await route.fulfill({ json: { ok: true, result: {} } });
    } else {
      await route.fulfill({ status: 400, json: { message: "Unexpected test command" } });
    }
  });
  await page.route("**/query", async (route) => {
    const query = route.request().postDataJSON();
    let data: unknown;
    if (query.name === "sale.getCounters") data = [{ saleId: "search-sale", counter: 1, status: "open", itemCount: lines.length * 10, total: lines.length * 10000 }];
    else if (query.name === "sale.getSale") data = { saleId: "search-sale", counter: 1, status: "open", lines,
      billDiscountMode: "amount", billDiscountValue: 0, gross: lines.length * 10000, total: lines.length * 10000,
      itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 };
    else if (query.name === "search.resolve") data = { exact: query.params.q === "none" ? [] : products, substitute: null };
    else if (query.name === "inventory.getProduct") data = products.find(product => product.productId === query.params.id);
    else if (query.name === "inventory.getProductBatches") data = [{ batchId: `batch-${query.params.medId}`, batchNo: "B1234", exp: "2099-01-31", mrp: 10000, qty: 100, status: "saleable" }];
    else { await route.continue(); return; }
    await route.fulfill({ json: { data } });
  });
  await page.setViewportSize({ width: 1150, height: 662 });
  await openScreen(page, "billing");
  const search = page.getByRole("combobox", { name: "Find medicine", exact: true });
  await search.fill("Test");
  const options = page.getByRole("listbox", { name: "Medicine results" }).getByRole("option");
  await expect(options).toHaveCount(9);
  await search.press("ArrowDown");
  await expect(options.nth(0)).toHaveAttribute("aria-selected", "true");
  await search.press("ArrowDown");
  await expect(options.nth(1)).toHaveAttribute("aria-selected", "true");
  await search.press("ArrowUp");
  await expect(options.nth(0)).toHaveAttribute("aria-selected", "true");
  await search.press("ArrowDown");
  await search.press("Enter");
  await expect(page.locator(".billing__grid tbody tr[data-line-id]")).toHaveCount(1);
  expect(commands[0].payload.medId).toBe(products[1].productId);
  await search.fill("Test");
  await expect(options).toHaveCount(9);
  for (let index = 0; index < 11; index++) await search.press("ArrowDown");
  await expect(options.last()).toHaveAttribute("aria-selected", "true");
  await expect(search).toBeFocused();
  const dropdown = (await page.locator(".billing__results").boundingBox())!;
  const lastOption = (await options.last().boundingBox())!;
  expect(lastOption.y + lastOption.height).toBeLessThanOrEqual(dropdown.y + dropdown.height + 1);
  await search.press("Enter");
  const rows = page.locator(".billing__grid tbody tr[data-line-id]");
  await expect(rows).toHaveCount(2);
  expect(commands[1].payload.medId).toBe(products[8].productId);
  await rows.first().click();
  await page.keyboard.press("Delete");
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toBeFocused();
  expect(commands[2].payload.lineId).toBe(`line-${products[1].productId}`);
  const discount = page.getByRole("textbox", { name: `Discount for ${products[8].brand}`, exact: true });
  await discount.focus();
  await discount.press("Delete");
  await expect(rows).toHaveCount(1);
  await rows.first().click();
  await page.keyboard.press("Delete");
  await expect(rows).toHaveCount(0);
  await expect(search).toBeFocused();
  await expect(page.getByLabel("Keyboard shortcuts")).toHaveCount(0);
  await search.fill("none");
  await expect(options).toHaveCount(0);
  await search.press("ArrowDown");
  await search.press("Enter");
  expect(commands.filter(command => command.name === "sale.addLine")).toHaveLength(2);
  await expectSingleScreen(page);
});

test("typing a medicine discount and adjustment updates the live bill", async ({ page, request }) => {
  const command = async (name: string, payload: Record<string, unknown>) => {
    const response = await request.post("http://127.0.0.1:8765/command", {
      data: { name, payload, correlation: crypto.randomUUID() },
    });
    expect(response.ok()).toBeTruthy();
    return response.json();
  };
  const started = await command("sale.start", { label: "Discount UI check", counter: 10 });
  const saleId = started.result.saleId;
  try {
    await command("sale.addLine", { saleId, medId: "prod-dolo", batchId: "batch-dolo-b", qty: 1, unit: "strip" });
    await page.route("**/query", async (route) => {
      if (route.request().postDataJSON()?.name !== "sale.getCounters") { await route.continue(); return; }
      const response = await route.fetch();
      const body = await response.json();
      body.data = body.data.filter((row: { saleId: string }) => row.saleId === saleId);
      await route.fulfill({ json: body });
    });
    await page.setViewportSize({ width: 1150, height: 662 });
    await openScreen(page, "billing");
    const discount = page.getByRole("textbox", { name: "Discount for Dolo 650", exact: true });
    await expect(discount).toHaveValue("0");
    await discount.fill("10");
    await expect(page.locator(".billing__amount")).toHaveText("₹27.45");
    await expect(page.locator(".billing__net b")).toHaveText("₹27.45");
    await expect(discount).toBeFocused();
    await expect(page.locator(".billing__net span")).toHaveText("To pay");
    await expect(page.getByRole("button", { name: "Print", exact: true })).toBeEnabled();
    const adjustment = page.getByRole("textbox", { name: "Adjust amount", exact: true });
    await expect(adjustment).toHaveValue("0");
    await adjustment.fill("5");
    await expect(page.locator(".billing__net b")).toHaveText("₹22.45");
    await expect(page.locator(".billing__amount")).toHaveText("₹27.45");
    await expect(adjustment).toBeFocused();
    await expect(page.getByRole("button", { name: "Print", exact: true })).toBeEnabled();
    await page.reload();
    await expect(adjustment).toHaveValue("5");
    await expect(page.locator(".billing__net b")).toHaveText("₹22.45");
    await expect(page.getByText("GST missing", { exact: true })).toHaveCount(0);
    const saved = await request.post("http://127.0.0.1:8765/query", { data: { name: "sale.getSale", params: { id: saleId } } });
    const { data } = await saved.json();
    expect(data.lines[0].lineTotal).toBe(2745);
    expect(data.adjustment).toBe(500);
    expect(data.total).toBe(2245);
    await expectSingleScreen(page);
  } finally {
    await command("sale.void", { saleId, reason: "Completed isolated UI verification" });
  }
});