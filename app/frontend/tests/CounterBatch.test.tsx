import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BatchPicker } from "../src/components/BatchPicker";
import { Counter } from "../src/screens/Counter";

const dolo = { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc", packSize: 10 };
const batchA = { batchId: "batch-a", batchNo: "BEC1142", exp: "2028-04-30", qty: 30, mrp: 35925, status: "saleable" };
const batchB = { batchId: "batch-b", batchNo: "BEC1191", exp: "2028-06-30", qty: 20, mrp: 35925, status: "saleable" };
const emptySale = { saleId: "sale-1", counter: 1, status: "open", label: "", lines: [], billDiscountMode: "amount",
  billDiscountValue: 0, gross: 0, total: 0, itemDiscount: 0, billDiscount: 0, roundOff: 0, roundTo: 0 };

type Server = { held?: unknown[]; spoken?: unknown; batchMatch?: unknown };

function server({ held = [batchA, batchB], spoken, batchMatch }: Server = {}) {
  const added: Record<string, unknown>[] = [];
  const addedMany: Record<string, unknown>[] = [];
  const selectedBatches: Record<string, unknown>[] = [];
  let currentLines: Record<string, unknown>[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    const parsed = new URL(String(url));
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (parsed.pathname.startsWith("/station")) return new Response(JSON.stringify(parsed.pathname === "/stations" ? [] : { latest: 0, results: [], ok: true, state: { phones: 0 } }));
    if (parsed.pathname === "/command") {
      if (body.name === "sale.addLine") {
        added.push(body.payload);
        const qty = Number(body.payload.qty ?? 1);
        const unit = String(body.payload.unit ?? "strip");
        currentLines = [{
          lineId: "new-line", medId: body.payload.medId, medName: "Dolo 650", batchId: body.payload.batchId,
          qty: unit === "strip" ? qty * 10 : qty, displayQty: qty, saleUnit: unit,
          price: 35925, mrp: 35925, packSize: 10, lineDiscount: 0, lineTotal: 35925 * qty, scheduled: false,
        }];
      }
      if (body.name === "sale.selectBatch") {
        selectedBatches.push(body.payload);
        currentLines = currentLines.map((ln) => ln.lineId === body.payload.lineId ? { ...ln, batchId: body.payload.batchId } : ln);
      }
      if (body.name === "sale.addLines") {
        addedMany.push(body.payload);
        return new Response(JSON.stringify({ ok: true, result: { lines: (body.payload.lines as unknown[]).map((_, i) => ({ lineId: `new-line-${i}` })) } }));
      }
      return new Response(JSON.stringify({ ok: true, result: { lineId: "new-line", saleId: "sale-1" } }));
    }
    const data = body.name === "sale.getCounters" ? [{ saleId: "sale-1", counter: 1, status: "open", itemCount: currentLines.length, total: 0 }]
      : body.name === "sale.getSale" ? { ...emptySale, lines: currentLines }
      : body.name === "inventory.getProduct" ? dolo
      : body.name === "inventory.getProductBatches" ? held
      : body.name === "inventory.getBatch" ? (held as { batchId: string }[]).find((b) => b.batchId === body.params?.id) ?? batchA
      : body.name === "search.resolve" ? { exact: [{ ...dolo, inStock: true, bestBatch: batchA }], substitute: null }
      : body.name === "inventory.interpretSpoken" ? spoken
      : body.name === "inventory.matchSpokenBatch" ? batchMatch
      : { level: 30 };
    return new Response(JSON.stringify({ data }));
  }) as typeof fetch;
  return { added, addedMany, selectedBatches };
}

async function typeAndChooseDolo() {
  const search = await screen.findByLabelText("Find medicine");
  fireEvent.change(search, { target: { value: "dolo" } });
  fireEvent.click(await screen.findByRole("option", { name: /Dolo 650/ }));
}

test("two batches on the shelf: auto-selects the first batch and offers an inline batch dropdown on the row", async () => {
  const s = server();
  render(<Counter />);
  await typeAndChooseDolo();
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.equal(s.added[0].batchId, "batch-a");
  assert.equal(screen.queryByRole("region", { name: /Choose batch/ }), null);
  const select = await screen.findByLabelText("Batch for Dolo 650") as HTMLSelectElement;
  assert.equal(select.value, "batch-a");
  assert.equal(select.options.length, 2);
  fireEvent.change(select, { target: { value: "batch-b" } });
  await waitFor(() => assert.equal(s.selectedBatches.length, 1));
  assert.equal(s.selectedBatches[0].batchId, "batch-b");
});

test("a single batch is implied and still named on the line", async () => {
  const s = server({ held: [batchA] });
  render(<Counter />);
  await typeAndChooseDolo();
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.equal(s.added[0].batchId, "batch-a");
  assert.equal(screen.queryByRole("region", { name: /Choose batch/ }), null);
  assert.equal(screen.queryByLabelText("Batch for Dolo 650"), null);
});

test("no saleable batch: nothing is added", async () => {
  const s = server({ held: [] });
  render(<Counter />);
  await typeAndChooseDolo();
  await screen.findByText(/no saleable batch/);
  assert.equal(s.added.length, 0);
});

test("the batch choice can be cancelled with Escape and adds nothing", async () => {
  let cancelled = false;
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never]} pack={10} onPick={() => undefined} onCancel={() => { cancelled = true; }} />);
  await screen.findByRole("region", { name: /Choose batch/ });
  fireEvent.keyDown(window, { key: "Escape" });
  assert.equal(cancelled, true);
});

test("number keys pick the batch from the list", async () => {
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  await screen.findByRole("region", { name: /Choose batch/ });
  fireEvent.keyDown(window, { key: "1" });
  assert.equal(picked[0], "batch-a");
});

const planLine = (extra: Record<string, unknown> = {}) => ({ qty: 1, unit: "strip", base: 10, saidUnit: "strip", assumedUnit: false,
  boxes: null, error: null, batchHeard: "", batchState: "unsaid", batchId: null, fits: [], ...extra });
const plan = (state: string, lines: unknown[], extra: Record<string, unknown> = {}) =>
  ({ state, error: null, lines, shortBase: 0, shortBatchId: null, ...extra });
const candidate = (extra: Record<string, unknown> = {}) => ({
  ...dolo, score: 1, inStock: true, batches: [batchA, batchB], batchChoice: "choose", stripsPerBox: 0, packKnown: true,
  plan: plan("choose", [planLine({ qty: 2, base: 20 })]), ...extra });

async function say(text: string) {
  const line = await screen.findByLabelText("Say or type a request");
  fireEvent.change(line, { target: { value: text } });
  fireEvent.keyDown(line, { key: "Enter" });
}

test("a spoken request with quantity and unit auto-selects the first batch and adds the line immediately", async () => {
  const s = server({ spoken: { heard: "dolo 650 two strips", qty: 2, unit: "strip", decision: "add", candidates: [candidate()] } });
  render(<Counter />);
  await say("dolo 650 two strips");
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.deepEqual([s.added[0].batchId, s.added[0].qty, s.added[0].unit], ["batch-a", 2, "strip"]);
  const select = await screen.findByLabelText("Batch for Dolo 650") as HTMLSelectElement;
  assert.equal(select.options.length, 2);
});

test("an unsure match is offered as choices and adds nothing by itself", async () => {
  const sole = { batches: [batchA], batchChoice: "single",
    plan: plan("ready", [planLine({ batchState: "implied", batchId: "batch-a" })]) };
  const s = server({ held: [batchA], spoken: { heard: "dolu", qty: 1, unit: null, decision: "choose_product",
    candidates: [candidate({ score: 0.6, ...sole }), candidate({ productId: "crocin", brand: "Crocin 650", score: 0.55, ...sole })] } });
  render(<Counter />);
  await say("dolu");
  await screen.findByRole("group", { name: "Which medicine?" });
  assert.equal(s.added.length, 0);
  fireEvent.click(screen.getByRole("button", { name: /Dolo 650/ }));
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.equal(s.added[0].medId, "dolo");
});

test("an out-of-stock or unknown request adds nothing", async () => {
  const s = server({ spoken: { heard: "calpol", qty: 1, unit: null, decision: "out_of_stock",
    candidates: [candidate({ brand: "Calpol 650", inStock: false, batches: [], batchChoice: "none" })] } });
  render(<Counter />);
  await say("calpol");
  await screen.findByText(/Calpol 650 is not on your rack/);
  assert.equal(s.added.length, 0);
});

const heldA = { ...batchA, qty: 50 };        // 5 strips of 10
const heldB = { ...batchB, qty: 100 };       // 10 strips

test("a named batch that holds enough goes on the bill with its batch, quantity and unit, no questions", async () => {
  const s = server({ spoken: { heard: "dolo 650 five strips 1142", qty: 5, unit: "strip", decision: "add", candidates: [candidate({
    batches: [heldA, heldB], plan: plan("ready", [planLine({ qty: 5, base: 50, batchState: "unique", batchId: "batch-a", batchHeard: "1142" })]) })] } });
  render(<Counter />);
  await say("dolo 650 five strips 1142");
  await waitFor(() => assert.equal(s.added.length, 1));
  assert.deepEqual([s.added[0].batchId, s.added[0].qty, s.added[0].unit], ["batch-a", 5, "strip"]);
  assert.equal(screen.queryByRole("region", { name: /Choose batch/ }), null);
  await screen.findByText(/= 50 tabs/);                  // the conversion is shown on the row, not asked about
  assert.ok(screen.getByTitle("5 strips of 10 tablets"));
});

test("a split across two batches goes on together in one command", async () => {
  const s = server({ spoken: { heard: "dolo 650 five strips 1142 three strips 1191", qty: 5, unit: "strip", decision: "add", candidates: [candidate({
    batches: [heldA, heldB], plan: plan("ready", [
      planLine({ qty: 5, base: 50, batchState: "unique", batchId: "batch-a" }),
      planLine({ qty: 3, base: 30, batchState: "unique", batchId: "batch-b" })]) })] } });
  render(<Counter />);
  await say("dolo 650 five strips 1142 three strips 1191");
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  assert.equal(s.added.length, 0);
  assert.deepEqual((s.addedMany[0].lines as Record<string, unknown>[]).map((l) => [l.batchId, l.qty, l.unit]),
    [["batch-a", 5, "strip"], ["batch-b", 3, "strip"]]);
});

const shortSpoken = () => ({ heard: "dolo 650 ten strips 1142", qty: 10, unit: "strip", decision: "add", candidates: [candidate({
  batches: [heldA, heldB],
  plan: plan("short", [planLine({ qty: 10, base: 100, batchState: "unique", batchId: "batch-a" })], { shortBase: 50, shortBatchId: "batch-a" }) })] });

test("a batch that holds less than asked asks where the rest comes from and adds nothing yet", async () => {
  const s = server({ spoken: shortSpoken() });
  render(<Counter />);
  await say("dolo 650 ten strips 1142");
  await screen.findByRole("region", { name: /Not enough in batch for Dolo 650/ });
  assert.equal(s.added.length + s.addedMany.length, 0);
  assert.ok(screen.getByText(/holds 5 strips, you asked for 10 strips/));
  assert.ok(screen.getByText(/other 5 strips come from which batch/));
});

test("the rest is taken from the batch the pharmacist picks, and only that batch", async () => {
  const s = server({ spoken: shortSpoken() });
  render(<Counter />);
  await say("dolo 650 ten strips 1142");
  await screen.findByRole("region", { name: /Not enough in batch/ });
  fireEvent.click(screen.getByText("1191").closest("button")!);
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  assert.deepEqual((s.addedMany[0].lines as Record<string, unknown>[]).map((l) => [l.batchId, l.qty, l.unit]),
    [["batch-a", 5, "strip"], ["batch-b", 5, "strip"]]);
});

test("a short batch can be sold as far as it goes, or sold in full with a count flag - never topped up silently", async () => {
  let s = server({ spoken: shortSpoken() });
  const first = render(<Counter />);
  await say("dolo 650 ten strips 1142");
  await screen.findByRole("region", { name: /Not enough in batch/ });
  fireEvent.click(screen.getByRole("button", { name: /Sell only 5 strips/ }));
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  assert.deepEqual((s.addedMany[0].lines as Record<string, unknown>[]).map((l) => [l.batchId, l.qty]), [["batch-a", 5]]);
  first.unmount();

  s = server({ spoken: shortSpoken() });
  render(<Counter />);
  await say("dolo 650 ten strips 1142");
  await screen.findByRole("region", { name: /Not enough in batch/ });
  fireEvent.click(screen.getByRole("button", { name: /My record is short/ }));
  await waitFor(() => assert.equal(s.addedMany.length, 1));
  assert.deepEqual((s.addedMany[0].lines as Record<string, unknown>[]).map((l) => [l.batchId, l.qty]), [["batch-a", 10]]);
  await screen.findByText(/count this shelf/);
});

test("an assumed pack size is said on the line, not trusted silently", async () => {
  const s = server({ spoken: { heard: "dolo 650 five strips 1142", qty: 5, unit: "strip", decision: "add", candidates: [candidate({
    packKnown: false, batches: [heldA, heldB],
    plan: plan("ready", [planLine({ qty: 5, base: 50, batchState: "unique", batchId: "batch-a" })]) })] } });
  render(<Counter />);
  await say("dolo 650 five strips 1142");
  await waitFor(() => assert.equal(s.added.length, 1));
  await screen.findByText(/pack size not recorded, assuming 10 tabs per strip/);
});

test("a unit that cannot be converted is refused and nothing is added", async () => {
  const s = server({ spoken: { heard: "dolo 650 two boxes", qty: 2, unit: "box", decision: "add", candidates: [candidate({
    plan: plan("unit_error", [planLine({ qty: 2, saidUnit: "box", error: "no box size is recorded" })], { error: "no box size is recorded for this medicine - say strips or tablets" }) })] } });
  render(<Counter />);
  await say("dolo 650 two boxes");
  await screen.findByText(/no box size is recorded/);
  assert.equal(s.added.length + s.addedMany.length, 0);
});

test("saying the batch picks it when it is unambiguous", async () => {
  server({ batchMatch: { heard: "1142", reason: "unique", batchId: "batch-a", candidates: [batchA] } });
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  const say = await screen.findByLabelText("Say or type the batch");
  fireEvent.change(say, { target: { value: "eleven forty two" } });
  fireEvent.keyDown(say, { key: "Enter" });
  await waitFor(() => assert.equal(picked.length, 1));
  assert.equal(picked[0], "batch-a");
});

test("a batch can be said by its MRP or expiry; the words go to the matcher as said, and several fits are offered", async () => {
  const batchC = { ...batchB, batchId: "batch-c", batchNo: "XYZ9999", mrp: 4100 };
  server({ held: [batchA, batchB, batchC],
    batchMatch: { heard: "mrp 35", reason: "ambiguous", batchId: null, candidates: [batchA, batchB] } });
  const inner = globalThis.fetch;
  const heard: string[] = [];
  globalThis.fetch = (async (url: string | URL, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (body?.name === "inventory.matchSpokenBatch") heard.push(body.params.heard);
    return inner(url, init);
  }) as typeof fetch;
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never, batchC as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  const say = await screen.findByLabelText("Say or type the batch");
  assert.match(say.getAttribute("placeholder") ?? "", /MRP/);
  fireEvent.change(say, { target: { value: "mrp 35 june 2028" } });
  fireEvent.keyDown(say, { key: "Enter" });
  await screen.findByText(/More than one batch fits/);
  assert.deepEqual(heard, ["mrp 35 june 2028"]);
  assert.equal(picked.length, 0);
  assert.equal(screen.queryByText("9999"), null);
});

test("the batch in the pharmacist's hand can be one the record shows as finished, and selling it is allowed", async () => {
  const finished = { ...batchA, batchId: "batch-old", batchNo: "OLD5555", qty: 0, empty: true };
  server();
  const inner = globalThis.fetch;
  const asked: Record<string, unknown>[] = [];
  globalThis.fetch = (async (url: string | URL, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (body?.name === "inventory.getProductBatches" && body.params.includeEmpty) {
      asked.push(body.params);
      return new Response(JSON.stringify({ data: [batchA, batchB, finished] }));
    }
    return inner(url, init);
  }) as typeof fetch;
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  fireEvent.click(await screen.findByRole("button", { name: /not here/ }));
  await screen.findByText(/record shows none/);
  await screen.findByText(/the shelf will be flagged for a count/);
  assert.equal(asked.length, 1);
  fireEvent.click(screen.getByText("5555").closest("button")!);
  assert.equal(picked[0], "batch-old");
});

test("a batch with goods set aside for a customer says so, and can still be picked", async () => {
  const reserved = { ...batchA, reservedUnits: 20, reservedFor: ["Ramesh"] };
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[reserved as never, batchB as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  await screen.findByText(/set aside for Ramesh/);
  fireEvent.click(screen.getByText("1142").closest("button")!);
  assert.equal(picked[0], "batch-a");                  // a note only: nothing is refused
});

test("saying a batch that fits both narrows the list and adds nothing", async () => {
  const batchC = { ...batchB, batchId: "batch-c", batchNo: "XYZ9999" };
  server({ held: [batchA, batchB, batchC],
    batchMatch: { heard: "BEC11", reason: "ambiguous", batchId: null, candidates: [batchA, batchB] } });
  const picked: string[] = [];
  render(<BatchPicker medId="dolo" title="Dolo 650" batches={[batchA as never, batchB as never, batchC as never]} pack={10} onPick={(b) => picked.push(b.batchId)} onCancel={() => undefined} />);
  const say = await screen.findByLabelText("Say or type the batch");
  fireEvent.change(say, { target: { value: "b e c one one" } });
  fireEvent.keyDown(say, { key: "Enter" });
  await screen.findByText(/More than one batch fits/);
  assert.equal(picked.length, 0);
  assert.equal(screen.queryByText("9999"), null);
});
