import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { RequestLine } from "../src/components/RequestLine";
import type { SpokenCandidate, SpokenResult } from "../src/types";

function candidate(score: number): SpokenCandidate {
  return {
    productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", schedule: "otc",
    packSize: 10, score, stripsPerBox: 1, packKnown: true, inStock: true, batches: [], batchChoice: "none",
    plan: { state: "ready", error: null, shortBase: 0, shortBatchId: null, lines: [{
      qty: 2, unit: "strip", base: 20, saidUnit: "strip", assumedUnit: false, error: null,
      batchHeard: "", batchState: "unsaid", batchId: null, fits: [] }] },
  };
}

const result = (score: number): SpokenResult => ({ heard: "dolo 650 do strip", qty: 2, unit: "strip", decision: "add", candidates: [candidate(score)] });

/** A recogniser that hears whatever the test says, when the button is let go. */
class FakeRecognition {
  static says = "";
  static started = 0;
  lang = "";
  continuous = false;
  interimResults = false;
  maxAlternatives = 1;
  onresult: ((event: { results: unknown[] }) => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;
  start() { FakeRecognition.started += 1; }
  stop() {
    const heard = Object.assign([{ transcript: FakeRecognition.says }], { isFinal: true });
    this.onresult?.({ results: [heard] });
    this.onend?.();
  }
  abort() { /* nothing to cancel */ }
}

const commands: { name: string; payload: Record<string, unknown> }[] = [];

function setup(spoken: SpokenResult, withEngine = true) {
  (window as unknown as Record<string, unknown>).SpeechRecognition = withEngine ? FakeRecognition : undefined;
  FakeRecognition.says = "dolo 650 do strip";
  FakeRecognition.started = 0;
  commands.length = 0;
  globalThis.fetch = mock.fn(async (_url: string | URL, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (body?.name === "voice.recordOutcome") commands.push(body);
    return new Response(JSON.stringify({ data: spoken }));
  }) as typeof fetch;
  const chosen: SpokenCandidate[] = [];
  render(<RequestLine onChoose={(c) => chosen.push(c)} onMessage={() => undefined} />);
  return chosen;
}

async function talk() {
  const mic = screen.getByRole("button", { name: /Hold to talk/ });
  await act(async () => { fireEvent.pointerDown(mic); });
  await act(async () => { fireEvent.pointerUp(screen.getByRole("button", { name: /Listening/ })); });
}

test("what is said is shown as heard and understood, and nothing is added until Add", async () => {
  const chosen = setup(result(1));
  await talk();
  const preview = await screen.findByRole("group", { name: "What was understood" });
  assert.match(preview.textContent ?? "", /Heard .dolo 650 do strip./);
  assert.match(preview.textContent ?? "", /Dolo 650/);
  assert.match(preview.textContent ?? "", /2 strips/);
  assert.equal(chosen.length, 0);
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  assert.equal(chosen.length, 1);
  assert.equal(screen.queryByRole("group", { name: "What was understood" }), null);
});

test("a name that is only close needs an explicit Yes, and Enter does not take it", async () => {
  const chosen = setup(result(0.8));
  await talk();
  await screen.findByText(/Not an exact name/);
  fireEvent.keyDown(screen.getByLabelText("Say or type a request"), { key: "Enter" });
  assert.equal(chosen.length, 0);
  fireEvent.click(screen.getByRole("button", { name: "Yes, this one" }));
  assert.equal(chosen.length, 1);
});

test("words the pharmacist already confirmed are previewed as before, with a plain Add and no 'is this the one' question", async () => {
  const learned = { ...result(0.92), candidates: [{ ...candidate(0.92), learned: true }] };
  const chosen = setup(learned);
  await talk();
  await screen.findByText(/As you chose before/);
  assert.equal(screen.queryByText(/Not an exact name/), null);
  assert.equal(chosen.length, 0);                              // still previewed: nothing is added by itself
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  assert.equal(chosen.length, 1);
});

test("words a phone heard are previewed like spoken ones, with its other readings tried, and nothing is added by themselves", async () => {
  (window as unknown as Record<string, unknown>).SpeechRecognition = undefined;
  commands.length = 0;
  const asked: Record<string, unknown>[] = [];
  let delivered = false;
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    if (String(url).endsWith("/voice/next")) {
      const item = delivered ? null : { utteranceId: "utt-phone-0001", text: "ditor 5", lang: "mr-IN", alternatives: ["dolo 650"], device: "ph-1" };
      delivered = true;
      return new Response(JSON.stringify({ item }));
    }
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (body?.name === "voice.recordOutcome") commands.push(body);
    if (body?.name === "inventory.interpretSpoken") asked.push(body.params);
    return new Response(JSON.stringify({ data: result(1) }));
  }) as typeof fetch;
  const chosen: SpokenCandidate[] = [];
  render(<RequestLine onChoose={(c) => chosen.push(c)} onMessage={() => undefined} />);
  const preview = await screen.findByRole("group", { name: "What was understood" });
  assert.match(preview.textContent ?? "", /Dolo 650/);
  assert.deepEqual(asked[0], { text: "ditor 5", alternatives: ["dolo 650"] });
  assert.equal(chosen.length, 0);
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  assert.equal(chosen.length, 1);
  await waitFor(() => assert.equal(commands.length, 1));
  assert.equal((commands[0].payload as { lang: string }).lang, "mr-IN");     // the language the phone heard, for the measurements
});

test("Cancel drops what was heard and adds nothing", async () => {
  const chosen = setup(result(1));
  await talk();
  await screen.findByRole("group", { name: "What was understood" });
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  assert.equal(screen.queryByRole("group", { name: "What was understood" }), null);
  assert.equal(chosen.length, 0);
});

test("typing an exact name still goes straight on, as before", async () => {
  const chosen = setup(result(1));
  const input = screen.getByLabelText("Say or type a request");
  fireEvent.change(input, { target: { value: "dolo 650 do strip" } });
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => assert.equal(chosen.length, 1));
});

test("holding F9 talks and letting go sends", async () => {
  const chosen = setup(result(1));
  await act(async () => { fireEvent.keyDown(window, { key: "F9" }); });
  assert.equal(FakeRecognition.started, 1);
  await act(async () => { fireEvent.keyUp(window, { key: "F9" }); });
  await screen.findByRole("group", { name: "What was understood" });
  assert.equal(chosen.length, 0);
});

test("with no speech engine there is no mic and the typed line still works", async () => {
  const chosen = setup(result(1), false);
  assert.equal(screen.queryByRole("button", { name: /Hold to talk/ }), null);
  const input = screen.getByLabelText("Say or type a request");
  fireEvent.change(input, { target: { value: "dolo" } });
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => assert.equal(chosen.length, 1));
});

test("the headset button listens on the first press and sends on the second", async () => {
  let press: () => void = () => undefined;
  let removed = false;
  (window as unknown as Record<string, unknown>).RXPHARMA_VOICE = {
    onToggle: (callback: () => void) => { press = callback; return () => { removed = true; }; },
  };
  const chosen = setup(result(1));
  await act(async () => { press(); });
  assert.equal(FakeRecognition.started, 1);
  await screen.findByRole("button", { name: /Listening/ });
  await act(async () => { press(); });
  await screen.findByRole("group", { name: "What was understood" });
  assert.equal(chosen.length, 0);                          // heard, shown, waiting for Add
  cleanup();
  assert.equal(removed, true);
  delete (window as unknown as Record<string, unknown>).RXPHARMA_VOICE;
});

test("an engine that cannot work here takes the mic away without any error banner, typing stays", async () => {
  class Broken extends FakeRecognition {
    start() { setTimeout(() => { this.onerror?.({ error: "network" }); this.onend?.(); }, 0); }
  }
  const chosen = setup(result(1));
  (window as unknown as Record<string, unknown>).SpeechRecognition = Broken;
  cleanup();
  render(<RequestLine onChoose={(c) => chosen.push(c)} onMessage={() => undefined} />);
  const mic = screen.getByRole("button", { name: /Hold to talk/ });
  await act(async () => { fireEvent.pointerDown(mic); await new Promise((r) => setTimeout(r, 10)); });
  await waitFor(() => assert.equal(screen.queryByRole("button", { name: /Hold to talk/ }), null));
  assert.equal(screen.queryByRole("alert"), null);
  assert.equal(screen.queryByText(/not available in this app on this PC/), null);
  const input = screen.getByLabelText("Say or type a request");
  fireEvent.change(input, { target: { value: "dolo" } });
  fireEvent.keyDown(input, { key: "Enter" });
  await waitFor(() => assert.equal(chosen.length, 1));
});

test("what the pharmacist does with each spoken request is recorded, and typed requests are not", async () => {
  setup(result(1));
  await talk();
  await screen.findByRole("group", { name: "What was understood" });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  await waitFor(() => assert.equal(commands.length, 1));
  assert.deepEqual(
    { outcome: commands[0].payload.outcome, lang: commands[0].payload.lang, productId: commands[0].payload.productId, close: commands[0].payload.close },
    { outcome: "added", lang: "en-IN", productId: "dolo", close: false });
  assert.match(String(commands[0].payload.utteranceId), /^utt-/);
  assert.equal(typeof commands[0].payload.ms, "number");

  const input = screen.getByLabelText("Say or type a request");
  fireEvent.change(input, { target: { value: "dolo 650 do strip" } });
  fireEvent.keyDown(input, { key: "Enter" });
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(commands.length, 1);                      // typing is not measured
});

test("cancelling what was understood is recorded as a correction, with the name that was only close", async () => {
  setup(result(0.8));
  await talk();
  await screen.findByText(/Not an exact name/);
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await waitFor(() => assert.equal(commands.length, 1));
  assert.equal(commands[0].payload.outcome, "cancelled");
  assert.equal(commands[0].payload.close, true);
  assert.equal(commands[0].payload.suggestedId, "dolo");
});

test("choosing a different medicine from the choices is a correction; choosing the first is not", async () => {
  const other = { ...candidate(0.7), productId: "dolo-500", brand: "Dolo 500" };
  const choices: SpokenResult = { heard: "dolo", qty: 1, unit: null, decision: "choose_product", candidates: [candidate(0.7), other] };
  setup(choices);
  await talk();
  fireEvent.click(await screen.findByRole("button", { name: /Dolo 500/ }));
  await waitFor(() => assert.equal(commands.length, 1));
  assert.deepEqual([commands[0].payload.outcome, commands[0].payload.productId, commands[0].payload.suggestedId], ["chose_other", "dolo-500", "dolo"]);

  await talk();
  fireEvent.click(await screen.findByRole("button", { name: /Dolo 650/ }));
  await waitFor(() => assert.equal(commands.length, 2));
  assert.equal(commands[1].payload.outcome, "added");
});

test("a spoken request that matches nothing is recorded as not found; a stock-out is not", async () => {
  setup({ heard: "xyz", qty: 1, unit: null, decision: "no_match", candidates: [] });
  await talk();
  await waitFor(() => assert.equal(commands.length, 1));
  assert.equal(commands[0].payload.outcome, "not_found");
  cleanup();
  setup({ ...result(1), decision: "out_of_stock", candidates: [{ ...candidate(1), inStock: false }] });
  await talk();
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(commands.length, 0);
});

test("speaking again while an earlier request is still waiting drops the earlier one", async () => {
  setup(result(1));
  await talk();
  await screen.findByRole("group", { name: "What was understood" });
  await talk();
  await waitFor(() => assert.equal(commands.length, 1));
  assert.equal(commands[0].payload.outcome, "cancelled");
});

test("spoken medicine names use English recognition without a language selector", async () => {
  setup(result(1));
  assert.equal(screen.queryByLabelText("Spoken language"), null);
  await talk();
  fireEvent.click(await screen.findByRole("button", { name: "Add" }));
  await waitFor(() => assert.equal(commands.length, 1));
  assert.equal(commands[0].payload.lang, "en-IN");
});
