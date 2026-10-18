const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const electron = require("electron");

const { app, BrowserWindow } = electron;
const desktopPath = path.resolve(__dirname, "..");
const backendUrl = `http://127.0.0.1:${process.env.RXPHARMA_PORT || "8765"}`;
const prints = [];

function PreviewWindow(options) {
  const window = new BrowserWindow(options);
  window.webContents.on("console-message", (_event, _level, message) => console.error("Print renderer:", message));
  window.webContents.print = (options, callback) => { prints.push(options); callback(true, ""); };
  return window;
}
PreviewWindow.fromWebContents = BrowserWindow.fromWebContents;

app.whenReady().then(async () => {
  let owner;
  let stage = "loading built app";
  try {
    const context = { __dirname: desktopPath, console, process, setTimeout, URL, fetch: globalThis.fetch,
      require: name => name === "electron" ? { ...electron, BrowserWindow: PreviewWindow,
        app: { whenReady: () => ({ then() {} }), on() {} } } : require(name) };
    vm.runInNewContext(readFileSync(path.join(desktopPath, "main.js"), "utf8"), context);
    owner = new BrowserWindow({ show: false, webPreferences: {
      preload: path.join(desktopPath, "preload.js"), contextIsolation: true, nodeIntegration: false,
    } });
    owner.webContents.on("console-message", (_event, _level, message) => console.error("App renderer:", message));
    await owner.loadURL(backendUrl + "/app/#/settings");
    stage = "preload API connectivity";
    const connectivity = await owner.webContents.executeJavaScript(`fetch(window.RXPHARMA_API + '/query', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: 'printing.getSettings', params: {}})
    }).then(async response => ({status: response.status, data: await response.json(), bridge: typeof window.RXPHARMA_PRINTER.print}))`);
    assert.equal(connectivity.status, 200);
    assert.equal(connectivity.bridge, "function");
    assert.equal(typeof connectivity.data.data.version, "number");
    for (const mode of ["preprinted", "plain"]) {
      stage = mode + " print layout";
      const response = await fetch(backendUrl + "/printing/preview", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ settings: { pharmacy: { name: "Runtime Test Medical" } }, mode, guides: false }) });
      assert.equal(response.status, 200);
      const output = await response.json();
      assert.equal((await context.printOutput(owner, output)).status, "submitted");
    }
    assert.equal(prints.length, 2);
    assert.equal(prints[0].pageSize.height, 148000);
    assert.equal(prints[1].pageSize.height, 297000);
    assert.equal(prints.every(options => options.scaleFactor === 100), true);
    console.log("PASS: built app connects through preload; both layouts render in sandboxed Electron at actual size. Windows printing was stubbed.");
    owner.destroy();
    app.exit(0);
  } catch (error) {
    console.error("Failed stage:", stage);
    console.error(error);
    if (owner && !owner.isDestroyed()) owner.destroy();
    app.exit(1);
  }
});