const assert = require("node:assert/strict");
const { test } = require("node:test");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const desktopPath = path.resolve(__dirname, "..");

function shell() {
  const electron = {
    BrowserWindow: class {},
    ipcMain: { handle() {} },
    app: { isPackaged: false, getPath: () => "", whenReady: () => ({ then() {} }), on() {} },
  };
  const context = { require: name => name === "electron" ? electron : require(name), __dirname: desktopPath,
    process: { ...process, env: {}, platform: "win32" }, console, setTimeout, URL };
  vm.runInNewContext(readFileSync(path.join(desktopPath, "main.js"), "utf8"), context);
  return context;
}

const APP = "http://127.0.0.1:8765";

function fakeSession() {
  const session = {};
  session.setPermissionRequestHandler = handler => { session.request = handler; };
  session.setPermissionCheckHandler = handler => { session.check = handler; };
  return session;
}

const ask = (session, permission, details) => {
  let answer;
  session.request({}, permission, value => { answer = value; }, details);
  return answer;
};

test("the pharmacy page may use the microphone, and only the microphone", () => {
  const { restrictPermissions } = shell();
  const session = fakeSession();
  restrictPermissions(session);
  assert.equal(ask(session, "media", { mediaTypes: ["audio"], requestingUrl: APP + "/app/" }), true);
  assert.equal(ask(session, "media", { mediaTypes: ["video"], requestingUrl: APP + "/app/" }), false);
  assert.equal(ask(session, "media", { mediaTypes: ["audio", "video"], requestingUrl: APP + "/app/" }), false);
  assert.equal(ask(session, "media", { mediaTypes: [], requestingUrl: APP + "/app/" }), false);
  assert.equal(ask(session, "geolocation", { requestingUrl: APP + "/app/" }), false);
  assert.equal(ask(session, "notifications", { requestingUrl: APP + "/app/" }), false);
});

test("a page from anywhere else never gets the microphone", () => {
  const { restrictPermissions } = shell();
  const session = fakeSession();
  restrictPermissions(session);
  assert.equal(ask(session, "media", { mediaTypes: ["audio"], requestingUrl: "https://example.com/" }), false);
  assert.equal(ask(session, "media", { mediaTypes: ["audio"], requestingUrl: "http://127.0.0.1:9999/app/" }), false);
  assert.equal(ask(session, "media", { mediaTypes: ["audio"], requestingUrl: "not a url" }), false);
});

test("the permission check agrees with the request", () => {
  const { restrictPermissions } = shell();
  const session = fakeSession();
  restrictPermissions(session);
  assert.equal(session.check({}, "media", APP, { mediaType: "audio" }), true);
  assert.equal(session.check({}, "media", APP, { mediaType: "video" }), false);
  assert.equal(session.check({}, "media", APP, undefined), false);
  assert.equal(session.check({}, "media", "https://example.com", { mediaType: "audio" }), false);
  assert.equal(session.check({}, "clipboard-read", APP, { mediaType: "audio" }), false);
});

function fakeWindow({ focused = false } = {}) {
  const handlers = {};
  const sent = [];
  return {
    handlers, sent, destroyed: false,
    on(event, handler) { handlers[event] = handler; },
    isFocused: () => focused,
    isDestroyed() { return this.destroyed; },
    webContents: { send: (channel) => sent.push(channel) },
  };
}

function fakeShortcuts() {
  const held = new Map();
  return { held, register: (key, handler) => { held.set(key, handler); return true; }, unregister: key => { held.delete(key); } };
}

test("the headset button is claimed only while the pharmacy window has focus", () => {
  const { wireHeadsetButton } = shell();
  const win = fakeWindow();
  const shortcuts = fakeShortcuts();
  wireHeadsetButton(win, shortcuts);
  assert.equal(shortcuts.held.size, 0);                       // another program has the button until we are in front
  win.handlers.focus();
  assert.ok(shortcuts.held.has("MediaPlayPause"));
  win.handlers.blur();
  assert.equal(shortcuts.held.size, 0);
  win.handlers.focus();
  win.handlers.closed();
  assert.equal(shortcuts.held.size, 0);
});

test("pressing the headset button tells the page, and a window that is already focused claims it at once", () => {
  const { wireHeadsetButton } = shell();
  const win = fakeWindow({ focused: true });
  const shortcuts = fakeShortcuts();
  wireHeadsetButton(win, shortcuts);
  shortcuts.held.get("MediaPlayPause")();
  assert.deepEqual(win.sent, ["rxpharma:voice-toggle"]);
  win.destroyed = true;
  shortcuts.held.get("MediaPlayPause")();                      // a button pressed as the window closes does nothing
  assert.equal(win.sent.length, 1);
});
