import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StripCamera } from "../src/components/StripCamera";
import type { StripReadResult } from "../src/ipc";

const exact: StripReadResult = {
  verdict: "confident", reason: "exact batch and expiry match", medId: "dolo", medName: "Dolo 650",
  medVerified: true, batchId: "batch-1", batchNo: "AB1234", expiryAgrees: "yes", score: 1, runnerUp: 0,
  candidates: 1, read: { batch: "AB1234", exp: "04/28", mfg: "", mrp: 3050, pack: "10" },
};

beforeEach(() => {
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: {
    getUserMedia: async () => ({ getTracks: () => [{ stop() {} }], getVideoTracks: () => [{ label: "Test camera", getSettings: () => ({ width: 1280, height: 720 }) }] }),
    enumerateDevices: async () => [], addEventListener() {}, removeEventListener() {},
  } });
  Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { configurable: true, get: () => 1280 });
  Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { configurable: true, get: () => 720 });
  Object.defineProperty(HTMLCanvasElement.prototype, "getContext", { configurable: true, value: () => ({ drawImage() {}, getImageData: () => ({ data: new Uint8ClampedArray(480 * 270 * 4) }) }) });
  Object.defineProperty(HTMLCanvasElement.prototype, "toBlob", { configurable: true, value: (callback: BlobCallback) => callback(new Blob(["image"], { type: "image/jpeg" })) });
});

async function startScan(answer: StripReadResult, onIdentified = mock.fn(async () => {})) {
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify(answer), { status: 200 }));
  const pending = mock.fn();
  const view = render(<StripCamera contextId="sale-1" onIdentified={onIdentified} onPendingChange={pending} />);
  fireEvent.click(screen.getByRole("button", { name: "Start", exact: true }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Scan strip" }) as HTMLButtonElement).disabled, false));
  fireEvent.click(screen.getByRole("button", { name: "Scan strip" }));
  return { view, onIdentified, pending };
}

test("idle camera has no footer and capture stays available in the header", () => {
  render(<StripCamera contextId="sale-1" onIdentified={async () => {}} />);
  assert.equal(document.querySelector(".cam__foot"), null);
  assert.equal(screen.queryByText("Hold a strip up and press"), null);
  assert.equal(screen.queryByText("Scan strip"), null);
  const capture = screen.getByRole("button", { name: "Scan strip", exact: true });
  assert.ok(capture.closest("header"));
  assert.equal(capture.textContent, "");
});

for (const verdict of ["check", "ambiguous", "unmatched"] as const) {
  test(`${verdict} never adds a batch automatically`, async () => {
    const { onIdentified } = await startScan({ ...exact, verdict, reason: "Needs review" });
    await waitFor(() => assert.match(screen.getByRole("alert").textContent || "", /Not added/), { timeout: 3000 });
    assert.equal(onIdentified.mock.callCount(), 0);
    assert.ok(sessionStorage.getItem("rx.scan.pending.v1:sale-1"));
    assert.ok(screen.getByRole("button", { name: "Resolve manually" }));
  });
}

test("exact verified product, batch and expiry add once", async () => {
  const { onIdentified } = await startScan(exact);
  await waitFor(() => assert.equal(onIdentified.mock.callCount(), 1), { timeout: 3000 });
  assert.equal(sessionStorage.getItem("rx.scan.pending.v1:sale-1"), null);
});

test("a confident batch without a verified product still requires review", async () => {
  const { onIdentified } = await startScan({ ...exact, medVerified: false });
  await screen.findByRole("alert", {}, { timeout: 3000 });
  assert.equal(onIdentified.mock.callCount(), 0);
});

test("a rejected bill command remains pending instead of showing successful addition", async () => {
  const onIdentified = mock.fn(async () => { throw new Error("Patient and prescriber required"); });
  await startScan(exact, onIdentified);
  await waitFor(() => assert.match(screen.getByRole("alert").textContent || "", /Patient and prescriber/), { timeout: 3000 });
  assert.ok(sessionStorage.getItem("rx.scan.pending.v1:sale-1"));
});

test("unresolved scans return after remount and can be explicitly cancelled", async () => {
  sessionStorage.setItem("rx.scan.pending.v1:sale-1", JSON.stringify({ ...exact, verdict: "check", reason: "Expiry differs" }));
  const onIdentified = mock.fn(async () => {});
  render(<StripCamera contextId="sale-1" onIdentified={onIdentified} />);
  assert.match(screen.getByRole("alert").textContent || "", /Expiry differs/);
  fireEvent.click(screen.getByRole("button", { name: "Cancel scan" }));
  assert.equal(screen.queryByRole("alert"), null);
  assert.equal(sessionStorage.getItem("rx.scan.pending.v1:sale-1"), null);
  assert.equal(onIdentified.mock.callCount(), 0);
});

test("a scan finishing after navigation cannot add to the old counter", async () => {
  let release: (response: Response) => void = () => {};
  const request = mock.fn(() => new Promise<Response>((resolve) => { release = resolve; }));
  globalThis.fetch = request;
  const onIdentified = mock.fn(async () => {});
  const view = render(<StripCamera contextId="sale-1" onIdentified={onIdentified} />);
  fireEvent.click(screen.getByRole("button", { name: "Start", exact: true }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Scan strip" }) as HTMLButtonElement).disabled, false));
  fireEvent.click(screen.getByRole("button", { name: "Scan strip" }));
  await waitFor(() => assert.equal(request.mock.callCount(), 1), { timeout: 3000 });
  view.unmount();
  await act(async () => release(new Response(JSON.stringify(exact))));
  assert.equal(onIdentified.mock.callCount(), 0);
});