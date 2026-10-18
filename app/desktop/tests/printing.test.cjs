const assert = require("node:assert/strict");
const { test } = require("node:test");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function bridge({ printer = "Receipt printer", cancelled = false, overflow = false } = {}) {
  const handlers = new Map();
  const printed = [];
  const windows = [];
  const mainFrame = {};
  const desktopPath = path.resolve(__dirname, "..");
  const sender = { mainFrame, getURL: () => `http://127.0.0.1:${process.env.RXPHARMA_PORT || "8765"}/app/#/bills` };
  const owner = { webContents: { getPrintersAsync: async () => [{ name: "Receipt printer" }] } };
  class BrowserWindow {
    static fromWebContents(contents) { return contents === sender ? owner : null; }
    constructor(options) {
      this.options = options;
      this.destroyed = false;
      this.webContents = {
        setWindowOpenHandler() {}, on() {}, executeJavaScript: async () => overflow,
        print: (options, callback) => { printed.push(options); callback(!cancelled, cancelled ? "cancelled" : ""); },
      };
      windows.push(this);
    }
    async loadURL(url) { this.url = url; }
    isDestroyed() { return this.destroyed; }
    destroy() { this.destroyed = true; }
  }
  const electron = { BrowserWindow, ipcMain: { handle: (name, handler) => handlers.set(name, handler) },
    app: { whenReady: () => ({ then() {} }), on() {} } };
  const context = {
    require: name => name === "electron" ? electron : require(name),
    __dirname: desktopPath, process, console, setTimeout, URL,
    fetch: async () => ({ ok: true, json: async () => ({ status: "ready", html: "<!doctype html><p>Saved bill</p>", width: 210, height: 148, printer }) }),
  };
  vm.runInNewContext(readFileSync(path.join(desktopPath, "main.js"), "utf8"), context);
  return { print: jobId => handlers.get("rxpharma:print")({ sender, senderFrame: mainFrame }, jobId),
    handlers, sender, printed, windows };
}

test("printing uses exact millimetre dimensions and blocks concurrent duplicate jobs", async () => {
  const harness = bridge();
  const pending = harness.print("bill-job-1");
  await assert.rejects(harness.print("bill-job-1"), /already been submitted/);
  assert.equal((await pending).status, "submitted");
  assert.equal(harness.printed.length, 1);
  const options = harness.printed[0];
  assert.equal(options.pageSize.width, 210000);
  assert.equal(options.pageSize.height, 148000);
  assert.equal(options.scaleFactor, 100);
  assert.equal(options.margins.marginType, "none");
  assert.equal(options.silent, true);
  assert.equal(harness.windows[0].destroyed, true);
});

test("cancelled dialog is not reported as printed and the temporary window is destroyed", async () => {
  const harness = bridge({ printer: "", cancelled: true });
  assert.equal((await harness.print("cancel-job")).status, "cancelled");
  assert.equal(harness.printed[0].silent, false);
  assert.equal(harness.windows[0].destroyed, true);
});

test("unavailable printers and overflowing fields never reach Windows printing", async () => {
  const missing = bridge({ printer: "Disconnected printer" });
  assert.equal((await missing.print("missing-job")).status, "failed");
  assert.equal(missing.printed.length, 0);
  const clipped = bridge({ overflow: true });
  assert.equal((await clipped.print("clipped-job")).status, "failed");
  assert.equal(clipped.printed.length, 0);
  assert.equal(clipped.windows[0].destroyed, true);
});

test("printing rejects an embedded frame and invalid job IDs", async () => {
  const harness = bridge();
  await assert.rejects(harness.handlers.get("rxpharma:print")({ sender: harness.sender, senderFrame: {} }, "job"), /pharmacy window/);
  await assert.rejects(harness.print("../not-a-job"), /Invalid print job/);
  harness.sender.getURL = () => "http://127.0.0.1:8765/capture";
  await assert.rejects(harness.print("other-page-job"), /Untrusted print request/);
  assert.equal(harness.printed.length, 0);
});