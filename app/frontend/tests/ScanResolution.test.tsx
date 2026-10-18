import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ScanResolution } from "../src/components/ScanResolution";
import type { StripReadResult } from "../src/ipc";

const result: StripReadResult = { verdict: "check", reason: "The expiry differs", medId: "dolo", medName: "Dolo 650",
  batchId: "batch-1", batchNo: "AB1234", expiryAgrees: "no", score: 1, runnerUp: 0, candidates: 1,
  read: { batch: "AB1234", exp: "03/28", mfg: "", mrp: 3050, pack: "10" } };

async function openResolution(schedule = "otc") {
  const product = { productId: "dolo", brand: "Dolo 650", molecule: "paracetamol", strength: "650mg", form: "tablet", packSize: 10, schedule };
  globalThis.fetch = mock.fn(async (_url, options) => {
    const query = JSON.parse(String(options?.body));
    const data = query.name === "inventory.getProduct" ? product
      : query.name === "inventory.getProductBatches" ? [{ batchId: "batch-1", batchNo: "AB1234", exp: "2099-04-30", qty: 20, mrp: 3050, status: "saleable" }]
      : { exact: [] };
    return new Response(JSON.stringify({ data }), { status: 200 });
  });
  const onConfirm = mock.fn(async () => {});
  const onClose = mock.fn();
  render(<ScanResolution result={result} onConfirm={onConfirm} onClose={onClose} />);
  await screen.findByRole("option", { name: /AB1234/ });
  fireEvent.change(screen.getByLabelText("Stock batch"), { target: { value: "batch-1" } });
  return { onConfirm, onClose };
}

function enterLabel(batch = "AB1234", expiry = "2099-04") {
  fireEvent.change(screen.getByLabelText("Batch on physical label"), { target: { value: batch } });
  fireEvent.change(screen.getByLabelText("Expiry on physical label"), { target: { value: expiry } });
  fireEvent.click(screen.getByRole("checkbox"));
}

test("manual resolution requires matching physical values and explicit verification", async () => {
  const { onConfirm } = await openResolution();
  const add = screen.getByRole("button", { name: "Add verified item" }) as HTMLButtonElement;
  assert.equal(add.disabled, true);
  enterLabel("ZZ9999");
  assert.equal(add.disabled, true);
  assert.match(screen.getByRole("alert").textContent || "", /does not match/);
  enterLabel();
  assert.equal(add.disabled, false);
  fireEvent.click(add);
  await waitFor(() => assert.equal(onConfirm.mock.callCount(), 1));
  const argumentsUsed = onConfirm.mock.calls[0].arguments as unknown[];
  assert.equal((argumentsUsed[1] as { batchId: string }).batchId, "batch-1");
  assert.equal((argumentsUsed[2] as { expiry: string }).expiry, "2099-04");
});

test("manual resolution of scheduled medicine requires patient and prescriber", async () => {
  await openResolution("h1");
  enterLabel();
  const add = screen.getByRole("button", { name: "Add verified item" }) as HTMLButtonElement;
  assert.equal(add.disabled, true);
  fireEvent.change(screen.getByLabelText("Patient"), { target: { value: "Test patient" } });
  fireEvent.change(screen.getByLabelText("Prescriber"), { target: { value: "Test prescriber" } });
  assert.equal(add.disabled, false);
});

test("back to scan never adds an unresolved item", async () => {
  const { onConfirm, onClose } = await openResolution();
  fireEvent.click(screen.getByRole("button", { name: "Back to scan" }));
  assert.equal(onClose.mock.callCount(), 1);
  assert.equal(onConfirm.mock.callCount(), 0);
});