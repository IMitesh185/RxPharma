/* ============================================================================
   RxPharma — Dummy Data (frontend only, no backend)
   Believable, interlinked sample data for a mid-size Indian retail pharmacy.
   ========================================================================== */
window.DB = (function () {
  const store = {
    name: "Sunrise Medical & General Stores",
    licence: "DL-20B / 21B",
    licenceRenewMonths: 4,
    user: { name: "Priya", role: "owner" },
    assistant: { name: "Ramesh", role: "assistant" },
    date: "Monday, 20 July 2026",
  };

  // ---- Distributors --------------------------------------------------------
  const distributors = [
    { id: "ajanta", name: "Ajanta Distributors", terms: "30-day · 2% early", dueIn: 2, trueNet: 42000, invoices: 44510, cns: 1150, disputedReturns: 1000, schemeAdj: 360, phone: "98450 11223", freightSlab: 10000, reliability: "high", pendingCN: 1150 },
    { id: "kynoch", name: "Kynoch Agencies", terms: "30-day", dueIn: 5, trueNet: 18400, invoices: 18400, cns: 0, disputedReturns: 0, schemeAdj: 0, phone: "98860 44551", freightSlab: 8000, reliability: "medium", pendingCN: 0 },
    { id: "zenith", name: "Zenith Pharma (Zydus)", terms: "21-day", dueIn: -1, trueNet: 6100, invoices: 6100, cns: 0, disputedReturns: 0, schemeAdj: 0, phone: "90080 77129", freightSlab: 6000, reliability: "high", pendingCN: 0 },
    { id: "medlink", name: "MedLink Pharma", terms: "45-day", dueIn: 9, trueNet: 12750, invoices: 12750, cns: 0, disputedReturns: 0, schemeAdj: 0, phone: "97310 55620", freightSlab: 7500, reliability: "medium", pendingCN: 0 },
  ];

  // ---- Medicines (products) ------------------------------------------------
  const medicines = [
    { id: "dolo", name: "Dolo 650", molecule: "Paracetamol 650mg", form: "Tablet", schedule: "OTC", shelf: "B-3", mover: "fast" },
    { id: "pand", name: "Pan-D", molecule: "Pantoprazole 40 + Domperidone 30", form: "Capsule", schedule: "H", shelf: "A-1", mover: "fast" },
    { id: "azithral", name: "Azithral 500", molecule: "Azithromycin 500mg", form: "Tablet", schedule: "H", shelf: "C-1", mover: "medium" },
    { id: "mox", name: "Mox 500", molecule: "Amoxicillin 500mg", form: "Capsule", schedule: "H", shelf: "C-2", mover: "medium" },
    { id: "glycomet", name: "Glycomet 500", molecule: "Metformin 500mg", form: "Tablet", schedule: "H", shelf: "D-2", mover: "fast" },
    { id: "amlong", name: "Amlong 5", molecule: "Amlodipine 5mg", form: "Tablet", schedule: "H", shelf: "D-1", mover: "fast" },
    { id: "basalog", name: "Basalog", molecule: "Insulin Glargine 100IU", form: "Cartridge", schedule: "H", shelf: "Fridge-2", cold: true, mover: "medium" },
    { id: "cetzine", name: "Cetzine", molecule: "Cetirizine 10mg", form: "Tablet", schedule: "OTC", shelf: "A-3", mover: "fast" },
    { id: "telma", name: "Telma 40", molecule: "Telmisartan 40mg", form: "Tablet", schedule: "H", shelf: "D-3", mover: "fast" },
    { id: "atorva", name: "Atorva 10", molecule: "Atorvastatin 10mg", form: "Tablet", schedule: "H", shelf: "D-4", mover: "medium" },
    { id: "augmentin", name: "Augmentin 625", molecule: "Amoxicillin + Clavulanate 625", form: "Tablet", schedule: "H", shelf: "C-3", mover: "medium" },
    { id: "montek", name: "Montek LC", molecule: "Montelukast + Levocetirizine", form: "Tablet", schedule: "H", shelf: "A-4", mover: "medium" },
    { id: "thyronorm", name: "Thyronorm 50", molecule: "Thyroxine 50mcg", form: "Tablet", schedule: "H", shelf: "D-5", mover: "fast" },
    { id: "ecosprin", name: "Ecosprin 75", molecule: "Aspirin 75mg", form: "Tablet", schedule: "OTC", shelf: "D-6", mover: "medium" },
    { id: "shelcal", name: "Shelcal 500", molecule: "Calcium + Vitamin D3", form: "Tablet", schedule: "OTC", shelf: "B-2", mover: "medium" },
    { id: "vicks", name: "Vicks VapoRub", molecule: "Menthol / Camphor", form: "Balm", schedule: "OTC", shelf: "B-1", mover: "fast" },
  ];

  // ---- Batches / lots ------------------------------------------------------
  const batches = [
    { id: "DL650-2411", med: "dolo", exp: "03/2026", qty: 42, mrp: 30.5, cost: 22.0, dist: "ajanta", inv: "AJ-5567", status: "saleable", loc: "B-3" },
    { id: "DL650-2312", med: "dolo", exp: "11/2026", qty: 20, mrp: 28.0, cost: 21.0, dist: "ajanta", inv: "AJ-5501", status: "recalled", loc: "B-3" },
    { id: "PD40-2409", med: "pand", exp: "09/2025", qty: 6, mrp: 214.0, cost: 168.0, dist: "ajanta", inv: "AJ-5501", status: "short", loc: "A-1" },
    { id: "AZ500-2410", med: "azithral", exp: "10/2026", qty: 0, mrp: 118.0, cost: 92.0, dist: "kynoch", inv: "KY-3320", status: "out", loc: "C-1" },
    { id: "MOX500-2503", med: "mox", exp: "05/2027", qty: 34, mrp: 96.0, cost: 71.0, dist: "kynoch", inv: "KY-3320", status: "saleable", loc: "C-2" },
    { id: "GLY500-2502", med: "glycomet", exp: "02/2027", qty: 58, mrp: 44.0, cost: 31.0, dist: "medlink", inv: "ML-2207", status: "saleable", loc: "D-2" },
    { id: "AML5-2501", med: "amlong", exp: "01/2027", qty: 63, mrp: 61.0, cost: 41.0, dist: "medlink", inv: "ML-2207", status: "saleable", loc: "D-1" },
    { id: "INS-2409", med: "basalog", exp: "08/2026", qty: 12, mrp: 402.0, cost: 331.0, dist: "zenith", inv: "ZN-8890", status: "excursed", loc: "Fridge-2", cold: true },
    { id: "CZ-2408", med: "cetzine", exp: "10/2025", qty: 30, mrp: 44.0, cost: 28.0, dist: "kynoch", inv: "KY-3320", status: "short", loc: "A-3" },
    { id: "TEL40-2504", med: "telma", exp: "04/2027", qty: 40, mrp: 128.0, cost: 96.0, dist: "medlink", inv: "ML-2207", status: "saleable", loc: "D-3" },
    { id: "ATV10-2412", med: "atorva", exp: "12/2026", qty: 25, mrp: 88.0, cost: 62.0, dist: "kynoch", inv: "KY-3320", status: "saleable", loc: "D-4" },
    { id: "THY50-2506", med: "thyronorm", exp: "06/2027", qty: 47, mrp: 145.0, cost: 108.0, dist: "medlink", inv: "ML-2207", status: "saleable", loc: "D-5" },
    { id: "AUG625-2502", med: "augmentin", exp: "02/2027", qty: 18, mrp: 231.0, cost: 182.0, dist: "kynoch", inv: "KY-3320", status: "saleable", loc: "C-3" },
    { id: "AX-2312", med: "mox", exp: "11/2025", qty: 3, mrp: 96.0, cost: 71.0, dist: "kynoch", inv: "KY-3111", status: "expired", loc: "Bin" },
  ];

  // ---- Patients ------------------------------------------------------------
  const patients = [
    { id: "ravi", name: "Ravi Gupta", age: 58, regimen: ["Metformin 500 — BD", "Amlodipine 5 — OD"], adherence: "on-track", cold: false, lastVisit: "14 Jul", years: 3 },
    { id: "rao", name: "Mr. Rao", age: 62, regimen: ["Metformin 1000 — BD", "Insulin Glargine — nightly ❄"], adherence: "stretched", cold: true, lastVisit: "8 Jul", lateRefillDays: 6, signal: "Insulin refill 6 days late", years: 4 },
    { id: "mehta", name: "Mrs. Mehta", age: 67, regimen: ["Telma 40 — OD", "Thyronorm 50 — OD (empty stomach)"], adherence: "on-track", cold: false, lastVisit: "11 Jul", years: 6 },
  ];

  // ---- Customers -----------------------------------------------------------
  const customers = [
    { id: "anjali", name: "Anjali Gupta", phone: "98111 20345", udhar: 1240, oldest: 16, buysFor: "ravi", isPatient: false },
    { id: "iqbal", name: "Iqbal Khan", phone: "99001 87766", udhar: 3050, oldest: 47, buysFor: null, isPatient: true, note: "3-yr regular, seasonal earner" },
    { id: "verma", name: "Verma ji", phone: "98203 41190", udhar: 640, oldest: 8, buysFor: null, isPatient: true },
    { id: "sharma", name: "Sharma ji", phone: "97400 55210", udhar: 0, oldest: 0, buysFor: null, isPatient: true },
    { id: "rao", name: "Mr. Rao", phone: "90088 12245", udhar: 0, oldest: 0, buysFor: "rao", isPatient: true },
    { id: "mehta", name: "Mrs. Mehta", phone: "98996 71100", udhar: 0, oldest: 0, buysFor: "mehta", isPatient: true },
  ];

  // ---- Sales (today) -------------------------------------------------------
  const sales = [
    { id: "S-2041", time: "10:24 AM", customer: "anjali", patient: "ravi", method: "udhar", scheduled: false, total: 61.0, lines: [{ med: "dolo", batch: "DL650-2411", qty: 2, price: 30.5 }] },
    { id: "S-2042", time: "10:51 AM", customer: "sharma", patient: "sharma", method: "cash", scheduled: false, total: 128.0, lines: [{ med: "telma", batch: "TEL40-2504", qty: 1, price: 128.0 }] },
    { id: "S-2043", time: "11:38 AM", customer: "iqbal", patient: "iqbal", method: "udhar", scheduled: true, total: 231.0, lines: [{ med: "augmentin", batch: "AUG625-2502", qty: 1, price: 231.0 }] },
    { id: "S-2044", time: "12:10 PM", customer: "mehta", patient: "mehta", method: "upi", scheduled: false, total: 290.0, lines: [{ med: "thyronorm", batch: "THY50-2506", qty: 1, price: 145.0 }, { med: "telma", batch: "TEL40-2504", qty: 1, price: 128.0 }] },
    { id: "S-2045", time: "12:47 PM", customer: "verma", patient: "verma", method: "cash", scheduled: false, total: 88.0, lines: [{ med: "atorva", batch: "ATV10-2412", qty: 1, price: 88.0 }] },
    { id: "S-2046", time: "1:22 PM", customer: "rao", patient: "rao", method: "upi", scheduled: true, total: 804.0, lines: [{ med: "basalog", batch: "INS-2409", qty: 2, price: 402.0 }] },
  ];

  // ---- Invoices ------------------------------------------------------------
  const invoices = [
    { id: "AJ-5567", dist: "ajanta", date: "12 Jul 2026", amount: 8300, status: "verified", lines: [{ med: "dolo", qty: 10, batch: "DL650-2411", rate: 22.0 }, { med: "pand", qty: 8, batch: "PD40-2409", rate: 168.0 }] },
    { id: "AJ-5501", dist: "ajanta", date: "2 Jul 2026", amount: 36210, status: "paid", lines: [{ med: "dolo", qty: 30, batch: "DL650-2312", rate: 21.0 }] },
    { id: "KY-3320", dist: "kynoch", date: "9 Jul 2026", amount: 18400, status: "verified", lines: [{ med: "azithral", qty: 6, batch: "AZ500-2410", rate: 92.0 }, { med: "mox", qty: 12, batch: "MOX500-2503", rate: 71.0 }] },
    { id: "ML-2207", dist: "medlink", date: "6 Jul 2026", amount: 12750, status: "verified", lines: [{ med: "glycomet", qty: 20, batch: "GLY500-2502", rate: 31.0 }] },
    { id: "ZN-8890", dist: "zenith", date: "4 Jul 2026", amount: 6100, status: "verified", lines: [{ med: "basalog", qty: 12, batch: "INS-2409", rate: 331.0 }] },
  ];

  // ---- Purchase order arriving (receiving) ---------------------------------
  const receiving = {
    po: "PO-2231", dist: "ajanta", invoice: "AJ-5567",
    lines: [
      { med: "dolo", ordered: 10, invoiced: 10, physical: 10, batch: "DL650-2411", exp: "03/2026", state: "ok" },
      { med: "pand", ordered: 10, invoiced: 10, physical: 8, batch: "PD40-2409", exp: "09/2025", state: "short", delta: -2 },
      { med: "azithral", ordered: 6, invoiced: 6, physical: 6, batch: "AZ500-2410", exp: "10/2026", state: "rate", note: "rate ↑ ₹4" },
      { med: "mox", ordered: 12, invoiced: 12, physical: 12, batch: "MOX500-2503", exp: "05/2027", state: "ok" },
      { med: "amlong", ordered: 8, invoiced: 8, physical: 8, batch: "AML5-2501", exp: "01/2027", state: "ok" },
    ],
    scheduled: 2, cold: 1,
  };

  // ---- Orders (reorder plan) ----------------------------------------------
  const orderPlan = [
    { med: "dolo", stock: 4, demand: "up", depth: 10, supplier: "ajanta", reconciled: true },
    { med: "pand", stock: 0, demand: "steady", depth: 8, supplier: "kynoch", reconciled: true, scheme: true },
    { med: "azithral", stock: 0, demand: "steady", depth: 6, supplier: "ajanta", reconciled: true, seed: "counter" },
    { med: "cetzine", stock: 30, demand: "down", depth: 0, supplier: "kynoch", reconciled: true, overstock: true },
    { med: "glycomet", stock: 12, demand: "up", depth: 20, supplier: "medlink", reconciled: true },
  ];

  // ---- Deliveries ----------------------------------------------------------
  const deliveries = [
    { id: "D-118", name: "Anjali Gupta", forPatient: "Ravi", items: 5, stage: "to-verify", cold: false, scheduled: true, short: 2, settle: "cash ₹420", address: "Flat 3B, Green Residency", by: "6:00 PM" },
    { id: "D-119", name: "Mr. Rao", forPatient: "self", items: 1, stage: "packing", cold: true, scheduled: true, short: 0, settle: "UPI ₹804", address: "12, Nehru Colony", by: "7:00 PM" },
    { id: "D-120", name: "Sharma ji", forPatient: "self", items: 3, stage: "out", cold: false, scheduled: false, short: 0, settle: "cash ₹420", address: "88, Station Road", by: "6:00 PM" },
    { id: "D-121", name: "Verma ji", forPatient: "self", items: 2, stage: "handed", cold: false, scheduled: false, short: 0, settle: "settled ₹300", address: "5, Market Lane", by: "5:30 PM" },
  ];

  // ---- Expiry (burning fuses) ---------------------------------------------
  const expiryLots = [
    { batch: "PD40-2409", med: "pand", exp: "09/2025", windowDays: 8, dist: "ajanta", returnable: true, credit: 360 },
    { batch: "CZ-2408", med: "cetzine", exp: "10/2025", windowDays: 21, dist: "kynoch", returnable: false, credit: 0 },
    { batch: "AX-2407", med: "mox", exp: "11/2025", windowDays: null, dist: "kynoch", returnable: true, credit: 0, uncertain: true },
  ];

  // ---- Cold chain ----------------------------------------------------------
  const coldChain = {
    status: "excursion", // 'intact' | 'excursion'
    window: "02:10 – 04:40",
    peak: "14.2°C",
    outMinutes: 150,
    min: "3.1°", max: "6.4°",
    trace: [3.2, 3.4, 3.1, 6.4, 12.8, 14.2, 11.9, 6.2, 4.1, 3.6],
    affected: [
      { batch: "INS-2409", med: "basalog", qty: 12 },
      { batch: "VX-2405", med: "Vaccine (Typhoid)", qty: 4 },
    ],
  };

  // ---- Recall --------------------------------------------------------------
  const recall = {
    batch: "DL650-2312", med: "dolo",
    onHand: 8, sold: 22, buyers: 9, namedBuyers: ["Sharma ji", "Verma ji", "Anjali Gupta", "Mrs. Mehta", "+4 more"], anonymous: 1,
  };

  // ---- Standing awareness --------------------------------------------------
  const awareness = [
    { tone: "red", cat: "Cold chain", text: "Fridge excursion 02:10–04:40 · 6 lots non-dispensable", action: "Resolve", route: "coldchain" },
    { tone: "amber", cat: "Register", text: "1 scheduled entry left open on today's counter", action: "Finish", route: "billing" },
    { tone: "amber", cat: "Payments", text: "Ajanta ₹42,000 due in 2 days · 1 credit note unchased", action: "Open", route: "distributor?id=ajanta" },
    { tone: "neutral", cat: "Promises", text: "4 set-asides to hand over today", action: "See", route: "deliveries" },
  ];

  // ---- Parked work queue ---------------------------------------------------
  const parked = [
    { kind: "Sale", who: "Anjali Gupta", at: "batch select · 2 lines done", verified: "identity ✓, price ✓", idle: "3 min", route: "billing" },
    { kind: "Crate", who: "Ajanta Inv AJ-5567", at: "line 9 of 14 · counted 8", verified: "batches 1–8 ✓", idle: "25 min", route: "receiving?step=count" },
  ];

  // ---- KPIs ----------------------------------------------------------------
  const kpis = { salesToday: 18240, toPayWeek: 42000, runningOut: 8 };

  const comingIn = [
    { dist: "ajanta", items: 14, eta: "expected today" },
    { dist: "kynoch", items: 9, eta: "expected Tue" },
  ];

  // ---- Helpers to look things up ------------------------------------------
  const byId = (arr, id) => arr.find((x) => x.id === id);
  const med = (id) => byId(medicines, id) || { name: id, molecule: "", form: "", schedule: "OTC" };
  const dist = (id) => byId(distributors, id) || { name: id };
  const cust = (id) => byId(customers, id) || { name: id };
  const pat = (id) => byId(patients, id) || null;
  const batch = (id) => byId(batches, id) || null;
  const invoice = (id) => byId(invoices, id) || null;
  const sale = (id) => byId(sales, id) || null;

  return {
    store, distributors, medicines, batches, patients, customers, sales, invoices,
    receiving, orderPlan, deliveries, expiryLots, coldChain, recall, awareness,
    parked, kpis, comingIn,
    med, dist, cust, pat, batch, invoice, sale, byId,
  };
})();
