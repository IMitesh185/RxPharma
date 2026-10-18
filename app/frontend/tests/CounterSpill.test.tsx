import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

const dolo = { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
// one batch, received on two bills: 30 tablets in the first lot and 20 in the second
const merged = { batchId: "lot-1", batchNo: "BEC1142", exp: "2028-04-30", qty: 50, mrp: 35925, status: "saleable",
  lots: [{ batchId: "lot-1", qty: 30, exp: "2028-04-30", provisional: false }, { batchId: "lot-2", qty: 20, exp: "2028-06-30", provisional: false }] };
const emptySale = { saleId: "sale-1", counter: 1, status: "open", label: "", lines: [], billDiscountMode: "amount",
  billDiscountValue: 0, gross: 0, total: 0, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0 };

function server(parts: { batchId: string; qty: number }[], short = 0) {
  const added: Record<string, unknown>[] = [];
  const addedMany: { lines: Record<string, unknown>[] }[] = [];
  const asked: Record<string, unknown>[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (parsed.pathname.startsWith("/station")) return new Response(JSON.stringify(parsed.pathname === "/stations" ? [] : { latest: 0, results: [], ok: true, state: { phones: 0 } }));
    if (parsed.pathname === "/command") {
      if (body.name === "sale.addLine") added.push(body.payload);
      if (body.name === "sale.addLines") {
        addedMany.push(body.payload);
        return new Response(JSON.stringify({ ok: true, result: { lines: (body.payload.lines as unknown[]).map((_, i) => ({ lineId: `new-line-${i}` })) } }));
      }
      return new Response(JSON.stringify({ ok: true, result: { lineId: "new-line", saleId: "sale-1" } }));
    }
    if (body.name === "inventory.allocateBatch") asked.push(body.params);
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }]
      : body.name === "sale.getSale" ? emptySale
      : body.name === "inventory.getProduct" ? dolo
      : body.name === "inventory.getProductBatches" ? [merged]
      : body.name === "inventory.allocateBatch" ? { parts, short, batchNo: "BEC1142" }
      : body.name === "search.resolve" ? { exact: [{ ...dolo, inStock: true, bestBatch: merged }], substitute: null }
      : { level: 30 };
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { added, addedMany, asked };
}

async function chooseDolo() {
  fireEvent.change(await screen.findByLabelText("Find medicine"), { target: { value: "dolo" } });
  fireEvent.click(await screen.findByRole("option", { name: /Dolo 650/ }));
}

test("a batch received on two bills is offered once and the sale spills into the second lot", async () => {
  const s = server([{ batchId: "lot-1", qty: 30 }, { batchId: "lot-2", qty: 10 }]);
  render(<Counter />);
  await chooseDolo();
  // asked for four strips (40 tablets); the first lot holds only 30
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  assert.deepEqual(s.asked[0], { batchId: "lot-1", qty: 10 });                     // the default is one strip: 10 tablets
  assert.equal(s.added.length, 0);
});

test("when a single lot covers the quantity it is an ordinary one-line sale", async () => {
  const s = server([{ batchId: "lot-1", qty: 10 }]);
  render(<Counter />);
  await chooseDolo();
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.equal(s.added[0].batchId, "lot-1");
  assert.equal(s.addedMany.length, 0);
});

test("when the lots together are short, the rest is sold anyway and the shelf is flagged for a count", async () => {
  const s = server([{ batchId: "lot-1", qty: 30 }, { batchId: "lot-2", qty: 20 }], 5);
  render(<Counter />);
  await chooseDolo();
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  const lines = s.addedMany[0].lines;
  assert.deepEqual(lines.map((l) => [l.batchId, l.qty, l.unit]), [["lot-1", 3, "strip"], ["lot-2", 25, "tab"]]);
  await screen.findByText(/count this shelf/);
});
