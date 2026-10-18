import assert from "node:assert/strict";
import { mock, test } from "node:test";
import {
  ackStationResults, getMat, getStationResults, getStations, matLayoutPdfUrl, matLayouts, putStationState, startPairing,
} from "../src/ipc";

function record() {
  const calls: { method: string; url: string; body: unknown }[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    calls.push({ method: init?.method ?? "GET", url: new URL(String(url)).pathname + new URL(String(url)).search, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return new Response(JSON.stringify({ ok: true }));
  }) as typeof fetch;
  return calls;
}

test("the station endpoints are called as the contract says", async () => {
  const calls = record();
  await putStationState("main", { mode: "receiving", receiptId: "r-1" });
  await getStationResults("main", 4);
  await ackStationResults("main", 7);
  await getStations();
  await matLayouts();
  await getMat("mat 1");
  assert.deepEqual(calls, [
    { method: "PUT", url: "/station/main/state", body: { mode: "receiving", receiptId: "r-1" } },
    { method: "GET", url: "/station/main/results?after=4", body: undefined },
    { method: "POST", url: "/station/main/ack", body: { upTo: 7 } },
    { method: "GET", url: "/stations", body: undefined },
    { method: "GET", url: "/station/mat-layouts", body: undefined },
    { method: "GET", url: "/station/mat/mat%201", body: undefined },
  ]);
  assert.match(matLayoutPdfUrl("a3-20"), /\/station\/mat-layouts\/a3-20\.pdf$/);
});

test("pairing names the station, main by default", async () => {
  const calls = record();
  await startPairing();
  await startPairing("phone", "store");
  assert.deepEqual(calls.map((c) => c.body), [{ kind: "phone", station: "main" }, { kind: "phone", station: "store" }]);
});

test("a rejected station call is thrown as the server's own answer", async () => {
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ ok: false, code: "FORBIDDEN", message: "shop PC only" }), { status: 403 })) as typeof fetch;
  await assert.rejects(putStationState("main", { mode: "idle" }), (e: { code?: string }) => e.code === "FORBIDDEN");
});
