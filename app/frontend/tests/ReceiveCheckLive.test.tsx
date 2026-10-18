import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { ReceiveCheck } from "../src/screens/ReceiveCheck";

/** Stands in for the browser's EventSource so a test can play a live change notice. */
class FakeEventSource {
  static last: FakeEventSource | null = null;
  listeners: Record<string, ((event: { data: string }) => void)[]> = {};
  constructor(public url: string) { FakeEventSource.last = this; }
  addEventListener(type: string, listener: (event: { data: string }) => void) { (this.listeners[type] ??= []).push(listener); }
  close() { /* nothing to close */ }
  emit(type: string, data: unknown) { for (const listener of this.listeners[type] ?? []) listener({ data: JSON.stringify(data) }); }
}

const live = globalThis as unknown as { EventSource?: unknown };
afterEach(() => { delete live.EventSource; FakeEventSource.last = null; });

type Line = Record<string, unknown> & { lineId: string; batches: Record<string, unknown>[] };

function line(overrides: Partial<Line> = {}): Line {
  return { lineId: "line-1", medId: "dolo", medName: "Dolo 650", orderedQty: 10, receivedQty: 0, batchNo: "DL650A12",
    exp: "2028-04-30", mrp: 3360, rate: 2300, verified: false, matchedBrand: "Dolo 650", confidence: 1, batches: [],
    version: 0, ...overrides };
}

function scan(overrides: Record<string, unknown> = {}) {
  return { scanId: "scan-1", lineId: "line-1", deviceId: "dev-1", status: "proposed", verdict: "check",
    reason: "check this strip against the bill line", flags: ["batch_differs"], choices: [], elsewhere: null,
    medName: "Dolo 650", batchNo: "DL650B07", exp: "06/28", mrp: 3360, confirmed: null, at: "", ...overrides };
}

function server(state: { lines: Line[]; scans?: unknown[]; presence?: unknown[]; version?: number }) {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const reply = { verifyLine: null as null | ((payload: Record<string, unknown>) => Response | null) };
  const receipt = () => ({ receiptId: "receipt-1", invoiceId: "invoice-1", status: "verifying", discrepancies: [],
    version: state.version ?? 0, scans: state.scans ?? [], counts: [], recount: [],
    invoice: { invoiceId: "invoice-1", invoiceNo: "INV-77", distributor: "Medico", date: "2026-10-08", amount: 0,
      status: "verified", source: "mail", lines: state.lines } });
  globalThis.fetch = mock.fn(async (url: string | URL, options?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    if (path === "/devices") return new Response(JSON.stringify([{ deviceId: "dev-1", name: "Ramesh's phone", kind: "phone",
      owner: "Ramesh", scope: "scanner", pairedAt: "", lastSeenAt: "", revoked: false, revokedAt: "" }]));
    const body = JSON.parse(String(options?.body));
    if (path === "/command") {
      commands.push(body);
      if (body.name === "receiving.verifyLine" && reply.verifyLine) {
        const answer = reply.verifyLine(body.payload);
        if (answer) return answer;
      }
      if (body.name === "receiving.confirmScan") {
        state.scans = (state.scans ?? []).map((s) => ({ ...(s as object), status: "confirmed" }));
        return new Response(JSON.stringify({ ok: true, result: { ok: true, lineId: body.payload.lineId, exp: "2028-06-30" } }));
      }
      return new Response(JSON.stringify({ ok: true, result: { batches: [{ batchId: "b-1" }] } }));
    }
    let data: unknown;
    if (body.name === "receiving.getReceipt") data = receipt();
    else if (body.name === "receiving.getPresence") data = state.presence ?? [];
    else throw new Error("Unexpected query " + body.name);
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { commands, reply };
}

const accept = () => screen.getByRole("button", { name: "Add to stock" }) as HTMLButtonElement;

test("a phone's scan shows on its line and is used with one click", async () => {
  const api = server({ lines: [line()], scans: [scan()] });
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
  await screen.findByText(/Ramesh's phone read/);
  await screen.findByText("1 scan needs a decision");
  assert.equal(accept().disabled, true);
  fireEvent.click(screen.getByRole("button", { name: "Use scan of DL650B07 for Dolo 650" }));
  const added = await screen.findByLabelText("Dolo 650 batch 2") as HTMLInputElement;
  assert.equal(added.value, "DL650B07");
  assert.equal((screen.getByLabelText("Dolo 650 expiry 2") as HTMLInputElement).value, "2028-06-30");
  assert.deepEqual(api.commands.find((c) => c.name === "receiving.confirmScan")?.payload,
    { receiptId: "receipt-1", scanId: "scan-1", lineId: "line-1", batchNo: "DL650B07", exp: "06/28", mrp: 3360 });
});

test("a scan that fits no line is placed on the line the person chooses", async () => {
  const api = server({ lines: [line()], scans: [scan({ lineId: "", verdict: "not_on_bill", flags: [],
    reason: "this batch is not on this bill", batchNo: "ZX99", exp: "01/29" })] });
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
  const section = (await screen.findByText("1 scan needs a line")).parentElement as HTMLElement;
  const use = within(section).getByRole("button", { name: "Use scan of ZX99 for the chosen line" }) as HTMLButtonElement;
  assert.equal(use.disabled, true);
  fireEvent.change(within(section).getByLabelText("Line for scan ZX99"), { target: { value: "line-1" } });
  fireEvent.click(use);
  await waitFor(() => assert.equal(api.commands.at(-1)?.name, "receiving.confirmScan"));
  assert.equal(api.commands.at(-1)?.payload.lineId, "line-1");
});

test("Add to stock waits while a phone still has scans to send, then takes the bill that was on screen", async () => {
  live.EventSource = FakeEventSource;
  const checked = line({ verified: true, receivedQty: 10, version: 1,
    batches: [{ batchNo: "DL650A12", exp: "2028-04-30", mrp: 3360, receivedQty: 10 }] });
  const state = { lines: [checked], version: 4, presence: [{ deviceId: "dev-1", name: "Ramesh's phone", owner: "Ramesh",
    lineId: "line-1", queued: 2, seenSecondsAgo: 3, holdsUnsent: true }] as unknown[] };
  const api = server(state);
  const accepted = mock.fn();
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={accepted} />);
  await screen.findByText("Ramesh's phone still has 2 scans to send");
  assert.equal(accept().disabled, true);

  state.presence = [];                                     // the phone caught up
  FakeEventSource.last?.emit("changes", [{ seq: 9, aggregate: "receipt", id: "receipt-1", type: "PresenceChanged", device: "dev-1" }]);
  await screen.findByText("Every line checked against the goods.");
  fireEvent.click(accept());
  await waitFor(() => assert.equal(accepted.mock.callCount(), 1));
  assert.deepEqual(api.commands.find((c) => c.name === "receiving.acceptGoods")?.payload,
    { receiptId: "receipt-1", expectedVersion: 4 });
});

test("an edit overtaken by another device is shown side by side, never saved over it", async () => {
  const state = { lines: [line()] };
  const api = server(state);
  render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
  fireEvent.change(await screen.findByLabelText("Dolo 650 quantity 1"), { target: { value: "8" } });

  // meanwhile a phone checks the same line: 9 arrived
  state.lines = [line({ verified: true, receivedQty: 9, version: 1,
    batches: [{ batchNo: "DL650A12", exp: "2028-04-30", mrp: 3360, receivedQty: 9 }] })];
  api.reply.verifyLine = (payload) => payload.baseVersion === 0
    ? new Response(JSON.stringify({ ok: false, code: "STALE_VERSION", rule: "receiving.lineVersion",
      message: "this line was changed on another device - showing the latest" }), { status: 422 })
    : null;
  fireEvent.click(screen.getByRole("button", { name: "Confirm", exact: true }));
  await screen.findByText(/Checked on another device while you were editing: DL650A12 × 9/);
  assert.equal((screen.getByLabelText("Dolo 650 quantity 1") as HTMLInputElement).value, "8");   // mine is kept to compare
  fireEvent.click(screen.getByRole("button", { name: "Use theirs" }));
  await waitFor(() => assert.equal((screen.getByLabelText("Dolo 650 quantity 1") as HTMLInputElement).value, "9"));
  assert.equal(screen.queryByText(/Checked on another device/), null);
});

test("unconfirmed edits come back after the bill is closed and opened again", async () => {
  server({ lines: [line()] });
  const previous = window.confirm;
  const asked = mock.fn(() => true);
  window.confirm = asked;
  try {
    const first = render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
    fireEvent.change(await screen.findByLabelText("Dolo 650 quantity 1"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Close", exact: true }));
    assert.equal(asked.mock.callCount(), 1);
    first.unmount();
    render(<ReceiveCheck receiptId="receipt-1" onClose={() => {}} onAccepted={() => {}} />);
    await waitFor(() => assert.equal((screen.getByLabelText("Dolo 650 quantity 1") as HTMLInputElement).value, "7"));
    await screen.findByText("Unconfirmed changes");
  } finally { window.confirm = previous; }
});
