import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Counter } from "../src/screens/Counter";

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

const product = { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
const batch = { batchId: "batch-1", batchNo: "AB1234", exp: "2099-04-30", qty: 20, mrp: 3050 };
const emptySale = { saleId: "sale-1", counter: 1, status: "open", label: "", lines: [], billDiscountMode: "amount",
  billDiscountValue: 0, gross: 0, total: 0, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0 };

const phoneRead = (overrides: Record<string, unknown> = {}) => ({
  verdict: "confident", reason: "exact batch and expiry match", medId: "dolo", medName: "Dolo 650", medVerified: true,
  batchId: "batch-1", batchNo: "AB1234", expiryAgrees: "yes", score: 1, runnerUp: 0, candidates: 1, source: "phone",
  read: { batch: "AB1234", exp: "04/99", mfg: "", mrp: 3050, pack: "10" }, ...overrides });

function phoneResult(seq: number, scanId: string, payload: unknown) {
  return { seq, kind: "counter", scanId, station: "main", at: "", deviceId: "dev-1", deviceName: "Ramesh's phone", payload };
}

function counterServer(options: { noSale?: boolean } = {}) {
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const states: Record<string, unknown>[] = [];
  const acks: number[] = [];
  const queue: ReturnType<typeof phoneResult>[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, options2?: RequestInit) => {
    const parsed = new URL(String(url));
    const body = options2?.body ? JSON.parse(String(options2.body)) : undefined;
    if (parsed.pathname === "/station/main/state") { states.push(body); return new Response(JSON.stringify({ ok: true, state: { phones: 1 } })); }
    if (parsed.pathname === "/station/main/results") {
      const after = Number(parsed.searchParams.get("after") || 0);
      return new Response(JSON.stringify({ latest: queue.at(-1)?.seq ?? 0, results: queue.filter((r) => r.seq > after) }));
    }
    if (parsed.pathname === "/station/main/ack") { acks.push(body.upTo); return new Response(JSON.stringify({ ok: true })); }
    if (parsed.pathname === "/stations") return new Response(JSON.stringify([]));
    if (parsed.pathname === "/command") {
      if (options?.noSale && body.name === "sale.start") return new Response(JSON.stringify({ message: "no counter" }), { status: 500 });
      commands.push(body);
      return new Response(JSON.stringify({ ok: true, result: { lineId: "new-line", saleId: "sale-1" } }));
    }
    const data = body.name === "sale.getCounters" ? (options.noSale ? [] : [{ saleId: "sale-1", counter: 1, status: "open", itemCount: 0, total: 0 }])
      : body.name === "sale.getSale" ? emptySale
      : body.name === "inventory.getProduct" ? product
      : body.name === "inventory.getBatch" ? batch
      : body.name === "inventory.getProductBatches" ? [batch]
      : { level: 30 };
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { commands, states, acks, queue };
}

const notice = () => act(async () => {
  FakeEventSource.last?.emit("changes", [{ seq: 1, aggregate: "station", id: "main", type: "ScanResult", device: "dev-1" }]);
  await new Promise((resolve) => setTimeout(resolve, 30));
});

test("the counter tells the phones it is taking strips for the open bill", async () => {
  live.EventSource = FakeEventSource;
  const server = counterServer();
  render(<Counter />);
  await waitFor(() => assert.ok(server.states.some((s) => s.mode === "counter" && s.saleId === "sale-1")));
  await screen.findByText("Phone scanner connected");
});

test("a confident strip read on the phone goes on the bill by itself, like one read at the counter", async () => {
  live.EventSource = FakeEventSource;
  const server = counterServer();
  render(<Counter />);
  await waitFor(() => assert.ok(server.states.some((s) => s.mode === "counter" && s.saleId === "sale-1")));
  server.queue.push(phoneResult(1, "scan-aaaa1111", phoneRead()));
  await notice();
  await waitFor(() => assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 1));
  const added = server.commands.find((c) => c.name === "sale.addLine")!;
  assert.equal(added.payload.saleId, "sale-1");
  assert.equal(added.payload.medId, "dolo");
  assert.equal(added.payload.batchId, "batch-1");
  assert.equal(screen.queryByRole("alert"), null);
  await waitFor(() => assert.deepEqual(server.acks, [1]));
  await notice();                                              // offered again: still added once
  assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 1);
});

for (const verdict of ["check", "ambiguous", "unmatched"] as const) {
  test(`a ${verdict} phone read is never added: it waits for the person in the same resolution dialog`, async () => {
    live.EventSource = FakeEventSource;
    const server = counterServer();
    render(<Counter />);
    await waitFor(() => assert.ok(server.states.some((s) => s.mode === "counter" && s.saleId === "sale-1")));
    server.queue.push(phoneResult(1, "scan-bbbb2222", phoneRead({ verdict, reason: "Expiry differs" })));
    await notice();
    const alert = await screen.findByRole("alert");
    assert.match(alert.textContent || "", /Not added to bill\. Expiry differs/);
    assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 0);
    assert.ok(sessionStorage.getItem("rx.scan.pending.v1:sale-1"));
    fireEvent.click(screen.getByRole("button", { name: "Resolve manually" }));
    await screen.findByRole("option", { name: /AB1234/ });
    assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 0);
    await waitFor(() => assert.deepEqual(server.acks, [1]));
  });
}

test("a phone read without a readable expiry stays pending even if the server called it confident", async () => {
  live.EventSource = FakeEventSource;
  const server = counterServer();
  render(<Counter />);
  await waitFor(() => assert.ok(server.states.some((s) => s.mode === "counter" && s.saleId === "sale-1")));
  // a read with no expiry on the label is not confident enough, whatever the server's verdict says
  server.queue.push(phoneResult(1, "scan-cccc3333", phoneRead({ read: { batch: "AB1234", exp: "", mfg: "", mrp: 3050, pack: "10" } })));
  await notice();
  await screen.findByRole("alert");
  assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 0);
});

test("with no open bill the counter stays idle and a stray phone read is not put anywhere", async () => {
  live.EventSource = FakeEventSource;
  const server = counterServer({ noSale: true });
  render(<Counter />);
  await screen.findByText(/backend not reachable/);
  await waitFor(() => assert.ok(server.states.length > 0));
  assert.ok(server.states.every((s) => s.mode === "idle"));
  server.queue.push(phoneResult(1, "scan-dddd4444", phoneRead()));
  await notice();
  await screen.findByText(/no open bill and was not added/);
  assert.equal(server.commands.filter((c) => c.name === "sale.addLine").length, 0);
});
