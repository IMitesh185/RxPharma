import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

test("pending scans disable printing and the F10 shortcut", async () => {
  const sale = { saleId: "sale-1", counter: 1, status: "open", label: "Review", billDiscountMode: "amount", billDiscountValue: 0,
    gross: 3050, total: 3050, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0,
    lines: [{ lineId: "line-1", medId: "dolo", medName: "Dolo 650", batchId: "batch-1", qty: 10,
      displayQty: 1, saleUnit: "strip", price: 3050, mrp: 3050, packSize: 10, lineDiscount: 0, lineTotal: 3050, scheduled: false }] };
  const commands: string[] = [];
  globalThis.fetch = mock.fn(async (url, options) => {
    const body = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) { commands.push(body.name); return new Response(JSON.stringify({ ok: true, result: {} })); }
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, label: "Review", status: "open", itemCount: 10, total: 3050 }]
      : body.name === "sale.getSale" ? sale
      : body.name === "inventory.getProduct" ? { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 }
      : body.name === "inventory.getBatch" ? { batchId: "batch-1", batchNo: "AB1234", exp: "2099-04-30", qty: 20, mrp: 3050 }
      : body.name === "inventory.getProductBatches" ? [] : { level: 30 };
    return new Response(JSON.stringify({ data }));
  });
  sessionStorage.setItem("rx.scan.pending.v1:sale-1", JSON.stringify({ verdict: "check", reason: "Expiry differs", medId: "dolo", batchId: "batch-1" }));
  render(<Counter />);
  await screen.findByRole("alert");
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, true));
  fireEvent.keyDown(window, { key: "F10" });
  assert.equal(commands.includes("sale.settle"), false);
  fireEvent.click(screen.getByRole("button", { name: "Cancel scan" }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Print", exact: true }) as HTMLButtonElement).disabled, false));
});

test("a committed scan with a failed display refresh is not offered for addition again", async () => {
  const product = { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
  const batch = { batchId: "batch-1", batchNo: "AB1234", exp: "2099-04-30", qty: 20, mrp: 3050 };
  const sale = { saleId: "sale-1", counter: 1, status: "open", label: "Review", lines: [], billDiscountMode: "amount",
    billDiscountValue: 0, gross: 0, total: 0, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0 };
  let additions = 0;
  globalThis.fetch = mock.fn(async (url, options) => {
    const body = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      assert.equal(body.name, "sale.addLine");
      additions += 1;
      return new Response(JSON.stringify({ ok: true, result: { lineId: "new-line" } }));
    }
    if (body.name === "sale.getSale" && additions > 0) {
      return new Response(JSON.stringify({ message: "Temporary read failure" }), { status: 503 });
    }
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }]
      : body.name === "sale.getSale" ? sale
      : body.name === "inventory.getProduct" ? product
      : body.name === "inventory.getProductBatches" ? [batch]
      : { exact: [] };
    return new Response(JSON.stringify({ data }));
  });
  sessionStorage.setItem("rx.scan.pending.v1:sale-1", JSON.stringify({ verdict: "check", reason: "Verify label", medId: "dolo", medName: "Dolo 650", batchId: "batch-1" }));
  render(<Counter />);
  fireEvent.click(await screen.findByRole("button", { name: "Resolve manually" }));
  await screen.findByRole("option", { name: /AB1234/ });
  fireEvent.change(screen.getByLabelText("Stock batch"), { target: { value: "batch-1" } });
  fireEvent.change(screen.getByLabelText("Batch on physical label"), { target: { value: "AB1234" } });
  fireEvent.change(screen.getByLabelText("Expiry on physical label"), { target: { value: "2099-04" } });
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "Add verified item" }));
  await screen.findByText(/Item added. Reload this bill/);
  assert.equal(additions, 1);
  assert.equal(screen.queryByRole("button", { name: "Resolve manually" }), null);
  assert.equal(sessionStorage.getItem("rx.scan.pending.v1:sale-1"), null);
});