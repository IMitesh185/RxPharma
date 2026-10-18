import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

function serveCounter(gst: number | null = null) {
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
      : body.name === "inventory.getBatch" ? { batchId: "batch-1", batchNo: "AB1234", exp: "2099-04-30", qty: 20, mrp: 10000,
        purchaseRate: 6000, purchaseRateKnown: true, purchaseGstBps: gst, effectivePurchaseCost: gst === null ? null : 6720, locationId: "shelf-A" }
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
  assert.equal(document.querySelectorAll(".billing__grid th").length, 10);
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

test("selected purchase fields are whole-strip costs and unknown GST is never assumed", async () => {
  serveCounter();
  render(<Counter />);
  await screen.findByLabelText("Discount for Dolo 650");
  await waitFor(() => assert.equal(document.querySelectorAll(".billing__productgrid > div")[2]?.querySelector("b")?.textContent, "₹60.00"));
  assert.deepEqual([...document.querySelectorAll(".billing__productgrid small")].map(element => element.textContent), [
    "Total stock", "Shelf", "Buy price", "Pack", "Schedule", "Cost with GST",
  ]);
  const fields = document.querySelectorAll(".billing__productgrid > div");
  assert.equal(fields[2].querySelector("b")?.textContent, "₹60.00");
  assert.equal(fields[5].querySelector("b")?.textContent, "—");
  assert.equal(screen.queryByText("GST missing"), null);
});

test("recorded GST is displayed as acquisition cost rather than profit", async () => {
  serveCounter(1200);
  render(<Counter />);
  await screen.findByText("₹67.20");
  const cost = document.querySelector<HTMLElement>(".billing__purchase-cost")!;
  assert.match(cost.title, /12% recorded GST/);
  assert.match(cost.title, /Before tax credit/);
  assert.equal(cost.querySelector("b")?.textContent, "₹67.20");
});

test("typing 10 in medicine discount updates both amounts without leaving the cell", async () => {
  const commands = serveCounter();
  render(<Counter />);
  const input = await screen.findByLabelText("Discount for Dolo 650") as HTMLInputElement;
  act(() => input.focus());
  fireEvent.change(input, { target: { value: "10" } });
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, true);
  fireEvent.keyDown(window, { key: "F10" });
  assert.equal(commands.some(command => command.name === "sale.settle"), false);
  await waitFor(() => {
    assert.equal(document.querySelector(".billing__amount")?.textContent, "₹90.00");
    assert.equal(document.querySelector(".billing__net b")?.textContent, "₹90.00");
  });
  assert.equal(commands.length, 1);
  assert.equal(document.activeElement, input);
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, false));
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
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, true);
  assert.equal(commands.length, 0);
  fireEvent.keyDown(input, { key: "Escape" });
  assert.equal(input.value, "0");
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, false);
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
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, true);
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
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, true);
  fireEvent.keyDown(adjustment, { key: "Escape" });
  assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, false);
});