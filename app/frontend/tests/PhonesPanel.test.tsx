import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PhonesPanel } from "../src/components/PhonesPanel";

type Server = { calls: { method: string; path: string; body: unknown }[] };

function phonesServer(enabled: boolean, devices: unknown[] = []): Server {
  const server: Server = { calls: [] };
  let on = enabled;
  const status = () => ({ enabled: on, running: on, port: 8766, hosts: on ? ["192.168.1.20"] : [], serverName: "SHOP-PC",
    certSha256: on ? "ab".repeat(32) : null, announcing: on, firewall: on ? "present" : "unknown" });
  globalThis.fetch = mock.fn(async (url: string | URL, options?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = options?.method ?? "GET";
    const body = options?.body ? JSON.parse(String(options.body)) : undefined;
    server.calls.push({ method, path, body });
    if (path === "/network" && method === "POST") { on = Boolean(body.enabled); return new Response(JSON.stringify(status())); }
    if (path === "/network") return new Response(JSON.stringify(status()));
    if (path === "/devices") return new Response(JSON.stringify(devices));
    if (path === "/devices/pairing") return new Response(JSON.stringify({ code: "pair-code-123", expiresIn: 120,
      qr: JSON.stringify({ rx: 1, hosts: ["192.168.1.20"], port: 8766, code: "pair-code-123" }) }));
    if (path.endsWith("/revoke")) return new Response(JSON.stringify({ ok: true, revoked: true }));
    throw new Error("Unexpected request " + method + " " + path);
  }) as typeof fetch;
  return server;
}

test("phones are let in from this PC and the address they will use is shown", async () => {
  const server = phonesServer(false);
  render(<PhonesPanel />);
  const toggle = await screen.findByRole("checkbox", { name: "Let phones connect to this PC" }) as HTMLInputElement;
  await waitFor(() => assert.equal(toggle.disabled, false));
  assert.equal(toggle.checked, false);
  assert.equal((screen.getByRole("button", { name: "Show pairing code" }) as HTMLButtonElement).disabled, true);
  fireEvent.click(toggle);
  await screen.findByText("192.168.1.20:8766");
  assert.deepEqual(server.calls.find(c => c.method === "POST" && c.path === "/network")?.body, { enabled: true });
});

test("pairing shows a code that works once and counts down", async () => {
  phonesServer(true);
  render(<PhonesPanel />);
  const show = await screen.findByRole("button", { name: "Show pairing code" }) as HTMLButtonElement;
  await waitFor(() => assert.equal(show.disabled, false));
  fireEvent.click(show);
  const image = await screen.findByAltText("Pairing code for the RxPharma phone app") as HTMLImageElement;
  assert.ok(image.src.startsWith("data:image/png;base64,"));
  await screen.findByText("2:00");
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await screen.findByRole("button", { name: "Show pairing code" });
});

test("a lost phone is removed after a confirmation", async () => {
  const server = phonesServer(true, [{ deviceId: "dev-1", name: "Ramesh's phone", kind: "phone", owner: "Ramesh",
    scope: "scanner", pairedAt: "2026-10-08T10:00:00Z", lastSeenAt: "", revoked: false, revokedAt: "" }]);
  const previous = window.confirm;
  window.confirm = mock.fn(() => true);
  try {
    render(<PhonesPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Remove Ramesh's phone" }));
    await screen.findByText("Ramesh's phone removed.");
    assert.ok(server.calls.some(c => c.method === "POST" && c.path === "/devices/dev-1/revoke"));
  } finally { window.confirm = previous; }
});
