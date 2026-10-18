/* ============================================================================
   RxPharma — UI helpers, registries & component builders
   ========================================================================== */

/* Registries populated by screen files, consumed by the router in app.js */
window.SCREENS = {};
window.DRAWERS = {};
window.MODALS = {};

/* ---- Formatting ---------------------------------------------------------- */
function money(n, opts) {
  opts = opts || {};
  const neg = n < 0;
  n = Math.abs(Math.round(n * (opts.paise ? 100 : 1)) / (opts.paise ? 100 : 1));
  let s = n.toFixed(opts.paise ? 2 : 0);
  let [i, dec] = s.split(".");
  // Indian grouping
  let last3 = i.slice(-3);
  let rest = i.slice(0, -3);
  if (rest) last3 = "," + last3;
  rest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  let out = "₹" + rest + last3 + (dec ? "." + dec : "");
  return (neg ? "−" : "") + out;
}
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function initials(name) {
  return String(name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}

/* ---- Small components ---------------------------------------------------- */
function pill(text, tone) {
  return `<span class="pill pill--${tone || "neutral"}">${text}</span>`;
}
function dot(tone) {
  return `<span class="cdot cdot--${tone || "neutral"}"></span>`;
}
function avatar(name, tone) {
  return `<span class="avatar ${tone ? "avatar--" + tone : ""}">${esc(initials(name))}</span>`;
}
function sched(schedule) {
  if (schedule === "OTC") return pill("not scheduled", "neutral");
  if (schedule === "H") return pill("Schedule H", "amber");
  if (schedule === "H1") return pill("Schedule H1", "red");
  if (schedule === "X") return pill("Schedule X", "red");
  return pill(schedule, "neutral");
}

/* Key-value chip */
function kv(label, value, tone) {
  return `<div class="kv"><span class="kv__l">${label}</span><span class="kv__v ${tone ? "t-" + tone : ""}">${value}</span></div>`;
}

/* KPI card */
function kpi(o) {
  return `<button class="kpi ${o.tone ? "kpi--" + o.tone : ""}" ${o.route ? `data-route="${o.route}"` : ""}>
    <span class="kpi__top"><span class="kpi__label">${o.label}</span>${o.icon ? `<span class="kpi__icon">${icon(o.icon)}</span>` : ""}</span>
    <span class="kpi__value">${o.value}</span>
    ${o.sub ? `<span class="kpi__sub">${o.sub}</span>` : ""}
  </button>`;
}

/* Card wrapper */
function card(o) {
  return `<section class="card ${o.pad === false ? "card--flush" : ""} ${o.cls || ""}">
    ${o.title || o.actions ? `<header class="card__head">
      <div class="card__title">${o.title || ""}${o.count != null ? `<span class="count">${o.count}</span>` : ""}${o.sub ? `<span class="card__sub">${o.sub}</span>` : ""}</div>
      <div class="card__actions">${o.actions || ""}</div>
    </header>` : ""}
    <div class="card__body">${o.body || ""}</div>
  </section>`;
}

/* Section label */
function sectionLabel(t) {
  return `<div class="seclabel">${t}</div>`;
}

/* Button */
function btn(label, o) {
  o = o || {};
  const attrs = [];
  if (o.route) attrs.push(`data-route="${o.route}"`);
  if (o.drawer) attrs.push(`data-drawer="${o.drawer}"`);
  if (o.modal) attrs.push(`data-modal="${o.modal}"`);
  if (o.action) attrs.push(`data-action="${o.action}"`);
  if (o.back) attrs.push(`data-back`);
  if (o.disabled) attrs.push("disabled");
  if (o.title) attrs.push(`title="${o.title}"`);
  return `<button class="btn ${o.variant ? "btn--" + o.variant : ""} ${o.size ? "btn--" + o.size : ""} ${o.cls || ""}" ${attrs.join(" ")}>
    ${o.icon ? icon(o.icon) : ""}${label ? `<span>${label}</span>` : ""}${o.kbd ? `<kbd>${o.kbd}</kbd>` : ""}
  </button>`;
}

/* Generic table
   cols: [{k, label, align, cls, w}]  rows: [{...values, _route, _drawer, _sel}] */
function table(cols, rows, o) {
  o = o || {};
  const head = cols.map((c) => `<th class="${c.align ? "ta-" + c.align : ""}" ${c.w ? `style="width:${c.w}"` : ""}>${c.label || ""}</th>`).join("");
  const body = rows.map((r) => {
    const attrs = [];
    if (r._route) attrs.push(`data-route="${r._route}"`);
    if (r._drawer) attrs.push(`data-drawer="${r._drawer}"`);
    const cls = [r._route || r._drawer ? "is-click" : "", r._sel ? "is-sel" : "", r._tone ? "row--" + r._tone : ""].join(" ");
    const tds = cols.map((c) => `<td class="${c.align ? "ta-" + c.align : ""} ${c.cls || ""}">${r[c.k] != null ? r[c.k] : ""}</td>`).join("");
    return `<tr class="${cls}" ${attrs.join(" ")}>${tds}</tr>`;
  }).join("");
  return `<div class="tbl-wrap ${o.cls || ""}"><table class="tbl"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

/* List row */
function listRow(o) {
  const attrs = [];
  if (o.route) attrs.push(`data-route="${o.route}"`);
  if (o.drawer) attrs.push(`data-drawer="${o.drawer}"`);
  return `<div class="lrow ${o.route || o.drawer ? "is-click" : ""} ${o.cls || ""}" ${attrs.join(" ")}>
    ${o.lead ? `<div class="lrow__lead">${o.lead}</div>` : ""}
    <div class="lrow__main"><div class="lrow__title">${o.title}${o.tag ? ` ${o.tag}` : ""}</div>${o.sub ? `<div class="lrow__sub">${o.sub}</div>` : ""}</div>
    ${o.right ? `<div class="lrow__right">${o.right}</div>` : ""}
    ${o.route || o.drawer ? `<span class="lrow__chev">${icon("chevR")}</span>` : ""}
  </div>`;
}

/* Page header with breadcrumbs + actions */
function pageHeader(o) {
  const crumbs = (o.crumbs || []).map((c, i, a) =>
    `<span class="crumb ${c.route ? "is-click" : ""}" ${c.route ? `data-route="${c.route}"` : ""}>${c.label}</span>${i < a.length - 1 ? `<span class="crumb-sep">${icon("chevR")}</span>` : ""}`
  ).join("");
  return `<header class="page-head">
    <div class="page-head__l">
      ${o.back ? `<button class="iconbtn" data-back title="Back">${icon("arrowL")}</button>` : ""}
      <div>
        ${crumbs ? `<div class="crumbs">${crumbs}</div>` : ""}
        <h1 class="page-title">${o.title}${o.badge ? ` ${o.badge}` : ""}</h1>
        ${o.sub ? `<div class="page-sub">${o.sub}</div>` : ""}
      </div>
    </div>
    ${o.actions ? `<div class="page-head__r">${o.actions}</div>` : ""}
  </header>`;
}

/* Filter chips */
function filters(items) {
  return `<div class="filters">${items.map((f, i) => `<button class="chip ${i === 0 ? "is-active" : ""}">${f}</button>`).join("")}</div>`;
}

/* Empty / note strip */
function note(text, tone) {
  return `<div class="note ${tone ? "note--" + tone : ""}">${text}</div>`;
}

/* Progress bar */
function progress(done, total) {
  const pct = Math.round((done / total) * 100);
  return `<div class="progress"><span style="width:${pct}%"></span></div>`;
}

/* Sparkline (inline bars) */
function spark(values, tone) {
  const max = Math.max.apply(null, values);
  return `<span class="spark ${tone ? "spark--" + tone : ""}">${values.map((v) => `<i style="height:${Math.max(12, Math.round((v / max) * 100))}%"></i>`).join("")}</span>`;
}

/* Chase / stepper strip for CN lifecycle */
function chaseStrip(steps, current) {
  return `<div class="chase">${steps.map((s, i) =>
    `<span class="chase__step ${i <= current ? "is-done" : ""} ${i === current ? "is-now" : ""}">${dot(i <= current ? "green" : "neutral")}${s}</span>${i < steps.length - 1 ? `<span class="chase__line ${i < current ? "is-done" : ""}"></span>` : ""}`
  ).join("")}</div>`;
}

/* Temperature trace */
function traceChart(values, threshold) {
  const max = Math.max.apply(null, values.concat([threshold || 8]));
  return `<div class="trace">${values.map((v) => {
    const over = v > (threshold || 8);
    return `<span class="trace__bar ${over ? "is-over" : ""}" style="height:${Math.round((v / max) * 100)}%" title="${v}°C"></span>`;
  }).join("")}</div>`;
}
