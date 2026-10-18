import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { act, render, screen } from "@testing-library/react";
import { useStation } from "../src/hooks/useStation";
import { PhoneScannerBadge } from "../src/components/PhoneScannerBadge";
import type { StationMode, StationResult } from "../src/types";

class FakeEventSource {
  static last: FakeEventSource | null = null;
  listeners: Record<string, ((event: { data: string }) => void)[]> = {};
  constructor(public url: string) { FakeEventSource.last = this; }
  addEventListener(type: string, listener: (event: { data: string }) => void) { (this.listeners[type] ??= []).push(listener); }
  close() { /* nothing to close */ }
  emit(type: string, data: unknown) { for (const listener of this.listeners[type] ?? []) listener({ data: JSON.stringify(data) }); }
}
const live = globalThis as unknown as { EventSource?: unknown };
afterEach(() => { delete live.EventSource; FakeEventSource.last = null; mock.timers.reset(); });

const flush = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((resolve) => setImmediate(resolve)); });

type Call = { method: string; path: string; search: string; body: unknown };

function result(seq: number, scanId: string, kind: "counter" | "receiving" = "counter"): StationResult {
  return { seq, kind, scanId, station: "main", at: "", deviceId: "dev-1", deviceName: "Phone",
    payload: kind === "counter" ? { verdict: "confident" } : { receiptId: "r", proposal: {}, status: "proposed" } } as unknown as StationResult;
}

/** A station endpoint. `sloppy` answers every result again, ignoring `after` and acks. */
function station(options: { phones?: number; sloppy?: boolean } = {}) {
  const calls: Call[] = [];
  const log: string[] = [];
  const queue: StationResult[] = [];
  let acked = 0;
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    const parsed = new URL(String(url));
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path: parsed.pathname, search: parsed.search, body });
    if (method === "PUT" && parsed.pathname === "/station/main/state") {
      return new Response(JSON.stringify({ ok: true, state: { station: "main", mode: body.mode, phones: options.phones ?? 0 } }));
    }
    if (parsed.pathname === "/station/main/results") {
      const after = Number(parsed.searchParams.get("after") || 0);
      const results = queue.filter((r) => options.sloppy || (r.seq > after && r.seq > acked));
      return new Response(JSON.stringify({ latest: queue.at(-1)?.seq ?? 0, results }));
    }
    if (parsed.pathname === "/station/main/ack") { acked = body.upTo; log.push(`ack ${body.upTo}`); return new Response(JSON.stringify({ ok: true })); }
    if (parsed.pathname === "/stations") return new Response(JSON.stringify([{ station: "main", mode: "counter", phones: options.phones ?? 0 }]));
    throw new Error("Unexpected request " + method + parsed.pathname);
  }) as typeof fetch;
  return { calls, log, queue, stateBodies: () => calls.filter((c) => c.method === "PUT").map((c) => c.body) };
}

function Harness({ mode = "counter", saleId = "sale-1", onResult }: { mode?: StationMode; saleId?: string; onResult?: (r: StationResult) => void | Promise<void> }) {
  const { phones, connected } = useStation(mode, { saleId }, onResult);
  return <div><span data-testid="phones">{phones}</span><PhoneScannerBadge connected={connected} /></div>;
}

test("the screen reports its mode on every change and every 20 seconds, and goes idle when it closes", async () => {
  mock.timers.enable({ apis: ["setInterval"] });
  const server = station();
  const view = render(<Harness />);
  await flush();
  assert.deepEqual(server.stateBodies(), [{ mode: "counter", saleId: "sale-1" }]);

  view.rerender(<Harness saleId="sale-2" />);
  await flush();
  assert.deepEqual(server.stateBodies().at(-1), { mode: "counter", saleId: "sale-2" });

  const before = server.stateBodies().length;
  await act(async () => { mock.timers.tick(20000); });
  await flush();
  assert.equal(server.stateBodies().length, before + 1);
  assert.deepEqual(server.stateBodies().at(-1), { mode: "counter", saleId: "sale-2" });

  view.rerender(<Harness mode="idle" />);
  await flush();
  assert.deepEqual(server.stateBodies().at(-1), { mode: "idle" });

  view.rerender(<Harness saleId="sale-3" />);
  await flush();
  view.unmount();
  await flush();
  assert.deepEqual(server.stateBodies().at(-1), { mode: "idle" });
});

test("a result reaches the screen once even when the server offers it again and again", async () => {
  live.EventSource = FakeEventSource;
  const server = station({ sloppy: true });
  server.queue.push(result(1, "scan-aaaa1111"), result(2, "scan-aaaa1111"), result(3, "scan-bbbb2222"));
  const seen: string[] = [];
  render(<Harness onResult={(r) => { seen.push(`${r.seq}:${r.scanId}`); }} />);
  await flush();
  assert.deepEqual(seen, ["1:scan-aaaa1111", "3:scan-bbbb2222"]);

  for (let i = 0; i < 3; i++) FakeEventSource.last?.emit("changes", [{ seq: 10 + i, aggregate: "station", id: "main", type: "ScanResult", device: "dev-1" }]);
  await flush();
  assert.deepEqual(seen, ["1:scan-aaaa1111", "3:scan-bbbb2222"]);
  assert.deepEqual(server.log, ["ack 3"]);
  assert.ok(server.calls.some((c) => c.path === "/station/main/results" && c.search === "?after=3"));
});

test("a result is acknowledged only after the screen has dealt with it", async () => {
  live.EventSource = FakeEventSource;
  const server = station();
  server.queue.push(result(1, "scan-aaaa1111"));
  let fail = true;
  const attempts: string[] = [];
  render(<Harness onResult={async (r) => {
    server.log.push(`handle ${r.seq}`);
    await new Promise((resolve) => setImmediate(resolve));
    if (fail) { attempts.push("failed"); throw new Error("no open bill"); }
    attempts.push("done");
  }} />);
  await flush();
  assert.deepEqual(server.log, ["handle 1"]);                  // not acknowledged: it is offered again

  fail = false;
  FakeEventSource.last?.emit("changes", [{ seq: 1, aggregate: "station", id: "main", type: "ScanResult", device: "dev-1" }]);
  await flush();
  assert.deepEqual(server.log, ["handle 1", "handle 1", "ack 1"]);
  assert.deepEqual(attempts, ["failed", "done"]);
});

test("results are fetched by polling every 3 seconds when the live channel is not there", async () => {
  mock.timers.enable({ apis: ["setInterval"] });
  const server = station();
  const seen: string[] = [];
  render(<Harness onResult={(r) => { seen.push(r.scanId); }} />);
  await flush();
  assert.deepEqual(seen, []);
  server.queue.push(result(1, "scan-aaaa1111"));
  await act(async () => { mock.timers.tick(3000); });
  await flush();
  assert.deepEqual(seen, ["scan-aaaa1111"]);
  assert.deepEqual(server.log, ["ack 1"]);
});

test("the badge says whether a phone is paired and awake", async () => {
  live.EventSource = FakeEventSource;
  station({ phones: 0 });
  const quiet = render(<Harness />);
  await flush();
  assert.ok(screen.getByText("No phone connected"));
  quiet.unmount();

  station({ phones: 2 });
  render(<Harness />);
  await flush();
  assert.ok(screen.getByText("Phone scanner connected"));
  assert.equal(screen.getByTestId("phones").textContent, "2");
});

test("a scan seen recently counts as a connected phone even before the phone count catches up", async () => {
  live.EventSource = FakeEventSource;
  const server = station({ phones: 0 });
  server.queue.push(result(1, "scan-aaaa1111"));
  render(<Harness onResult={() => {}} />);
  await flush();
  assert.ok(screen.getByText("Phone scanner connected"));
});
