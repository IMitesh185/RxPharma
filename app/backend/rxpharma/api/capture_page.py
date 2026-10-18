"""The capture page — a phone pointed at a strip, served straight from the backend.

Deliberately one self-contained page on the backend's own origin: the phone then
needs a single address, there is no build step and no second server, and nothing
has to be relaxed in CORS. It is a measuring instrument, not a screen of the
product, so it lives here rather than in the React app.
"""
from __future__ import annotations

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>RxPharma - strip reader trial</title>
<style>
  :root{
    --ink:#12213a; --muted:#5b6b83; --line:#dde4ee; --bg:#f4f7fb; --card:#fff;
    --brand:#1f6feb; --good:#0f8a52; --warn:#b7791f; --bad:#c0392b; --r:.7rem;
  }
  *{box-sizing:border-box}
  body{margin:0;font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       color:var(--ink);background:var(--bg);padding:1rem;padding-bottom:6rem}
  h1{font-size:1.15rem;margin:0 0 .15rem}
  .sub{color:var(--muted);font-size:.85rem;margin:0 0 1rem}
  .card{background:var(--card);border:1px solid var(--line);border-radius:var(--r);
        padding:.9rem;margin-bottom:.85rem}
  label{display:block;font-size:.78rem;color:var(--muted);margin-bottom:.25rem}
  input,select,textarea{width:100%;padding:.6rem .7rem;border:1px solid var(--line);
        border-radius:.5rem;font:inherit;background:#fff;color:var(--ink)}
  button{font:inherit;border:0;border-radius:.5rem;padding:.7rem 1rem;cursor:pointer}
  .primary{background:var(--brand);color:#fff;width:100%;font-weight:600}
  .primary[disabled]{opacity:.5}
  .shoot{display:block;background:var(--brand);color:#fff;text-align:center;
         font-weight:700;font-size:1.05rem;padding:1.1rem;border-radius:var(--r)}
  .shoot input{display:none}
  .row{display:flex;gap:.5rem;flex-wrap:wrap}
  .row>*{flex:1}
  .kv{display:flex;justify-content:space-between;gap:1rem;padding:.35rem 0;
      border-bottom:1px dashed var(--line);font-size:.9rem}
  .kv:last-child{border-bottom:0}
  .kv b{font-variant-numeric:tabular-nums}
  .big{font-size:1.5rem;font-weight:700;letter-spacing:.02em;
       font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
  .muted{color:var(--muted)}
  .pill{display:inline-block;padding:.15rem .55rem;border-radius:999px;
        font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em}
  .p-good{background:#e3f5eb;color:var(--good)}
  .p-warn{background:#fdf1dc;color:var(--warn)}
  .p-bad{background:#fdeae7;color:var(--bad)}
  .chips{display:flex;gap:.4rem;flex-wrap:wrap;margin:.5rem 0}
  .chip{background:#eef2f8;color:var(--ink);border:1px solid var(--line);
        border-radius:999px;padding:.45rem .8rem;font-size:.85rem}
  .chip.on{background:var(--brand);color:#fff;border-color:var(--brand)}
  .ok{background:var(--good);color:#fff}
  .no{background:var(--bad);color:#fff}
  .bar{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);
       padding:.6rem 1rem;font-size:.8rem;color:var(--muted);display:flex;gap:1rem;
       justify-content:space-between;flex-wrap:wrap}
  .hide{display:none}
  .err{color:var(--bad);font-size:.85rem;margin-top:.5rem}
  pre{white-space:pre-wrap;word-break:break-word;font-size:.72rem;color:var(--muted);
      max-height:9rem;overflow:auto;background:#f7f9fc;padding:.5rem;border-radius:.4rem}
</style>
</head>
<body>

<h1>Strip reader trial</h1>
<p class="sub">Invoice candidates and independently judged strip readings.</p>

<section id="signin" class="card hide">
  <label for="pass">Shop passcode</label>
  <input id="pass" type="password" autocomplete="current-password" inputmode="text">
  <div style="height:.6rem"></div>
  <button class="primary" id="signinBtn">Sign in</button>
  <div class="err hide" id="signinErr"></div>
</section>

<main id="app" class="hide">

  <section class="card">
    <label for="bill">Which bill are these strips from?</label>
    <select id="bill"></select>
    <div class="row" style="margin-top:.6rem">
      <div>
        <label for="maxside">Read at</label>
        <select id="maxside">
          <option value="1280">1280 px (bill setting)</option>
          <option value="2000" selected>2000 px</option>
          <option value="2600">2600 px</option>
        </select>
      </div>
      <div>
        <label for="lighting">Light</label>
        <select id="lighting">
          <option value="">not noted</option><option value="daylight">daylight</option>
          <option value="tube">tube light</option><option value="led">LED</option><option value="dim">dim</option>
        </select>
      </div>
      <div>
        <label for="torch">Torch</label>
        <select id="torch">
          <option value="">not noted</option><option value="off">off</option>
          <option value="on">on</option><option value="polariser">on + polariser</option>
        </select>
      </div>
    </div>
  </section>

  <label class="shoot" id="shoot">
    Take a photo of a strip
    <input id="file" type="file" accept="image/*" capture="environment">
  </label>
  <p class="sub" style="margin-top:.5rem">Aim at the printed block with the batch and
  expiry. Hold still for a moment.</p>

  <section class="card hide" id="working">
    <b>Reading…</b> <span class="muted" id="elapsed">0.0s</span>
    <div class="sub" style="margin-top:.3rem">The first photo after a restart also
    loads the model.</div>
  </section>

  <section class="card hide" id="result">
    <div class="kv"><span>Batch read</span><b class="big" id="rBatch">—</b></div>
    <div class="kv"><span>Expiry read</span><b class="big" id="rExp">—</b></div>
    <div class="kv"><span>MRP / pack</span><b id="rMrp">—</b></div>
    <hr style="border:0;border-top:1px solid var(--line);margin:.6rem 0">
    <div class="kv"><span>Matched to</span><b id="rMatch">—</b></div>
    <div class="kv"><span>Verdict</span><b><span id="rVerdict" class="pill">—</span></b></div>
    <div class="kv"><span>Score / runner-up</span><b id="rScore">—</b></div>
    <div class="kv"><span>Expiry agrees with bill</span><b id="rAgree">—</b></div>
    <hr style="border:0;border-top:1px solid var(--line);margin:.6rem 0">
    <div class="kv"><span>Took</span><b id="rTime">—</b></div>
    <div class="kv"><span>Rotations / angle</span><b id="rRot">—</b></div>
    <div class="kv"><span>Image</span><b id="rImg">—</b></div>

    <div id="judge">
      <p class="sub" style="margin:.9rem 0 .3rem"><b>Is that the right strip?</b></p>
      <div class="row">
        <button class="ok" id="btnOk">Right</button>
        <button class="no" id="btnNo">Wrong</button>
      </div>
      <div id="wrong" class="hide">
        <p class="sub" style="margin:.8rem 0 .2rem">What went wrong?</p>
        <div class="chips" id="reasons"></div>
        <div class="row">
          <div><label for="tBatch">It actually says (batch)</label>
               <input id="tBatch" autocapitalize="characters"></div>
          <div><label for="tExp">Expiry</label><input id="tExp" placeholder="MM/YY"></div>
        </div>
        <div style="height:.5rem"></div>
        <button class="primary" id="btnSave">Save</button>
      </div>
    </div>
    <details style="margin-top:.8rem">
      <summary class="sub">What the OCR actually saw</summary>
      <pre id="rRaw"></pre>
    </details>
  </section>

  <section class="card" id="phoneJudge">
    <b>Phone scans to judge</b>
    <p class="sub" style="margin:.2rem 0 .5rem">Strips scanned in the phone's trial mode. Judge each against the strip itself.</p>
    <div id="phoneList" class="muted">None waiting.</div>
  </section>

  <section class="card">
    <b>Experiment report</b>
    <p class="sub" style="margin:.2rem 0 .5rem">Every way of capturing, against the bar: right batch &ge; 99%,
    nothing wrong accepted without a person, second aim on under 10%.</p>
    <button class="primary" id="reportBtn">Show report</button>
    <div id="report" style="overflow:auto;margin-top:.6rem"></div>
  </section>
</main>

<div class="bar">
  <span id="tally">No trials yet</span>
  <a href="#" id="exportLink">Export</a>
</div>

<script>
const REASONS = [
  ["glare","Glare on the foil"], ["blur","Blurred"], ["covered","Finger over it"],
  ["framing","Not in frame"], ["misread","Read it wrong"], ["other","Something else"]
];
let token = localStorage.getItem("rx.capture.token") || "";
let trialId = "", reason = "", timer = null, t0 = 0;

const $ = id => document.getElementById(id);
const show = (id, on) => $(id).classList.toggle("hide", !on);

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (token) headers["Authorization"] = "Bearer " + token;
  const res = await fetch(path, Object.assign({}, opts, { headers }));
  if (res.status === 401 || res.status === 403) { signedOut(); throw new Error("auth"); }
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function signedOut() {
  token = ""; localStorage.removeItem("rx.capture.token");
  show("signin", true); show("app", false);
}

$("signinBtn").onclick = async () => {
  const passcode = $("pass").value;
  $("signinBtn").disabled = true;
  try {
    const res = await fetch("/auth/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ passcode })
    });
    const body = await res.json();
    if (!res.ok || !body.token) throw new Error(body.message || "Wrong passcode");
    token = body.token; localStorage.setItem("rx.capture.token", token);
    $("pass").value = ""; show("signinErr", false);
    start();
  } catch (err) {
    $("signinErr").textContent = err.message; show("signinErr", true);
  } finally { $("signinBtn").disabled = false; }
};

async function start() {
  try {
    const bills = await api("/strip/bills");
    const sel = $("bill");
    sel.innerHTML = "";
    if (!bills.length) {
      sel.innerHTML = '<option value="">No read bills yet - match will be skipped</option>';
    }
    bills.forEach(b => {
      const o = document.createElement("option");
      o.value = b.fetchId;
      o.textContent = (b.invoiceNo || b.filename) + " - " + (b.distributor || "unknown")
                    + " (" + b.lineCount + " medicines)";
      sel.appendChild(o);
    });
    const saved = localStorage.getItem("rx.capture.bill");
    if (saved && [...sel.options].some(o => o.value === saved)) sel.value = saved;
    sel.onchange = () => localStorage.setItem("rx.capture.bill", sel.value);
    show("signin", false); show("app", true);
    tally(); phoneTrials();
  } catch (err) { /* signedOut already handled */ }
}

$("file").onchange = async ev => {
  const file = ev.target.files && ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  show("result", false); show("working", true);
  t0 = Date.now();
  timer = setInterval(() => { $("elapsed").textContent = ((Date.now() - t0) / 1000).toFixed(1) + "s"; }, 100);
  try {
    // Sent as a raw body rather than multipart so the backend needs no extra library.
    const qs = new URLSearchParams({
      fetchId: $("bill").value || "", maxSide: $("maxside").value,
      filename: file.name || "strip.jpg",
      capture: JSON.stringify({
        source: "pc-webcam", deviceModel: (navigator.userAgent || "").slice(0, 60),
        lighting: $("lighting").value, torch: $("torch").value, stripsPerPhoto: 1
      })
    });
    render(await api("/strip/trials/read?" + qs, {
      method: "POST", body: file,
      headers: { "Content-Type": file.type || "application/octet-stream" }
    }));
  } catch (err) {
    alert("Could not read that photo: " + err.message);
  } finally {
    clearInterval(timer); show("working", false);
  }
};

function pill(el, text, cls) {
  el.textContent = text; el.className = "pill " + cls;
}

function render(t) {
  trialId = t.trialId; reason = "";
  $("rBatch").textContent = t.batch || "—";
  $("rExp").textContent = t.exp || "—";
  $("rMrp").textContent = (t.mrp ? "₹" + (t.mrp / 100).toFixed(2) : "—") + (t.pack ? " · " + t.pack : "");
  $("rMatch").textContent = t.matchedBatch ? (t.matchedBatch + (t.matchedName ? " · " + t.matchedName : "")) : "—";
  const v = t.verdict || "no bill";
  pill($("rVerdict"), v, v === "confident" ? "p-good" : v === "ambiguous" ? "p-warn" : "p-bad");
  $("rScore").textContent = t.candidates ? t.score.toFixed(2) + " / " + t.runnerUp.toFixed(2)
                                         + " of " + t.candidates : "—";
  $("rAgree").textContent = t.expiryAgrees === "yes" ? "yes" :
                            t.expiryAgrees === "no" ? "NO - different batch?" : "unknown";
  $("rTime").textContent = (t.totalMs / 1000).toFixed(1) + "s  (ocr " + (t.ocrMs / 1000).toFixed(1) + "s)";
  $("rRot").textContent = t.rotations + " / " + t.angle + "°";
  $("rImg").textContent = t.width + "×" + t.height + " · " + Math.round(t.size / 1024) + " KB";
  $("rRaw").textContent = t.rawText || "(nothing)";
  $("tBatch").value = ""; $("tExp").value = "";
  show("wrong", false); show("result", true);
  const box = $("reasons"); box.innerHTML = "";
  REASONS.forEach(([id, text]) => {
    const b = document.createElement("button");
    b.className = "chip"; b.textContent = text;
    b.onclick = () => {
      reason = id;
      [...box.children].forEach(c => c.classList.toggle("on", c === b));
    };
    box.appendChild(b);
  });
}

$("btnOk").onclick = () => save(true);
$("btnNo").onclick = () => show("wrong", true);
$("btnSave").onclick = () => save(false);

async function save(correct) {
  if (!trialId) return;
  await api("/strip/judge", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      trialId, correct, reason: correct ? "" : reason,
      truthBatch: $("tBatch").value, truthExp: $("tExp").value
    })
  });
  show("result", false); trialId = "";
  tally();
}

async function tally() {
  try {
    const s = await api("/strip/summary");
    $("tally").textContent = s.total
      ? s.total + " photos · both fields " + s.bothFields + " · judged right "
        + s.correct + "/" + s.judged + " · median " + (s.medianMs / 1000).toFixed(1) + "s"
      : "No trials yet";
  } catch (err) { /* not signed in */ }
}

$("exportLink").onclick = e => {
  e.preventDefault();
  fetch("/strip/export", { headers: token ? { Authorization: "Bearer " + token } : {} })
    .then(r => r.blob()).then(b => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(b); a.download = "strip-trials.json"; a.click();
    });
};

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

async function phoneTrials() {
  let rows = [];
  try { rows = (await api("/strip/trials?unjudged=true&limit=40")).filter(t => t.source && t.source !== "pc-webcam"); }
  catch (err) { return; }
  const box = $("phoneList");
  box.replaceChildren();
  if (!rows.length) { box.textContent = "None waiting."; return; }
  rows.forEach(t => {
    const card = el("div", undefined, "kv");
    const how = [t.source, t.deviceModel, t.strategy && ("strategy " + t.strategy), t.torch && ("torch " + t.torch),
                 t.slot ? ("slot " + t.slot) : "", t.lighting].filter(Boolean).join(" · ");
    const left = el("span");
    left.append(el("b", (t.batch || "—") + "  " + (t.exp || "—")), el("br"), el("span", how, "muted"));
    const right = el("span");
    const ok = el("button", "Right", "ok"), no = el("button", "Wrong", "no");
    ok.onclick = async () => { await judgeRow(t.trialId, true, ""); };
    no.onclick = async () => {
      const why = prompt("What went wrong? glare / blur / covered / framing / misread / other", "misread");
      if (why === null) return;
      const truth = prompt("What does the strip actually say? (batch)", "") || "";
      await judgeRow(t.trialId, false, why.trim(), truth);
    };
    right.append(ok, document.createTextNode(" "), no);
    card.append(left, right);
    box.appendChild(card);
  });
}

async function judgeRow(id, correct, reasonText, truthBatch) {
  await api("/strip/judge", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trialId: id, correct, reason: reasonText, truthBatch: truthBatch || "" })
  });
  phoneTrials(); tally();
}

$("reportBtn").onclick = async () => {
  const body = await api("/strip/experiment");
  const box = $("report");
  box.replaceChildren();
  if (!body.groups.length) { box.textContent = "No strips with capture details yet."; return; }
  const table = el("table");
  table.style.cssText = "border-collapse:collapse;font-size:.75rem;width:100%";
  const head = ["source", "phone", "strat", "torch", "strips/photo", "light", "n", "judged", "right", "silent wrong",
                "2nd aim", "median s", "gate"];
  const hr = el("tr");
  head.forEach(h => hr.appendChild(el("th", h)));
  table.appendChild(hr);
  body.groups.forEach(g => {
    const tr = el("tr");
    [g.source, g.deviceModel, g.strategy, g.torch, g.stripsPerPhoto, g.lighting, g.strips, g.judged,
     (g.rightBatch * 100).toFixed(1) + "%", g.silentWrong, (g.secondAim * 100).toFixed(0) + "%",
     (g.medianMs / 1000).toFixed(1)].forEach(v => tr.appendChild(el("td", String(v))));
    const gate = el("td");
    gate.appendChild(el("span", g.gate, "pill " + (g.gate === "pass" ? "p-good" : g.gate === "fail" ? "p-bad" : "p-warn")));
    tr.appendChild(gate);
    table.appendChild(tr);
  });
  table.querySelectorAll("td,th").forEach(c => { c.style.cssText = "border-bottom:1px solid var(--line);padding:.25rem .35rem;text-align:left"; });
  box.appendChild(table);
};

// Try straight in: on the shop PC itself no passcode is needed at all.
api("/strip/bills").then(() => start()).catch(() => show("signin", true));
</script>
</body>
</html>
"""
