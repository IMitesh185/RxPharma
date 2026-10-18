import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PhonesPanel } from "../src/components/PhonesPanel";

function server(layouts: unknown) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, options?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = options?.method ?? "GET";
    const body = options?.body ? JSON.parse(String(options.body)) : undefined;
    calls.push({ method, path, body });
    if (path === "/network") return new Response(JSON.stringify({ enabled: true, running: true, port: 8766, hosts: ["192.168.1.20"],
      serverName: "SHOP-PC", certSha256: "ab".repeat(32), announcing: true, firewall: "present" }));
    if (path === "/devices") return new Response(JSON.stringify([]));
    if (path === "/station/mat-layouts") {
      if (!layouts) return new Response(JSON.stringify({ message: "down" }), { status: 500 });
      return new Response(JSON.stringify(layouts));
    }
    if (path === "/devices/pairing") return new Response(JSON.stringify({ code: "c", expiresIn: 120, qr: JSON.stringify({ rx: 1, station: body.station }) }));
    throw new Error("Unexpected request " + method + " " + path);
  }) as typeof fetch;
  return calls;
}

const LAYOUTS = [
  { name: "a4-6", label: "A4 - 6 strips", slots: 6, widthMm: 297, heightMm: 210, cols: 3, rows: 2 },
  { name: "a3-20", label: "A3 - 20 strips", slots: 20, widthMm: 420, heightMm: 297, cols: 5, rows: 4 },
];

async function ready() {
  const show = await screen.findByRole("button", { name: "Show pairing code" }) as HTMLButtonElement;
  await waitFor(() => assert.equal(show.disabled, false));
  return show;
}

test("a phone is paired to the main station unless another name is typed", async () => {
  const calls = server(LAYOUTS);
  render(<PhonesPanel />);
  const field = await screen.findByRole("textbox", { name: "Station name" }) as HTMLInputElement;
  assert.equal(field.value, "main");
  fireEvent.click(await ready());
  await screen.findByAltText("Pairing code for the RxPharma phone app");
  assert.deepEqual(calls.find((c) => c.path === "/devices/pairing")?.body, { kind: "phone", station: "main" });
});

test("the station name typed here is sent with the pairing request", async () => {
  const calls = server(LAYOUTS);
  render(<PhonesPanel />);
  const field = await screen.findByRole("textbox", { name: "Station name" }) as HTMLInputElement;
  fireEvent.change(field, { target: { value: "back-room" } });
  fireEvent.click(await ready());
  await screen.findByAltText("Pairing code for the RxPharma phone app");
  assert.deepEqual(calls.find((c) => c.path === "/devices/pairing")?.body, { kind: "phone", station: "back-room" });
});

test("a station name the server would refuse is not sent", async () => {
  const calls = server(LAYOUTS);
  render(<PhonesPanel />);
  const field = await screen.findByRole("textbox", { name: "Station name" }) as HTMLInputElement;
  fireEvent.change(field, { target: { value: "back room!" } });
  fireEvent.click(await ready());
  await screen.findByText(/letters, numbers/);
  assert.equal(calls.some((c) => c.path === "/devices/pairing"), false);
});

test("every mat layout has a print link", async () => {
  server(LAYOUTS);
  render(<PhonesPanel />);
  const small = await screen.findByRole("link", { name: "Print mat A4 - 6 strips" }) as HTMLAnchorElement;
  const big = await screen.findByRole("link", { name: "Print mat A3 - 20 strips" }) as HTMLAnchorElement;
  assert.match(small.href, /\/station\/mat-layouts\/a4-6\.pdf$/);
  assert.match(big.href, /\/station\/mat-layouts\/a3-20\.pdf$/);
});

test("the mats can still be printed when the layout list cannot be fetched", async () => {
  server(null);
  render(<PhonesPanel />);
  const link = await screen.findByRole("link", { name: "Print mat A4 - 6 strips" }) as HTMLAnchorElement;
  assert.match(link.href, /\/station\/mat-layouts\/a4-6\.pdf$/);
});
