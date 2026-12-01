import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

test("counter saves a numbered bill before opening print preview", async () => {
  let settled = false;
  let settingsEnabled = false;
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const sale = { saleId: "old-sale", counter: 1, status: "open", label: "Test customer", billDiscountMode: "amount", billDiscountValue: 0,
    gross: 10000, total: 10000, itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0,
    lines: [{ lineId: "line", medId: "medicine", medName: "Medicine", batchId: null, qty: 1, displayQty: 1, saleUnit: "unit", price: 10000, mrp: 10000, packSize: 1, lineDiscount: 0, lineTotal: 10000, scheduled: false }] };
  globalThis.fetch = mock.fn(async (url, options) => {
    const request = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      commands.push(request);
      if (request.name === "sale.settle") { settled = true; return new Response(JSON.stringify({ ok: true, result: { billId: "old-sale", billNo: "RX26-27-000001", total: 10000 } })); }
      if (request.name === "sale.start") return new Response(JSON.stringify({ ok: true, result: { saleId: "next-sale" } }));
      throw new Error("Unexpected command " + request.name);
    }
    const data = request.name === "sale.getCounters" ? settled ? [] : [{ saleId: "old-sale", counter: 1, status: "open", itemCount: 1, total: 10000 }]
      : request.name === "sale.getSale" ? settled ? { ...sale, saleId: "next-sale", lines: [], gross: 0, total: 0 } : sale
      : request.name === "inventory.getProduct" ? { productId: "medicine", brand: "Medicine", molecule: "", strength: "", form: "unit", schedule: "otc", packSize: 1 }
      : request.name === "inventory.getProductBatches" ? []
      : request.name === "printing.getSettings" ? { pharmacy: {}, printing: { configured: false, plainPaperEnabled: settingsEnabled, defaultMode: "preprinted" } }
      : request.name === "printing.getBill" ? { saleId: "old-sale", billNo: "RX26-27-000001", customerName: "Test customer", total: 10000, lines: [] }
      : request.name === "printing.getHistory" ? [] : null;
    return new Response(JSON.stringify({ data }));
  });
  render(<Counter />);
  await screen.findByLabelText("Quantity for Medicine");
  assert.equal(screen.queryByText("Plain Paper"), null);
  fireEvent.click(screen.getByRole("button", { name: "Save & Print", exact: true }));
  await screen.findByRole("dialog", { name: "Saved bill" });
  await screen.findByRole("heading", { name: "RX26-27-000001" });
  assert.equal(commands[0].name, "sale.settle");
  assert.equal(commands[0].payload.saveOnly, true);
  assert.equal(commands.filter(command => command.name === "sale.settle").length, 1);
  assert.ok(screen.getByText(/Bill saved. Set up your bill paper/));
  assert.equal(commands.some(command => command.name === "printing.request"), false);
});

test("Add Counter opens Counter 6 and vanishes back to 5 counters after the bill is settled", async () => {
  const line = { lineId: "line-6", medId: "medicine", medName: "Medicine", batchId: null, qty: 1, displayQty: 1, saleUnit: "unit", price: 10000, mrp: 10000, packSize: 1, lineDiscount: 0, lineTotal: 10000, scheduled: false };
  let counters = [1, 2, 3, 4, 5].map((slot) => ({
    saleId: `sale-${slot}`, counter: slot, status: "parked", itemCount: 1, total: 10000,
  }));
  counters[4].status = "open";
  const sales: Record<string, { saleId: string; counter: number; status: string; label: string | null; billDiscountMode: string; billDiscountValue: number; gross: number; total: number; itemDiscount: number; billDiscount: number; discountTotal: number; adjustment: number; roundOff: number; roundTo: number; lines: typeof line[] }> = {};
  for (const row of counters) {
    sales[row.saleId] = {
      saleId: row.saleId, counter: row.counter, status: row.status, label: null,
      billDiscountMode: "amount", billDiscountValue: 0, gross: 10000, total: 10000,
      itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0,
      lines: [line],
    };
  }
  globalThis.fetch = mock.fn(async (url, options) => {
    const request = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      if (request.name === "sale.park") {
        counters = counters.map((row) => row.saleId === request.payload.saleId ? { ...row, status: "parked" } : row);
        return new Response(JSON.stringify({ ok: true, result: {} }));
      }
      if (request.name === "sale.resume") {
        counters = counters.map((row) => row.saleId === request.payload.saleId ? { ...row, status: "open" } : row);
        return new Response(JSON.stringify({ ok: true, result: {} }));
      }
      if (request.name === "sale.start") {
        const slot = Number(request.payload.counter);
        const saleId = `sale-${slot}`;
        counters = [...counters, { saleId, counter: slot, status: "open", itemCount: 1, total: 10000 }];
        sales[saleId] = {
          saleId, counter: slot, status: "open", label: null,
          billDiscountMode: "amount", billDiscountValue: 0, gross: 10000, total: 10000,
          itemDiscount: 0, billDiscount: 0, discountTotal: 0, adjustment: 0, roundOff: 0, roundTo: 0,
          lines: [line],
        };
        return new Response(JSON.stringify({ ok: true, result: { saleId } }));
      }
      if (request.name === "sale.settle") {
        counters = counters.filter((row) => row.saleId !== request.payload.saleId);
        return new Response(JSON.stringify({ ok: true, result: { billId: request.payload.saleId, billNo: "RX26-27-000002", total: 10000 } }));
      }
      throw new Error("Unexpected command " + request.name);
    }
    const data = request.name === "sale.getCounters" ? counters
      : request.name === "sale.getSale" ? sales[request.payload?.id ?? request.params?.id] ?? null
      : request.name === "inventory.getProduct" ? { productId: "medicine", brand: "Medicine", molecule: "", strength: "", form: "unit", schedule: "otc", packSize: 1 }
      : request.name === "inventory.getProductBatches" ? []
      : request.name === "printing.getSettings" ? { pharmacy: {}, printing: { configured: false, plainPaperEnabled: false, defaultMode: "preprinted" } }
      : null;
    return new Response(JSON.stringify({ data }));
  });
  render(<Counter />);
  await screen.findByLabelText("Quantity for Medicine");
  const board = screen.getByLabelText("Counters");
  assert.equal(within(board).queryByText("Counter 6"), null);
  fireEvent.click(screen.getByRole("button", { name: "Add Counter" }));
  await screen.findByRole("heading", { name: "Counter 6" });
  assert.ok(within(board).getByText("Counter 6"));
  fireEvent.click(screen.getByRole("button", { name: "Save bill", exact: true }));
  await waitFor(() => {
    assert.equal(within(board).queryByText("Counter 6"), null);
  });
  assert.ok(within(board).getByText("Counter 5"));
});