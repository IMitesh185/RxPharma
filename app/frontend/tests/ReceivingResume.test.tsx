import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MailImport } from "../src/screens/MailImport";

function receivingServer(verified = false) {
  const line = { lineId: "line-1", medId: "dolo", medName: "Dolo 650", orderedQty: 2, receivedQty: verified ? 2 : 0,
    batchNo: "AB1234", exp: "2028-04-30", mrp: 3050, rate: 2000, verified, matchedBrand: "Dolo 650", confidence: 1,
    batches: verified ? [{ batchNo: "AB1234", exp: "2028-04-30", mrp: 3050, receivedQty: 2 }] : [] };
  const receipt = { receiptId: "receipt-1", invoiceId: "invoice-1", status: "verifying", discrepancies: [],
    invoice: { invoiceId: "invoice-1", invoiceNo: "INV-1", distributor: "Test supplier", date: "2026-09-09", amount: 4000, status: "verifying", source: "mail", lines: [line] } };
  const commands: { name: string; payload: Record<string, unknown> }[] = [];
  const receiptRequests: string[] = [];
  globalThis.fetch = mock.fn(async (url, options) => {
    const body = JSON.parse(String(options?.body));
    if (String(url).endsWith("/command")) {
      commands.push(body);
      if (body.name === "receiving.verifyLine") {
        line.batches = body.payload.batches;
        Object.assign(line, { verified: true, receivedQty: line.batches[0].receivedQty,
          batchNo: line.batches[0].batchNo, exp: line.batches[0].exp });
      }
      if (body.name === "receiving.acceptGoods") receipt.status = "accepted";
      return new Response(JSON.stringify({ ok: true, result: { batches: [{ batchId: "new-batch" }] } }));
    }
    let data: unknown;
    if (body.name === "mailbox.getStatus") data = { configured: true, encrypted: true, address: "test@example.com", lastError: "", lastFetchAt: "" };
    else if (body.name === "mailbox.getInbound") data = [];
    else if (body.name === "distributor.getMaster") data = [{ name: "Test supplier", email: "bills@example.com" }];
    else if (body.name === "receiving.getOpenReceipts") data = receipt.status === "accepted" ? [] : [{
      receiptId: receipt.receiptId, invoiceId: receipt.invoiceId, status: receipt.status, invoiceNo: "INV-1",
      distributor: "Test supplier", date: "2026-09-09", lineCount: 1, checkedCount: line.verified ? 1 : 0,
    }];
    else if (body.name === "receiving.getReceipt") { receiptRequests.push(body.params.id); data = receipt; }
    else throw new Error("Unexpected query " + body.name);
    return new Response(JSON.stringify({ data }));
  });
  return { commands, receiptRequests };
}

test("a saved receipt can close, reload, resume and finish without importing again", async () => {
  const server = receivingServer();
  const first = render(<MailImport />);
  fireEvent.click(await screen.findByRole("button", { name: "Resume" }));
  fireEvent.click(await screen.findByRole("button", { name: "Change or report issue for Dolo 650" }));
  const quantity = await screen.findByLabelText("Dolo 650 quantity 1");
  fireEvent.change(quantity, { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Save", exact: true }));
  await screen.findByText("Checked Dolo 650.");
  fireEvent.click(screen.getByRole("button", { name: "Close", exact: true }));
  await screen.findByText("1 / 1");
  first.unmount();
  render(<MailImport />);
  fireEvent.click(await screen.findByRole("button", { name: "Resume" }));
  fireEvent.click(await screen.findByRole("button", { name: "Change or report issue for Dolo 650" }));
  const restored = await screen.findByLabelText("Dolo 650 quantity 1") as HTMLInputElement;
  assert.equal(restored.value, "3");
  fireEvent.click(screen.getByRole("button", { name: "Add to stock" }));
  await waitFor(() => assert.equal(screen.queryByRole("button", { name: "Resume" }), null));
  assert.deepEqual(server.receiptRequests, ["receipt-1", "receipt-1", "receipt-1"]);
  assert.equal(server.commands.filter((command) => command.name === "receiving.acceptGoods").length, 1);
  assert.equal(server.commands.some((command) => command.name === "receiving.importInvoice"), false);
});

test("edits to a confirmed line block acceptance and warn before close or Escape", async () => {
  const server = receivingServer(true);
  const previousConfirm = window.confirm;
  const confirm = mock.fn(() => false);
  window.confirm = confirm;
  try {
    render(<MailImport />);
    fireEvent.click(await screen.findByRole("button", { name: "Resume" }));
    fireEvent.click(await screen.findByRole("button", { name: "Change or report issue for Dolo 650" }));
    const quantity = await screen.findByLabelText("Dolo 650 quantity 1");
    const accept = screen.getByRole("button", { name: "Add to stock" }) as HTMLButtonElement;
    assert.equal(accept.disabled, false);
    fireEvent.change(quantity, { target: { value: "4" } });
    assert.equal(accept.disabled, true);
    fireEvent.click(screen.getByRole("button", { name: "Close", exact: true }));
    assert.equal(confirm.mock.callCount(), 1);
    fireEvent.keyDown(window, { key: "Escape" });
    assert.equal(confirm.mock.callCount(), 2);
    assert.ok(screen.getByRole("dialog"));
    assert.equal(server.commands.length, 0);
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Re-check", exact: true }));
    await screen.findByText("Checked Dolo 650.");
    assert.equal(accept.disabled, false);
  } finally { window.confirm = previousConfirm; }
});