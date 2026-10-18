import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ArrivedOrders } from "../src/components/ArrivedOrders";

const order = (over: Record<string, unknown> = {}) => ({
  orderId: "o1", customerId: "c1", customerName: "Ramesh", medId: "az", medName: "Azithral 500", qty: 10, status: "arrived",
  reservedUnits: 10, reservedPacks: 2, wantedPacks: 2, reservedBatchId: "b1", reservedBatchNo: "AZ1001", arrivedAt: "2026-10-18T10:00:00", told: "queued", ...over,
});

function server(initial: unknown[]) {
  let current = initial;
  const sent: Record<string, unknown>[] = [];
  globalThis.fetch = mock.fn(async (_url: string | URL, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body));
    if (body.name === "custorder.close") { sent.push(body); current = []; return new Response(JSON.stringify({ ok: true, result: {} })); }
    return new Response(JSON.stringify({ data: current }));
  }) as typeof fetch;
  return sent;
}

test("nothing is shown when no order is waiting to be collected", async () => {
  server([]);
  const { container } = render(<ArrivedOrders />);
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(container.textContent, "");
});

test("an arrived order says what was set aside and how the customer was told", async () => {
  server([order(), order({ orderId: "o2", customerName: "Sita", told: "not_opted_in", reservedPacks: 1 }),
    order({ orderId: "o3", customerName: "Walk-in", told: "in_person" })]);
  render(<ArrivedOrders />);
  await screen.findByText("Ramesh");
  assert.equal(screen.getAllByText(/2 of 2 strips set aside \(batch AZ1001\)/).length, 2);        // Ramesh and Walk-in
  screen.getByText(/1 of 2 strips set aside/);                                                      // Sita's share
  screen.getByText("message sent");
  screen.getByText(/has not agreed to messages/);
  screen.getByText("tell them when they come in");
});

test("collecting an order closes it and it leaves the list", async () => {
  const sent = server([order()]);
  render(<ArrivedOrders />);
  fireEvent.click(await screen.findByRole("button", { name: "Collected" }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual((sent[0].payload as Record<string, unknown>), { orderId: "o1", outcome: "collected" });
  await waitFor(() => assert.equal(screen.queryByText("Ramesh"), null));
});

test("cancelling an order sends the cancel outcome", async () => {
  const sent = server([order()]);
  render(<ArrivedOrders />);
  fireEvent.click(await screen.findByRole("button", { name: "Cancel order" }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.equal((sent[0].payload as Record<string, unknown>).outcome, "cancelled");
});
