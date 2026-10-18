const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const { PYTHON_SHA256, keepBackendPath, runtimeRequirements, patchPth } = require("../scripts/stage.cjs");
const pkg = JSON.parse(fs.readFileSync(path.join(desktop, "package.json"), "utf8"));

test("the installer carries Python, the backend and the UI where the app looks for them", () => {
  const [resource] = pkg.build.extraResources;
  assert.equal(resource.from, "build/stage");
  assert.equal(resource.to, ".");                                  // build/stage/{python,backend,frontend/dist} -> resources/...
  const main = fs.readFileSync(path.join(desktop, "main.js"), "utf8");
  assert.match(main, /resourceRoot\(\), "python"/);                // main.js looks for resources/python ...
  assert.match(main, /path\.join\(resourceRoot\(\), "backend"\)/);  // ... and resources/backend
  const api = fs.readFileSync(path.join(desktop, "..", "backend", "rxpharma", "api", "__init__.py"), "utf8");
  assert.match(api, /parents\[3\] \/ "frontend" \/ "dist"/);       // ... and the backend serves resources/frontend/dist
});

test("the installer needs no administrator and no installed Python, and leaves the shop's data on uninstall", () => {
  assert.equal(pkg.build.nsis.perMachine, false);
  assert.equal(pkg.build.nsis.deleteAppDataOnUninstall, false);
  assert.equal(pkg.build.nsis.oneClick, false);                    // the pharmacist can see where it goes
  assert.deepEqual(pkg.build.win.target[0].arch, ["x64"]);
  assert.deepEqual(pkg.build.files, ["main.js", "preload.js", "package.json"]);   // only the shell is packed; no source, tests or data
});

test("the pinned Python checksums are SHA-256 values for the version the script downloads", () => {
  const script = fs.readFileSync(path.join(desktop, "scripts", "stage.cjs"), "utf8");
  const version = script.match(/PYTHON_VERSION = "([\d.]+)"/)[1];
  for (const arch of ["amd64", "win32"]) assert.match(PYTHON_SHA256[version][arch], /^[0-9A-F]{64}$/);
});

test("the shop's data, secrets, tests and caches never go into the installer", () => {
  for (const kept of ["rxpharma", "api", "main.py", "requirements.txt", "pyproject.toml", "contexts", "SECURITY.md"]) {
    assert.equal(keepBackendPath(path.join("backend", kept)), true, kept);
  }
  for (const dropped of ["rxpharma.db", "rxpharma.db-wal", "rxpharma.db-shm", "smoke.db", ".venv", "tests", "__pycache__", "bills_in",
    "scans_in", "msg_out", "print_out", "prescriptions_in", "db-backup", "tls", "x.pyc", "_migrate_bill_date.py", ".pytest_cache"]) {
    assert.equal(keepBackendPath(path.join("backend", dropped)), false, dropped);
  }
});

test("only what the shop runs on is installed: no test tools and no optional OCR", () => {
  const wanted = runtimeRequirements("# comment\nfastapi>=0.115\n\npytest>=8.0\nPillow>=10.0\n");
  assert.deepEqual(wanted, ["fastapi>=0.115", "Pillow>=10.0"]);
  const real = runtimeRequirements(fs.readFileSync(path.join(desktop, "..", "backend", "requirements.txt"), "utf8"));
  assert.ok(real.length > 5);
  assert.equal(real.some((line) => /pytest|rapidocr|onnx/i.test(line)), false);
});

test("an embeddable Python is told to look in site-packages, and that is done once", () => {
  const original = "python312.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n";
  const patched = patchPth(original);
  assert.match(patched, /^python312\.zip\nLib\\site-packages\n\.\n/m);
  assert.match(patched, /^import site$/m);
  assert.doesNotMatch(patched, /^#import site/m);
  assert.equal(patchPth(patched), patched);                          // running it again changes nothing
});
