import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  fireEvent.click(screen.getByRole("button", { name: "Print", exact: true }));
  await screen.findByRole("dialog", { name: "Saved bill" });
  await screen.findByRole("heading", { name: "RX26-27-000001" });
  assert.equal(commands[0].name, "sale.settle");
  assert.equal(commands[0].payload.saveOnly, true);
  assert.equal(commands.filter(command => command.name === "sale.settle").length, 1);
  assert.ok(screen.getByText(/Bill saved. Set up your bill paper/));
  assert.equal(commands.some(command => command.name === "printing.request"), false);
});