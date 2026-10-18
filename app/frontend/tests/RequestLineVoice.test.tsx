import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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

function setup(spoken: SpokenResult, withEngine = true) {
  (window as unknown as Record<string, unknown>).SpeechRecognition = withEngine ? FakeRecognition : undefined;
  FakeRecognition.says = "dolo 650 do strip";
  FakeRecognition.started = 0;
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ data: spoken }))) as typeof fetch;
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

test("the spoken language can be changed and is remembered", async () => {
  setup(result(1));
  fireEvent.change(screen.getByLabelText("Spoken language"), { target: { value: "mr-IN" } });
  assert.equal(localStorage.getItem("rx.voice.lang.v1"), "mr-IN");
});
