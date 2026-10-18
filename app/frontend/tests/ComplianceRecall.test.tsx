import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Compliance } from "../src/screens/Compliance";

const buyer = (over: Record<string, unknown> = {}) => ({
  saleId: "s1", customerId: "c1", qty: 2, billNo: "RX26-27-000001", soldAt: "2026-10-12T10:00:00", customerName: "Ramesh", phone: "9820011111",
  optIn: true, lotId: "lot-1", told: "", contacted: "", ...over,
});

function server(buyers: ReturnType<typeof buyer>[]) {
  const sent: { name: string; payload: Record<string, unknown> }[] = [];
  let current = buyers;
  const summary = () => ({ buyers: current.length, messaged: current.filter((b) => b.told === "queued").length,
    toCall: current.filter((b) => b.customerId && b.phone && !b.optIn && !b.contacted).length,
    noRecord: current.filter((b) => !(b.customerId && b.phone) && !b.contacted).length,
    reached: current.filter((b) => b.told === "queued" || b.contacted).length,
    unreached: current.filter((b) => !(b.told === "queued" || b.contacted)).length });
  globalThis.fetch = mock.fn(async (_url: string | URL, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body));
    if (body.name === "recall.notifyCustomers") {
      sent.push(body);
      current = current.map((b) => (b.customerId && b.phone && b.optIn ? { ...b, told: "queued" } : b));
      return new Response(JSON.stringify({ ok: true, result: {} }));
    }
    if (body.name === "recall.markContacted") {
      sent.push(body);
      current = current.map((b) => (b.saleId === body.payload.saleId || (body.payload.customerId && b.customerId === body.payload.customerId) ? { ...b, contacted: body.payload.how } : b));
      return new Response(JSON.stringify({ ok: true, result: {} }));
    }
    const data = body.name === "recall.getRecalls" ? [{ recallId: "r1", batchId: "lot-1", reason: "contamination", status: "exposure_computed", buyerCount: current.length, batchNo: "DL650-2411", brand: "Dolo 650", lotCount: 2 }]
      : body.name === "recall.getExposure" ? { recallId: "r1", batchId: "lot-1", status: "exposure_computed", buyers: current, summary: summary() }
      : body.name === "inventory.getExpiring" ? []
      : body.name === "compliance.getLicence" ? null
      : [];
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return sent;
}

async function openBuyers() {
  fireEvent.click(await screen.findByRole("button", { name: "View buyers" }));
  return screen.findByRole("region", { name: "Who bought it" });
}

test("a recall is shown by medicine and batch number, and says when it covers more than one lot", async () => {
  server([buyer()]);
  render(<Compliance />);
  await screen.findByText("Dolo 650 DL650-2411");
  screen.getByText("2 lots");
});

test("each buyer is listed with name, phone, bill, date and how they can be reached", async () => {
  server([buyer(), buyer({ saleId: "s2", customerId: "c2", customerName: "Sita", phone: "9820022222", optIn: false, billNo: "RX26-27-000002" }),
    buyer({ saleId: "s3", customerId: "c3", customerName: "Gopal", phone: null, billNo: "RX26-27-000003" }),
    buyer({ saleId: "s4", customerId: null, customerName: "", phone: null, optIn: false, billNo: "RX26-27-000004" })]);
  render(<Compliance />);
  const region = await openBuyers();
  within(region).getByText(/4 bills · 0 messaged · 1 to ring · 2 to tell in person/);
  within(region).getByText("4 still unreached");
  const row = (bill: string) => within(within(region).getByText(bill).closest("tr") as HTMLElement);
  row("RX26-27-000001").getByText("Ramesh");
  row("RX26-27-000001").getByText("not messaged yet");
  row("RX26-27-000001").getByText("2026-10-12");
  row("RX26-27-000002").getByText(/has not agreed to messages — ring them/);
  row("RX26-27-000003").getByText(/no phone on record — tell them in person/);
  row("RX26-27-000004").getByText("Walk-in");
  row("RX26-27-000004").getByText(/no customer on the bill/);
});

test("messaging the customers who agreed marks them reached and leaves the rest to the pharmacist", async () => {
  const sent = server([buyer(), buyer({ saleId: "s2", customerId: "c2", customerName: "Sita", phone: "9820022222", optIn: false, billNo: "RX26-27-000002" })]);
  render(<Compliance />);
  const region = await openBuyers();
  fireEvent.click(within(region).getByRole("button", { name: "Message the customers who agreed" }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual(sent[0].payload, { recallId: "r1" });
  await within(region).findByText("message sent");
  within(region).getByText("1 still unreached");
  within(region).getByText(/has not agreed to messages — ring them/);
});

test("marking someone reached by phone is recorded against their customer and the list updates", async () => {
  const sent = server([buyer({ saleId: "s2", customerId: "c2", customerName: "Sita", phone: "9820022222", optIn: false, billNo: "RX26-27-000002" })]);
  render(<Compliance />);
  const region = await openBuyers();
  fireEvent.click(within(region).getByRole("button", { name: /Rang Sita/ }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual(sent[0].payload, { recallId: "r1", customerId: "c2", how: "phone" });
  await within(region).findByText("rang them");
  within(region).getByText("0 still unreached");
  assert.equal(within(region).queryByRole("button", { name: /Rang Sita/ }), null);
});

test("a walk-in is marked by the bill, since there is no customer to name", async () => {
  const sent = server([buyer({ saleId: "s4", customerId: null, customerName: "", phone: null, optIn: false, billNo: "RX26-27-000004" })]);
  render(<Compliance />);
  const region = await openBuyers();
  fireEvent.click(within(region).getByRole("button", { name: /Told walk-in RX26-27-000004 in person/ }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual(sent[0].payload, { recallId: "r1", saleId: "s4", how: "in_person" });
});
