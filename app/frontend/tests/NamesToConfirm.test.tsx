import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NamesToConfirm } from "../src/components/NamesToConfirm";

const name = (over: Record<string, unknown> = {}) => ({
  name: "DYTR 10 TAB", distributor: "Kamal Medico", distributors: ["Kamal Medico"], productCode: "4369", hsn: "", mfr: "Acme Labs", lastRate: 8877, lastMrp: 11651,
  lastSeen: "2026-10-12", bills: 2, orders: 0, sources: ["bill"],
  draft: { brand: "Dytr", molecule: "", strength: "10mg", form: "tablet", pack: "", schedule: "otc" },
  suggestions: [{ productId: "dytor", brand: "Dytor 10", strength: "10mg", form: "tablet", score: 0.89 }], ...over,
});

function server(initial: unknown[], { bindWaiting = false } = {}) {
  let current = initial;
  const sent: { name: string; payload: Record<string, unknown> }[] = [];
  globalThis.fetch = mock.fn(async (_url: string | URL, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body));
    if (body.name === "catalogue.confirmName" || body.name === "catalogue.bindWaiting") {
      sent.push(body);
      if (body.name === "catalogue.bindWaiting" || !bindWaiting) current = [];
      return new Response(JSON.stringify({ ok: true, result: { bindWaiting: bindWaiting && body.name === "catalogue.confirmName" } }));
    }
    return new Response(JSON.stringify({ data: current }));
  }) as typeof fetch;
  return sent;
}

test("a name is shown with where it was seen, a close existing medicine as a suggestion, and nothing is decided", async () => {
  const sent = server([name(), name({ name: "ZZ BRAND 5 TAB", bills: 0, orders: 1, sources: ["order"], distributors: [], distributor: "", mfr: "", suggestions: [] })]);
  render(<NamesToConfirm />);
  await screen.findByText("DYTR 10 TAB");
  screen.getByText(/2 bills · Kamal Medico/);
  screen.getByText("Acme Labs");
  screen.getByText(/1 customer order/);
  screen.getByRole("button", { name: "DYTR 10 TAB is the same as Dytor 10" });
  assert.equal(sent.length, 0);
});

test("saying it is the same as an existing medicine settles it and the name leaves the list", async () => {
  const sent = server([name()]);
  render(<NamesToConfirm />);
  fireEvent.click(await screen.findByRole("button", { name: "DYTR 10 TAB is the same as Dytor 10" }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual(sent[0].payload, { name: "DYTR 10 TAB", action: "same", productId: "dytor" });
  await screen.findByText("DYTR 10 TAB will now be read as Dytor 10.");
  await screen.findByText("Every medicine on your bills is in your list.");
});

test("a new medicine starts from a draft read from the name, which the pharmacist corrects before anything is added", async () => {
  const sent = server([name({ suggestions: [] })], { bindWaiting: true });
  render(<NamesToConfirm />);
  fireEvent.click(await screen.findByRole("button", { name: "Add DYTR 10 TAB as a new medicine" }));
  const form = await screen.findByRole("group", { name: "New medicine DYTR 10 TAB" });
  assert.equal((within(form).getByLabelText("Brand") as HTMLInputElement).value, "Dytr");
  assert.equal((within(form).getByLabelText("Strength") as HTMLInputElement).value, "10mg");
  assert.equal((within(form).getByLabelText("Form") as HTMLSelectElement).value, "tablet");
  fireEvent.change(within(form).getByLabelText("Brand"), { target: { value: "Dytor" } });
  fireEvent.change(within(form).getByLabelText("Molecule"), { target: { value: "torsemide" } });
  fireEvent.change(within(form).getByLabelText("Pack"), { target: { value: "15s" } });
  assert.equal(sent.length, 0);
  fireEvent.click(within(form).getByRole("button", { name: "Add to my list" }));
  await waitFor(() => assert.equal(sent.length, 2));
  assert.equal(sent[0].name, "catalogue.confirmName");
  assert.deepEqual(sent[0].payload, { name: "DYTR 10 TAB", action: "new", brand: "Dytor", molecule: "torsemide", strength: "10mg", form: "tablet", pack: "15s", schedule: "otc" });
  assert.equal(sent[1].name, "catalogue.bindWaiting");                                // the waiting lines and orders, once it exists
  assert.deepEqual(sent[1].payload, { name: "DYTR 10 TAB" });
  await screen.findByText("Dytor added to your list.");
});

test("the Add button waits for a name, a strength and a form", async () => {
  server([name({ suggestions: [], draft: { brand: "Mystery", molecule: "", strength: "", form: "", pack: "", schedule: "otc" } })]);
  render(<NamesToConfirm />);
  fireEvent.click(await screen.findByRole("button", { name: /as a new medicine/ }));
  const form = await screen.findByRole("group", { name: /New medicine/ });
  const add = within(form).getByRole("button", { name: "Add to my list" }) as HTMLButtonElement;
  assert.equal(add.disabled, true);
  fireEvent.change(within(form).getByLabelText("Strength"), { target: { value: "5mg" } });
  assert.equal(add.disabled, true);
  fireEvent.change(within(form).getByLabelText("Form"), { target: { value: "syrup" } });
  assert.equal(add.disabled, false);
});

test("something that is not a medicine can be put aside for good", async () => {
  const sent = server([name({ name: "FREIGHT CHARGES", suggestions: [] })]);
  render(<NamesToConfirm />);
  fireEvent.click(await screen.findByRole("button", { name: "FREIGHT CHARGES is not a medicine" }));
  await waitFor(() => assert.equal(sent.length, 1));
  assert.deepEqual(sent[0].payload, { name: "FREIGHT CHARGES", action: "ignore" });
});

test("cancelling the form adds nothing", async () => {
  const sent = server([name()]);
  render(<NamesToConfirm />);
  fireEvent.click(await screen.findByRole("button", { name: "Add DYTR 10 TAB as a new medicine" }));
  fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
  assert.equal(screen.queryByRole("group", { name: /New medicine/ }), null);
  assert.equal(sent.length, 0);
});
