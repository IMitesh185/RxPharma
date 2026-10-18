import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OrderLine, orderedUnits } from "../src/components/OrderLine";
import type { SpokenCandidate, SpokenResult } from "../src/types";

function candidate(over: Partial<SpokenCandidate> & { base?: number; error?: string | null } = {}): SpokenCandidate {
  const { base = 50, error = null, ...rest } = over;
  return {
    productId: "az500", brand: "Azithral 500", molecule: "azithromycin", strength: "500mg", form: "tablet", schedule: "otc",
    packSize: 5, score: 1, stripsPerBox: 1, packKnown: true, inStock: false, batches: [], batchChoice: "none",
    plan: { state: "unknown", error, shortBase: 0, shortBatchId: null, lines: [{
      qty: 10, unit: "strip", base, saidUnit: "strip", assumedUnit: false, error, batchHeard: "", batchState: "unsaid", batchId: null, fits: [] }] },
    ...rest,
  };
}

const answer = (decision: SpokenResult["decision"], candidates: SpokenCandidate[]): SpokenResult =>
  ({ heard: "azithral 500 ten strips", qty: 10, unit: "strip", decision, candidates });

function setup(result: SpokenResult) {
  (window as unknown as Record<string, unknown>).SpeechRecognition = undefined;
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ data: result }))) as typeof fetch;
  const added: { productId: string; units: number }[] = [];
  const messages: string[] = [];
  render(<OrderLine onAdd={(c, units) => { added.push({ productId: c.productId, units }); }} onMessage={(m) => messages.push(m)} />);
  return { added, messages };
}

async function type(text: string) {
  const input = screen.getByLabelText("Say or type an order line");
  fireEvent.change(input, { target: { value: text } });
  fireEvent.keyDown(input, { key: "Enter" });
}

test("an order line is shown as understood and added in tablets, in strips on screen, only when confirmed", async () => {
  const { added } = setup(answer("out_of_stock", [candidate()]));       // out of stock is the usual thing to order
  await type("azithral 500 ten strips");
  const preview = await screen.findByRole("group", { name: "What was understood" });
  assert.match(preview.textContent ?? "", /10 strips of Azithral 500 500mg/);
  assert.equal(added.length, 0);
  fireEvent.click(screen.getByRole("button", { name: "Add to list" }));
  await waitFor(() => assert.equal(added.length, 1));
  assert.deepEqual(added[0], { productId: "az500", units: 50 });
  assert.equal(screen.queryByRole("group", { name: "What was understood" }), null);
});

test("a name that is only close asks first, and Enter does not take it", async () => {
  const { added } = setup(answer("add", [candidate({ score: 0.9 })]));
  await type("azitral");
  await screen.findByText(/Not an exact name/);
  fireEvent.keyDown(screen.getByLabelText("Say or type an order line"), { key: "Enter" });
  assert.equal(added.length, 0);
  fireEvent.click(screen.getByRole("button", { name: "Yes, this one" }));
  await waitFor(() => assert.equal(added.length, 1));
});

test("several medicines fit: they are offered and the pharmacist picks", async () => {
  const other = candidate({ productId: "az250", brand: "Azithral 250", strength: "250mg", base: 25 });
  const { added } = setup(answer("choose_product", [candidate({ score: 0.7 }), other]));
  await type("azithral");
  fireEvent.click(await screen.findByRole("button", { name: /Azithral 250/ }));
  const preview = await screen.findByRole("group", { name: "What was understood" });
  assert.match(preview.textContent ?? "", /5 strips of Azithral 250/);
  fireEvent.click(screen.getByRole("button", { name: /Yes, this one|Add to list/ }));
  await waitFor(() => assert.equal(added.length, 1));
  assert.equal(added[0].productId, "az250");
});

test("a quantity that cannot be read is said so and nothing is offered", async () => {
  const { added, messages } = setup(answer("out_of_stock", [candidate({ base: 0, error: "for tablets say strips, tablets or boxes - a pack could be either" })]));
  await type("azithral 500 two packs");
  await waitFor(() => assert.ok(messages.some((m) => /say strips, tablets or boxes/.test(m))));
  assert.equal(screen.queryByRole("group", { name: "What was understood" }), null);
  assert.equal(added.length, 0);
});

test("nothing matching says so", async () => {
  const { messages } = setup(answer("no_match", []));
  await type("xyzzy");
  await waitFor(() => assert.ok(messages.some((m) => /Nothing matches/.test(m))));
});

test("loose tablets are said as tablets, and a medicine sold whole is counted in units", async () => {
  assert.equal(orderedUnits(candidate({ base: 12 })), 12);
  assert.equal(orderedUnits(candidate({ base: 0 })), null);
  assert.equal(orderedUnits(candidate({ base: 10, error: "no box size" })), null);
  const { added } = setup(answer("out_of_stock", [candidate({ packSize: 1, base: 3, brand: "Cough Syrup", strength: "100ml" })]));
  await type("cough syrup 3 bottles");
  const preview = await screen.findByRole("group", { name: "What was understood" });
  assert.match(preview.textContent ?? "", /3 units of Cough Syrup/);
  fireEvent.click(screen.getByRole("button", { name: "Add to list" }));
  await waitFor(() => assert.equal(added[0].units, 3));
});
