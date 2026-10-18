const assert = require("node:assert/strict");
const { test } = require("node:test");
const { mkdtempSync, mkdirSync, writeFileSync, readFileSync } = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const vm = require("node:vm");

const desktopPath = path.resolve(__dirname, "..");

// Loads main.js with Electron faked, so where it looks for Python and where it keeps data can be checked.
function shell({ packaged = false, resources = "", userData = "", env = {} } = {}) {
  const spawned = [];
  const electron = {
    BrowserWindow: class {},
    ipcMain: { handle() {} },
    app: { isPackaged: packaged, getPath: () => userData, whenReady: () => ({ then() {} }), on() {} },
  };
  const fakeProcess = { ...process, env, platform: "win32", resourcesPath: resources };
  const context = {
    require: name => name === "electron" ? electron
      : name === "child_process" ? { spawn: (...call) => { spawned.push(call); return { on() {}, killed: false }; } }
      : require(name),
    __dirname: desktopPath, process: fakeProcess, console, setTimeout, URL,
  };
  vm.runInNewContext(readFileSync(path.join(desktopPath, "main.js"), "utf8"), context);
  return { context, spawned };
}

function installFolder(withPython) {
  const root = mkdtempSync(path.join(os.tmpdir(), "rxpharma-install-"));
  if (withPython) {
    mkdirSync(path.join(root, "python"), { recursive: true });
    writeFileSync(path.join(root, "python", "python.exe"), "");
  }
  return root;
}

test("from a source checkout the backend's virtual environment is used", () => {
  const { context } = shell();
  assert.equal(context.backendPython(), path.join(desktopPath, "..", "backend", ".venv", "Scripts", "python.exe"));
  assert.equal(context.backendDir(), path.join(desktopPath, "..", "backend"));
});

test("an installed app uses the Python it ships with, and nothing the pharmacist installed", () => {
  const resources = installFolder(true);
  const { context } = shell({ packaged: true, resources, userData: path.join(resources, "profile") });
  assert.equal(context.backendPython(), path.join(resources, "python", "python.exe"));
  assert.equal(context.backendDir(), path.join(resources, "backend"));
});

test("an installed app runs the API with the backend folder put on the path explicitly", () => {
  const resources = installFolder(true);
  const { context } = shell({ packaged: true, resources, userData: path.join(resources, "profile") });
  const { args } = context.backendCommand();
  assert.equal(args[0], "-c");
  assert.match(args[1], /sys\.path\.insert\(0, sys\.argv\[1\]\).*rxpharma\.api\.main/);
  assert.equal(args[2], path.join(resources, "backend"));
});

test("an installed app keeps its data in the user's profile, not in the install folder", () => {
  const resources = installFolder(true);
  const profile = path.join(resources, "profile");
  const { context, spawned } = shell({ packaged: true, resources, userData: profile });
  context.startBackend();
  const [python, , options] = spawned[0];
  assert.equal(python, path.join(resources, "python", "python.exe"));
  assert.equal(options.cwd, profile);
  assert.ok(options.env.RXPHARMA_DB.startsWith("sqlite:///") && options.env.RXPHARMA_DB.includes("profile"));
  assert.equal(options.env.RXPHARMA_BILLS_DIR, path.join(profile, "bills_in"));
});

test("a machine without the bundled Python falls back to the checkout's environment, and an override wins", () => {
  const empty = installFolder(false);
  const { context } = shell({ packaged: true, resources: empty, userData: empty });
  assert.ok(context.backendPython().endsWith(path.join(".venv", "Scripts", "python.exe")));
  const { context: forced } = shell({ env: { RXPHARMA_PYTHON: "C:\\custom\\python.exe" } });
  assert.equal(forced.backendPython(), "C:\\custom\\python.exe");
});
