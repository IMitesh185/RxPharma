/* ============================================================================
   RxPharma — App shell, router, overlays & interactions (frontend only)
   ========================================================================== */
(function () {
  const D = window.DB;

  /* ---- Navigation model --------------------------------------------------- */
  const NAV = [
    { group: null, items: [
      { id: "dashboard", label: "Dashboard", icon: "dashboard", dot: "red" },
      { id: "billing", label: "Billing", icon: "billing", dot: "amber" },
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
    { group: null, items: [
      { id: "settings", label: "Settings", icon: "settings" },
    ]},
  ];

  // route name -> which rail item is active
  const ROUTE_NAV = {
    open: "dashboard", close: "dashboard", reconcile: "dashboard", review: "dashboard", standback: "dashboard", sales: "dashboard", sale: "dashboard",
    returns: "billing",
    orders: "orders",
    receiving: "receiving",
    stock: "stock", audit: "stock", medicine: "stock",
    expiry: "expiry", expiryReturn: "expiry", returnDispatch: "expiry", disposal: "expiry",
    customers: "customers", customer: "customers",
    deliveries: "deliveries", delivery: "deliveries",
    payments: "payments", distributor: "payments", settlement: "payments", invoice: "payments",
    settings: "settings",
  };

  /* ---- Shell -------------------------------------------------------------- */
  function shell() {
    const nav = NAV.map((g) =>
      (g.group ? `<div class="rail__group">${g.group}</div>` : "") +
      g.items.map((it) =>
        `<button class="navitem" data-nav="${it.id}" data-navid="${it.id}">
          <span class="navitem__dot ${it.dot === "red" ? "red" : it.dot ? "on" : ""}"></span>
          ${icon(it.icon)}<span class="navitem__label">${it.label}</span>
        </button>`).join("")
    ).join("");

    return `
    <div class="app">
      <aside class="rail">
        <div class="rail__brand">
          <span class="rail__logo">${icon("pill")}</span>
          <span class="rail__brandtext"><b>RxPharma</b><span>Pharmacy OS</span></span>
        </div>
        <nav class="rail__nav">${nav}</nav>
        <div class="rail__foot">
          <span class="avatar avatar--brand">${initials(D.store.user.name)}</span>
          <span class="who"><b>${D.store.user.name}</b><span>${D.store.user.role}</span></span>
          ${icon("logout")}
        </div>
      </aside>
      <div class="main">
        <header class="topbar">
          <div class="topbar__search">
            <div class="searchbar" data-action="search">${icon("search")}<span>Find a medicine, person, bill, batch…</span><kbd>⌘K</kbd></div>
          </div>
          <div class="topbar__spacer"></div>
          <div class="topbar__right">
            <div class="store-chip"><b>${D.store.name}</b></div>
            <button class="shield shield--red" data-route="readiness" title="Readiness">${icon("shield")} Attention</button>
            <button class="iconbtn" data-pop="quickadd" title="Quick actions">${icon("plus")}</button>
            <button class="iconbtn" data-pop="notifications" title="Notifications">${icon("bell")}<span class="badge">${D.awareness.length}</span></button>
            <button class="iconbtn" data-pop="parked" title="Parked work">${icon("layers")}<span class="badge badge--amber">${D.parked.length}</span></button>
            <span class="avatar avatar--brand" style="width:30px;height:30px">${initials(D.store.user.name)}</span>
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

  /* ---- Router ------------------------------------------------------------- */
  function parseHash() {
    let h = location.hash.slice(1) || "/dashboard";
    if (h[0] !== "/") h = "/" + h;
    const [path, q] = h.slice(1).split("?");
    const name = path || "dashboard";
    const params = {};
    if (q) q.split("&").forEach((kv) => { const [k, v] = kv.split("="); params[decodeURIComponent(k)] = decodeURIComponent(v || ""); });
    return { name, params };
  }
  function go(to) {
    to = String(to).replace(/^#?\/?/, "");
    location.hash = "#/" + to;
  }
  window.go = go;

  function render() {
    const { name, params } = parseHash();
    const fn = SCREENS[name];
    const content = document.getElementById("content");
    content.innerHTML = fn ? fn(params) : notFound(name);
    content.scrollTop = 0;
    // active nav
    const activeNav = ROUTE_NAV[name] || name;
    document.querySelectorAll(".navitem").forEach((n) =>
      n.classList.toggle("is-active", n.dataset.navid === activeNav));
    closeAllPopovers();
  }
  function notFound(name) {
    return `<div class="view"><div class="card"><div class="card__body center" style="min-height:200px;flex-direction:column;gap:10px">
      ${icon("alert")}<b>Screen "${esc(name)}" not found</b>${btn("Back to dashboard", { route: "dashboard", variant: "primary" })}</div></div></div>`;
  }

  /* ---- Drawer ------------------------------------------------------------- */
  function openDrawer(spec) {
    const [name, q] = spec.split("?");
    const params = {};
    if (q) q.split("&").forEach((kv) => { const [k, v] = kv.split("="); params[k] = decodeURIComponent(v || ""); });
    const builder = DRAWERS[name];
    if (!builder) return;
    const d = builder(params);
    const el = document.getElementById("drawer");
    el.innerHTML = `
      <div class="drawer__head"><h3>${d.title}</h3><button class="iconbtn" data-action="close">${icon("close")}</button></div>
      <div class="drawer__body">${d.body}</div>
      ${d.foot ? `<div class="drawer__foot">${d.foot}</div>` : ""}`;
    showScrim();
    requestAnimationFrame(() => el.classList.add("show"));
    openStack.push(() => el.classList.remove("show"));
  }

  /* ---- Modal -------------------------------------------------------------- */
  function openModal(spec) {
    const [name] = spec.split("?");
    const builder = MODALS[name];
    if (!builder) return;
    const m = builder();
    const wrap = document.getElementById("modalWrap");
    wrap.style.display = "grid";
    wrap.innerHTML = `<div class="modal ${m.wide ? "modal--wide" : ""}">
      <div class="modal__head"><h3>${m.title}</h3><button class="iconbtn" data-action="close">${icon("close")}</button></div>
      <div class="modal__body">${m.body}</div>
      ${m.foot ? `<div class="modal__foot">${m.foot}</div>` : ""}</div>`;
    showScrim();
    const modal = wrap.querySelector(".modal");
    requestAnimationFrame(() => modal.classList.add("show"));
    openStack.push(() => { modal.classList.remove("show"); setTimeout(() => { wrap.style.display = "none"; }, 180); });
  }

  /* ---- Command palette (Find-Anything U1) --------------------------------- */
  function openCmd() {
    const wrap = document.getElementById("modalWrap");
    wrap.style.display = "grid";
    wrap.innerHTML = `<div class="cmd">
      <div class="cmd__in">${icon("search")}<input id="cmdInput" placeholder="find a medicine, person, bill, batch…" autocomplete="off"><kbd class="hint">esc</kbd></div>
      <div class="cmd__results" id="cmdResults"></div>
    </div>`;
    showScrim();
    const cmd = wrap.querySelector(".cmd");
    requestAnimationFrame(() => cmd.classList.add("show"));
    const input = document.getElementById("cmdInput");
    const results = document.getElementById("cmdResults");
    function renderResults(query) {
      const qq = (query || "").toLowerCase().trim();
      const meds = D.medicines.filter((m) => !qq || m.name.toLowerCase().includes(qq) || m.molecule.toLowerCase().includes(qq)).slice(0, 5);
      const custs = D.customers.filter((c) => !qq || c.name.toLowerCase().includes(qq)).slice(0, 4);
      const dists = D.distributors.filter((x) => !qq || x.name.toLowerCase().includes(qq)).slice(0, 3);
      let html = "";
      if (qq && meds[0]) {
        const m = meds[0];
        const b = D.batches.find((x) => x.med === m.id) || {};
        html += `<div class="cmd__result-answer">
          <b>${m.name}</b> <span class="muted">${m.molecule}</span><br>
          <span class="t-green">✓ in stock</span> · batch <span class="mono">${b.id || "—"}</span> exp ${b.exp || "—"} · ${b.mrp ? money(b.mrp, { paise: true }) : "—"} (MRP, this batch)
          <div class="hstack" style="margin-top:8px">${btn("Provenance", { size: "sm", variant: "subtle", drawer: "provenance?batch=" + (b.id || ""), action: "close" })}${btn("Open medicine", { size: "sm", variant: "subtle", route: "medicine?id=" + m.id, action: "close" })}</div>
        </div>`;
      }
      if (meds.length) html += `<div class="cmd__grouplabel">Medicines</div>` + meds.map((m) =>
        `<div class="cmd__item" data-route="medicine?id=${m.id}" data-action="close">${icon("pill")}<b>${m.name}</b><span class="muted">${m.molecule}</span><span class="cmd__meta">${D.med(m.id).shelf || ""}</span></div>`).join("");
      if (custs.length) html += `<div class="cmd__grouplabel">People</div>` + custs.map((c) =>
        `<div class="cmd__item" data-route="customer?id=${c.id}" data-action="close">${icon("user")}<b>${c.name}</b><span class="cmd__meta">${c.udhar ? money(c.udhar) : ""}</span></div>`).join("");
      if (dists.length) html += `<div class="cmd__grouplabel">Distributors</div>` + dists.map((x) =>
        `<div class="cmd__item" data-route="distributor?id=${x.id}" data-action="close">${icon("truck")}<b>${x.name}</b><span class="cmd__meta">${money(x.trueNet)}</span></div>`).join("");
      if (!html) html = `<div class="cmd__grouplabel">No matches — try a different name</div>`;
      results.innerHTML = html;
    }
    renderResults("");
    input.addEventListener("input", () => renderResults(input.value));
    setTimeout(() => input.focus(), 30);
    openStack.push(() => { cmd.classList.remove("show"); setTimeout(() => { wrap.style.display = "none"; }, 160); });
  }

  /* ---- Popovers ----------------------------------------------------------- */
  let currentPop = null;
  function closeAllPopovers() { if (currentPop) { currentPop.remove(); currentPop = null; } }
  function openPopover(kind, anchor) {
    if (currentPop) { const was = currentPop.dataset.kind; closeAllPopovers(); if (was === kind) return; }
    let head = "", body = "";
    if (kind === "notifications") {
      head = "Notifications";
      body = D.awareness.map((a) =>
        `<div class="pop-item" data-route="${a.route}">${dot(a.tone)}<div class="pop-item__main"><b>${a.cat}</b><span>${a.text}</span></div></div>`).join("");
    } else if (kind === "parked") {
      head = "Parked work (" + D.parked.length + ")";
      body = D.parked.map((p) =>
        `<div class="pop-item" data-route="${p.route}"><span class="avatar" style="width:28px;height:28px">◐</span><div class="pop-item__main"><b>${p.kind} · ${p.who}</b><span>${p.at} · idle ${p.idle}</span></div></div>`).join("");
    } else if (kind === "quickadd") {
      head = "Quick actions";
      const acts = [["New sale", "billing", "billing"], ["New order", "orders", "orders"], ["Receive shipment", "receiving", "receiving"], ["New delivery", "deliveries", "deliveries"], ["Find anything", "search", "search"]];
      body = acts.map((a) => `<div class="pop-item" ${a[1] === "search" ? 'data-action="search"' : `data-route="${a[1]}"`}>${icon(a[2])}<div class="pop-item__main"><b>${a[0]}</b></div></div>`).join("");
    }
    const pop = document.createElement("div");
    pop.className = "popover";
    pop.dataset.kind = kind;
    pop.innerHTML = `<div class="popover__head"><h4>${head}</h4></div><div class="popover__body">${body}</div>`;
    document.body.appendChild(pop);
    const r = anchor.getBoundingClientRect();
    pop.style.top = r.bottom + 8 + "px";
    pop.style.right = Math.max(12, window.innerWidth - r.right) + "px";
    currentPop = pop;
  }

  /* ---- Overlays plumbing -------------------------------------------------- */
  const openStack = [];
  function showScrim() { document.getElementById("scrim").classList.add("show"); }
  function hideScrimIfEmpty() { if (!openStack.length) document.getElementById("scrim").classList.remove("show"); }
  function closeTop() {
    const close = openStack.pop();
    if (close) close();
    hideScrimIfEmpty();
  }
  function closeAllOverlays() { while (openStack.length) closeTop(); }

  /* ---- Toasts ------------------------------------------------------------- */
  function toast(msg, tone) {
    const t = document.createElement("div");
    t.className = "toast " + (tone ? "toast--" + tone : "");
    t.innerHTML = `${icon(tone === "red" ? "alert" : "check")}<span>${msg}</span>`;
    document.getElementById("toasts").appendChild(t);
    setTimeout(() => { t.style.opacity = "0"; t.style.transform = "translateY(8px)"; t.style.transition = "0.2s"; }, 2600);
    setTimeout(() => t.remove(), 2900);
  }
  window.toast = toast;

  /* ---- Actions ------------------------------------------------------------ */
  function runAction(spec) {
    const [verb, arg] = spec.split(/:(.+)/);
    switch (verb) {
      case "search": openCmd(); break;
      case "close": closeTop(); break;
      case "toast": toast(arg || "Done"); break;
      case "closeModal": closeTop(); if (arg) toast(arg); break;
      case "settleSale": toast("Sale recorded — four knots tied, bill printed"); break;
      case "openShop": toast("Open and verifiably safe — readiness receipt filed"); go("dashboard"); break;
      case "closeShop": toast("Reconciled, closed, safe — carried forward to tomorrow"); go("dashboard"); break;
      default: toast("Done");
    }
  }

  /* ---- Global event wiring ------------------------------------------------ */
  function wire() {
    document.addEventListener("click", (e) => {
      // scrim closes topmost overlay
      if (e.target.id === "scrim") { closeTop(); return; }
      // ignore clicks that land on modal backdrop area (modal-wrap but not modal)
      if (e.target.id === "modalWrap") { closeTop(); return; }

      const t = e.target.closest("[data-nav],[data-route],[data-drawer],[data-modal],[data-action],[data-back],[data-pop]");
      if (!t) { // clicking elsewhere closes popovers
        if (currentPop && !e.target.closest(".popover")) closeAllPopovers();
        return;
      }
      const ds = t.dataset;
      if (ds.pop) { e.preventDefault(); openPopover(ds.pop, t); return; }
      closeAllPopovers();

      if (ds.action) runAction(ds.action);
      if (ds.modal) openModal(ds.modal);
      if (ds.drawer) openDrawer(ds.drawer);
      if (ds.nav) { go(ds.nav); }
      if (ds.route) { closeOverlaysForNav(); go(ds.route); }
      if (ds.back !== undefined && ds.back !== null && t.hasAttribute("data-back")) history.back();
    });

    // price cap demo (over-MRP prevented at source)
    document.addEventListener("input", (e) => {
      const inp = e.target.closest(".pricecap input");
      if (!inp) return;
      const cap = 30.5;
      const wrap = inp.closest(".pricecap");
      if (parseFloat(inp.value) > cap) { inp.value = cap.toFixed(2); wrap.classList.add("is-blocked"); setTimeout(() => wrap.classList.remove("is-blocked"), 900); toast("Price capped at batch MRP ₹30.50 — over-MRP is impossible", "red"); }
    });

    // keyboard
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openCmd(); }
      if (e.key === "Escape") { if (openStack.length) closeTop(); else closeAllPopovers(); }
    });

    window.addEventListener("hashchange", render);
    window.addEventListener("resize", closeAllPopovers);
  }
  function closeOverlaysForNav() {
    // when navigating from within a drawer/modal, close overlays
    if (openStack.length) closeAllOverlays();
  }

  /* ---- Boot --------------------------------------------------------------- */
  function boot() {
    document.getElementById("root").innerHTML = shell();
    wire();
    if (!location.hash) location.hash = "#/dashboard";
    render();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
