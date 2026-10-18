// RxPharma desktop shell (Electron). Responsibilities are strictly:
//   1. spawn the Python/FastAPI backend (the single source of business logic),
//   2. wait until it is healthy on 127.0.0.1,
//   3. open the window and load the built React UI.
// No business logic lives here. IPC is HTTP/WebSocket on localhost only.

const { app, BrowserWindow, ipcMain, session, globalShortcut } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const http = require("http");

const BACKEND_PORT = process.env.RXPHARMA_PORT || "8765";
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;

let backend = null;
const rendererUrl = BACKEND_URL + "/app/";
const printJobs = new Set();

function requireApp(event) {
  const owner = BrowserWindow.fromWebContents(event.sender);
  if (!owner || event.senderFrame !== event.sender.mainFrame) {
    throw new Error("Printing is available only from the pharmacy window.");
  }
  const senderUrl = new URL(event.sender.getURL());
  if (senderUrl.origin !== BACKEND_URL || !["/app/", "/app/index.html"].includes(senderUrl.pathname)) throw new Error("Untrusted print request.");
  return owner;
}

async function backendJson(endpoint, body) {
  const response = await fetch(BACKEND_URL + endpoint, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || "Unable to prepare the print job.");
  return result;
}

async function printOutput(owner, output) {
  if (typeof output.html !== "string" || output.html.length > 8000000
      || !Number.isFinite(output.width) || !Number.isFinite(output.height)
      || output.width < 58 || output.width > 420 || output.height < 80 || output.height > 600) {
    throw new Error("Invalid print document.");
  }
  const printers = await owner.webContents.getPrintersAsync();
  if (output.printer && !printers.some(printer => printer.name === output.printer)) {
    throw new Error("The configured printer is unavailable. Select an installed printer in Settings.");
  }
  const printWindow = new BrowserWindow({ show: false, parent: owner, webPreferences: {
    contextIsolation: true, nodeIntegration: false, sandbox: true,
  } });
  printWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  printWindow.webContents.on("will-navigate", event => event.preventDefault());
  try {
    await printWindow.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(output.html));
    const overflow = await printWindow.webContents.executeJavaScript(`Array.from(document.querySelectorAll('.field')).some(element => element.scrollWidth > element.clientWidth + 2 || element.scrollHeight > element.clientHeight + 2)`);
    if (overflow) throw new Error("Text does not fit the selected bill layout. Review Bill Printing settings.");
    return await new Promise(resolve => {
      printWindow.webContents.print({ silent: Boolean(output.printer), deviceName: output.printer || "",
        printBackground: true, margins: { marginType: "none" }, scaleFactor: 100,
        pageSize: { width: Math.round(output.width * 1000), height: Math.round(output.height * 1000) },
      }, (success, failureReason) => {
        resolve({ status: success ? "submitted" : /cancel/i.test(failureReason || "") ? "cancelled" : "failed",
          message: success ? "Sent to printer" : failureReason || "Print cancelled" });
      });
    });
  } finally {
    if (!printWindow.isDestroyed()) printWindow.destroy();
  }
}

ipcMain.handle("rxpharma:printers", async event => {
  const owner = requireApp(event);
  return (await owner.webContents.getPrintersAsync()).map(printer => ({ name: printer.name, displayName: printer.displayName, isDefault: printer.isDefault }));
});

ipcMain.handle("rxpharma:print", async (event, jobId) => {
  const owner = requireApp(event);
  if (typeof jobId !== "string" || !/^[a-zA-Z0-9-]{1,100}$/.test(jobId)) throw new Error("Invalid print job.");
  if (printJobs.has(jobId)) throw new Error("This print job has already been submitted. Request a reprint from Bills.");
  printJobs.add(jobId);
  let output;
  try {
    output = await backendJson("/printing/output/" + encodeURIComponent(jobId));
    if (output.status !== "ready") throw new Error("Request a new reprint from Bills.");
  } catch (error) {
    printJobs.delete(jobId);
    throw error;
  }
  try { return await printOutput(owner, output); }
  catch (error) { return { status: "failed", message: error.message }; }
});

ipcMain.handle("rxpharma:test-print", async (event, settings, mode) => {
  const owner = requireApp(event);
  if (!["preprinted", "plain"].includes(mode)) throw new Error("Invalid paper mode.");
  const output = await backendJson("/printing/preview", { settings, mode, guides: false });
  return printOutput(owner, output);
});

// Where things live. Installed, the app carries its own Python and backend under the install's
// resources folder (resources/python, resources/backend, resources/frontend/dist) and keeps its
// data in the user's profile, because the install folder is not writable. From a source checkout
// the backend sits beside this folder and its virtual environment is used.
function resourceRoot() {
  return app.isPackaged ? process.resourcesPath : path.join(__dirname, "..");
}

function backendDir() {
  return path.join(resourceRoot(), "backend");
}

function dataDir() {
  return app.isPackaged ? app.getPath("userData") : backendDir();
}

function backendPython() {
  if (process.env.RXPHARMA_PYTHON) return process.env.RXPHARMA_PYTHON;
  const bundled = path.join(resourceRoot(), "python", process.platform === "win32" ? "python.exe" : path.join("bin", "python"));
  if (fs.existsSync(bundled)) return bundled;
  return process.platform === "win32"
    ? path.join(backendDir(), ".venv", "Scripts", "python.exe")
    : path.join(backendDir(), ".venv", "bin", "python");
}

// An embedded Python ignores PYTHONPATH and the working directory, so the backend folder is put
// on its path explicitly before running the API as __main__ (what `-m rxpharma.api.main` does).
const PACKAGED_BOOT = "import sys, runpy; sys.path.insert(0, sys.argv[1]); "
  + "runpy.run_module('rxpharma.api.main', run_name='__main__', alter_sys=True)";

function backendCommand() {
  return app.isPackaged
    ? { args: ["-c", PACKAGED_BOOT, backendDir()] }
    : { args: ["-m", "rxpharma.api.main"] };
}

function startBackend() {
  const data = dataDir();
  fs.mkdirSync(data, { recursive: true });
  backend = spawn(backendPython(), backendCommand().args, {
    cwd: data,
    env: {
      ...process.env,
      RXPHARMA_PORT: BACKEND_PORT,
      RXPHARMA_DB: process.env.RXPHARMA_DB || `sqlite:///${path.join(data, "rxpharma.db").replace(/\\/g, "/")}`,
      RXPHARMA_BILLS_DIR: process.env.RXPHARMA_BILLS_DIR || path.join(data, "bills_in"),
    },
    stdio: "inherit",
  });
  backend.on("exit", (code) => {
    console.log(`[backend] exited with code ${code}`);
  });
}

function waitForHealth(retries = 80) {
  return new Promise((resolve, reject) => {
    const attempt = (n) => {
      const req = http.get(BACKEND_URL + "/health", (res) => {
        res.resume();
        resolve();
      });
      req.on("error", () => {
        if (n <= 0) reject(new Error("backend did not become healthy"));
        else setTimeout(() => attempt(n - 1), 250);
      });
    };
    attempt(retries);
  });
}

// Speech input. Only the app's own page may use the microphone, and nothing else (camera, location,
// notifications, ...) is ever granted to any page.
function isAppOrigin(url) {
  try { return new URL(url).origin === BACKEND_URL; } catch { return false; }
}

function restrictPermissions(ses) {
  ses.setPermissionRequestHandler((_contents, permission, callback, details) => {
    const types = details && Array.isArray(details.mediaTypes) ? details.mediaTypes : [];
    callback(permission === "media" && types.length > 0 && types.every(type => type === "audio")
      && isAppOrigin(details.requestingUrl));
  });
  ses.setPermissionCheckHandler((_contents, permission, origin, details) =>
    permission === "media" && Boolean(details) && details.mediaType === "audio" && isAppOrigin(origin));
}

// A headset's play/pause button is a media key. It is claimed only while the pharmacy window has
// focus, so a music player elsewhere keeps its button the rest of the time. Pressing it starts
// listening and pressing again sends what was said.
const HEADSET_KEY = "MediaPlayPause";

function wireHeadsetButton(win, shortcuts) {
  const press = () => { if (!win.isDestroyed()) win.webContents.send("rxpharma:voice-toggle"); };
  const claim = () => shortcuts.register(HEADSET_KEY, press);
  const release = () => shortcuts.unregister(HEADSET_KEY);
  win.on("focus", claim);
  win.on("blur", release);
  win.on("closed", release);
  if (win.isFocused()) claim();
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 1024,
    minHeight: 700,
    title: "RxPharma",
    backgroundColor: "#f4f1ea",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  restrictPermissions(session.defaultSession);
  wireHeadsetButton(win, globalShortcut);
  await win.loadURL(rendererUrl);
}

app.whenReady().then(async () => {
  startBackend();
  try {
    await waitForHealth();
  } catch (err) {
    console.error(err);
  }
  await createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

function stopBackend() {
  if (backend && !backend.killed) backend.kill();
}

app.on("will-quit", () => globalShortcut.unregisterAll());

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});
app.on("before-quit", stopBackend);
