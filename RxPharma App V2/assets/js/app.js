/* ============================================================================
   RxPharma V2 — App shell, router, overlays & the ACTION layer.
   Actions dispatch to DB.* mutations, then re-render — so every settle,
   disposition, claim, withdrawal and equivalence changes real state.
   ========================================================================== */
(function () {
  const DB = window.DB;

  const NAV = [
    { group: null, items: [
      { id: "dashboard", label: "Dashboard", icon: "dashboard" },
      { id: "billing", label: "Billing", icon: "billing" },
    ]},
    { group: "Buy & Stock", items: [
      { id: "orders", label: "Orders", icon: "orders", dot: "amber" },
      { id: "receiving", label: "Receiving", icon: "receiving" },
      { id: "stock", label: "Stock", icon: "stock" },
      { id: "expiry", label: "Expiry", icon: "expiry", dot: "amber" },
    ]},
    { group: "People & Money", items: [
      { id: "customers", label: "Customers", icon: "customers" },
      { id: "deliveries", label: "Deliveries", icon: "deliveries", dot: "amber" },
      { id: "payments", label: "Payments", icon: "payments", dot: "amber" },
    ]},
    { group: null, items: [{ id: "settings", label: "Settings", icon: "settings" }]},
  ];
  const ROUTE_NAV = {
    open: "dashboard", close: "dashboard", reconcile: "dashboard", review: "dashboard", standback: "dashboard", sales: "dashboard", sale: "dashboard",
    returns: "billing", orders: "orders", receiving: "receiving", stock: "stock", audit: "stock", medicine: "stock",
    expiry: "expiry", expiryReturn: "expiry", returnDispatch: "expiry", disposal: "expiry", recallDispatch: "expiry",
    customers: "customers", customer: "customers", deliveries: "deliveries", delivery: "deliveries",
    payments: "payments", distributor: "payments", settlement: "payments", invoice: "payments", settings: "settings",
  };

  function shell() {
    const nav = NAV.map((g) =>
      (g.group ? `<div class="rail__group">${g.group}</div>` : "") +
      g.items.map((it) =>
        `<button class="navitem" data-nav="${it.id}" data-navid="${it.id}">
          <span class="navitem__dot ${it.dot === "red" ? "red" : it.dot ? "on" : ""}"></span>
          ${icon(it.icon)}<span class="navitem__label">${it.label}</span>
        </button>`).join("")).join("");
    return `
    <div class="app">
      <aside class="rail">
        <div class="rail__brand"><span class="rail__logo">${icon("pill")}</span>
          <span class="rail__brandtext"><b>RxPharma</b><span>Pharmacy OS · V2</span></span></div>
        <nav class="rail__nav">${nav}</nav>
        <div class="rail__foot"><span class="avatar avatar--brand">${initials(DB.store.user.name)}</span>
          <span class="who"><b>${DB.store.user.name}</b><span>${DB.store.user.role}</span></span>${icon("logout")}</div>
      </aside>
      <div class="main">
        <header class="topbar">
          <div class="topbar__search"><div class="searchbar" data-action="search">${icon("search")}<span>Find a medicine, person, bill, batch…</span><kbd>⌘K</kbd></div></div>
          <div class="topbar__spacer"></div>
          <div class="topbar__right">
            <div class="store-chip"><b>${DB.store.name}</b></div>
            <button class="shield" id="shield" data-route="readiness" title="Readiness">${icon("shield")}<span id="shieldTxt">Ready</span></button>
            <button class="iconbtn" data-pop="quickadd" title="Quick actions">${icon("plus")}</button>
            <button class="iconbtn" data-pop="notifications" title="Notifications">${icon("bell")}<span class="badge" id="bellBadge">0</span></button>
            <button class="iconbtn" data-pop="parked" title="Parked work">${icon("layers")}<span class="badge badge--amber" id="parkBadge">0</span></button>
            <span class="avatar avatar--brand" style="width:30px;height:30px">${initials(DB.store.user.name)}</span>
          </div>
        </header>
        <main class="content" id="content"></main>
      </div>
    </div>
    <div class="scrim" id="scrim"></div>
    <aside class="drawer" id="drawer"></aside>
    <div class="modal-wrap" id="modalWrap" style="display:none"></div>
    <div class="toasts" id="toasts"></div>`;
  }

  /* ---- Router ---- */
  function parseHash() {
    let h = location.hash.slice(1) || "/dashboard";
    if (h[0] !== "/") h = "/" + h;
    const [path, q] = h.slice(1).split("?");
    const params = {};
    if (q) q.split("&").forEach((kv) => { const [k, v] = kv.split("="); params[decodeURIComponent(k)] = decodeURIComponent(v || ""); });
    return { name: path || "dashboard", params };
  }
  function go(to) { to = String(to).replace(/^#?\/?/, ""); location.hash = "#/" + to; }
  window.go = go;

  function render() {
    const { name, params } = parseHash();
    const fn = SCREENS[name];
    const content = document.getElementById("content");
    content.innerHTML = fn ? fn(params) : notFound(name);
    content.scrollTop = 0;
    const activeNav = ROUTE_NAV[name] || name;
    document.querySelectorAll(".navitem").forEach((n) => n.classList.toggle("is-active", n.dataset.navid === activeNav));
    updateChrome();
    closeAllPopovers();
  }
  window.rerender = render;

  function updateChrome() {
    // consequence-driven chrome recomputed from live state
    const coldOpen = !DB.openReady();
    const recallOpen = !DB.recall.withdrawn;
    const dashDot = document.querySelector('[data-navid="dashboard"] .navitem__dot');
    if (dashDot) dashDot.className = "navitem__dot" + (coldOpen ? " red" : "");
    const billDot = document.querySelector('[data-navid="billing"] .navitem__dot');
    if (billDot) billDot.className = "navitem__dot" + (DB.counter.parked.some((p) => (p.note || "").includes("register")) ? " on" : "");
    const shield = document.getElementById("shield"), sTxt = document.getElementById("shieldTxt");
    if (shield) {
      shield.className = "shield " + (coldOpen || recallOpen ? "shield--red" : "shield--ok");
      sTxt.textContent = coldOpen || recallOpen ? "Attention" : "Ready";
    }
    const bell = document.getElementById("bellBadge"); if (bell) bell.textContent = DB.awareness.length;
    const park = document.getElementById("parkBadge"); if (park) park.textContent = DB.counter.parked.length;
  }

  function notFound(name) {
    return `<div class="view"><div class="card"><div class="card__body center" style="min-height:200px;flex-direction:column;gap:10px">
      ${icon("alert")}<b>Screen "${esc(name)}" not found</b>${btn("Back to dashboard", { route: "dashboard", variant: "primary" })}</div></div></div>`;
  }

  /* ---- Drawer / Modal ---- */
  function openDrawer(spec) {
    const [name, q] = spec.split("?"); const params = {};
    if (q) q.split("&").forEach((kv) => { const [k, v] = kv.split("="); params[k] = decodeURIComponent(v || ""); });
    const b = DRAWERS[name]; if (!b) return; const d = b(params);
    const el = document.getElementById("drawer");
    el.innerHTML = `<div class="drawer__head"><h3>${d.title}</h3><button class="iconbtn" data-action="close">${icon("close")}</button></div>
      <div class="drawer__body">${d.body}</div>${d.foot ? `<div class="drawer__foot">${d.foot}</div>` : ""}`;
    showScrim(); requestAnimationFrame(() => el.classList.add("show"));
    openStack.push(() => el.classList.remove("show"));
  }
  function openModal(spec) {
    const [name] = spec.split("?"); const b = MODALS[name]; if (!b) return; const m = b();
    const wrap = document.getElementById("modalWrap"); wrap.style.display = "grid";
    wrap.innerHTML = `<div class="modal ${m.wide ? "modal--wide" : ""}"><div class="modal__head"><h3>${m.title}</h3><button class="iconbtn" data-action="close">${icon("close")}</button></div>
      <div class="modal__body">${m.body}</div>${m.foot ? `<div class="modal__foot">${m.foot}</div>` : ""}</div>`;
    showScrim(); const modal = wrap.querySelector(".modal"); requestAnimationFrame(() => modal.classList.add("show"));
    openStack.push(() => { modal.classList.remove("show"); setTimeout(() => { wrap.style.display = "none"; }, 180); });
  }

  /* ---- Command palette · U1 with brand↔salt resolution ---- */
  function openCmd() {
    const wrap = document.getElementById("modalWrap"); wrap.style.display = "grid";
    wrap.innerHTML = `<div class="cmd"><div class="cmd__in">${icon("search")}<input id="cmdInput" placeholder="find a medicine, person, bill, batch…" autocomplete="off"><kbd class="hint">esc</kbd></div>
      <div class="cmd__results" id="cmdResults"></div></div>`;
    showScrim(); const cmd = wrap.querySelector(".cmd"); requestAnimationFrame(() => cmd.classList.add("show"));
    const input = document.getElementById("cmdInput"), results = document.getElementById("cmdResults");
    function draw(query) {
      const r = DB.searchResolve(query);
      const custs = DB.customers.filter((c) => query && c.name.toLowerCase().includes(query.toLowerCase())).slice(0, 3);
      let html = "";
      if (r.substitute) {
        const s = r.substitute;
        html += `<div class="cmd__result-answer"><b>${esc(s.brand)}</b> <span class="muted">(${s.salt})</span> — not stocked here.<br>
          ${s.equiv
            ? `<span class="t-green">✓ Same salt in stock:</span> <b>${s.equiv.name}</b> (${s.equiv.molecule}).
               <div class="hstack" style="margin-top:8px">${btn("Add " + s.equiv.name + " — equivalent", { size: "sm", variant: "primary", action: "addEquiv:" + s.equiv.id })}${btn("Open medicine", { size: "sm", variant: "subtle", action: "gomed:" + s.equiv.id })}</div>
               <div class="hint" style="margin-top:6px">A proposal — you confirm the substitution.</div>`
            : `<span class="t-amber">No same-salt equivalent on the shelf.</span> Order it, or offer a doctor-approved alternative.`}
        </div>`;
      }
      if (r.exact && r.exact.length) {
        const m = r.exact[0]; const b = DB.batches.find((x) => x.med === m.id) || {};
        if (query) html += `<div class="cmd__result-answer"><b>${m.name}</b> <span class="muted">${m.molecule}</span><br>
          <span class="${(b.qty || 0) > 0 ? "t-green" : "t-red"}">${(b.qty || 0) > 0 ? "✓ in stock " + b.qty : "○ out of stock"}</span> · batch <span class="mono">${b.id || "—"}</span> exp ${b.exp || "—"} · ${b.mrp ? money(b.mrp, { paise: true }) : "—"} (MRP)
          <div class="hstack" style="margin-top:8px">${btn("Add to bill", { size: "sm", variant: "primary", action: "addEquiv:" + m.id })}${btn("Provenance", { size: "sm", variant: "subtle", drawer: "provenance?batch=" + (b.id || ""), action: "close" })}</div></div>`;
        html += `<div class="cmd__grouplabel">Medicines</div>` + r.exact.map((m) =>
          `<div class="cmd__item" data-action="gomed:${m.id}">${icon("pill")}<b>${m.name}</b><span class="muted">${m.molecule}</span><span class="cmd__meta">${m.shelf || ""}</span></div>`).join("");
      }
      if (custs.length) html += `<div class="cmd__grouplabel">People</div>` + custs.map((c) =>
        `<div class="cmd__item" data-route="customer?id=${c.id}" data-action="close">${icon("user")}<b>${c.name}</b><span class="cmd__meta">${c.udhar ? money(c.udhar) : ""}</span></div>`).join("");
      if (!html) html = `<div class="cmd__grouplabel">No matches — try a molecule (e.g. "para")</div>`;
      results.innerHTML = html;
    }
    draw(""); input.addEventListener("input", () => draw(input.value)); setTimeout(() => input.focus(), 30);
    openStack.push(() => { cmd.classList.remove("show"); setTimeout(() => { wrap.style.display = "none"; }, 160); });
  }

  /* ---- Popovers ---- */
  let currentPop = null;
  function closeAllPopovers() { if (currentPop) { currentPop.remove(); currentPop = null; } }
  function openPopover(kind, anchor) {
    if (currentPop) { const was = currentPop.dataset.kind; closeAllPopovers(); if (was === kind) return; }
    let head = "", body = "";
    if (kind === "notifications") { head = "Notifications"; body = DB.awareness.map((a) => `<div class="pop-item" data-route="${a.route}">${dot(a.tone)}<div class="pop-item__main"><b>${a.cat}</b><span>${a.text}</span></div></div>`).join("") || '<div class="pop-item"><div class="pop-item__main"><b>All clear</b><span>nothing needs you</span></div></div>'; }
    else if (kind === "parked") { head = "Parked work (" + DB.counter.parked.length + ")"; body = DB.counter.parked.map((p) => `<div class="pop-item" data-route="billing"><span class="avatar" style="width:28px;height:28px">◐</span><div class="pop-item__main"><b>${p.customer ? DB.cust(p.customer).name : "Walk-in / phone"}</b><span>${p.note || (p.lines.length + " line(s)")}</span></div></div>`).join("") || '<div class="pop-item"><div class="pop-item__main"><b>Nothing parked</b></div></div>'; }
    else if (kind === "quickadd") { head = "Quick actions"; const acts = [["New sale", "billing", "billing"], ["New order", "orders", "orders"], ["Receive shipment", "receiving", "receiving"], ["New delivery", "deliveries", "deliveries"], ["Find anything", "search", "search"]]; body = acts.map((a) => `<div class="pop-item" ${a[1] === "search" ? 'data-action="search"' : `data-route="${a[1]}"`}>${icon(a[2])}<div class="pop-item__main"><b>${a[0]}</b></div></div>`).join(""); }
    const pop = document.createElement("div"); pop.className = "popover"; pop.dataset.kind = kind;
    pop.innerHTML = `<div class="popover__head"><h4>${head}</h4></div><div class="popover__body">${body}</div>`;
    document.body.appendChild(pop);
    const r = anchor.getBoundingClientRect(); pop.style.top = r.bottom + 8 + "px"; pop.style.right = Math.max(12, window.innerWidth - r.right) + "px";
    currentPop = pop;
  }

  /* ---- Overlays plumbing / toasts ---- */
  const openStack = [];
  function showScrim() { document.getElementById("scrim").classList.add("show"); }
  function closeTop() { const c = openStack.pop(); if (c) c(); if (!openStack.length) document.getElementById("scrim").classList.remove("show"); }
  function closeAllOverlays() { while (openStack.length) closeTop(); }
  function toast(msg, tone) {
    const t = document.createElement("div"); t.className = "toast " + (tone ? "toast--" + tone : "");
    t.innerHTML = `${icon(tone === "red" ? "alert" : "check")}<span>${msg}</span>`;
    document.getElementById("toasts").appendChild(t);
    setTimeout(() => { t.style.opacity = "0"; t.style.transform = "translateY(8px)"; t.style.transition = "0.2s"; }, 3200);
    setTimeout(() => t.remove(), 3500);
  }
  window.toast = toast;

  /* ---- ACTIONS ---- */
  function runAction(spec) {
    const [verb, arg] = spec.split(/:(.+)/);
    switch (verb) {
      case "search": openCmd(); break;
      case "close": closeTop(); break;
      case "toast": toast(arg || "Done"); break;
      case "closeModal": closeTop(); if (arg) toast(arg); break;
      case "gomed": closeAllOverlays(); go("medicine?id=" + arg); break;
      case "settle": { const r = DB.settle(arg); toast(r.msg, r.ok ? "" : "red"); render(); break; }
      case "addEquiv": { const r = DB.addToCounter(arg); toast(r.msg, r.ok ? "" : "red"); closeAllOverlays(); go("billing"); break; }
      case "park": { const r = DB.parkAndNew(); toast(r.msg); go("billing"); render(); break; }
      case "disposition": { const r = DB.dispositionCold(arg); toast(r.msg); render(); break; }
      case "openShop": { if (!DB.openReady()) { toast("Cold-chain not resolved — cannot open", "red"); break; } toast("Open and verifiably safe — readiness receipt filed"); go("dashboard"); break; }
      case "closeShop": toast("Reconciled, closed, safe — carried forward to tomorrow"); go("dashboard"); break;
      case "withdrawRecall": { const r = DB.withdrawRecall(); toast(r.msg); go("recallDispatch"); break; }
      case "raiseClaim": { const r = DB.raiseClaim(); toast(r.msg); go("receiving?step=verify"); break; }
      case "produce": { DB.inspector.produced = arg; toast("Produced — " + arg + " (read-only)"); render(); break; }
      case "remind": { const c = DB.cust(arg); toast(c && !c.phone ? c.name + " has no phone — reminder noted to give in person" : "Private reminder queued — dignity preserved"); break; }
      default: toast("Done");
    }
  }

  function wire() {
    document.addEventListener("click", (e) => {
      if (e.target.id === "scrim") { closeTop(); return; }
      if (e.target.id === "modalWrap") { closeTop(); return; }
      const t = e.target.closest("[data-nav],[data-route],[data-drawer],[data-modal],[data-action],[data-back],[data-pop]");
      if (!t) { if (currentPop && !e.target.closest(".popover")) closeAllPopovers(); return; }
      const ds = t.dataset;
      if (ds.pop) { e.preventDefault(); openPopover(ds.pop, t); return; }
      closeAllPopovers();
      if (ds.action) runAction(ds.action);
      if (ds.modal) openModal(ds.modal);
      if (ds.drawer) openDrawer(ds.drawer);
      if (ds.nav) go(ds.nav);
      if (ds.route) { if (openStack.length) closeAllOverlays(); go(ds.route); }
      if (t.hasAttribute("data-back")) history.back();
    });
    document.addEventListener("input", (e) => {
      const inp = e.target.closest(".pricecap input"); if (!inp) return;
      const cap = parseFloat(inp.dataset.mrp || "30.5");
      if (parseFloat(inp.value) > cap) { inp.value = cap.toFixed(2); const w = inp.closest(".pricecap"); w.classList.add("is-blocked"); setTimeout(() => w.classList.remove("is-blocked"), 900); toast("Price capped at batch MRP ₹" + cap.toFixed(2) + " — over-MRP is impossible", "red"); }
    });
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openCmd(); }
      if (e.key === "Escape") { if (openStack.length) closeTop(); else closeAllPopovers(); }
    });
    window.addEventListener("hashchange", render);
    window.addEventListener("resize", closeAllPopovers);
  }

  function boot() { document.getElementById("root").innerHTML = shell(); wire(); if (!location.hash) location.hash = "#/dashboard"; render(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
