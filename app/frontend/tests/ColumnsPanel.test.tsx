import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ColumnsPanel } from "../src/components/ColumnsPanel";

const columns = {
  ok: true, fingerprint: "abc12345", saved: false,
  columns: [
    { index: 0, label: "Goods", attr: "", guessed: false },
    { index: 1, label: "How Many", attr: "", guessed: false },
    { index: 2, label: "Valid To", attr: "exp", guessed: true },
  ],
  sample: [["DOLO 650", "10", "04/28"]],
  kinds: [{ attr: "name", label: "Medicine" }, { attr: "qty", label: "Quantity" }, { attr: "exp", label: "Expiry" }],
};

function server(result: Record<string, unknown> = { ok: true, lines: 1, saved: true }) {
  const posted: Record<string, unknown>[] = [];
  globalThis.fetch = mock.fn(async (url: string | URL, init?: RequestInit) => {
    if (init?.method === "POST") {
      posted.push(JSON.parse(String(init.body)));
      return new Response(JSON.stringify(result));
    }
    assert.match(String(url), /\/mailbox\/columns\/fetch-1$/);
    return new Response(JSON.stringify(columns));
  }) as typeof fetch;
  return posted;
}

test("the person says what each column is and the bill is read again", async () => {
  const posted = server();
  const done = mock.fn();
  render(<ColumnsPanel fetchId="fetch-1" onDone={done} onCancel={() => {}} />);
  fireEvent.change(await screen.findByLabelText("What is Goods"), { target: { value: "name" } });
  fireEvent.change(screen.getByLabelText("What is How Many"), { target: { value: "qty" } });
  assert.ok(screen.getByText("DOLO 650"));
  assert.ok(screen.getAllByText(/guessed/).length >= 2);           // the help line and the marked column
  fireEvent.click(screen.getByRole("button", { name: /Save for bills like this/ }));
  await waitFor(() => assert.equal(done.mock.callCount(), 1));
  assert.deepEqual(posted[0], { headers: { Goods: "name", "How Many": "qty", "Valid To": "exp" }, save: true });
});

test("reading only this bill does not ask to remember the columns", async () => {
  const posted = server();
  render(<ColumnsPanel fetchId="fetch-1" onDone={() => {}} onCancel={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: "Read this bill only" }));
  await waitFor(() => assert.equal(posted.length, 1));
  assert.equal(posted[0].save, false);
});

test("a refusal is shown and the panel stays open", async () => {
  server({ ok: false, reason: "not_read", message: "Choose the medicine and quantity columns at least." });
  const done = mock.fn();
  render(<ColumnsPanel fetchId="fetch-1" onDone={done} onCancel={() => {}} />);
  fireEvent.click(await screen.findByRole("button", { name: /Save for bills like this/ }));
  assert.match((await screen.findByRole("alert")).textContent ?? "", /medicine and quantity/);
  assert.equal(done.mock.callCount(), 0);
});

test("a PDF has no columns to check and says so", async () => {
  globalThis.fetch = mock.fn(async () => new Response(JSON.stringify({ ok: false, reason: "not_a_table" }))) as typeof fetch;
  render(<ColumnsPanel fetchId="fetch-1" onDone={() => {}} onCancel={() => {}} />);
  assert.ok(await screen.findByText(/no columns to check/));
});
