/* ============================================================================
   RxPharma — Screens (Part 1): Dashboard, Daily rhythm, Counter, Orders,
   Receiving chain, Stock, Expiry.
   Each SCREENS[name](params) -> HTML string.
   ========================================================================== */
(function () {
  const D = window.DB;
  const mname = (id) => D.med(id).name;
  const mmol = (id) => D.med(id).molecule;

  /* ------------------------------------------------------------------ Dashboard */
  SCREENS.dashboard = function () {
    const aw = D.awareness;
    const ribbon = `<div class="aw">${aw.map((a) =>
      `<div class="aw__row ${a.tone === "red" ? "aw__row--red" : ""}" data-route="${a.route}">
        ${dot(a.tone)}<span class="aw__cat">${a.cat}</span>
        <span class="aw__text">${a.text}</span>
        <span class="aw__act">${a.action} ${icon("chevR")}</span>
      </div>`).join("")}</div>`;

    const deliveries = D.deliveries.slice(0, 4).map((d) =>
      listRow({
        lead: avatar(d.name), title: d.name,
        tag: d.short ? pill(`${d.short} short`, "red") : "",
        sub: `${d.items} item${d.items > 1 ? "s" : ""} · ${d.stage === "handed" ? "handed over" : "by " + d.by}`,
        route: "delivery?id=" + d.id,
      })).join("");

    const coming = D.comingIn.map((c) =>
      listRow({ lead: `<span class="avatar avatar--brand">${icon("truck")}</span>`, title: D.dist(c.dist).name, sub: `${c.items} items · ${c.eta}`, route: "receiving" })).join("");

    return `
    <div class="view">
      <div class="greeting">
        <div><h1>Good afternoon, Priya.</h1></div>
        <div class="hstack">
          <span class="date">${D.store.date}</span>
          ${btn("Open the shop", { icon: "check", route: "open", variant: "subtle", size: "sm" })}
          ${btn("Close the day", { icon: "clock", route: "close", variant: "subtle", size: "sm" })}
          ${btn("Stand back", { icon: "trend", route: "standback", variant: "subtle", size: "sm" })}
        </div>
      </div>

      ${D.coldChain.status === "excursion" ? `<div class="aw"><div class="aw__row aw__row--red" data-route="coldchain">${dot("red")}<span class="aw__cat">Cold chain</span><span class="aw__text"><b>Excursion 02:10–04:40</b> · 6 lots non-dispensable regardless of appearance</span><span class="aw__act">Resolve before opening ${icon("chevR")}</span></div></div>` : ""}

      <div class="kpi-row">
        ${kpi({ label: "Sales today", value: money(D.kpis.salesToday), icon: "billing", route: "sales" })}
        ${kpi({ label: "To pay this week", value: money(D.kpis.toPayWeek), icon: "rupee", tone: "amber", route: "payments" })}
        ${kpi({ label: "Running out soon", value: `${D.kpis.runningOut} <span class="kpi__sub" style="font-size:14px">medicines</span>`, icon: "alert", tone: "amber", route: "orders" })}
      </div>

      <div class="grid grid-2">
        ${card({ title: "Deliveries today", count: D.deliveries.length, sub: "to hand over today", actions: btn("New", { icon: "plus", size: "sm", route: "deliveries" }), body: `<div class="list">${deliveries}</div>`, pad: false })}
        ${card({ title: "Coming in", count: D.comingIn.length, sub: "orders on the way", actions: btn("Receiving", { size: "sm", variant: "ghost", route: "receiving" }), body: `<div class="list">${coming}</div>`, pad: false })}
      </div>

      ${sectionLabel("Standing awareness")}
      ${ribbon}
      <div class="hint" style="margin-top:8px">Consequence-ranked · sample data — placement &amp; behaviour, not final numbers.</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Open shop */
  SCREENS.open = function () {
    const cc = D.coldChain;
    const excursion = cc.status === "excursion";
    const resolved = cc.status === "resolved";
    const coldCard = excursion
      ? `<div class="rtile rtile--red">
          <div class="spread"><div class="rtile__l">① Cold chain</div>${pill("EXCURSION", "red")}</div>
          <div style="margin-top:8px">Out of range ${cc.window} (power event) · peak ${cc.peak} · ${Math.floor(cc.outMinutes / 60)}h${cc.outMinutes % 60} out</div>
          <div class="note note--red" style="margin-top:8px">6 lots are <b>non-dispensable</b> however good they look — spoiled cold stock cannot be sold.</div>
          <div style="margin-top:10px">${btn("Disposition now", { icon: "snow", route: "coldchain", variant: "danger", size: "sm" })}</div>
        </div>`
      : resolved
      ? `<div class="rtile"><div class="spread"><div class="rtile__l">① Cold chain</div>${pill("resolved · " + cc.disposition, "green")}</div><div style="margin-top:8px">Excursion dispositioned (${cc.disposition}) · affected lots kept out of sale · safe to open.</div></div>`
      : `<div class="rtile"><div class="spread"><div class="rtile__l">① Cold chain</div>${pill("intact ✓", "green")}</div><div style="margin-top:8px">Fridge held overnight · 2°–8°C · min ${cc.min} max ${cc.max} · 0 min out</div></div>`;

    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Dashboard", route: "dashboard" }, { label: "Open the shop" }], title: "Open the shop", sub: "A fixed, unhurried order. Step ① cannot be skipped." })}
      <div class="stack">
        ${coldCard}
        <div class="rtile">
          <div class="rtile__l">② Opening float</div>
          <div class="hstack" style="gap:20px;margin-top:6px">
            ${kv("Expected", money(2000))}${kv("Counted", `<input class="input" style="width:130px" placeholder="count the drawer">`)}${kv("Variance", "—")}
          </div>
        </div>
        <div class="rtile">
          <div class="rtile__l">③ Today, preloaded (quiet — nothing forced)</div>
          <div class="list" style="margin-top:6px">
            ${listRow({ title: "4 promises to hand over", right: dot("amber"), route: "deliveries" })}
            ${listRow({ title: "₹42,000 to pay this week", right: dot("amber"), route: "payments" })}
            ${listRow({ title: D.runningOut() + " medicines running out", right: dot("amber"), route: "orders" })}
            ${listRow({ title: "3 lots dying this month", right: dot("neutral"), route: "expiry" })}
          </div>
        </div>
        <div class="spread">
          <span class="hint">${excursion ? '<span class="blocked">' + icon("alert") + " Open blocked — resolve the excursion first</span>" : (resolved ? '<span class="t-green">Cold-chain resolved — you may open.</span>' : "Everything after the cold-chain check can be parked to serve a customer at the shutter.")}</span>
          <div class="btn-row">${btn("Park (serve shutter)", { icon: "park", variant: "subtle", route: "billing" })}${btn("Open the shop", { variant: "primary", disabled: excursion, action: "openShop" })}</div>
        </div>
      </div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Close day */
  SCREENS.close = function () {
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Dashboard", route: "dashboard" }, { label: "Close the day" }], title: "Close the day", sub: "Monday, 20 Jul · 9:40 PM" })}
      <div class="stack">
        ${card({ title: "① Safe to leave", body: `
          <div class="list" style="margin:-16px">
            ${listRow({ lead: dot("green"), title: "Cold chain holding (2°–8°C)", right: pill("green", "green") })}
            ${listRow({ lead: dot("green"), title: "Expired segregated (3 lots in bin)", right: pill("green", "green") })}
            ${listRow({ lead: dot("amber"), title: "Register — 1 scheduled entry open", right: btn("Resolve now", { size: "sm", variant: "subtle", route: "billing" }) })}
            ${listRow({ lead: dot("green"), title: "Premises securing checklist", right: pill("green", "green") })}
          </div>` })}
        ${card({ title: "② Reconcile the drawer", sub: "cash · UPI · udhar · delivery", actions: btn("Reconcile", { route: "reconcile", size: "sm", variant: "primary" }), body: `<div class="muted">Expected vs counted across all streams — locate a variance in place.</div>` })}
        ${card({ title: "③ Sweep — carry forward or close", body: `
          <div class="list" style="margin:-16px">
            ${listRow({ lead: dot("amber"), title: "Half-checked crate (Ajanta AJ-5567, line 9/14)", right: `${btn("Resolve", { size: "sm", variant: "ghost", route: "receiving?step=count" })}${btn("Park forward", { size: "sm", variant: "subtle" })}` })}
            ${listRow({ lead: dot("amber"), title: "1 promise not handed (Iqbal Khan)", right: `${btn("Close", { size: "sm", variant: "ghost" })}${btn("Park forward", { size: "sm", variant: "subtle" })}` })}
          </div>` })}
        <div class="spread">
          <span class="hint"><span class="blocked">${icon("alert")} 1 red open — resolve or park before a clean close</span></span>
          ${btn("Close the shop", { variant: "primary", action: "closeShop" })}
        </div>
      </div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Reconcile */
  SCREENS.reconcile = function () {
    const rows = [
      { s: "Cash drawer", e: 14300, c: 14120 },
      { s: "UPI", e: 9540, c: 9540 },
      { s: "Udhar (given)", e: 2100, c: 2100 },
      { s: "Delivery cash", e: 3600, c: 3600 },
    ].map((r) => {
      const d = r.c - r.e;
      return {
        Stream: `<b>${r.s}</b>`, Expected: money(r.e), Counted: money(r.c),
        Variance: d === 0 ? `<span class="t-green">${icon("check")} 0</span>` : `<span class="t-red">${money(d)} ⚠</span>`,
        _tone: d !== 0 ? "red" : "",
      };
    });
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Close the day", route: "close" }, { label: "Cash reconciliation" }], title: "Cash reconciliation" })}
      ${card({ pad: false, body: table(
        [{ k: "Stream", label: "Stream" }, { k: "Expected", label: "Expected", align: "right" }, { k: "Counted", label: "Counted", align: "right" }, { k: "Variance", label: "Variance", align: "right" }],
        rows) })}
      <div class="spacer-16"></div>
      ${card({ title: "Investigating — Cash −₹180", body: `
        <div class="list" style="margin:-16px">
          ${listRow({ lead: dot("neutral"), title: "3:15 PM — loose-cash sale (Dolo ×2), no entry captured", right: btn("Add entry", { size: "sm", variant: "subtle" }) })}
          ${listRow({ lead: dot("neutral"), title: "Likely source: this line. Add it, or flag & carry.", right: btn("Flag −₹180 &amp; carry", { size: "sm" }) })}
        </div>` })}
      <div class="spread" style="margin-top:14px"><span class="hint">An irreconcilable variance is flagged and carried — never forced to zero.</span>${btn("Accept reconciliation", { variant: "primary", action: "toast:Reconciliation accepted" })}</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Daily review */
  SCREENS.review = function () {
    const reads = [
      { d: "on", t: "Ran out today (3)", s: "Dolo 650, Pan-D, Azithral 500", a: "Seed reorder", r: "orders" },
      { d: "on", t: "Refills now due (5)", s: "chronic patients overdue this week", a: "Gentle nudge", r: "customers" },
      { d: "on", t: "Short-dated to push (4 lots)", s: "sell in last days", a: "See", r: "expiry" },
      { d: "on", t: "CN chases pending (2)", s: "Ajanta ₹1,150 · Kynoch ₹640", a: "Chase", r: "distributor?id=ajanta" },
      { d: "", t: "Adherence lapses (2)", s: "Mr. Rao stretched insulin refill", a: "Refer/nudge", r: "customer?id=rao" },
    ];
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Dashboard", route: "dashboard" }, { label: "Stand back" }], title: "Daily review — today's reads", actions: `<div class="filters"><button class="chip is-active">Today</button><button class="chip" data-route="standback">This week</button></div>` })}
      ${card({ pad: false, body: `<div class="list">${reads.map((x) =>
        listRow({ lead: dot(x.d ? "amber" : "neutral"), title: x.t, sub: x.s, right: btn(x.a, { size: "sm", variant: "subtle", route: x.r }) })).join("")}
        ${listRow({ lead: dot("amber"), title: `<span class="t-amber">"Cetirizine spike" may be a count-drift</span>`, sub: "reconcile stock first, then act", right: btn("Reconcile", { size: "sm", variant: "ghost", route: "audit" }) })}</div>` })}
      <div class="hint" style="margin-top:10px">A read layer — it decides nothing. Every row seeds elsewhere, carrying its reason.</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Stand back */
  SCREENS.standback = function () {
    const pcard = (title, big, sub, spk, tone, act, route) => `
      <div class="card"><div class="card__body">
        <div class="rtile__l">${title}</div>
        <div class="spread" style="margin-top:6px"><div style="font-size:18px;font-weight:640">${big}</div>${spk}</div>
        <div class="muted" style="margin:6px 0 12px">${sub}</div>
        ${btn(act, { size: "sm", variant: "subtle", route: route })}
      </div></div>`;
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Dashboard", route: "dashboard" }, { label: "Stand back" }], title: "Stand back — the shop over weeks", actions: `<div class="filters"><button class="chip" data-route="review">Today</button><button class="chip is-active">This week</button></div>` })}
      <div class="grid grid-2">
        ${pcard("Demand rhythm", "Antipyretics ↑ 38%", "seasonal shift — deepen reorder", spark([2, 3, 4, 5, 7, 8], "up"), "up", "Adjust reorder policy", "orders")}
        ${pcard("Dead-stock &amp; expiry loss", money(6400) + " / 90 days", "11 repeat losers — stop buying 4", spark([6, 5, 6, 4, 5, 3], "down"), "down", "Stop buying", "orders")}
        ${pcard("Capital stuck", money(31000), "in udhar + dead stock", spark([4, 5, 5, 6, 6, 7], "down"), "down", "Review exposure", "customers")}
        ${pcard("Lapsing chronic patients", "6 overdue", "> 2 refill cycles — gentle outreach", spark([1, 2, 2, 3, 4, 6], "down"), "down", "Queue outreach", "customers")}
      </div>
      <div class="hint" style="margin-top:10px">Patterns only — every decision is handed to the workspace that owns it.</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Counter */
  SCREENS.billing = function () {
    const C = D.counter.active;
    const cust = C.customer ? D.cust(C.customer) : null;
    const pat = C.patient ? D.pat(C.patient) : null;

    const qcards = [`<div class="qcard is-active"><b>${cust ? cust.name : "Walk-in"}</b><span>active · ${C.lines.length} line(s)</span></div>`]
      .concat(D.counter.parked.map((p) => `<div class="qcard" data-action="park"><b>${p.customer ? D.cust(p.customer).name : "Phone / walk-in"}</b><span>${p.note || (p.lines.length + " line(s)")}</span></div>`))
      .concat([`<div class="qcard" data-action="park"><b>+ Walk-in</b><span>start a fresh sale</span></div>`]).join("");
    const queue = `<div class="qrail" style="margin-bottom:14px"><div class="hstack wrap">${qcards}</div></div>`;

    const total = C.lines.reduce((a, l) => a + l.qty * l.price, 0);
    const lines = C.lines.length ? C.lines.map((l, i) => {
      const m = D.med(l.med); const b = D.batch(l.batch) || {};
      const active = i === C.lines.length - 1;
      return `<div class="step ${active ? "is-active" : "is-done"}"><div class="step__n"><b>${active ? i + 1 : icon("check")}</b> ${m.name}</div><div class="step__body">
        <div class="lead">${m.name} · ${m.form} ${sched(m.schedule)}</div>
        <div class="muted">✓ ${b.qty != null ? b.qty : "?"} in stock · shelf ${b.loc || m.shelf} · batch ${l.batch} · exp ${b.exp || "—"}</div>
        <div class="pricecap" style="margin-top:6px">${l.qty} × <input value="${l.price.toFixed(2)}" data-mrp="${b.mrp || l.price}"> = <b>${money(l.qty * l.price, { paise: true })}</b> <span class="tag-inline">(≤ MRP ✓)</span></div>
      </div></div>`;
    }).join("") : `<div class="step is-active"><div class="step__n"><b>1</b> Identify</div><div class="step__body muted">Scan or search a medicine to start this bill. Open Find (⌘K) — try even "Crocin".</div></div>`;

    const spine = `<div class="spine">
      <div class="spine__id"><div><b>Sale · ${cust ? cust.name : "Walk-in"}</b> <span class="muted">${cust ? "(customer)" : "(anonymous)"}</span></div>${btn("Park", { icon: "park", size: "sm", variant: "ghost", action: "park" })}</div>
      <div class="identbar" data-action="search">${icon("search")}<input placeholder="identify — type, scan or speak…" readonly>
        <div class="seg"><button title="type">${icon("billing")}</button><button title="scan">${icon("scan")}</button><button title="speak">${icon("mic")}</button></div></div>
      <div class="steps">${lines}${C.lines.length ? '<div class="hint" style="padding:0 12px 8px">Try typing 34.00 in a price — it caps at batch MRP.</div>' : ""}</div>
      <div class="settle">
        <span class="settle__total">Total ${money(total, { paise: true })}</span>
        <div class="btn-row">
          ${btn("Prescription", { icon: "file", size: "sm", variant: "subtle", modal: "rx" })}
          ${btn("Stockout", { size: "sm", variant: "subtle", modal: "stockout" })}
          ${btn("Return", { size: "sm", variant: "subtle", route: "returns" })}
          ${btn("Cash", { variant: "primary", action: "settle:cash" })}
          ${btn("UPI", { variant: "subtle", action: "settle:upi" })}
          ${btn("Udhar", { variant: "subtle", action: "settle:udhar" })}
        </div>
      </div>
    </div>`;

    const person = cust ? `<aside class="person">
      <div class="person__head"><div class="person__name">${cust.name}</div><div class="person__meta">${pat && pat.id !== cust.id ? "buys for: " + pat.name : (cust.isPatient ? "patient" : "customer")}</div></div>
      ${pat ? `<div class="person__sec"><div class="rtile__l">Regimen (${pat.name})</div><div class="reglist" style="margin-top:6px">${pat.regimen.map((r) => `<div>${r}</div>`).join("")}</div><div class="muted" style="margin-top:6px">⚠ duplication: none</div></div>` : ""}
      <div class="person__sec spread"><div><div class="rtile__l">Udhar</div><b>${money(cust.udhar)}</b></div>${btn("Account", { size: "sm", variant: "ghost", route: "customer?id=" + cust.id })}</div>
      <div class="person__sec"><div class="hstack wrap gap-6">${pat ? btn("Patient history", { size: "sm", variant: "subtle", drawer: "patient?id=" + pat.id }) : ""}${C.lines[0] ? btn("Provenance", { size: "sm", variant: "subtle", drawer: "provenance?batch=" + C.lines[0].batch }) : ""}</div></div>
    </aside>` : `<aside class="person"><div class="person__head"><div class="person__name">Walk-in</div><div class="person__meta">anonymous — a small sale summons no record</div></div><div class="person__sec muted">Attach a customer only for udhar or delivery.</div></aside>`;

    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Billing · The Counter", sub: "Serve this person — the right medicine, correctly, now.", actions: `${btn("Chronic refill", { size: "sm", variant: "subtle", drawer: "patient?id=rao" })}${btn("MR visit", { size: "sm", variant: "subtle", modal: "mr" })}` })}
      ${queue}
      <div class="counter">${spine}${person}</div>
      <div class="hint" style="margin-top:10px">V2: settling actually persists — stock drops, the bill joins Today's sales, and udhar updates on the customer's book.</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Returns */
  SCREENS.returns = function () {
    const s = D.sale("S-2041");
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Billing", route: "billing" }, { label: "Return" }], title: "Return", sub: "At the counter, in the original sale's context — no returns module." })}
      ${card({ title: "Original Sale #S-2041", sub: "18 Jul · Anjali Gupta", actions: btn("Find another bill", { size: "sm", variant: "subtle" }), body: `
        <div class="list" style="margin:-16px">
          <div class="lrow"><div class="check on">${icon("check")}</div><div class="lrow__main"><div class="lrow__title">Dolo 650 × 2 <span class="tag-inline">batch DL650-2411</span></div><div class="lrow__sub">reason: changed mind</div></div><div class="lrow__right"><b>₹61.00</b></div></div>
          <div class="lrow"><div class="check">${icon("check")}</div><div class="lrow__main"><div class="lrow__title">Pan-D 40 × 1 <span class="tag-inline">batch PD40-2409</span></div></div><div class="lrow__right"><b>₹214.00</b></div></div>
        </div>` })}
      <div class="spacer-16"></div>
      ${card({ title: "Re-verify before re-entry", body: `
        <div class="checkline">${dot("green")} batch identity ✓ matches · condition ✓ sealed, boxed → <b>may re-enter</b></div>
        ${note('⛔ if boxless / unconfirmable → cannot re-enter saleable stock; segregate or dispose.', "red")}` })}
      <div class="spread" style="margin-top:14px"><span class="muted">Refund ₹61.00 (cash) · stock +2 → saleable</span>${btn("Reverse &amp; route", { variant: "primary", action: "toast:Sale reversed — stock restored, refund recorded" })}</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Orders */
  SCREENS.orders = function () {
    const demandSpark = (d) => d === "up" ? spark([2, 4, 6], "up") : d === "down" ? spark([6, 4, 2], "down") : spark([4, 4, 4]);
    const rows = D.orderPlan.map((o) => ({
      Item: `<b>${mname(o.med)}</b>`,
      Stock: o.stock === 0 ? `<span class="t-red">0 ●</span>` : (o.overstock ? `${o.stock} ⚠` : `${o.stock} ✓`),
      Demand: demandSpark(o.demand),
      Depth: o.overstock ? `<span class="muted">—</span>` : `<b>${o.depth}</b>`,
      Supplier: o.overstock ? `<span class="t-amber">short-dated overstock — don't re-buy</span>` : `${D.dist(o.supplier).name}${o.scheme ? " " + pill("scheme »", "violet") : ""}${o.seed ? " " + pill("seed: counter", "blue") : ""}`,
      _tone: o.overstock ? "amber" : "",
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Orders · Ordering &amp; Schemes", sub: "Buy what I need, from the best supplier, without guessing blind.", actions: `<span class="pill pill--green">${icon("check")} offline draft saved</span>${btn("MR visit", { size: "sm", variant: "subtle", modal: "mr" })}` })}
      ${filters(["All", "Ran out today", "Short-dated overstock", "By supplier"])}
      <div class="spacer-16"></div>
      <div class="grid" style="grid-template-columns:1fr 300px">
        ${card({ pad: false, body: table(
          [{ k: "Item", label: "Item" }, { k: "Stock", label: "Stock", align: "center" }, { k: "Demand", label: "Demand" }, { k: "Depth", label: "Depth", align: "center" }, { k: "Supplier", label: "Supplier" }],
          rows.map((r, i) => Object.assign(r, { _drawer: "scheme?item=" + D.orderPlan[i].med }))) })}
        <div class="stack">
          ${card({ title: "Ajanta threshold", body: `<div>${money(8300)} / ${money(10000)} free freight</div><div class="progress" style="margin:8px 0"><span style="width:83%"></span></div><div class="muted">add ${money(1700)} to clear the slab</div>` })}
          ${card({ title: "Place order", body: `<div class="muted" style="margin-bottom:10px">Express per channel — voice gets read-back.</div><div class="btn-row">${btn("App", { size: "sm", variant: "subtle" })}${btn("Phone · read-back", { size: "sm", variant: "subtle" })}${btn("Paper", { size: "sm", variant: "subtle" })}</div><div class="spacer-16"></div>${btn("Place order", { variant: "primary", action: "toast:Orders placed — will seed Receiving on arrival" })}` })}
        </div>
      </div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Receiving chain */
  const CHAIN = [
    ["receive", "Receive", "custody"], ["import", "Import", "invoice"], ["verify", "Verify", "3-way"],
    ["count", "Count", "physical"], ["discrepancy", "Discrepancy", "claim"], ["label", "Label", "price"], ["shelve", "Shelve", "place"],
  ];
  function chainBar(active) {
    const idx = CHAIN.findIndex((c) => c[0] === active);
    return `<div class="chain">${CHAIN.map((c, i) =>
      `<div class="chain__step ${c[0] === active ? "is-active" : ""} ${i < idx ? "is-done" : ""}" data-route="receiving?step=${c[0]}">${c[1]}<small>${c[2]}</small></div>`).join("")}</div>`;
  }
  SCREENS.receiving = function (p) {
    const step = (p && p.step) || "receive";
    const r = D.receiving;
    let body = "";
    if (step === "receive") {
      body = card({ title: `Ajanta ${r.invoice}`, sub: "🚚 driver waiting — sign only what's verified", body: `
        ${note(`Order placed <b>${r.po}</b> (18 Jul) sits beside this crate.`)}
        <div class="spacer-16"></div>
        ${kv("Summary", `ordered ${r.lines.length} lines · scheduled ${r.scheduled} ❗ · cold ${r.cold} ❄`)}
        <div class="divider"></div>
        <div class="rtile__l">Custody</div>
        <div class="radio-row" style="margin-top:8px"><span class="radio">Accept all</span><span class="radio is-on">Accept WITH exceptions</span><span class="radio">Reject</span></div>
        ${note("⛔ scheduled &amp; cold lines cannot be accepted blind — verify first.", "red")}
        <div class="spread" style="margin-top:14px"><span></span><div class="btn-row">${btn("Mark exceptions", { size: "sm", variant: "subtle", route: "receiving?step=count" })}${btn("Sign", { variant: "primary", route: "receiving?step=import" })}</div></div>` });
    } else if (step === "import") {
      body = card({ title: `Import invoice — ${r.invoice}`, sub: "ingest — no re-keying", actions: `<div class="btn-row">${btn("WhatsApp", { size: "sm", variant: "subtle" })}${btn("Portal", { size: "sm", variant: "subtle" })}${btn("Photo", { size: "sm", variant: "subtle" })}</div>`, body: `
        <div class="note note--green">${icon("check")} 12 of 14 lines matched automatically · 2 need you</div>
        <div class="spacer-16"></div>
        <div class="list" style="margin:-16px;border-top:1px solid var(--line)">
          ${listRow({ title: `"PARA 500 TAB" → Paracetamol 500 ✓ (92%)`, sub: "⚠ or Dolo 650? — disambiguate", right: btn("Confirm", { size: "sm", variant: "subtle" }) })}
          ${listRow({ title: `"AMOX-CAP" → Amoxicillin 500 (88%)`, right: btn("Confirm", { size: "sm", variant: "subtle" }) })}
        </div>
        <div class="spread" style="margin-top:14px"><span class="hint">Won't store a confident guess — ambiguous lines must be disambiguated.</span>${btn("Done → verify", { variant: "primary", route: "receiving?step=verify" })}</div>` });
    } else if (step === "verify") {
      const rows = r.lines.filter((l) => l.state !== "ok").map((l) => ({
        Line: `<b>${mname(l.med)}</b>`, Ordered: l.ordered, Invoiced: l.invoiced, Physical: l.physical,
        Delta: l.state === "short" ? `<span class="t-red">−${Math.abs(l.delta)} short ⚠</span>` : `<span class="t-amber">${l.note} ⚠</span>`,
        Act: btn("Raise", { size: "sm", variant: "subtle", route: "receiving?step=discrepancy" }), _tone: l.state === "short" ? "red" : "amber",
      }));
      body = card({ title: `Three-way match — ${r.invoice}`, sub: "only discrepancies foregrounded", actions: `<span class="pill pill--green">${icon("check")} 11 lines match</span>`, body: table(
        [{ k: "Line", label: "Line" }, { k: "Ordered", label: "Ordered", align: "center" }, { k: "Invoiced", label: "Invoiced", align: "center" }, { k: "Physical", label: "Physical", align: "center" }, { k: "Delta", label: "Δ" }, { k: "Act", label: "", align: "right" }],
        rows) });
      body += (D.claims.find((c) => c.id === "CN-pand-short") ? note("✓ Short claim raised — seeded onto Ajanta's payable (see Payments).", "green") : "");
      body += `<div class="spread" style="margin-top:14px"><span class="hint">Rates · tax · scheme reconciled for settlement (Payments).</span>${btn("Accept clean &amp; close PO", { variant: "primary", route: "receiving?step=label" })}</div>`;
    } else if (step === "count") {
      body = `${card({ title: "Verify physical — line 9 / 14", sub: "8 done", actions: btn("Park", { icon: "park", size: "sm", variant: "ghost", action: "toast:Crate parked at line 9" }), body: `
        <div class="progress" style="margin-bottom:14px"><span style="width:57%"></span></div>
        <div class="rtile"><b>Dolo 650 · Tablet</b>
          <div class="formrow"><label>Count</label><input class="input" value="10"></div>
          <div class="formrow"><label>Batch</label><div class="hstack">${btn("Scan", { icon: "scan", size: "sm", variant: "subtle" })} <span class="mono">DL650-2411</span></div></div>
          <div class="formrow"><label>Expiry</label><span>03/2026 <span class="t-green">✓ fresh</span></span></div>
        </div>
        ${note("⛔ if the scanned batch ≠ the labelled product, shelving is blocked until reconciled.", "red")}
        <div class="spread" style="margin-top:14px">${btn("Flag discrepancy", { size: "sm", variant: "subtle", route: "receiving?step=discrepancy" })}${btn("Confirm line → next", { variant: "primary", route: "receiving?step=verify" })}</div>` })}`;
    } else if (step === "discrepancy") {
      body = card({ title: "Discrepancy — Pan-D 40 · −2 short (AJ-5567)", body: `
        <div class="formrow"><label>Type</label><span>short</span></div>
        <div class="formrow"><label>Evidence</label><span>📷 crate photo ✓ · counted 8 vs 10 invoiced</span></div>
        <div class="divider"></div>
        <div class="rtile__l">Chase: promise → money</div>
        <div style="margin-top:10px">${chaseStrip(["raised", "CN promised", "CN issued", "applied (Payments)"], 0)}</div>
        ${note("⚠ a CN that never lands will resurface before you pay Ajanta.", "amber")}
        <div class="spread" style="margin-top:14px">${btn("View in Payments", { size: "sm", variant: "ghost", route: "distributor?id=ajanta" })}${btn("Raise claim", { variant: "primary", action: "raiseClaim" })}</div>` });
    } else if (step === "label") {
      const rows = [
        { p: "Dolo 650", b: "DL650-2411", m: "₹30.50", c: "known ✓" },
        { p: "Dolo 650", b: "DL650-2312", m: "₹28.00 (older)", c: "known ✓ · ⚠ 2 MRPs → per-batch" },
        { p: "Zoxil 250 (new)", b: "ZX250-2406", m: "₹54.00", c: "teach code" },
      ].map((x) => ({ Product: `<b>${x.p}</b>`, Batch: `<span class="mono">${x.b}</span>`, MRP: x.m, Code: x.c }));
      body = card({ title: "Barcodes &amp; pricing", sub: "printer ✓ · roll ⚠ low (fallback ready)", body:
        table([{ k: "Product", label: "Product" }, { k: "Batch", label: "Batch" }, { k: "MRP", label: "MRP (this batch)" }, { k: "Code", label: "Code" }], rows) +
        note("Price binds to the batch — mingled-MRP over-charging is impossible.", "green") +
        `<div class="spread" style="margin-top:14px">${btn("Hand-write fallback", { size: "sm", variant: "subtle" })}${btn("Print labels → shelve", { variant: "primary", route: "receiving?step=shelve" })}</div>` });
    } else if (step === "shelve") {
      const rows = [
        { i: "Dolo 650", l: "B-3 (fast reach)", n: "FEFO: place behind older DL650-2312" },
        { i: "Azithral 500", l: "C-1", n: "⚠ separate from 'Azee 500' (look-alike)" },
        { i: "Insulin ❄", l: "Fridge shelf 2", n: "cold — label alt ID" },
      ].map((x) => ({ Item: `<b>${x.i}</b>`, Location: x.l, Note: `<span class="muted">${x.n}</span>` }));
      body = card({ title: "Shelve — 14 items", sub: "heap: 0 unplaced (all findable)", body:
        table([{ k: "Item", label: "Item" }, { k: "Location", label: "Proposed location" }, { k: "Note", label: "Note" }], rows) +
        `<div class="spread" style="margin-top:14px"><span class="hint">Old stock rotated forward · look-alikes separated · locations recorded.</span><div class="btn-row">${btn("Override", { size: "sm", variant: "subtle" })}${btn("Accept all placements", { variant: "primary", action: "toast:Stock live &amp; findable — sellable now", route: "stock" })}</div></div>` });
    }
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Receiving &amp; Putting Away", sub: "The one gate where a shipment's honesty is decided — seven flows, one continuous act." })}
      ${chainBar(step)}
      ${body}
    </div>`;
  };

  /* ------------------------------------------------------------------ Stock */
  SCREENS.stock = function () {
    const statusPill = (b) => {
      if (b.status === "saleable") return pill("saleable ✓", "green");
      if (b.status === "short") return pill("short-dated", "amber");
      if (b.status === "expired") return pill("expired", "red");
      if (b.status === "excursed") return pill("⛔ excursed", "red");
      if (b.status === "recalled") return pill("⛔ recalled", "red");
      if (b.status === "out") return pill("out", "neutral");
      return pill(b.status, "neutral");
    };
    const rows = D.batches.filter((b) => b.status !== "expired").map((b) => ({
      Product: `<b>${mname(b.med)}</b>${b.cold ? " ❄" : ""}`,
      Batch: `<span class="mono">${b.id}</span>`,
      Exp: b.exp === "—" ? "—" : `${b.exp} ${b.status === "short" ? "⚠" : b.status === "saleable" ? "✓" : ""}`,
      Qty: b.qty === 0 ? `<span class="t-red">0 ●</span>` : b.qty,
      Shelf: b.loc, Status: statusPill(b),
      _drawer: "provenance?batch=" + b.id,
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Stock · map &amp; inventory", sub: "The live, shared Stock Map — findable by anyone.", actions: btn("Audit &amp; adjust", { size: "sm", variant: "subtle", route: "audit" }) })}
      ${filters(["All", "Short-dated", "Low / out", "Cold", "Non-dispensable"])}
      <div class="spacer-16"></div>
      ${card({ pad: false, body: table(
        [{ k: "Product", label: "Product" }, { k: "Batch", label: "Batch" }, { k: "Exp", label: "Expiry" }, { k: "Qty", label: "Qty", align: "center" }, { k: "Shelf", label: "Shelf" }, { k: "Status", label: "Status" }],
        rows) })}
      <div class="hint" style="margin-top:10px">Select a lot to trace its provenance (where it came from · who received it · recall exposure).</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Audit & adjust */
  SCREENS.audit = function () {
    const rows = [
      { p: "Pan-D 40", b: "PD40-2409", rec: 8, cnt: 6, d: -2, r: "found broken strips" },
      { p: "Dolo 650", b: "DL650-2411", rec: 42, cnt: 42, d: 0, r: "" },
      { p: "Vicks", b: "—", rec: 15, cnt: 19, d: 4, r: "mis-key at receiving" },
    ].map((x) => ({
      Product: `<b>${x.p}</b>`, Batch: `<span class="mono">${x.b}</span>`, Recorded: x.rec,
      Counted: `<input class="input" style="width:70px" value="${x.cnt}">`,
      Delta: x.d === 0 ? `<span class="t-green">0 ✓</span>` : `<b class="${x.d < 0 ? "t-red" : "t-amber"}">${x.d > 0 ? "+" : ""}${x.d}</b>`,
      Reason: x.r ? `<select class="input"><option>${x.r}</option></select>` : `<span class="muted">—</span>`,
      _tone: x.d !== 0 ? (x.d < 0 ? "red" : "amber") : "",
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ back: true, crumbs: [{ label: "Stock", route: "stock" }, { label: "Audit &amp; adjust" }], title: "Audit &amp; adjust — zone A", sub: "The shelf is the arbiter. Every change is a linked correction with a reason." })}
      ${card({ pad: false, body: table(
        [{ k: "Product", label: "Product" }, { k: "Batch", label: "Batch" }, { k: "Recorded", label: "Recorded", align: "center" }, { k: "Counted", label: "Counted", align: "center" }, { k: "Delta", label: "Δ", align: "center" }, { k: "Reason", label: "Reason (required)" }],
        rows) })}
      <div class="spread" style="margin-top:14px"><span class="hint">Never a silent overwrite — history is append-only.</span><div class="btn-row">${btn("Flag &amp; investigate", { size: "sm", variant: "subtle" })}${btn("Adjust to physical", { variant: "primary", action: "toast:Record matches shelf — readiness green" })}</div></div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Expiry */
  SCREENS.expiry = function () {
    const rows = D.expiryLots.map((l) => ({
      Lot: `<b>${mname(l.med)}</b> <span class="mono">${l.batch}</span>`,
      Exp: l.exp,
      Window: l.uncertain ? `<span class="t-amber">⚠ date unsure</span>` : `${l.windowDays} days ${l.windowDays <= 10 ? "⚠" : ""}`,
      Returnable: l.uncertain ? "—" : (l.returnable ? `${D.dist(l.dist).name} ✓` : `${D.dist(l.dist).name} ✗`),
      Credit: l.uncertain ? btn("Check", { size: "sm", variant: "subtle" }) : (l.returnable ? "~" + money(l.credit) : `<span class="t-amber">write-off</span>`),
      _tone: l.windowDays != null && l.windowDays <= 10 ? "amber" : "",
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Expiry · burning fuses", sub: "Dying this month — proactively surfaced, not hunted.", actions: btn("Return processing", { size: "sm", variant: "primary", route: "expiryReturn" }) })}
      ${filters(["Window closing", "Returnable", "Non-returnable", "By distributor"])}
      <div class="spacer-16"></div>
      ${card({ pad: false, body: table(
        [{ k: "Lot", label: "Lot" }, { k: "Exp", label: "Expiry" }, { k: "Window", label: "Window left" }, { k: "Returnable", label: "Returnable" }, { k: "Credit", label: "Expected credit", align: "right" }],
        rows) })}
      <div class="hint" style="margin-top:10px">Uncertain dates prompt a physical check — never asserted.</div>
    </div>`;
  };

  SCREENS.expiryReturn = function () {
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Expiry", route: "expiry" }, { label: "Return processing" }], title: "Sort each dying lot into its fate" })}
      ${card({ pad: false, body: `<div class="list">
        <div class="lrow"><div class="lrow__main"><div class="lrow__title">Pan-D 40 <span class="mono">PD40-2409</span></div><div class="lrow__sub">Ajanta · Inv AJ-5501 · expected ${money(360)}</div></div><div class="radio-row"><span class="radio is-on">Return</span><span class="radio">Sell-last</span><span class="radio">Destroy</span></div></div>
        <div class="lrow"><div class="lrow__main"><div class="lrow__title">Cetzine <span class="mono">CZ-2408</span></div><div class="lrow__sub">non-returnable → write-off</div></div><div class="radio-row"><span class="radio">Return</span><span class="radio is-on">Sell-last</span><span class="radio">Destroy</span></div></div>
        <div class="lrow"><div class="lrow__main"><div class="lrow__title">Mox 500 <span class="mono">AX-2312</span></div><div class="lrow__sub">EXPIRED</div></div><div class="radio-row"><span class="radio">Return</span><span class="radio">Sell-last</span><span class="radio is-on">Destroy</span></div></div>
      </div>` })}
      <div class="grid grid-2" style="margin-top:14px">
        ${card({ title: "Consignment · Ajanta", body: `1 lot · expected credit ~${money(360)}<div class="spacer-16"></div>${btn("Build consignment → dispatch", { variant: "primary", route: "returnDispatch" })}` })}
        ${card({ title: "Expired (1)", body: `Route the truly expired to provable disposal.<div class="spacer-16"></div>${btn("Route → disposal", { variant: "subtle", route: "disposal" })}` })}
      </div>
    </div>`;
  };

  SCREENS.returnDispatch = function () {
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Expiry", route: "expiry" }, { label: "Return dispatch" }], title: "Return dispatch — Ajanta RC-114" })}
      ${card({ body: `<div class="spread"><div>1 lot Pan-D · expected credit ${money(360)}</div></div>
        <div class="divider"></div>
        <div class="rtile__l">Chase: promise → money</div>
        <div style="margin-top:10px">${chaseStrip(["dispatched", "CN promised", "CN issued", "applied (Payments)"], 0)}</div>
        ${note("⚠ if Ajanta disputes count/condition, it's carried and chased — not conceded.", "amber")}
        <div class="spread" style="margin-top:14px">${btn("View in Payments", { size: "sm", variant: "ghost", route: "distributor?id=ajanta" })}${btn("Mark dispatched", { variant: "primary", action: "toast:Dispatched — CN chase started" })}</div>` })}
    </div>`;
  };

  SCREENS.disposal = function () {
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Expiry", route: "expiry" }, { label: "Disposal" }], title: "Expired-stock disposal" })}
      ${card({ title: "Segregated (out of saleable)", body: `
        <div class="checkline">${dot("green")} Mox 500 · <span class="mono">AX-2312</span> · 3 strips · expired 11/25 · in disposal bin</div>
        ${note("⛔ expired can never re-enter saleable stock.", "red")}
        <div class="formrow"><label>Method</label><select class="input"><option>Manufacturer take-back</option><option>Authorised disposal</option></select></div>
        <div class="spread" style="margin-top:14px"><span class="hint">A producible disposal record is created for inspection.</span>${btn("Confirm disposal — record destruction", { variant: "primary", action: "toast:Disposal recorded — lot closed" })}</div>` })}
    </div>`;
  };
})();
