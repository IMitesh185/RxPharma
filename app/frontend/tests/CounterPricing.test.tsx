import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

function serveCounter(gst: number | null = null, exp = "2099-04-30") {
  const line = { lineId: "line-1", medId: "dolo", medName: "Dolo 650", batchId: "batch-1", qty: 10,
    displayQty: 1, saleUnit: "strip", price: 10000, mrp: 10000, packSize: 10, lineDiscount: 0,
    discountMode: "inherit", discountValue: 0, effectiveDiscountBps: 0, lineTotal: 10000, scheduled: false };
  const sale = { saleId: "sale-1", counter: 1, status: "open", label: "", billDiscountMode: "amount", billDiscountValue: 0,
    gross: 10000, total: 10000, itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0, lines: [line] };
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  globalThis.fetch = mock.fn(async (url, options) => {
    const body = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      commands.push(body);
      if (body.name === "sale.setLineDiscount") {
        line.discountMode = body.payload.mode;
        line.discountValue = body.payload.value || 0;
        line.lineDiscount = body.payload.mode === "percent" ? line.discountValue : 0;
        line.lineTotal = 10000 - line.lineDiscount;
        sale.total = line.lineTotal - sale.adjustment;
        sale.discountTotal = line.lineDiscount;
        sale.itemDiscount = line.lineDiscount;
      }
      if (body.name === "sale.setAdjustment") {
        if (body.payload.amount > line.lineTotal) return new Response(JSON.stringify({
          code: "VALIDATION_FAILED", message: "Adjust amount exceeds the bill. Reduce it first.",
        }), { status: 422 });
        sale.adjustment = body.payload.amount;
        sale.total = line.lineTotal - sale.adjustment;
      }
      return new Response(JSON.stringify({ ok: true, result: {} }));
    }
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 10, total: 10000 }]
      : body.name === "sale.getSale" ? sale
      : body.name === "inventory.getProduct" ? { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 }
      : body.name === "inventory.getBatch" ? { batchId: "batch-1", batchNo: "AB1234", exp, qty: 20, mrp: 10000,
        purchaseRate: 6000, purchaseRateKnown: true, purchaseGstBps: gst, effectivePurchaseCost: gst === null ? null : 6720, locationId: "shelf-A" }
      : body.name === "search.provenance" ? { batchId: "batch-1", origin: { invoiceId: "inv-1", distributor: "Trident Agencies", invoiceNo: "T-1", date: "2026-01-01" } }
      : body.name === "inventory.getProductBatches" ? [{ batchId: "batch-1", qty: 20, mrp: 10000 }] : null;
    return new Response(JSON.stringify({ data }));
  });
  return commands;
}

test("medicine discounts start at zero and an 80 percent override uses the existing cell", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const input = await screen.findByLabelText("Discount for Dolo 650") as HTMLInputElement;
  assert.equal(input.value, "0");
  assert.equal((screen.getByLabelText("Bill discount") as HTMLInputElement).value, "0");
  assert.equal(document.querySelectorAll(".billing__grid th").length, 9);
  fireEvent.change(input, { target: { value: "80" } });
  fireEvent.blur(input);
  await waitFor(() => assert.equal(commands.length, 1));
  assert.deepEqual(commands[0].payload, { saleId: "sale-1", lineId: "line-1", mode: "percent", value: 8000, amount: 0 });
  await waitFor(() => assert.equal((screen.getByLabelText("Discount for Dolo 650") as HTMLInputElement).value, "80"));
  const override = screen.getByLabelText("Discount for Dolo 650");
  fireEvent.change(override, { target: { value: "" } });
  fireEvent.blur(override);
  await waitFor(() => assert.equal(commands.length, 2));
  assert.equal(commands[1].payload.mode, "inherit");
  assert.equal(screen.queryByText("Round off"), null);
  assert.equal(screen.queryByText(/Item discount/), null);
});

test("the added medicine shows only salt, purchase rate, schedule, distributor, packaging and expiry", async () => {
  serveCounter();
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  await waitFor(() => assert.equal(document.querySelectorAll(".billing__productgrid > div")[3]?.querySelector("b")?.textContent, "Trident Agencies"));
  assert.deepEqual([...document.querySelectorAll(".billing__productgrid small")].map(element => element.textContent), [
    "Salt", "Purchase rate", "Schedule", "Distributor", "Packaging", "Exp date",
  ]);
  const fields = document.querySelectorAll(".billing__productgrid > div");
  assert.equal(fields[0].querySelector("b")?.textContent, "paracetamol 650 mg");
  assert.equal(fields[1].querySelector("b")?.textContent, "₹60.00");
  assert.equal(fields[2].querySelector("b")?.textContent, "OTC");
  assert.equal(fields[4].querySelector("b")?.textContent, "10 tabs/strip");
  assert.equal(fields[5].querySelector("b")?.textContent, "Apr 2099");
  assert.equal(document.querySelector(".billing__expsoon"), null);
  assert.equal(screen.queryByText("GST missing"), null);
});

test("recorded GST stays on the purchase rate as hover detail, never as profit", async () => {
  serveCounter(1200);
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  await waitFor(() => assert.match(document.querySelector<HTMLElement>(".billing__purchase-cost")!.title, /12% recorded GST/));
  const cost = document.querySelector<HTMLElement>(".billing__purchase-cost")!;
  assert.match(cost.title, /₹67\.20/);
  assert.match(cost.title, /Before tax credit/);
  assert.equal(cost.querySelector("b")?.textContent, "₹60.00");
});

test("an expiry less than three months away is highlighted in the bill row and the medicine panel", async () => {
  const soon = new Date(Date.now() + 40 * 86_400_000).toISOString().slice(0, 10);
  serveCounter(null, soon);
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  await waitFor(() => assert.equal(document.querySelectorAll(".billing__expsoon").length, 2));
  assert.ok(document.querySelector("td.billing__expsoon"));
  assert.ok(document.querySelector(".billing__productgrid > div.billing__expsoon"));
});

test("the search sits on the bill's next empty line and the counters offer five tiles", async () => {
  serveCounter();
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  const rows = document.querySelectorAll(".billing__grid tbody tr");
  assert.equal(rows.length, 2);
  assert.ok(rows[1].classList.contains("billing__searchrow"));
  assert.ok(rows[1].querySelector('input[aria-label="Find medicine"]'));
  assert.equal(document.querySelectorAll(".billing__counter").length, 5);
});

test("typing 10 in medicine discount updates both amounts without leaving the cell", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const input = await screen.findByLabelText("Discount for Dolo 650") as HTMLInputElement;
  act(() => input.focus());
  fireEvent.change(input, { target: { value: "10" } });
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, true);
  fireEvent.keyDown(window, { key: "F10" });
  assert.equal(commands.some(command => command.name === "sale.settle"), false);
  await waitFor(() => {
    assert.equal(document.querySelector(".billing__amount")?.textContent, "₹90.00");
    assert.equal(document.querySelector(".billing__net b")?.textContent, "₹90.00");
  });
  assert.equal(commands.length, 1);
  assert.equal(document.activeElement, input);
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, false));
});

test("rapid discount typing saves the final value only", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const input = await screen.findByLabelText("Discount for Dolo 650") as HTMLInputElement;
  act(() => input.focus());
  for (const value of ["1", "10", "15"]) fireEvent.change(input, { target: { value } });
  await waitFor(() => assert.equal(document.querySelector(".billing__net b")?.textContent, "₹85.00"));
  assert.equal(commands.length, 1);
  assert.equal(commands[0].payload.value, 1500);
  assert.equal(input.value, "15");
  assert.equal(document.activeElement, input);
});

test("invalid discount stays visible and cannot be printed", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const input = await screen.findByLabelText("Discount for Dolo 650") as HTMLInputElement;
  fireEvent.change(input, { target: { value: "110" } });
  assert.equal(input.getAttribute("aria-invalid"), "true");
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, true);
  assert.equal(commands.length, 0);
  fireEvent.keyDown(input, { key: "Escape" });
  assert.equal(input.value, "0");
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, false);
});

test("adjust amount starts at zero and subtracts separately without leaving the field", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const discount = await screen.findByLabelText("Discount for Dolo 650");
  fireEvent.change(discount, { target: { value: "10" } });
  await waitFor(() => assert.equal(document.querySelector(".billing__net b")?.textContent, "₹90.00"));
  const adjustment = screen.getByLabelText("Adjust amount") as HTMLInputElement;
  assert.equal(adjustment.value, "0");
  act(() => adjustment.focus());
  fireEvent.change(adjustment, { target: { value: "20" } });
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, true);
  fireEvent.keyDown(window, { key: "F10" });
  assert.equal(commands.some(command => command.name === "sale.settle"), false);
  await waitFor(() => assert.equal(document.querySelector(".billing__net b")?.textContent, "₹70.00"));
  assert.equal(document.querySelector(".billing__amount")?.textContent, "₹90.00");
  assert.equal(screen.getByLabelText("Total discount").textContent, "−₹10.00");
  assert.equal(document.activeElement, adjustment);
  assert.equal(commands.at(-1)?.name, "sale.setAdjustment");
  assert.deepEqual(commands.at(-1)?.payload, { saleId: "sale-1", amount: 2000 });
  fireEvent.change(adjustment, { target: { value: "" } });
  await waitFor(() => assert.equal(document.querySelector(".billing__net b")?.textContent, "₹90.00"));
  assert.equal(adjustment.value, "0");
});

test("an adjustment exceeding the bill remains unsaved and blocks printing", async () => {
  serveCounter();
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  const adjustment = screen.getByLabelText("Adjust amount");
  fireEvent.change(adjustment, { target: { value: "101" } });
  await waitFor(() => assert.equal(adjustment.getAttribute("aria-invalid"), "true"));
  assert.equal(document.querySelector(".billing__net b")?.textContent, "₹100.00");
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, true);
  fireEvent.keyDown(adjustment, { key: "Escape" });
  assert.equal((screen.getByRole("button", { name: "Save & Print", exact: true }) as HTMLButtonElement).disabled, false);
});

test("desired qty exceeding stock caps sold qty to DB stock and pops up Request with editable counter name", async () => {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  let qty = 10;
  const line = { lineId: "line-sh", medId: "prod-shel", medName: "Shelcal 500", batchId: "batch-sh",
    qty: 10, displayQty: 1, saleUnit: "strip", price: 10000, mrp: 10000, packSize: 10,
    lineDiscount: 0, discountMode: "inherit", discountValue: 0, lineTotal: 10000, scheduled: false };
  globalThis.fetch = mock.fn(async (url, options) => {
    const request = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      commands.push(request);
      if (request.name === "sale.setLineQuantity") {
        qty = Number(request.payload.qty) * 10;
        return new Response(JSON.stringify({ ok: true, result: { qty, saleUnit: "strip" } }));
      }
      if (request.name === "custorder.place") {
        return new Response(JSON.stringify({ ok: true, result: { orderId: "req-1" } }));
      }
      return new Response(JSON.stringify({ ok: true, result: {} }));
    }
    const data = request.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: qty, total: qty * 1000 }]
      : request.name === "sale.getSale" ? { saleId: "sale-1", counter: 1, status: "open", lines: [{ ...line, qty, displayQty: qty / 10 }],
          billDiscountMode: "amount", billDiscountValue: 0, gross: qty * 1000, total: qty * 1000,
          itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 }
      : request.name === "inventory.getProduct" ? { productId: "prod-shel", brand: "Shelcal 500", molecule: "Calcium", strength: "500mg", form: "tablet", schedule: "otc", packSize: 10 }
      : request.name === "inventory.getBatch" ? { batchId: "batch-sh", productId: "prod-shel", batchNo: "SH-01", exp: "2027-01-01", mrp: 10000, purchaseRate: 6000, qty: 20, status: "saleable" }
      : request.name === "inventory.getProductBatches" ? [{ batchId: "batch-sh", batchNo: "SH-01", exp: "2027-01-01", mrp: 10000, qty: 20, status: "saleable" }]
      : request.name === "printing.getSettings" ? { pharmacy: {}, printing: { configured: false, plainPaperEnabled: false, defaultMode: "preprinted" } }
      : [];
    return new Response(JSON.stringify({ data }));
  });
  render(<Counter />);
  const qtyInput = await screen.findByLabelText("Quantity for Shelcal 500") as HTMLInputElement;
  fireEvent.change(qtyInput, { target: { value: "5" } });
  fireEvent.blur(qtyInput);
  const dialog = await screen.findByRole("dialog", { name: "Shortfall medicine request" });
  assert.equal(commands.find((c) => c.name === "sale.setLineQuantity")?.payload.qty, 2);
  const nameInput = dialog.querySelector("input") as HTMLInputElement;
  assert.equal(nameInput.value, "Counter 1");
  fireEvent.change(nameInput, { target: { value: "Ramesh" } });
  fireEvent.click(screen.getByRole("button", { name: "Place Request (3)" }));
  await waitFor(() => assert.ok(commands.some((c) => c.name === "custorder.place")));
  await waitFor(() => assert.equal(screen.queryByRole("dialog", { name: "Shortfall medicine request" }), null));
  const reqCmd = commands.find((c) => c.name === "custorder.place");
  assert.ok(reqCmd);
  assert.equal(reqCmd.payload.qty, 30);
  assert.equal(reqCmd.payload.customerName, "Ramesh");
  assert.equal(reqCmd.payload.sourceSaleId, "sale-1");
});

test("Counter defaults to General, opens Family Details with per-member Udhaar and member medicines", async () => {
  const familyHit = {
    customerId: "cust-mitesh", name: "Mitesh Shah", phone: "9800011111", address: "Gokul Heights, Andheri",
    buildingName: "Gokul Heights", doctorId: "doc-1", doctorName: "Dr. Rao",
    balance: 10000, oldestDays: 0, accountType: "shared_household", creditMode: "open",
    softWarningAmount: 0, allowWhenOwnerAway: true, ownerGuidance: "",
    householdMembers: [{ memberId: "m-1", primaryCustomerId: "cust-mitesh", name: "Sunita Shah", relation: "Mother", phone: null, canBuyOnCredit: true, canCollect: true, isBeneficiary: true }],
    matchedMember: null,
  };
  const familyDetails = {
    customerId: "cust-mitesh", customerName: "Mitesh Shah", phone: "9800011111",
    address: "Gokul Heights, Andheri", buildingName: "Gokul Heights", doctorId: "doc-1", doctorName: "Dr. Rao",
    totalUdhaar: 10000,
    members: [
      { memberId: "self", name: "Mitesh Shah", relation: "Self", isSelf: true, udhaar: 10000, phone: "9800011111", canBuyOnCredit: true, canCollect: true },
      { memberId: "m-1", name: "Sunita Shah", relation: "Mother", isSelf: false, udhaar: 0, phone: null, canBuyOnCredit: true, canCollect: true },
    ],
  };
  const history = [
    { saleId: "s-1", billNo: "RX-001", lineId: "l-1", date: "2026-10-01", customerId: "cust-mitesh", customerName: "Mitesh Shah",
      medId: "p-1", brand: "Amlong 5", molecule: "Amlodipine", strength: "5mg", form: "tablet", category: "General", mrp: 5000,
      mfr: "Micro", informalClues: "Silver foil", packSize: 10, qty: 10, strips: 1, prescriber: "Dr Rao",
      buyerName: "Mitesh Shah", patientName: "Sunita Shah", patientRelation: "Mother", inStock: true },
    { saleId: "s-2", billNo: "RX-002", lineId: "l-2", date: "2026-10-02", customerId: "cust-mitesh", customerName: "Mitesh Shah",
      medId: "p-2", brand: "Dolo 650", molecule: "Paracetamol", strength: "650mg", form: "tablet", category: "General", mrp: 3000,
      mfr: "Micro", informalClues: "White strip", packSize: 15, qty: 15, strips: 1, prescriber: "",
      buyerName: "Mitesh Shah", patientName: "Mitesh Shah", patientRelation: "Self", inStock: true },
  ];
  globalThis.fetch = mock.fn(async (url, options) => {
    const request = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) return new Response(JSON.stringify({ ok: true, result: {} }));
    const data = request.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }]
      : request.name === "sale.getSale" ? { saleId: "sale-1", counter: 1, status: "open", lines: [],
          billDiscountMode: "amount", billDiscountValue: 0, gross: 0, total: 0,
          itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 }
      : request.name === "customer.searchWithHousehold" ? [familyHit]
      : request.name === "customer.getFamilyDetails" ? familyDetails
      : request.name === "customer.searchPurchaseHistory" ? (
          request.params?.memberName === "Sunita Shah" ? [history[0]] : history
        )
      : request.name === "printing.getSettings" ? { pharmacy: {}, printing: { configured: false, plainPaperEnabled: false, defaultMode: "preprinted" } }
      : [];
    return new Response(JSON.stringify({ data }));
  });
  render(<Counter />);
  const generalBtn = await screen.findByRole("button", { name: "General" });
  fireEvent.click(generalBtn);
  const dialog = await screen.findByRole("dialog", { name: "Family and past medicines" });
  const custSearch = within(dialog).getByPlaceholderText(/Type existing customer name or phone/i);
  fireEvent.change(custSearch, { target: { value: "Mitesh" } });
  const selectBtn = await within(dialog).findByRole("button", { name: "Select" });
  fireEvent.click(selectBtn);
  await screen.findByRole("button", { name: "Mitesh Shah" });
  assert.equal(screen.queryByRole("dialog", { name: "Family and past medicines" }), null);
  assert.equal(screen.queryByText(/Selected Mitesh Shah/), null);
  assert.equal(screen.queryByText(/0 lines/), null);
  fireEvent.click(screen.getByRole("button", { name: "Family / Past Meds" }));
  const detailsDialog = await screen.findByRole("dialog", { name: "Family and past medicines" });
  await within(detailsDialog).findByText("Gokul Heights");
  assert.equal((within(detailsDialog).getByLabelText("Customer doctor") as HTMLInputElement).value, "Dr. Rao");
  fireEvent.click(within(detailsDialog).getByRole("button", { name: "Family Details" }));
  const famDialog = await screen.findByRole("dialog", { name: "Family details" });
  assert.ok(within(famDialog).getByText("Mother"));
  fireEvent.click(within(famDialog).getByText("Sunita Shah"));
  await within(famDialog).findByText("Amlong 5");
  assert.ok(within(famDialog).getByText("Amlodipine"));
  assert.ok(within(famDialog).getByText("₹50.00"));
  assert.equal(within(famDialog).queryByText("Dolo 650"), null);
  fireEvent.click(within(famDialog).getByRole("button", { name: "Close" }));
  fireEvent.click(within(detailsDialog).getByRole("button", { name: "Close" }));
  fireEvent.click(screen.getByRole("button", { name: "Clear customer" }));
  await screen.findByRole("button", { name: "General" });
  assert.equal(screen.queryByText(/Selected/), null);
});

test("Request modal shows top 5 past meds, Medicine/Salt + Add only, editable Qty, MRP total, and upfront payment", async () => {
  const familyHit = {
    customerId: "cust-mitesh", name: "Mitesh Shah", phone: "9800011111", address: null,
    balance: 0, oldestDays: 0, accountType: "individual", creditMode: "open",
    softWarningAmount: 0, allowWhenOwnerAway: true, ownerGuidance: "",
    householdMembers: [], matchedMember: null,
  };
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  globalThis.fetch = mock.fn(async (url, options) => {
    const request = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      commands.push(request);
      return new Response(JSON.stringify({ ok: true, result: { orderId: "ord-1" } }));
    }
    const data = request.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }]
      : request.name === "sale.getSale" ? { saleId: "sale-1", counter: 1, status: "open", lines: [],
          billDiscountMode: "amount", billDiscountValue: 0, gross: 0, total: 0,
          itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0 }
      : request.name === "customer.searchWithHousehold" ? [familyHit]
      : request.name === "customer.searchPurchaseHistory" ? []
      : request.name === "search.resolve" ? {
          exact: [{ productId: "p-telma", brand: "Telma 40", molecule: "Telmisartan", strength: "40mg",
            form: "tablet", schedule: "otc", packSize: 15, inStock: false, bestBatch: null, lastMrp: 12000 }],
          substitute: null,
        }
      : request.name === "printing.getSettings" ? { pharmacy: {}, printing: { configured: false, plainPaperEnabled: false, defaultMode: "preprinted" } }
      : [];
    return new Response(JSON.stringify({ data }));
  });
  render(<Counter />);
  const reqBtn = await screen.findByRole("button", { name: "+ Request" });
  fireEvent.click(reqBtn);
  const dialog = await screen.findByRole("dialog", { name: "Customer medicine request" });
  fireEvent.change(within(dialog).getByPlaceholderText("Type customer full name..."), { target: { value: "Mitesh Shah" } });
  const medInput = within(dialog).getByPlaceholderText("Type brand or salt...");
  fireEvent.change(medInput, { target: { value: "Telma" } });
  const pickTelma = await within(dialog).findByRole("button", { name: /Telma 40/ });
  fireEvent.click(pickTelma);
  const qtyInput = await within(dialog).findByLabelText("Quantity for Telma 40");
  fireEvent.change(qtyInput, { target: { value: "2" } });
  const amounts = await within(dialog).findAllByText("₹240.00");
  assert.equal(amounts.length, 2);
  fireEvent.click(within(dialog).getByLabelText("Customer paid upfront (advance)"));
  fireEvent.click(within(dialog).getByRole("button", { name: /Save Request/ }));
  await waitFor(() => assert.equal(commands.some((c) => c.name === "custorder.place"), true));
  const placed = commands.find((c) => c.name === "custorder.place")!;
  assert.equal(placed.payload.kind, "customer");
  assert.equal(placed.payload.upfrontPaid, true);
  assert.equal(placed.payload.paidAmount, 24000);
  assert.equal(placed.payload.estimatedMrp, 12000);
});