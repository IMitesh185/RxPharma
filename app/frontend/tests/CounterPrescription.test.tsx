import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

const alprax = { productId: "prod-alprax", brand: "Alprax 0.5", molecule: "alprazolam", strength: "0.5mg", form: "tablet", schedule: "h1", packSize: 10 };
const batch = { batchId: "batch-x", batchNo: "AX05-2406", exp: "2026-12-31", qty: 50, mrp: 8500, status: "saleable" };
const emptySale = { saleId: "sale-1", counter: 1, status: "open", label: "", lines: [], billDiscountMode: "amount",
  billDiscountValue: 0, gross: 0, total: 0, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0 };

const earlier = (over: Record<string, unknown> = {}) => ({
  prescriptionId: "rx-old-0001", patient: "Sunita Rao", prescriber: "Dr Shah", issuedOn: "2026-10-10", note: "", hasPhoto: true,
  items: [{ medId: "prod-alprax", medName: "Alprax 0.5", packSize: 10, prescribed: 30, sold: 10, inOpenBills: 0, remaining: 20, overFilled: false,
    fills: [{ billNo: "INV-7", saleId: "s7", at: "2026-10-12T10:00:00", qty: 10, status: "settled" }] }], ...over,
});

function server(ledger: unknown[]) {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const ledgerQueries: Record<string, unknown>[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (parsed.pathname.startsWith("/station")) return new Response(JSON.stringify(parsed.pathname === "/stations" ? [] : { latest: 0, results: [], ok: true, state: { phones: 0 } }));
    if (parsed.pathname === "/command") {
      commands.push(body);
      return new Response(JSON.stringify({ ok: true, result: { lineId: "line-1", saleId: "sale-1" } }));
    }
    if (body.name === "prescription.getLedger") ledgerQueries.push(body.params);
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }]
      : body.name === "sale.getSale" ? emptySale
      : body.name === "inventory.getProduct" ? alprax
      : body.name === "inventory.getProductBatches" ? [batch]
      : body.name === "search.resolve" ? { exact: [{ ...alprax, inStock: true, bestBatch: batch }], substitute: null }
      : body.name === "prescription.getLedger" ? ledger
      : { level: 30 };
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { commands, ledgerQueries };
}

async function pickAlprax() {
  fireEvent.change(await screen.findByLabelText("Find medicine"), { target: { value: "alprax" } });
  fireEvent.click(await screen.findByRole("option", { name: /Alprax/ }));
  await screen.findByText(/H1 register/);
}

function fillIn(patient = "Sunita Rao") {
  fireEvent.change(screen.getByPlaceholderText("patient"), { target: { value: patient } });
  fireEvent.change(screen.getByPlaceholderText("prescriber"), { target: { value: "Dr Shah" } });
}

const lineCommand = (commands: { name: string; payload: Record<string, unknown> }[]) => commands.find((c) => c.name === "sale.addLine");

test("earlier prescriptions for the patient are shown with what was sold and what is left, and nothing is pre-selected", async () => {
  const s = server([earlier()]);
  render(<Counter />);
  await pickAlprax();
  fillIn();
  await screen.findByText(/Earlier prescriptions for Sunita Rao/);
  screen.getByText(/Dr Shah/);
  screen.getByText(/prescribed 3 strips · sold so far 1 strip \(bill INV-7, 2026-10-12\) · 2 strips left/);
  assert.deepEqual(s.ledgerQueries.at(-1), { patient: "Sunita Rao", medId: "prod-alprax" });
  assert.equal((screen.getByLabelText("Not against any of these") as HTMLInputElement).checked, true);
  assert.equal((screen.getByRole("radio", { name: /Dr Shah/ }) as HTMLInputElement).checked, false);
});

test("choosing an earlier prescription dispenses against it", async () => {
  const s = server([earlier()]);
  render(<Counter />);
  await pickAlprax();
  fillIn();
  fireEvent.click(await screen.findByRole("radio", { name: /Dr Shah/ }));
  fireEvent.click(screen.getByRole("button", { name: "Add to register and bill" }));
  await waitFor(() => assert.ok(lineCommand(s.commands)));
  assert.equal(lineCommand(s.commands)!.payload.prescriptionId, "rx-old-0001");
  assert.equal(s.commands.some((c) => c.name === "prescription.record"), false);
});

test("by default the line is dispensed against no prescription, exactly as before", async () => {
  const s = server([earlier()]);
  render(<Counter />);
  await pickAlprax();
  fillIn();
  await screen.findByText(/Earlier prescriptions/);
  fireEvent.click(screen.getByRole("button", { name: "Add to register and bill" }));
  await waitFor(() => assert.ok(lineCommand(s.commands)));
  assert.equal(lineCommand(s.commands)!.payload.prescriptionId, undefined);
});

test("a new prescription is recorded first, in the units it was written in, and the line is dispensed against it", async () => {
  const s = server([]);
  render(<Counter />);
  await pickAlprax();
  fillIn();
  fireEvent.click(screen.getByLabelText("Record this as a new prescription"));
  fireEvent.change(screen.getByLabelText("Quantity prescribed"), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Add to register and bill" }));
  await waitFor(() => assert.ok(lineCommand(s.commands)));
  const record = s.commands.find((c) => c.name === "prescription.record")!;
  assert.deepEqual((record.payload.items as unknown[])[0], { medId: "prod-alprax", qty: 3, unit: "strip" });
  assert.equal(record.payload.patient, "Sunita Rao");
  assert.equal(record.payload.prescriber, "Dr Shah");
  assert.ok(s.commands.indexOf(record) < s.commands.indexOf(lineCommand(s.commands)!));
  assert.equal(lineCommand(s.commands)!.payload.prescriptionId, record.payload.prescriptionId);
});

test("more sold than prescribed is said plainly and still allowed", async () => {
  const over = earlier({ items: [{ ...earlier().items[0], sold: 40, remaining: -10, overFilled: true }] });
  const s = server([over]);
  render(<Counter />);
  await pickAlprax();
  fillIn();
  const card = (await screen.findByRole("radio", { name: /Dr Shah/ })).closest("label") as HTMLElement;
  within(card).getByText(/MORE than prescribed has already been sold/);
  fireEvent.click(within(card).getByRole("radio"));
  fireEvent.click(screen.getByRole("button", { name: "Add to register and bill" }));
  await waitFor(() => assert.ok(lineCommand(s.commands)));                      // not refused
});
