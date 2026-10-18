/* ============================================================================
   RxPharma V2 — Stateful store: mutable state + actions + brand↔salt knowledge.
   Augments window.DB (from data.js) into a live store the screens read and
   the actions mutate. Loads after data.js + ui.js, before screens/app.
   Resolves the Correction Board trust breakers & knowledge gap.
   ========================================================================== */
(function () {
  const DB = window.DB;

  /* ---- BL-6 · Brand ↔ salt knowledge -------------------------------------- */
  const ALIASES = {
    dolo: ["dolo", "dolo 650", "p 650", "pcm", "paracip"],
    pand: ["pan-d", "pan d", "pantop-d"],
    azithral: ["azithral", "azithro"],
    mox: ["mox", "amoxil", "novamox"],
    glycomet: ["glycomet", "glyciphage"],
    amlong: ["amlong", "amlodac", "amlopres"],
    basalog: ["basalog", "glaritus"],
    cetzine: ["cetzine"],
    telma: ["telma", "telsar"],
    atorva: ["atorva", "storvas", "tonact"],
    augmentin: ["augmentin", "clavam"],
    montek: ["montek", "montair-lc"],
    thyronorm: ["thyronorm", "eltroxin"],
    ecosprin: ["ecosprin", "loprin"],
    shelcal: ["shelcal", "gemcal"],
    vicks: ["vicks", "vaporub"],
  };
  DB.medicines.forEach((m) => { m.aliases = ALIASES[m.id] || [m.name.toLowerCase()]; m.salt = (m.molecule || "").toLowerCase(); });

  // Brands NOT stocked here → the salt they belong to (for honest equivalence)
  DB.brands = {
    crocin: "paracetamol", calpol: "paracetamol", pacimol: "paracetamol", dolopar: "paracetamol",
    pan: "pantoprazole", pantop: "pantoprazole", azee: "azithromycin", azicip: "azithromycin",
    alerid: "cetirizine", okacet: "cetirizine", amlodac: "amlodipine", telsartan: "telmisartan",
    novamox: "amoxicillin", amoxil: "amoxicillin", metformin: "metformin",
    // known but not stocked at all (honest "no equivalent")
    combiflam: "ibuprofen + paracetamol", meftal: "mefenamic acid", zerodol: "aceclofenac", allegra: "fexofenadine",
  };

  /* ---- BL-7 · Coherent expiry dates (app clock = 20 Jul 2026) -------------- */
  DB.expiryLots = [
    { batch: "PD40-2409", med: "pand", exp: "08/2026", windowDays: 12, dist: "ajanta", returnable: true, credit: 360 },
    { batch: "CZ-2408", med: "cetzine", exp: "09/2026", windowDays: 34, dist: "kynoch", returnable: false, credit: 0 },
    { batch: "AX-2407", med: "mox", exp: "08/2026", windowDays: null, dist: "kynoch", returnable: true, credit: 0, uncertain: true },
  ];
  const fixExp = { "PD40-2409": "08/2026", "CZ-2408": "09/2026", "DL650-2411": "03/2027", "DL650-2312": "01/2027", "INS-2409": "11/2026", "MOX500-2503": "05/2027", "AX-2312": "05/2026" };
  DB.batches.forEach((b) => { if (fixExp[b.id]) b.exp = fixExp[b.id]; });

  // Data integrity: every batch's source invoice must resolve (no dangling provenance links)
  DB.batches.forEach((b) => {
    if (b.inv && !DB.invoice(b.inv)) {
      DB.invoices.push({ id: b.inv, dist: b.dist, date: "12 Feb 2025", status: "paid", amount: (b.qty || 1) * (b.mrp || 0), lines: [{ med: b.med, qty: b.qty || 1, batch: b.id, rate: b.mrp || 0 }] });
    }
  });

  /* ---- BL-16 · A real no-phone udhar customer ----------------------------- */
  if (!DB.byId(DB.customers, "ranga")) {
    DB.customers.push({ id: "ranga", name: "Ranga (rickshaw stand)", phone: null, udhar: 520, oldest: 22, isPatient: true, note: "no phone — remind in person" });
  }

  /* ---- BL-12 · Full recall buyer list + BL-4 withdrawal state -------------- */
  DB.recall.buyersFull = ["Sharma ji", "Verma ji", "Anjali Gupta", "Mrs. Mehta", "Iqbal Khan", "Mr. Rao", "Kavita Nair", "Deepak Shah"];
  DB.recall.withdrawn = false;
  DB.recall.consignment = null;

  /* ---- BL-2/BL-9 · Cold-chain disposition state --------------------------- */
  DB.coldChain.disposition = null; // 'held' | 'disposed'

  /* ---- BL-5 · Distributor pending credit-note lists ----------------------- */
  DB.distributors.forEach((d) => { d.pendingCNs = []; });
  DB.dist("ajanta").pendingCNs.push({ id: "CN-pre", label: "CN ₹1,150 promised, not issued", amount: 1150, status: "promised" });
  DB.claims = [];

  /* ---- BL-1/BL-11 · Live counter cart ------------------------------------- */
  DB.counter = {
    active: { id: "sale-anjali", customer: "anjali", patient: "ravi", lines: [{ med: "dolo", batch: "DL650-2411", qty: 2, price: 30.5 }] },
    parked: [
      { id: "sale-rao", customer: "rao", patient: "rao", note: "register open — can't finalise", lines: [{ med: "basalog", batch: "INS-2409", qty: 1, price: 402 }] },
      { id: "phone", customer: null, patient: null, note: "WhatsApp — verify blind", lines: [] },
    ],
  };

  /* ---- BL-10 · Float counted blank ---------------------------------------- */
  DB.float = { expected: 2000, counted: null };

  /* ---- BL-3 · Inspector produced-artifact state --------------------------- */
  DB.inspector = { produced: null };

  /* ---- Derived helpers ---------------------------------------------------- */
  DB.salesTotal = () => DB.sales.reduce((a, s) => a + s.total, 0);
  DB.salesSplit = () => { const o = { cash: 0, upi: 0, udhar: 0 }; DB.sales.forEach((s) => { o[s.method] = (o[s.method] || 0) + s.total; }); return o; };
  DB.runningOut = () => DB.batches.filter((b) => b.qty === 0 && b.status !== "expired").length + 6;

  function nowTime() { const d = new Date(); let h = d.getHours(); const m = String(d.getMinutes()).padStart(2, "0"); const ap = h >= 12 ? "PM" : "AM"; h = h % 12 || 12; return `${h}:${m} ${ap}`; }
  const inr = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

  /* ======================================================================== */
  /*  ACTIONS — every one mutates real state                                  */
  /* ======================================================================== */
  let seq = 2046;

  // BL-1 · Settle actually persists: stock ↓, sale recorded, udhar updated, cleared
  DB.settle = function (method) {
    const c = DB.counter.active;
    if (!c || !c.lines.length) return { ok: false, msg: "Nothing to settle" };
    const total = c.lines.reduce((a, l) => a + l.qty * l.price, 0);
    c.lines.forEach((l) => { const b = DB.batch(l.batch); if (b) b.qty = Math.max(0, b.qty - l.qty); }); // knot 1: stock
    const id = "S-" + (++seq);
    const scheduled = c.lines.some((l) => ["H", "H1", "X"].includes(DB.med(l.med).schedule));
    DB.sales.unshift({ id, time: nowTime(), customer: c.customer, patient: c.patient, method, scheduled, total, lines: c.lines.map((l) => ({ med: l.med, batch: l.batch, qty: l.qty, price: l.price })) }); // knots 2/3/4
    DB.kpis.salesToday += total;
    let msg = `Bill ${id} saved · stock updated`;
    if (method === "udhar" && c.customer) { const cu = DB.cust(c.customer); if (cu) { cu.udhar += total; msg += ` · ${cu.name}'s udhar now ${inr(cu.udhar)}`; } }
    else { msg += ` · ${method.toUpperCase()} ${inr(total)} taken`; }
    DB.counter.active = DB.counter.parked.length ? DB.counter.parked.shift() : { id: "sale-" + id, customer: null, patient: null, lines: [] };
    return { ok: true, msg, id };
  };

  DB.addToCounter = function (medId) {
    const b = DB.batches.filter((x) => x.med === medId && x.status === "saleable" && x.qty > 0).sort((a, z) => (a.exp > z.exp ? 1 : -1))[0];
    if (!b) return { ok: false, msg: "No saleable batch on shelf" };
    if (!DB.counter.active) DB.counter.active = { id: "sale-new", customer: null, patient: null, lines: [] };
    DB.counter.active.lines.push({ med: medId, batch: b.id, qty: 1, price: b.mrp });
    return { ok: true, msg: `${DB.med(medId).name} added to the bill` };
  };

  // BL-11 · Park opens a genuinely fresh context
  DB.parkAndNew = function () {
    if (DB.counter.active && DB.counter.active.lines.length) DB.counter.parked.push(DB.counter.active);
    DB.counter.active = { id: "sale-" + Date.now(), customer: null, patient: null, lines: [] };
    return { ok: true, msg: "New walk-in started — previous sale parked, nothing lost" };
  };

  // BL-2/BL-9 · Disposition resolves the excursion and unblocks open
  DB.dispositionCold = function (mode) {
    DB.coldChain.status = "resolved";
    DB.coldChain.disposition = mode;
    DB.coldChain.affected.forEach((a) => { const b = DB.batch(a.batch); if (b) b.status = mode === "held" ? "held" : "disposed"; });
    DB.awareness = DB.awareness.filter((a) => a.cat !== "Cold chain");
    return { ok: true, msg: mode === "held" ? "Held non-dispensable — recorded. Shop can now open." : "Disposed and recorded. Shop can now open." };
  };
  DB.openReady = () => DB.coldChain.status !== "excursion";

  // BL-4 · Recall withdrawal is batch-scoped to the recalled medicine
  DB.withdrawRecall = function () {
    DB.recall.withdrawn = true;
    DB.recall.consignment = { id: "RC-" + DB.recall.batch, med: DB.recall.med, batch: DB.recall.batch, qty: DB.recall.onHand };
    const b = DB.batch(DB.recall.batch); if (b) b.status = "withdrawn";
    return { ok: true, msg: `${DB.recall.onHand} units of ${DB.med(DB.recall.med).name} (${DB.recall.batch}) withdrawn — non-saleable` };
  };

  // BL-5 · Raising the short seeds a real credit note on the payable
  DB.raiseClaim = function () {
    if (DB.claims.find((c) => c.id === "CN-pand-short")) return { ok: true, msg: "Claim already raised" };
    DB.claims.push({ id: "CN-pand-short", dist: "ajanta", item: "Pan-D 40", qty: 2, amount: 360, status: "raised" });
    DB.dist("ajanta").pendingCNs.push({ id: "CN-pand-short", label: "Short −2 Pan-D (today's crate)", amount: 360, status: "raised", today: true });
    DB.dist("ajanta").cns += 360;
    DB.dist("ajanta").trueNet = Math.max(0, DB.dist("ajanta").trueNet - 360);
    return { ok: true, msg: "Claim raised — chase started, seeded onto Ajanta's payable" };
  };

  // BL-6 · Search resolves brand → salt → stocked equivalent (propose, never auto)
  DB.searchResolve = function (q) {
    q = (q || "").toLowerCase().trim();
    if (!q) return { exact: DB.medicines.slice(0, 6), substitute: null };
    const exact = DB.medicines.filter((m) =>
      m.name.toLowerCase().includes(q) || (m.molecule || "").toLowerCase().includes(q) ||
      (m.aliases || []).some((a) => a.includes(q) || q.includes(a)));
    if (exact.length) return { exact: exact.slice(0, 6), substitute: null };
    let saltKey = DB.brands[q];
    if (!saltKey) { const k = Object.keys(DB.brands).find((k) => q.includes(k)); if (k) saltKey = DB.brands[k]; }
    if (saltKey) {
      const first = saltKey.split(/[ +]/)[0];
      const equiv = DB.medicines.find((m) => (m.molecule || "").toLowerCase().includes(first));
      return { exact: [], substitute: { brand: q, salt: saltKey, equiv: equiv || null } };
    }
    return { exact: [], substitute: null };
  };

  // BL-3 · Inspector produces the real record (read-only)
  DB.produceArtifact = function (key) {
    if (key === "Purchase invoices") return DB.invoices.map((i) =>
      `<div class="lrow"><div class="lrow__main"><div class="lrow__title mono">${i.id}</div><div class="lrow__sub">${DB.dist(i.dist).name} · ${i.date} · ${i.lines.length} lines</div></div><div class="lrow__right"><b>${inr(i.amount)}</b></div></div>`).join("");
    if (key === "Scheduled register") { const rows = DB.sales.filter((s) => s.scheduled); return rows.length ? rows.map((s) =>
      `<div class="lrow"><div class="lrow__main"><div class="lrow__title">${DB.cust(s.customer).name}</div><div class="lrow__sub">${s.lines.map((l) => DB.med(l.med).name).join(", ")} · ${s.time}</div></div><div class="lrow__right mono">${s.id}</div></div>`).join("") : '<div class="muted" style="padding:12px">No scheduled dispenses recorded yet today.</div>'; }
    if (key === "Licence") return `<div class="lrow"><div class="lrow__main"><div class="lrow__title">${DB.store.name}</div><div class="lrow__sub">Drug Licence ${DB.store.licence} · valid · renew in ${DB.store.licenceRenewMonths} months</div></div><div class="lrow__right"><span class="pill pill--green">valid</span></div></div>`;
    if (key === "Retained Rx") return DB.sales.filter((s) => s.scheduled).map((s) =>
      `<div class="lrow"><div class="lrow__main"><div class="lrow__title">Rx for ${DB.cust(s.customer).name}</div><div class="lrow__sub">retained · producible · ties to ${s.id}</div></div><div class="lrow__right">📎</div></div>`).join("") || '<div class="muted" style="padding:12px">No scheduled Rx yet today.</div>';
    if (key === "Cold-chain proof") return `<div class="lrow"><div class="lrow__main"><div class="lrow__title">Fridge log · last 24h</div><div class="lrow__sub">${DB.coldChain.status === "resolved" ? "excursion 02:10–04:40 · dispositioned (" + DB.coldChain.disposition + ")" : "excursion open"} · trace retained</div></div></div>`;
    return '<div class="muted" style="padding:12px">Produced — record shown read-only.</div>';
  };
})();
