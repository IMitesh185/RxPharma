import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BillCheck } from "../src/screens/BillCheck";

type Line = Record<string, unknown> & { lineId: string; batches: Record<string, unknown>[] };

function line(overrides: Partial<Line> = {}): Line {
  return { lineId: "line-1", medId: "dolo", medName: "Dolo 650", orderedQty: 10, freeQty: 2, receivedQty: 0, batchNo: "DL650A12",
    exp: "2028-04-30", mrp: 3360, rate: 2300, verified: false, matchedBrand: "Dolo 650", confidence: 1, batches: [],
    version: 0, ...overrides };
}

type State = { lines: Line[]; discrepancies?: unknown[]; amendments?: unknown[]; lots?: unknown[]; status?: string };

function server(state: State) {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, options?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const body = JSON.parse(String(options?.body));
    if (path === "/command") {
      commands.push(body);
      if (body.name === "receiving.verifyAllAsBilled") {
        state.lines = state.lines.map((l) => ({ ...l, verified: true, receivedQty: 12, version: 1,
          batches: [{ batchNo: l.batchNo, exp: l.exp, mrp: l.mrp, receivedQty: 12 }] }));
        return new Response(JSON.stringify({ ok: true, result: { verified: state.lines.map((l) => l.lineId), skipped: [] } }));
      }
      return new Response(JSON.stringify({ ok: true, result: { batches: [{ batchId: "b-1" }] } }));
    }
    let data: unknown;
    if (body.name === "receiving.getReceipt") {
      data = { receiptId: "receipt-1", invoiceId: "invoice-1", status: state.status ?? "verifying",
        discrepancies: state.discrepancies ?? [], version: 3, scans: [], counts: [], recount: [],
        invoice: { invoiceId: "invoice-1", invoiceNo: "INV-77", distributor: "Medico", date: "2026-10-08", amount: 0,
          status: "verified", source: "mail", lines: state.lines } };
    } else if (body.name === "receiving.getAmendments") data = state.amendments ?? [];
    else if (body.name === "ledger.getProvisional") data = { lots: state.lots ?? [], count: 0, soldUnits: 0, reviewDue: false };
    else throw new Error("Unexpected query " + body.name);
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { commands };
}

const open = () => render(<BillCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);

test("the count starts at the billed quantity plus the free goods", async () => {
  server({ lines: [line()] });
  open();
  await screen.findByText("12");
  await screen.findByText(/10\+2 free/);
});

test("a correction needs a reason, and sends only what changed", async () => {
  const api = server({ lines: [line()] });
  open();
  fireEvent.click(await screen.findByRole("button", { name: "Change or report issue for Dolo 650" }));
  fireEvent.click(await screen.findByRole("tab", { name: "Correct the bill for Dolo 650" }));
  fireEvent.change(screen.getByLabelText("Billed qty"), { target: { value: "8" } });
  fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
  await screen.findByText("Say why the bill is being corrected.");
  assert.equal(api.commands.some((c) => c.name === "receiving.amendLine"), false);
  fireEvent.change(screen.getByLabelText("Reason for the correction"), { target: { value: "bill printed 10, cartons said 8" } });
  fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
  await waitFor(() => assert.ok(api.commands.some((c) => c.name === "receiving.amendLine")));
  assert.deepEqual(api.commands.find((c) => c.name === "receiving.amendLine")?.payload,
    { invoiceId: "invoice-1", lineId: "line-1", reason: "bill printed 10, cartons said 8", orderedQty: 8 });
});

test("a problem is reported on its line and decided with one of four outcomes", async () => {
  const state: State = { lines: [line()] };
  const api = server(state);
  open();
  fireEvent.click(await screen.findByRole("button", { name: "Change or report issue for Dolo 650" }));
  fireEvent.click(await screen.findByRole("tab", { name: "Damaged / expired" }));
  fireEvent.change(screen.getByLabelText("Units affected"), { target: { value: "3" } });
  state.discrepancies = [{ discrepancyId: "d-1", receiptId: "receipt-1", lineId: "line-1", kind: "breakage", qty: 3,
    status: "open", expectedCn: 0, note: "", outcome: "" }];
  fireEvent.click(screen.getByRole("button", { name: "Save", exact: true }));
  await waitFor(() => assert.deepEqual(api.commands.find((c) => c.name === "receiving.raiseDiscrepancy")?.payload,
    { receiptId: "receipt-1", lineId: "line-1", kind: "breakage", qty: 3, note: "" }));
  const group = await screen.findByRole("group", { name: /What to do about Broken/ });
  assert.equal(group.querySelectorAll("button").length, 4);
  fireEvent.click(screen.getByRole("button", { name: "Hold" }));
  await waitFor(() => assert.deepEqual(api.commands.find((c) => c.name === "receiving.decideDiscrepancy")?.payload,
    { discrepancyId: "d-1", outcome: "hold" }));
});

test("a returned problem can carry the credit note the distributor owes", async () => {
  const api = server({ lines: [line()], discrepancies: [{ discrepancyId: "d-1", receiptId: "receipt-1", lineId: "line-1",
    kind: "short", qty: 2, status: "open", expectedCn: 0, note: "", outcome: "return" }] });
  open();
  fireEvent.change(await screen.findByLabelText("Credit note amount"), { target: { value: "46" } });
  fireEvent.click(screen.getByRole("button", { name: "Expect it" }));
  await waitFor(() => assert.deepEqual(api.commands.find((c) => c.name === "receiving.expectCreditNote")?.payload,
    { discrepancyId: "d-1", amount: 4600 }));
});

test("corrections to the bill are listed, with a tick for the note raised", async () => {
  const api = server({ lines: [line()], amendments: [{ amendmentId: "a-1", lineId: "line-1", original: { orderedQty: 10 },
    actual: { orderedQty: 8 }, reason: "cartons said 8", amountChange: -4600, taxableChange: 0, by: "Mitesh", at: "", noteRaised: false }] });
  open();
  const tick = await screen.findByLabelText("Debit/credit note raised for the correction to Dolo 650") as HTMLInputElement;
  assert.equal(tick.checked, false);
  await screen.findByText(/orderedQty 10 → 8/);
  fireEvent.click(tick);
  await waitFor(() => assert.deepEqual(api.commands.find((c) => c.name === "receiving.markAmendmentNote")?.payload,
    { invoiceId: "invoice-1", amendmentId: "a-1", raised: true }));
});

test("goods sold before the check are shown on the bill and on their line", async () => {
  server({ lines: [line()], lots: [{ batchId: "prov-line-1", lineId: "line-1", invoiceId: "invoice-1", soldUnits: 4,
    concern: "not_received", billedUnits: 12, onHand: 8, lineChecked: false }] });
  open();
  await screen.findByText(/4 units have been sold already/);
  await screen.findByText(/4 sold before this check/);
  await screen.findByText(/nothing of this arrived/);
});

test("check all as billed then add to stock", async () => {
  const api = server({ lines: [line()] });
  const accepted = mock.fn();
  render(<BillCheck receiptId="receipt-1" onClose={() => {}} onAccepted={accepted} />);
  const add = await screen.findByRole("button", { name: "Add to stock" }) as HTMLButtonElement;
  assert.equal(add.disabled, true);
  fireEvent.click(screen.getByRole("button", { name: "Check all as billed" }));
  await screen.findByText("Every line checked against the goods.");
  fireEvent.click(add);
  await waitFor(() => assert.equal(accepted.mock.callCount(), 1));
  assert.deepEqual(api.commands.find((c) => c.name === "receiving.acceptGoods")?.payload, { receiptId: "receipt-1", expectedVersion: 3 });
});
