import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Trail } from "../src/screens/Trail";

const row = (over: Record<string, unknown> = {}) => ({
  productId: "dolo", brand: "Dolo 650", batchKey: "DL650A12", batchNo: "DL650A12", packSize: 15, exp: "2028-04-30", mrp: 3360,
  received: 60, sold: 15, adjusted: 0, withdrawn: 0, onHand: 45, strips: 3, looseUnits: 0, needsCount: false, holdingOnHand: 45,
  agreesWithShelf: true, bills: [], costPerPack: 2000, costBasis: "taxable", costPerUnit: 133, ...over,
});

function server(data: Record<string, unknown>) {
  const asked: { name: string; params: Record<string, unknown> }[] = [];
  globalThis.fetch = mock.fn(async (_url: string | URL, options?: RequestInit) => {
    const body = JSON.parse(String(options?.body));
    asked.push(body);
    if (!(body.name in data)) throw new Error("Unexpected query " + body.name);
    const answer = data[body.name];
    return new Response(JSON.stringify({ data: typeof answer === "function" ? (answer as (p: unknown) => unknown)(body.params) : answer }));
  }) as typeof fetch;
  return asked;
}

test("a batch opens its trail: where it came from, what was sold, and the sum", async () => {
  server({
    "ledger.getBatchLedger": [row(), row({ productId: "x", brand: "Azithral", batchNo: "Z1", batchKey: "Z1", needsCount: true, agreesWithShelf: false })],
    "ledger.getBatchEvidence": { ...row(), purchases: [{ invoiceId: "i1", distributor: "Kamal Medico", invoiceNo: "B-77", date: "2026-09-01",
      packs: 4, freePacks: 0, rate: 2300, mrp: 3360, taxable: 9200, gstBps: 500, hsn: "3004", productCode: "123" }],
      sales: [{ at: "2026-10-02T10:00:00", qty: -15, refId: "s1", doc: "INV-9", party: "", price: 3360, note: "", batchId: "b" }], adjustments: [] },
  });
  render(<Trail />);
  await screen.findByText("needs a count");
  fireEvent.click(await screen.findByRole("button", { name: "Trail of Dolo 650 batch DL650A12" }));
  const panel = await screen.findByRole("dialog", { name: "Trail of Dolo 650 batch DL650A12" });
  await within(panel).findByText("Kamal Medico");
  within(panel).getByText("INV-9");
  within(panel).getByText(/Received 60, sold 15/);
});

test("stock that no bill supports is marked as opening stock, in the list and in the batch's own trail", async () => {
  server({
    "ledger.getBatchLedger": [row({ batchNo: "OLD77", batchKey: "OLD77", openingUnits: 45, hasBill: false, bills: [] }),
      row({ productId: "x", brand: "Azithral", batchNo: "AB1", batchKey: "AB1", openingUnits: 10, hasBill: true })],
    "ledger.getBatchEvidence": { ...row({ openingUnits: 45, hasBill: false }), purchases: [], sales: [], adjustments: [] },
  });
  render(<Trail />);
  await screen.findByText("\u00b7 opening stock");
  screen.getByText("\u00b7 includes 10 opening");
  fireEvent.click(screen.getByRole("button", { name: "Trail of Dolo 650 batch OLD77" }));
  const panel = await screen.findByRole("dialog", { name: "Trail of Dolo 650 batch OLD77" });
  await within(panel).findByText(/45 of what was received is opening stock: no bill supports it/);
  within(panel).getByText(/No bill line is recorded for this batch \(opening stock\)/);
});

test("distributor offers show the latest net cost and the history on click", async () => {
  server({ "ledger.getOfferHistory": [{
    distributor: "Kamal Medico", productId: "dolo", brand: "Dolo 650", productCode: "123",
    latest: { date: "2026-10-01", invoiceNo: "B-80", packs: 10, freePacks: 2, rate: 2300, mrp: 3360, netPerPack: 1917, discountBps: 1670 },
    entries: [
      { date: "2026-10-01", invoiceNo: "B-80", packs: 10, freePacks: 2, rate: 2300, mrp: 3360, netPerPack: 1917, discountBps: 1670 },
      { date: "2026-09-01", invoiceNo: "B-77", packs: 4, freePacks: 0, rate: 2300, mrp: 3360, netPerPack: 2300, discountBps: 0 },
    ] }] });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "Distributor offers" }));
  await screen.findByText("\u20b919.17");
  await screen.findByText("16.7%");
  fireEvent.click(screen.getByRole("button", { name: "History of Dolo 650 from Kamal Medico" }));
  await screen.findByText(/bill B-77/);
});

test("names seen on bills but missing from the list are shown", async () => {
  server({ "ledger.getUnmatchedNames": [{ name: "NEWMED 10MG", distributor: "Kamal Medico", productCode: "9", hsn: "", mfr: "Acme",
    lastRate: 1000, lastMrp: 1500, lastSeen: "2026-10-01", bills: 3 }] });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "New names on bills" }));
  await screen.findByText("NEWMED 10MG");
  screen.getByText("Acme");
  screen.getByRole("button", { name: "Add NEWMED 10MG as a new medicine" });         // each one is settled right here
});

test("how spoken requests went is shown per language, with the words most often corrected", async () => {
  const one = { total: 10, added: 7, cancelled: 2, choseOther: 1, notFound: 0, corrections: 3, correctionRate: 0.3, notFoundRate: 0, neededConfirmation: 2, medianMsToAdd: 2400 };
  server({ "voice.getMetrics": { ...one, byLanguage: { "hi-IN": one, "mr-IN": { ...one, total: 0, correctionRate: null, notFoundRate: null, medianMsToAdd: null } },
    mostCorrected: [{ heard: "dolo 6 50", times: 2 }] } });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "Voice accuracy" }));
  await screen.findByText("Hindi");
  assert.equal(screen.getAllByText("30%").length, 2);        // overall and Hindi
  assert.equal(screen.getAllByText("2.4 s").length, 2);
  screen.getByText(/dolo 6 50/);
});

test("prescriptions are listed with what was dispensed, and can be found by the patient's name", async () => {
  const asked = server({ "prescription.getLedger": () => [{
    prescriptionId: "rx-1", patient: "Sunita Rao", prescriber: "Dr Shah", issuedOn: "2026-10-10", note: "", hasPhoto: true,
    items: [{ medId: "alp", medName: "Alprax 0.5", packSize: 10, prescribed: 30, sold: 10, inOpenBills: 0, remaining: 20, overFilled: false,
      fills: [{ billNo: "INV-7", saleId: "s7", at: "2026-10-12T10:00:00", qty: 10, status: "settled" }] }] }] });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "Prescriptions" }));
  await screen.findByText("Sunita Rao");
  screen.getByText(/prescribed 3 strips · sold so far 1 strip \(bill INV-7, 2026-10-12\) · 2 strips left/);
  screen.getByText("photo kept");
  fireEvent.change(screen.getByLabelText("Patient name"), { target: { value: "sunita" } });
  await waitFor(() => assert.deepEqual(asked.at(-1)?.params, { patient: "sunita" }));
});

test("goods sold before checking are listed, and the review prompt shows once everything else is checked", async () => {
  server({ "ledger.getSalesAtRisk": { count: 1, lots: [{ batchId: "b1", productId: "dolo", batchNo: "BR1", invoiceNo: "B-91", distributor: "Kamal Medico",
    discrepancyId: "d1", kind: "damaged", outcome: "return", soldUnits: 4, sales: [{ saleId: "s1", lineId: "l1", billNo: "INV-12", qty: 4 }] }] },
  "ledger.getProvisional": { count: 1, soldUnits: 4, reviewDue: true, lots: [{ batchId: "prov-1", lineId: "l1", productId: "dolo",
    brand: "Dolo 650", batchNo: "DL1", exp: "2028-04-30", mrp: 3360, invoiceId: "i1", invoiceNo: "B-90", distributor: "Kamal Medico",
    date: "2026-10-01", billedUnits: 30, soldUnits: 4, onHand: 26, lineChecked: false, concern: "hold" }] } });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "Sold before checking" }));
  await screen.findByText(/Every other bill is checked/);
  screen.getByText("on hold with the distributor");
  const region = screen.getByRole("region", { name: "Sold from goods being returned or held" });
  within(region).getByText(/4 sold from batch BR1/);
  within(region).getByText(/INV-12/);
});

test("a returned medicine is checked against the bill, the batch history and the customer's past, with the prescription", async () => {
  const asked = server({
    "ledger.getSaleReturnEvidence": (p: { medId?: string }) => ({
      bill: { billNo: "INV-9", saleId: "s1", at: "2026-10-02", customerId: "c1",
        lines: [{ productId: "dolo", brand: "Dolo 650", batchNo: "DL650A12", qty: 15, price: 3360 }] },
      item: p.medId ? { productId: "dolo", brand: "Dolo 650", batchNo: "DL650A12" } : null, customerId: "c1",
      evidence: p.medId ? { onThisBill: true, batchEverReceived: true, receivedFrom: ["Kamal Medico"], receivedQty: 60, soldQty: 15,
        customerBoughtBefore: [{ billNo: "INV-3", at: "2026-09-01", batchNo: "X", qty: 15 }] }
        : { onThisBill: null, batchEverReceived: null, receivedFrom: [], receivedQty: 0, soldQty: 0, customerBoughtBefore: [] } }),
    "prescription.get": [{ prescriptionId: "rx-1", saleId: "s1", billNo: "INV-9", takenAt: "", size: 100, note: "Dr Shah", device: "d", attachedAt: "2026-10-02T10:00:00" }],
  });
  render(<Trail />);
  fireEvent.click(screen.getByRole("tab", { name: "Customer brings back" }));
  fireEvent.change(screen.getByLabelText("Bill number"), { target: { value: "INV-9" } });
  fireEvent.click(screen.getByRole("button", { name: "Look up" }));
  fireEvent.click(await screen.findByRole("button", { name: "Check Dolo 650 batch DL650A12" }));
  await screen.findByText(/This medicine and batch are on that bill/);
  screen.getByText(/received here \(60\) from Kamal Medico; 15 sold/);
  screen.getByText(/bought it before: INV-3/);
  const link = await screen.findByRole("link", { name: /Photo from 2026-10-02/ }) as HTMLAnchorElement;
  assert.match(link.href, /\/prescriptions\/rx-1\/photo$/);
  assert.ok(asked.some((q) => q.name === "ledger.getSaleReturnEvidence" && q.params.medId === "dolo"));
});
