// Assembles everything the installer carries, so the pharmacist never installs Python or anything else (plan D16).
//
//   build/stage/python        an embeddable Python with the backend's packages already installed
//   build/stage/backend       the backend's source, without tests, databases or the shop's data
//   build/stage/frontend/dist the built UI
//
// electron-builder copies build/stage into the app's resources folder, which is where main.js looks for them
// (resources/python, resources/backend, resources/frontend/dist). Run `npm run stage` to assemble, `npm run dist` to
// assemble and build the installer.
//
//   node scripts/stage.cjs [--arch amd64|win32] [--keep-python]
"use strict";

const { createHash } = require("node:crypto");
const fs = require("node:fs");
const https = require("node:https");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const PYTHON_VERSION = "3.12.8";

// SHA-256 of the python.org embeddable packages, recorded from https://www.python.org/ftp/python/ over HTTPS on 2026-10-18.
// Compare with the release page before changing the version, and update both together.
const PYTHON_SHA256 = {
  "3.12.8": {
    amd64: "8D3F33BE9EB810F23C102F08475AF2854E50484B8E4E06275E937BE61CE3D2FB",
    win32: "611F13D1D5FC3A32E6DABFCBA580EE565940ECEDAF2CF64A7D6221E8C21C991F",
  },
};

const GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py";

const root = path.resolve(__dirname, "..");
const appRoot = path.resolve(root, "..");
const stage = path.join(root, "build", "stage");
const cache = path.join(root, "build", "cache");

// What never goes into the installer: tests, the shop's data, secrets and caches.
const BACKEND_SKIP_DIRS = new Set([".venv", "tests", "__pycache__", ".pytest_cache", "bills_in", "scans_in", "msg_out",
  "print_out", "prescriptions_in", "db-backup", "tls", "mats_in"]);
const BACKEND_SKIP_FILES = [/\.(db|db-wal|db-shm|db-journal|sqlite)$/i, /^smoke\./i, /^_migrate/i, /\.pyc$/i];

function keepBackendPath(source) {
  const name = path.basename(source);
  if (BACKEND_SKIP_DIRS.has(name)) return false;
  return !BACKEND_SKIP_FILES.some((pattern) => pattern.test(name));
}

// The packages the shop runs on. pytest is a development tool and stays out, and so does anything optional
// (requirements-ocr.txt is never read here).
function runtimeRequirements(text) {
  return text.split(/\r?\n/).map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#") && !/^pytest\b/i.test(line));
}

// An embeddable Python ignores PYTHONPATH and does not look in site-packages until its ._pth file says so.
function patchPth(text) {
  const lines = text.split(/\r?\n/).filter((line) => line.trim() !== "");
  const out = lines.map((line) => (/^#\s*import site/.test(line) ? "import site" : line));
  if (!out.some((line) => line.trim() === "Lib\\site-packages")) out.splice(out.findIndex((l) => l.startsWith("python")) + 1, 0, "Lib\\site-packages");
  if (!out.includes("import site")) out.push("import site");
  return out.join("\n") + "\n";
}

function sha256(file) {
  return createHash("sha256").update(fs.readFileSync(file)).digest("hex").toUpperCase();
}

function download(url, to) {
  return new Promise((resolve, reject) => {
    const get = (target, hops) => https.get(target, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && hops < 5) { res.resume(); return get(new URL(res.headers.location, target).href, hops + 1); }
      if (res.statusCode !== 200) { res.resume(); return reject(new Error(`${url}: HTTP ${res.statusCode}`)); }
      const out = fs.createWriteStream(to);
      res.pipe(out);
      out.on("finish", () => out.close(resolve));
      out.on("error", reject);
    }).on("error", reject);
    get(url, 0);
  });
}

function run(command, args, options = {}) {
  const result = spawnSync(command, args, { stdio: "inherit", ...options });
  if (result.status !== 0) throw new Error(`${command} ${args.join(" ")} failed (${result.status ?? result.error})`);
}

async function stagePython(arch, keep) {
  const target = path.join(stage, "python");
  if (keep && fs.existsSync(path.join(target, "python.exe"))) { console.log("keeping the Python already staged"); return; }
  const expected = (PYTHON_SHA256[PYTHON_VERSION] || {})[arch];
  if (!expected) throw new Error(`no pinned checksum for Python ${PYTHON_VERSION} ${arch}`);
  fs.mkdirSync(cache, { recursive: true });
  const zip = path.join(cache, `python-${PYTHON_VERSION}-embed-${arch}.zip`);
  if (!fs.existsSync(zip) || sha256(zip) !== expected) {
    console.log(`downloading Python ${PYTHON_VERSION} (${arch})`);
    await download(`https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-embed-${arch}.zip`, zip);
  }
  if (sha256(zip) !== expected) throw new Error("the downloaded Python does not match its pinned checksum; refusing to use it");
  fs.rmSync(target, { recursive: true, force: true });
  fs.mkdirSync(target, { recursive: true });
  run("tar", ["-xf", zip, "-C", target]);                       // Windows 10 and newer ship bsdtar, which reads zip
  const pth = fs.readdirSync(target).find((name) => /^python\d+\._pth$/.test(name));
  if (!pth) throw new Error("the embeddable Python has no ._pth file");
  fs.writeFileSync(path.join(target, pth), patchPth(fs.readFileSync(path.join(target, pth), "utf8")));
  const python = path.join(target, "python.exe");
  const getPip = path.join(cache, "get-pip.py");
  await download(GET_PIP_URL, getPip);
  run(python, [getPip, "--no-warn-script-location", "--disable-pip-version-check"]);
  const wanted = runtimeRequirements(fs.readFileSync(path.join(appRoot, "backend", "requirements.txt"), "utf8"));
  const list = path.join(cache, "runtime-requirements.txt");
  fs.writeFileSync(list, wanted.join("\n") + "\n");
  run(python, ["-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check", "-r", list]);
  // pip and its tools are only needed to install; the pharmacist's copy does not carry them
  for (const name of ["pip", "setuptools", "wheel"]) {
    for (const hit of fs.readdirSync(path.join(target, "Lib", "site-packages")).filter((f) => f === name || f.startsWith(name + "-"))) {
      fs.rmSync(path.join(target, "Lib", "site-packages", hit), { recursive: true, force: true });
    }
  }
  fs.rmSync(path.join(target, "Scripts"), { recursive: true, force: true });
}

function stageBackend() {
  const target = path.join(stage, "backend");
  fs.rmSync(target, { recursive: true, force: true });
  fs.cpSync(path.join(appRoot, "backend"), target, { recursive: true, filter: keepBackendPath });
}

function stageFrontend() {
  const dist = path.join(appRoot, "frontend", "dist");
  if (!fs.existsSync(path.join(dist, "index.html"))) {
    run(process.platform === "win32" ? "npm.cmd" : "npm", ["run", "build"], { cwd: path.join(appRoot, "frontend"), shell: process.platform === "win32" });
  }
  const target = path.join(stage, "frontend", "dist");
  fs.rmSync(path.join(stage, "frontend"), { recursive: true, force: true });
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.cpSync(dist, target, { recursive: true });
}

async function main(argv) {
  const arch = argv.includes("--arch") ? argv[argv.indexOf("--arch") + 1] : "amd64";
  const keep = argv.includes("--keep-python");
  fs.mkdirSync(stage, { recursive: true });
  await stagePython(arch, keep);
  stageBackend();
  stageFrontend();
  fs.writeFileSync(path.join(stage, "STAGED.txt"), `Python ${PYTHON_VERSION} ${arch}\n${new Date().toISOString()}\n`);
  console.log(`staged in ${stage}`);
}

module.exports = { PYTHON_SHA256, keepBackendPath, runtimeRequirements, patchPth };

if (require.main === module) {
  main(process.argv.slice(2)).catch((error) => { console.error(error.message); process.exit(1); });
}
