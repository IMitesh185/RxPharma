import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { ReceiveCheck } from "../src/screens/ReceiveCheck";

class FakeEventSource {
  static all: FakeEventSource[] = [];
  listeners: Record<string, ((event: { data: string }) => void)[]> = {};
  constructor(public url: string) { FakeEventSource.all.push(this); }
  addEventListener(type: string, listener: (event: { data: string }) => void) { (this.listeners[type] ??= []).push(listener); }
  close() { /* nothing to close */ }
  emit(type: string, data: unknown) { for (const listener of this.listeners[type] ?? []) listener({ data: JSON.stringify(data) }); }
  static to(topic: string) { return FakeEventSource.all.filter((source) => decodeURIComponent(source.url).includes(`topics=${topic}`)); }
}
const live = globalThis as unknown as { EventSource?: unknown };
afterEach(() => { delete live.EventSource; FakeEventSource.all = []; });

const line = { lineId: "line-1", medId: "dolo", medName: "Dolo 650", orderedQty: 10, receivedQty: 0, batchNo: "DL650A12",
  exp: "2028-04-30", mrp: 3360, rate: 2300, verified: false, matchedBrand: "Dolo 650", confidence: 1, batches: [], version: 0 };

type SlotRow = Record<string, unknown>;
const slot = (n: number, overrides: SlotRow = {}): SlotRow => ({ slot: n, attempt: 1, state: "read", scanId: `scan-${n}`, text: "", verdict: "match",
  lineId: "line-1", medName: "Dolo 650", batchNo: "DL650A12", exp: "04/28", reason: "", flags: [], duplicateOf: null, status: "proposed", ...overrides });

function receiptScan(scanId: string, overrides: SlotRow = {}) {
  return { scanId, lineId: "line-1", deviceId: "dev-1", status: "proposed", verdict: "match", reason: "", flags: [], choices: [], elsewhere: null,
    medName: "Dolo 650", batchNo: "DL650A12", exp: "04/28", mrp: 3360, confirmed: null, at: "", ...overrides };
}

function matServer() {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const requests: string[] = [];
  const queue: unknown[] = [];
  const mat = {
    matId: "mat-1", layout: "a4-6", receiptId: "receipt-1", state: "done", pxPerMm: 8, textPx: 20, warnings: [],
    slots: [
      slot(1),
      slot(2, { verdict: "check", batchNo: "DL650B07", exp: "06/28", flags: ["batch_differs"], reason: "check this strip against the bill line" }),
      slot(3, { verdict: "not_on_bill", lineId: "", medName: "", batchNo: "ZX99", exp: "01/29", reason: "this batch is not on this bill" }),
      slot(4, { state: "unreadable", verdict: "unread", scanId: "", lineId: "", medName: "", batchNo: "", exp: "" }),
      slot(5, { state: "empty", verdict: "", scanId: "", lineId: "", medName: "", batchNo: "", exp: "", status: "" }),
      slot(6, { state: "pending", verdict: "", scanId: "", lineId: "", medName: "", batchNo: "", exp: "", status: "" }),
      slot(7, { verdict: "match", duplicateOf: 1, scanId: "scan-7" }),
    ],
    summary: { total: 7, read: 5, matched: 2, check: 1, unmatched: 1, empty: 1, unreadable: 1 },
  };
  const scans = [
    receiptScan("scan-1"),
    receiptScan("scan-2", { verdict: "check", batchNo: "DL650B07", exp: "06/28", flags: ["batch_differs"] }),
    receiptScan("scan-3", { lineId: "", verdict: "not_on_bill", batchNo: "ZX99", exp: "01/29", medName: "" }),
  ];
  const setStatus = (scanId: string, status: string) => {
    for (const s of mat.slots) if (s.scanId === scanId) s.status = status;
    for (const s of scans) if (s.scanId === scanId) s.status = status;
  };
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    const parsed = new URL(String(url));
    const path = parsed.pathname;
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    requests.push(`${init?.method ?? "GET"} ${path}`);
    if (path === "/devices") return new Response(JSON.stringify([]));
    if (path === "/station/main/state") return new Response(JSON.stringify({ ok: true, state: { phones: 1 } }));
    if (path === "/station/main/results") {
      const after = Number(parsed.searchParams.get("after") || 0);
      return new Response(JSON.stringify({ latest: 9, results: queue.filter((r) => (r as { seq: number }).seq > after) }));
    }
    if (path === "/station/main/ack") return new Response(JSON.stringify({ ok: true }));
    if (path === "/stations") return new Response(JSON.stringify([]));
    if (path === "/station/mat-layouts") return new Response(JSON.stringify([
      { name: "a4-6", label: "A4 - 6 strips", slots: 6, widthMm: 297, heightMm: 210, cols: 3, rows: 2 },
      { name: "a3-20", label: "A3 - 20 strips", slots: 20, widthMm: 420, heightMm: 297, cols: 5, rows: 4 }]));
    if (path === "/station/mat/mat-1") return new Response(JSON.stringify(mat));
    if (path === "/command") {
      commands.push(body);
      if (body.name === "receiving.confirmScan") setStatus(body.payload.scanId, "confirmed");
      if (body.name === "receiving.discardScan") setStatus(body.payload.scanId, "discarded");
      return new Response(JSON.stringify({ ok: true, result: { ok: true, exp: "2028-06-30" } }));
    }
    const data = body.name === "receiving.getReceipt"
      ? { receiptId: "receipt-1", invoiceId: "invoice-1", status: "verifying", discrepancies: [], version: 0, scans, counts: [], recount: [],
        invoice: { invoiceId: "invoice-1", invoiceNo: "INV-77", distributor: "Medico", date: "2026-10-08", amount: 0, status: "verified", source: "mail", lines: [line] } }
      : body.name === "receiving.getPresence" ? [] : null;
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { commands, requests, queue, mat, notice: (type: string) => act(async () => {
    FakeEventSource.to("station:main").forEach((source) => source.emit("changes", [{ seq: 1, aggregate: "station", id: "main", type, device: "dev-1" }]));
    await new Promise((resolve) => setTimeout(resolve, 40));
  }) };
}

/** Opens the screen and lets the phone's first slot say which mat to show. */
async function openWithMat() {
  live.EventSource = FakeEventSource;
  const server = matServer();
  server.queue.push({ seq: 1, kind: "slot", scanId: "scan-1", station: "main", at: "", deviceId: "dev-1", deviceName: "Ramesh's phone",
    payload: { ...slot(1), matId: "mat-1", receiptId: "receipt-1" } });
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
  await screen.findByRole("group", { name: "Slot 1" }, { timeout: 3000 });
  return server;
}

const cell = (n: number) => screen.getByRole("group", { name: `Slot ${n}` });

test("the mat shows every slot with its own state", async () => {
  await openWithMat();
  assert.match(cell(1).textContent || "", /\u2713 Matched/);
  assert.match(cell(1).textContent || "", /Dolo 650/);
  assert.match(cell(1).textContent || "", /batch DL650A12/);
  assert.match(cell(1).textContent || "", /bill line: Dolo 650/);
  assert.match(cell(2).textContent || "", /Check/);
  assert.match(cell(3).textContent || "", /Not on bill/);
  assert.match(cell(4).textContent || "", /Unread/);
  assert.match(cell(5).textContent || "", /Empty/);
  assert.match(cell(6).textContent || "", /Pending/);
  assert.match(cell(7).textContent || "", /Same as slot 1/);
  assert.equal(within(cell(5)).queryByRole("button", { name: "Confirm slot 5" }), null);
  assert.equal(within(cell(4)).queryByRole("button", { name: "Confirm slot 4" }), null);
  await screen.findByText(/2 matched/);
});

test("a matched slot is confirmed with one click through the screen's own scan path", async () => {
  const server = await openWithMat();
  fireEvent.click(within(cell(1)).getByRole("button", { name: "Confirm slot 1" }));
  await waitFor(() => assert.match(cell(1).textContent || "", /Used/));
  assert.deepEqual(server.commands.find((c) => c.name === "receiving.confirmScan")?.payload,
    { receiptId: "receipt-1", scanId: "scan-1", lineId: "line-1", batchNo: "DL650A12", exp: "04/28", mrp: 3360 });
});

test("a slot that only needs checking is used only after the batch is confirmed", async () => {
  const server = await openWithMat();
  fireEvent.click(within(cell(2)).getByRole("button", { name: "Confirm slot 2" }));
  assert.equal(server.commands.length, 0);
  assert.match(cell(2).textContent || "", /batch differs from the bill/);
  fireEvent.click(within(cell(2)).getByRole("button", { name: "Use batch DL650B07 for slot 2" }));
  await waitFor(() => assert.match(cell(2).textContent || "", /Used/));
  assert.deepEqual(server.commands.find((c) => c.name === "receiving.confirmScan")?.payload,
    { receiptId: "receipt-1", scanId: "scan-2", lineId: "line-1", batchNo: "DL650B07", exp: "06/28", mrp: 3360 });
  const added = await screen.findByLabelText("Dolo 650 batch 2") as HTMLInputElement;
  assert.equal(added.value, "DL650B07");
});

test("a slot not on the bill needs a line chosen before it can be used", async () => {
  const server = await openWithMat();
  fireEvent.click(within(cell(3)).getByRole("button", { name: "Confirm slot 3" }));
  const use = within(cell(3)).getByRole("button", { name: "Use batch ZX99 for slot 3" }) as HTMLButtonElement;
  assert.equal(use.disabled, true);
  fireEvent.change(within(cell(3)).getByLabelText("Line for slot 3"), { target: { value: "line-1" } });
  assert.equal(use.disabled, false);
  assert.equal(server.commands.length, 0);
  fireEvent.click(use);
  await waitFor(() => assert.equal(server.commands.at(-1)?.name, "receiving.confirmScan"));
  assert.equal(server.commands.at(-1)?.payload.scanId, "scan-3");
  assert.equal(server.commands.at(-1)?.payload.lineId, "line-1");
});

test("a slot can be set aside", async () => {
  const server = await openWithMat();
  fireEvent.click(within(cell(3)).getByRole("button", { name: "Discard slot 3" }));
  await waitFor(() => assert.match(cell(3).textContent || "", /Discarded/));
  assert.equal(server.commands.find((c) => c.name === "receiving.discardScan")?.payload.scanId, "scan-3");
  assert.equal(within(cell(3)).queryByRole("button", { name: "Confirm slot 3" }), null);
});

test("a slot rescan waits on the phone and refreshes when the phone sends the slot again", async () => {
  const server = await openWithMat();
  fireEvent.click(within(cell(3)).getByRole("button", { name: "Rescan slot 3" }));
  assert.match(cell(3).textContent || "", /On the phone choose Mat > Rescan slot 3/);
  assert.match(cell(3).className, /mat__slot--waiting/);

  // the phone re-sends slot 3: second attempt, now a clean match
  Object.assign(server.mat.slots[2], slot(3, { attempt: 2, scanId: "scan-3b", batchNo: "DL650A12", exp: "04/28" }));
  await server.notice("MatProgress");
  await waitFor(() => assert.match(cell(3).textContent || "", /\u2713 Matched/));
  assert.doesNotMatch(cell(3).textContent || "", /On the phone choose/);
  assert.doesNotMatch(cell(3).className, /mat__slot--waiting/);
  assert.match(cell(3).textContent || "", /try 2/);
});

test("the mat can be printed from the panel", async () => {
  await openWithMat();
  const link = await screen.findByRole("link", { name: "Print mat A4 - 6 strips" }) as HTMLAnchorElement;
  assert.match(link.href, /\/station\/mat-layouts\/a4-6\.pdf$/);
  const big = screen.getByRole("link", { name: "Print mat A3 - 20 strips" }) as HTMLAnchorElement;
  assert.match(big.href, /\/station\/mat-layouts\/a3-20\.pdf$/);
});

test("nothing is shown for a mat until the phone has sent one, but the mat can still be printed", async () => {
  live.EventSource = FakeEventSource;
  matServer();
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
  await screen.findByText(/Mat > Scan mat/);
  assert.equal(screen.queryByRole("group", { name: "Slot 1" }), null);
  await screen.findByRole("link", { name: "Print mat A4 - 6 strips" });
});
