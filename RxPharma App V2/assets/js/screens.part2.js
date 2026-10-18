/* ============================================================================
   RxPharma — Screens (Part 2): Customers/Udhar, Deliveries, Payments,
   Compliance & Readiness, Settings, Object-detail screens.
   Plus DRAWERS and MODALS.
   ========================================================================== */
(function () {
  const D = window.DB;
  const mname = (id) => D.med(id).name;

  /* ------------------------------------------------------------------ Customers */
  SCREENS.customers = function () {
    const rows = D.customers.filter((c) => c.udhar > 0).map((c) => ({
      Person: `<b>${c.name}</b>`, Balance: `<b>${money(c.udhar)}</b>`,
      Oldest: c.oldest > 40 ? `<span class="t-amber">${c.oldest} d ⚠</span>` : `${c.oldest} d`,
      Last: c.oldest > 40 ? `<span class="muted">—</span>` : "regular",
      Act: `${btn(c.phone ? "Remind — private" : "No phone — remind in person", { size: "sm", variant: "subtle", action: "remind:" + c.id })}`,
      _route: "customer?id=" + c.id,
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Customers · receivables (udhar)", sub: "A proper, reconciled receivable — without stripping the humanity.", actions: filters(["Ageing", "Festival-settle season"]) })}
      ${card({ pad: false, body: table(
        [{ k: "Person", label: "Person" }, { k: "Balance", label: "Balance", align: "right" }, { k: "Oldest", label: "Oldest" }, { k: "Last", label: "Last movement" }, { k: "Act", label: "", align: "right" }],
        rows) })}
      <div class="hstack" style="margin-top:12px">
        ${kv("Ageing 0–30", money(1880))}${kv("31–60", money(3050), "amber")}${kv("60+", money(0))}
      </div>
      <div class="hint" style="margin-top:8px">Reminders are private — a debt is never shown to the queue.</div>
    </div>`;
  };

  SCREENS.customer = function (p) {
    const c = D.cust((p && p.id) || "iqbal");
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Customers", route: "customers" }, { label: c.name }], title: c.name + " — credit account", sub: `balance ${money(c.udhar)} · oldest ${c.oldest} days ${c.oldest > 40 ? "⚠" : ""}`, actions: `${btn("Settle", { size: "sm", variant: "subtle", action: "toast:Settlement recorded" })}${btn("Remind — private", { size: "sm", variant: "subtle", action: "toast:Private reminder sent" })}${btn("Forgive — record", { size: "sm", variant: "subtle", action: "toast:Forgiveness recorded — private" })}` })}
      ${card({ title: "Entries (each = a billed Sale)", body: `<div class="timeline">
        <div class="tl"><b>3 Jun · Sale #S-611 · ${money(1200)}</b><span> — Amoxicillin (scheduled ✓ register made) · <a class="crumb is-click" data-route="sale?id=S-2043">view sale</a></span></div>
        <div class="tl"><b>20 Jun · Sale #S-702 · ${money(1850)}</b><span> · <a class="crumb is-click" data-route="sale?id=S-2043">view sale</a></span></div>
        <div class="tl dim"><b>5 Jul · settlement</b><span> −${money(0)}</span></div>
      </div>` })}
      <div class="spacer-16"></div>
      ${note("Creditworthiness context: " + (c.note || "regular customer") + " (informs — never a score). A scheduled item on credit still needs its register.")}
      <div style="margin-top:14px">${btn("+ Credit as Sale", { variant: "primary", route: "billing" })}</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Deliveries */
  SCREENS.deliveries = function () {
    const stages = { "to-verify": "To verify (blind)", packing: "Packing", out: "Out for delivery", handed: "Handed over" };
    const byStage = {};
    D.deliveries.forEach((d) => { (byStage[d.stage] = byStage[d.stage] || []).push(d); });
    const cols = Object.keys(stages).map((st) => {
      const items = (byStage[st] || []).map((d) =>
        listRow({
          lead: st === "handed" ? dot("green") : (st === "out" ? `<span class="avatar avatar--brand">${icon("truck")}</span>` : avatar(d.name)),
          title: d.name,
          tag: d.short ? pill(`${d.short} short`, "red") : (d.cold ? pill("❄ cold", "blue") : (d.scheduled ? pill("❗scheduled", "amber") : "")),
          sub: `${d.items} item${d.items > 1 ? "s" : ""} · ${d.settle}`,
          route: "delivery?id=" + d.id,
        })).join("") || `<div class="lrow"><span class="muted">—</span></div>`;
      return card({ title: stages[st], count: (byStage[st] || []).length, pad: false, body: `<div class="list">${items}</div>` });
    }).join("");
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Deliveries · today's queue", sub: "The counter's duties at a distance — a separate resumable queue.", actions: btn("New from phone/photo", { icon: "plus", size: "sm", variant: "primary", action: "toast:Blind order captured — verify before commit" }) })}
      <div class="grid grid-2">${cols}</div>
    </div>`;
  };

  SCREENS.delivery = function (p) {
    const d = D.byId(D.deliveries, (p && p.id)) || D.deliveries[0];
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Deliveries", route: "deliveries" }, { label: d.name }], title: `Delivery — ${d.name}`, sub: d.forPatient !== "self" ? `for ${d.forPatient}` : "", actions: pill(d.stage, "neutral") })}
      ${card({ title: "① Verify blind (before commit)", body: `<div class="hstack wrap gap-6">${pill("repeat name ✓", "green")}${pill("confirm strength ✓", "green")}${pill("box photo ✓", "green")}</div>` })}
      <div class="spacer-16"></div>
      ${card({ title: "② Pack", body: `${d.scheduled ? "❗ 1 scheduled → register + retained Rx travel at distance<br>" : ""}${d.cold ? "❄ conditioned pack + journey tracking + handover confirmation" : "❄ 0 cold this trip"}` })}
      <div class="spacer-16"></div>
      ${card({ title: "③ Brief the proxy", body: `<div>Address: <b>${d.address}</b> · collect <b>${d.settle}</b></div><div class="muted">counsel: "after food, finish the course"</div>${note("Recipient rule: patient's own hand — do not leave with a neighbour.", "amber")}` })}
      <div class="spread" style="margin-top:14px"><span class="muted">Settle: ${d.settle} — reconciled to the delivery</span><div class="btn-row">${btn("Send out", { variant: "subtle", action: "toast:Out for delivery — tracked" })}${btn("Confirm handover &amp; settle", { variant: "primary", action: "toast:Handover confirmed · settled · cash reconciled" })}</div></div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Payments */
  SCREENS.payments = function () {
    const rows = D.distributors.map((x) => ({
      Distributor: `<b>${x.name}</b>`,
      Due: x.dueIn < 0 ? `<span class="t-red">overdue ⚠</span>` : `in ${x.dueIn} days`,
      Net: `<b>${money(x.trueNet)}</b>`,
      Pending: x.pendingCN ? `<span class="t-amber">⚠ 1 CN unchased ${money(x.pendingCN)}</span>` : "—",
      _route: "distributor?id=" + x.id, _tone: x.dueIn < 0 ? "red" : "",
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Payments · payables calendar", sub: "Who's due now — pay on time, nothing pending forgotten.", actions: btn("Monthly settlement", { size: "sm", variant: "subtle", route: "settlement" }) })}
      ${filters(["This week", "Overdue", "Has pending CN"])}
      <div class="spacer-16"></div>
      ${card({ pad: false, body: table(
        [{ k: "Distributor", label: "Distributor" }, { k: "Due", label: "Due" }, { k: "Net", label: "True net", align: "right" }, { k: "Pending", label: "Pending" }],
        rows) })}
      <div class="hint" style="margin-top:10px">Chase a pending CN before you pay — it nets the payable.</div>
    </div>`;
  };

  SCREENS.distributor = function (p) {
    const x = D.dist((p && p.id) || "ajanta");
    return `
    <div class="view view--wide">
      ${pageHeader({ back: true, crumbs: [{ label: "Payments", route: "payments" }, { label: x.name }], title: x.name, sub: `due ${x.dueIn < 0 ? "overdue" : "in " + x.dueIn + " days"} · ${x.terms}`, actions: `${btn("Chase CN", { size: "sm", variant: "subtle", action: "toast:CN chase escalated" })}${btn("Pay true net " + money(x.trueNet), { variant: "primary", action: "toast:Paid at true net — payable closed" })}` })}
      <div class="truenet"><div><div style="font-size:11px;letter-spacing:.08em;text-transform:uppercase;opacity:.7">True net</div><div class="big">${money(x.trueNet)}</div><div class="formula">invoices ${money(x.invoices)} − CNs ${money(x.cns)} − disputed returns ${money(x.disputedReturns)} − scheme adj ${money(x.schemeAdj)}</div></div>${icon("shield")}</div>
      <div class="spacer-16"></div>
      <div class="sixgrid">
        <div class="panel"><div class="panel__h">① Outstanding invoices</div><div class="panel__b">
          ${D.invoices.filter((i) => i.dist === x.id && i.status !== "paid").map((i) => `<div class="row"><span class="crumb is-click mono" data-route="invoice?id=${i.id}">${i.id}</span><span>${money(i.amount)}</span></div>`).join("") || '<div class="muted">none</div>'}
        </div></div>
        <div class="panel"><div class="panel__h">② Credit terms</div><div class="panel__b">${x.terms}<br>freight-free slab ${money(x.freightSlab)}<br>reliability: ${x.reliability}</div></div>
        <div class="panel"><div class="panel__h">③ Returned stock (in-flight)</div><div class="panel__b"><div class="row"><span>RC-114 Pan-D</span><span>${money(360)}</span></div>${x.disputedReturns ? `<div class="row"><span class="t-amber">dispute ⚠</span><span>${money(x.disputedReturns)}</span></div>` : ""}</div></div>
        <div class="panel"><div class="panel__h">④ Pending schemes</div><div class="panel__b">${x.schemeAdj ? `<div class="row"><span>10+1 Pan-D adj</span><span>${money(x.schemeAdj)}</span></div>` : '<div class="muted">none</div>'}</div></div>
        <div class="panel"><div class="panel__h">⑤ Pending credit notes</div><div class="panel__b">${(x.pendingCNs && x.pendingCNs.length) ? x.pendingCNs.map((c) => `<div class="row"><span class="${c.today ? "t-green" : "t-amber"}">${c.today ? "● " : "⚠ "}${c.label}</span><span>${money(c.amount)}</span></div>`).join("") : '<div class="t-green">all applied ✓</div>'}</div></div>
        <div class="panel"><div class="panel__h">⑥ Recent orders / payments</div><div class="panel__b"><div class="row"><span>PO-2231 · paid 5 Jul</span><span>${money(31000)} ✓</span></div></div></div>
      </div>
      <div class="hint" style="margin-top:12px">Six components, one surface — no page-hopping. Each pivots to its origin and returns.</div>
    </div>`;
  };

  SCREENS.settlement = function () {
    const rows = D.distributors.map((x) => ({
      Distributor: `<b>${x.name}</b>`, Invoices: money(x.invoices), CNs: money(x.cns), Returns: money(x.disputedReturns), Scheme: money(x.schemeAdj),
      Net: `<b>${money(x.trueNet)}</b>`, Status: x.dueIn < 0 ? `<span class="t-red">overdue ⚠</span>` : `due ${x.dueIn}d`,
      _route: "distributor?id=" + x.id, _tone: x.dueIn < 0 ? "red" : "",
    }));
    return `
    <div class="view view--wide">
      ${pageHeader({ back: true, crumbs: [{ label: "Payments", route: "payments" }, { label: "Monthly settlement" }], title: "Monthly settlement — July" })}
      ${card({ pad: false, body: table(
        [{ k: "Distributor", label: "Distributor" }, { k: "Invoices", label: "Invoices", align: "right" }, { k: "CNs", label: "− CNs", align: "right" }, { k: "Returns", label: "− Returns", align: "right" }, { k: "Scheme", label: "+ Scheme", align: "right" }, { k: "Net", label: "True net", align: "right" }, { k: "Status", label: "Status" }],
        rows) })}
      <div class="hint" style="margin-top:10px">One view · no paper archaeology — the net computed across all sources.</div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Readiness */
  SCREENS.readiness = function () {
    const tile = (l, v, mod) => `<div class="rtile ${mod || ""}"><div class="rtile__l">${l}</div><div class="rtile__v">${v}</div></div>`;
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Readiness", badge: pill("provably ready · 1 gap closing", "amber"), sub: "Not a place you go — a standing state every workspace keeps green.", actions: btn("Inspector visit mode", { size: "sm", variant: "subtle", route: "inspector" }) })}
      <div class="rtiles">
        ${tile("Registers", `${dot("green")} current`)}
        ${tile("Invoices", `${dot("green")} filed · producible`)}
        ${tile("Retained Rx", `${dot("green")} producible`)}
        ${tile("Cold chain", `${dot("red")} excursion ⛔`, "rtile--red")}
        ${tile("Expiry", `${dot("green")} segregated`)}
        ${tile("Stock vs record", `${dot("amber")} 1 drift open`, "rtile--warn")}
        ${tile("Licence", `${dot("green")} valid (renew 4mo)`)}
        ${tile("Recall", `${dot("red")} 1 active ⛔`, "rtile--red")}
      </div>
      <div class="grid grid-2" style="margin-top:16px">
        ${card({ title: "Active events", body: `<div class="list" style="margin:-16px">
          ${listRow({ lead: dot("red"), title: "Recall — batch DL650-2312 (Dolo 650)", sub: "hold 8 · sold 22 to 9 buyers", route: "recall" })}
          ${listRow({ lead: dot("red"), title: "Cold-chain excursion 02:10–04:40", sub: "6 lots non-dispensable", route: "coldchain" })}
        </div>` })}
        ${card({ title: "Close the gap", body: `<div class="list" style="margin:-16px">
          ${listRow({ lead: dot("amber"), title: "Stock drift (zone A)", sub: "correct in Audit &amp; adjust", route: "audit" })}
        </div>` })}
      </div>
    </div>`;
  };

  SCREENS.recall = function () {
    const r = D.recall;
    return `
    <div class="view view--wide">
      ${pageHeader({ back: true, crumbs: [{ label: "Readiness", route: "readiness" }, { label: "Recall" }], title: `Recall — batch ${r.batch} (${mname(r.med)})`, sub: "The trace comes to you — nothing reconstructed by hand." })}
      <div class="answers">
        <div class="answer"><div class="answer__l">Hold</div><div class="answer__v">${r.withdrawn ? 0 : r.onHand} units</div><div>${r.withdrawn ? pill("withdrawn ✓", "green") : pill("⛔ non-saleable now", "red")}</div></div>
        <div class="answer"><div class="answer__l">Sold</div><div class="answer__v">${r.sold} units</div><div class="muted">${r.buyers} customers · identifiable</div></div>
        <div class="answer"><div class="answer__l">To whom</div><div style="margin-top:8px">${r.buyersFull.map((b) => pill(b, "neutral")).join(" ")}<br><span class="t-amber" style="font-size:12px">${r.anonymous} anonymous ⚠ (honest gap)</span></div></div>
      </div>
      <div class="spread" style="margin-top:16px"><span class="hint">A severed thread (anonymous sale) is shown honestly as a gap — never faked.</span><div class="btn-row">${btn("Notify " + r.buyers + " named buyers", { variant: "subtle", action: "toast:Buyers being notified privately" })}${r.withdrawn ? btn("View withdrawal", { variant: "subtle", route: "recallDispatch" }) : btn("Withdraw " + r.onHand + " → return/dispose", { variant: "danger", action: "withdrawRecall" })}</div></div>
    </div>`;
  };

  SCREENS.recallDispatch = function () {
    const c = D.recall.consignment;
    if (!c) return `<div class="view">${pageHeader({ back: true, crumbs: [{ label: "Recall", route: "recall" }, { label: "Withdrawal" }], title: "Recall withdrawal" })}${note("Nothing withdrawn yet.", "amber")}</div>`;
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Recall", route: "recall" }, { label: "Withdrawal" }], title: `Recall withdrawal — ${mname(c.med)}`, badge: pill("batch " + c.batch, "red") })}
      ${card({ title: "Withdrawn from saleable", body: `
        <div class="checkline">${dot("red")} ${mname(c.med)} · <span class="mono">${c.batch}</span> · ${c.qty} units · pulled from the shelf</div>
        ${note("Correct batch, correct quantity — this is the recalled Dolo, not another medicine.", "green")}
        <div class="formrow"><label>Route</label><select class="input"><option>Return to manufacturer</option><option>Segregate &amp; destroy</option></select></div>
        <div class="spread" style="margin-top:14px"><span class="hint">Buyers of the sold units remain identifiable for notification.</span>${btn("Confirm route — record", { variant: "primary", action: "toast:Recalled stock routed — record kept" })}</div>` })}
    </div>`;
  };

  SCREENS.coldchain = function () {
    const cc = D.coldChain;
    const done = cc.status === "resolved";
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Readiness", route: "readiness" }, { label: "Cold chain" }], title: "Cold-chain excursion", badge: done ? pill("resolved · " + cc.disposition, "green") : pill("⛔ affected stock", "red"), sub: `20 Jul ${cc.window} (power event) · peak ${cc.peak} · ${Math.floor(cc.outMinutes / 60)}h${cc.outMinutes % 60} out of range` })}
      ${card({ title: "Temperature trace", body: traceChart(cc.trace, 8) + `<div class="hint">Threshold 2–8°C · red bars = out of range</div>` })}
      <div class="spacer-16"></div>
      ${card({ title: "Affected lots — spoiled cold stock cannot be sold (appearance lies)", body: `<div class="list" style="margin:-16px">
        ${cc.affected.map((a) => { const b = D.batch(a.batch) || {}; return listRow({ lead: `<span class="avatar avatar--brand">${icon("snow")}</span>`, title: mname(a.med) === a.med ? a.med : mname(a.med), sub: `${a.batch} · ${a.qty} units`, right: pill(done ? (b.status || "held") : "non-dispensable", done ? "amber" : "red") }); }).join("")}
      </div>` })}
      ${done
        ? `${note("✓ Dispositioned (" + cc.disposition + ") and recorded — the shop can now open.", "green")}<div style="margin-top:12px">${btn("Back to opening", { variant: "primary", route: "open" })}</div>`
        : `<div class="spread" style="margin-top:14px"><span class="hint">The disposition is yours — recorded and defensible.</span><div class="btn-row">${btn("Hold non-dispensable", { variant: "subtle", action: "disposition:held" })}${btn("Dispose", { variant: "danger", action: "disposition:dispose" })}</div></div>`}
    </div>`;
  };

  SCREENS.inspector = function () {
    const keys = ["Licence", "Scheduled register", "Purchase invoices", "Retained Rx", "Cold-chain proof"];
    const produced = D.inspector.produced;
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Readiness", route: "readiness" }, { label: "Inspector mode" }], title: "Inspector visit — produce on demand", badge: pill("🛡 ready", "green") })}
      ${card({ title: "What is being asked?", body: `<div class="big-buttons">
        ${keys.map((x) => `<button class="bigbtn" data-action="produce:${x}" style="${produced === x ? "border-color:var(--brand);background:var(--brand-weak)" : ""}">${x}</button>`).join("")}
      </div>` })}
      <div class="spacer-16"></div>
      ${produced
        ? card({ title: "Produced: " + produced, sub: "read-only · turn the screen to the officer", pad: false, body: `<div class="list">${D.produceArtifact(produced)}</div>` })
        : note("Tap what the officer is asking for — the record produces itself from where it was made.")}
    </div>`;
  };

  /* ------------------------------------------------------------------ Settings */
  SCREENS.settings = function () {
    return `
    <div class="view view--wide">
      ${pageHeader({ title: "Settings", sub: "Set up the shop, hardware, and people — out of the day's flow, on purpose." })}
      <div class="grid grid-2">
        ${card({ title: "Store & Licence", body: `<div><b>${D.store.name}</b></div><div class="muted">${D.store.licence} · renew in ${D.store.licenceRenewMonths} months</div><div class="spacer-16"></div>${btn("Edit", { size: "sm", variant: "subtle" })}` })}
        ${card({ title: "Hardware", body: `<div class="list" style="margin:-16px">
          ${listRow({ title: "Scanner", right: pill("✓", "green") })}
          ${listRow({ title: "Label printer", right: pill("⚠ roll low", "amber") })}
          ${listRow({ title: "Fridge sensor", right: pill("✓", "green") })}
          ${listRow({ title: "Inverter", right: pill("✓", "green") })}
        </div>` })}
        ${card({ title: "People & roles", body: `<div class="hstack">${avatar("Priya", "brand")} <b>Priya</b> <span class="muted">owner</span></div><div class="hstack" style="margin-top:8px">${avatar("Ramesh")} <b>Ramesh</b> <span class="muted">assistant</span></div><div class="spacer-16"></div>${btn("+ Add person", { size: "sm", variant: "subtle" })}` })}
        ${card({ title: "Preferences", body: `<div class="muted">Order channels · reminder tone · offline sync · voice read-back</div>` })}
      </div>
    </div>`;
  };

  /* ------------------------------------------------------------------ Object screens */
  SCREENS.sales = function () {
    const rows = D.sales.map((s) => ({
      Bill: `<span class="mono">${s.id}</span>`, Time: s.time, Customer: `<b>${s.customer ? D.cust(s.customer).name : "Walk-in"}</b>`,
      Items: s.lines.length, Method: pill(s.method, s.method === "udhar" ? "amber" : "neutral"),
      Sched: s.scheduled ? pill("scheduled", "amber") : "", Total: `<b>${money(s.total)}</b>`,
      _route: "sale?id=" + s.id,
    }));
    const sp = D.salesSplit();
    return `
    <div class="view view--wide">
      ${pageHeader({ back: true, crumbs: [{ label: "Dashboard", route: "dashboard" }, { label: "Today's sales" }], title: "Today's sales", sub: `${D.sales.length} bills · ${money(D.salesTotal())}` })}
      <div class="grid grid-3" style="margin-bottom:14px">
        ${kpi({ label: "Cash", value: money(sp.cash) })}
        ${kpi({ label: "UPI", value: money(sp.upi) })}
        ${kpi({ label: "Udhar (given)", value: money(sp.udhar), tone: "amber" })}
      </div>
      ${card({ pad: false, body: table(
        [{ k: "Bill", label: "Bill" }, { k: "Time", label: "Time" }, { k: "Customer", label: "Customer" }, { k: "Items", label: "Items", align: "center" }, { k: "Method", label: "Method" }, { k: "Sched", label: "" }, { k: "Total", label: "Total", align: "right" }],
        rows) })}
    </div>`;
  };

  SCREENS.sale = function (p) {
    const s = D.sale((p && p.id) || "S-2041");
    if (!s) return '<div class="view">' + card({ title: "Sale not found", body: '<div class="muted">This bill isn\'t on record — the link may be stale.</div>' }) + '</div>';
    const lines = s.lines.map((l) =>
      listRow({ title: mname(l.med), sub: `batch ${l.batch} · ${l.qty} × ${money(l.price, { paise: true })}`, right: `<b>${money(l.qty * l.price, { paise: true })}</b>`, drawer: "provenance?batch=" + l.batch })).join("");
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Today's sales", route: "sales" }, { label: s.id }], title: `Sale ${s.id}`, sub: `${s.time} · ${D.cust(s.customer).name}`, actions: `${s.scheduled ? pill("scheduled ✓ register made", "amber") : ""}${pill(s.method, "neutral")}` })}
      ${card({ title: "Lines", sub: "the bill is the receipt", pad: false, body: `<div class="list">${lines}</div>` })}
      <div class="grid grid-2" style="margin-top:14px">
        ${card({ title: "Customer", body: `<div class="hstack">${avatar(D.cust(s.customer).name)} <div><b>${D.cust(s.customer).name}</b><div class="muted">${D.cust(s.customer).phone}</div></div></div><div class="spacer-16"></div>${btn("Open customer", { size: "sm", variant: "subtle", route: "customer?id=" + s.customer })}` })}
        ${card({ title: "Settlement", body: `${kv("Total", money(s.total, { paise: true }))}${kv("Method", s.method)}${kv("Price ≤ MRP", '<span class="t-green">✓</span>')}` })}
      </div>
    </div>`;
  };

  SCREENS.medicine = function (p) {
    const m = D.med((p && p.id) || "dolo");
    if (!m) return '<div class="view">' + card({ title: "Medicine not found", body: '<div class="muted">Not in the catalogue.</div>' }) + '</div>';
    const bs = D.batches.filter((b) => b.med === m.id);
    const rows = bs.map((b) => ({
      Batch: `<span class="mono">${b.id}</span>`, Exp: b.exp, Qty: b.qty, MRP: money(b.mrp, { paise: true }),
      From: `<span class="crumb is-click" data-route="invoice?id=${b.inv}">${b.inv}</span>`,
      _drawer: "provenance?batch=" + b.id,
    }));
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Stock", route: "stock" }, { label: m.name }], title: m.name, sub: `${m.molecule} · ${m.form}`, actions: `${sched(m.schedule)}${btn("Add to order", { size: "sm", variant: "subtle", route: "orders" })}` })}
      ${card({ title: "Batches on hand", pad: false, body: table(
        [{ k: "Batch", label: "Batch" }, { k: "Exp", label: "Expiry" }, { k: "Qty", label: "Qty", align: "center" }, { k: "MRP", label: "MRP", align: "right" }, { k: "From", label: "Invoice" }],
        rows) })}
      <div class="grid grid-2" style="margin-top:14px">
        ${card({ title: "Selling rhythm", body: `<div class="spread"><span class="muted">last 6 weeks</span>${spark([3, 4, 4, 5, 7, 8], "up")}</div>` })}
        ${card({ title: "Shelf", body: `${kv("Location", m.shelf)}${kv("Mover", m.mover || "—")}` })}
      </div>
    </div>`;
  };

  SCREENS.invoice = function (p) {
    const i = D.invoice((p && p.id) || "AJ-5567");
    if (!i) return '<div class="view">' + card({ title: "Invoice not found", body: '<div class="muted">This invoice isn\'t on record.</div>' }) + '</div>';
    const rows = i.lines.map((l) => ({ Item: `<b>${mname(l.med)}</b>`, Qty: l.qty, Batch: `<span class="mono">${l.batch}</span>`, Rate: money(l.rate, { paise: true }), Amt: `<b>${money(l.qty * l.rate)}</b>`, _drawer: "provenance?batch=" + l.batch }));
    return `
    <div class="view">
      ${pageHeader({ back: true, crumbs: [{ label: "Payments", route: "payments" }, { label: D.dist(i.dist).name, route: "distributor?id=" + i.dist }, { label: i.id }], title: `Invoice ${i.id}`, sub: `${D.dist(i.dist).name} · ${i.date}`, actions: pill(i.status, i.status === "paid" ? "green" : "blue") })}
      ${card({ title: "Lines", pad: false, body: table([{ k: "Item", label: "Item" }, { k: "Qty", label: "Qty", align: "center" }, { k: "Batch", label: "Batch" }, { k: "Rate", label: "Rate", align: "right" }, { k: "Amt", label: "Amount", align: "right" }], rows) })}
      <div class="spread" style="margin-top:14px"><span class="muted">Producible for inspection — filed as a by-product of receiving.</span><div class="btn-row">${btn("Distributor", { variant: "subtle", route: "distributor?id=" + i.dist })}${btn("Total " + money(i.amount), { variant: "primary" })}</div></div>
    </div>`;
  };

  /* ================================================================= DRAWERS */
  DRAWERS.provenance = function (p) {
    const b = D.batch((p && p.batch) || "DL650-2411");
    if (!b) return { title: "Provenance", body: '<div class="muted">Not found.</div>' };
    const recalled = b.status === "recalled";
    const excursed = b.status === "excursed";
    return {
      title: "Where did this come from",
      body: `
        <div class="spread"><div><b>${mname(b.med)}</b><div class="muted mono">batch ${b.id}</div></div>${sched(D.med(b.med).schedule)}</div>
        <div class="hstack" style="margin:10px 0">${kv("Exp", b.exp)}${kv("MRP", money(b.mrp, { paise: true }))}</div>
        ${recalled ? note("⛔ RECALLED batch — withdraw from saleable.", "red") : ""}
        ${excursed ? note("⛔ Cold-chain excursion — non-dispensable regardless of appearance.", "red") : ""}
        <div class="seclabel" style="margin-top:14px">Lot timeline</div>
        <div class="timeline">
          <div class="tl"><b>Received ${b.exp ? "12 Jul" : "—"}</b><span> · Inv <a class="crumb is-click" data-route="invoice?id=${b.inv}">${b.inv}</a> · ${D.dist(b.dist).name}</span></div>
          <div class="tl"><b>Placed 12 Jul</b><span> · shelf ${b.loc}</span></div>
          <div class="tl"><b>Sold ${Math.max(0, 42 - b.qty)} units</b><span> · across customers</span></div>
          <div class="tl dim"><b>On hand ${b.qty} units</b><span> · ${b.status}</span></div>
        </div>
        <div class="seclabel" style="margin-top:14px">Recall exposure</div>
        <div>${recalled ? pill("active recall", "red") : pill("none", "green")}</div>`,
      foot: `${btn("Invoice", { variant: "subtle", route: "invoice?id=" + b.inv })}${btn("Distributor", { variant: "subtle", route: "distributor?id=" + b.dist })}${recalled ? btn("Recall", { variant: "danger", route: "recall" }) : ""}`,
    };
  };

  DRAWERS.patient = function (p) {
    const pt = D.pat((p && p.id) || "ravi");
    if (!pt) return { title: "Patient", body: '<div class="muted">Not found.</div>' };
    return {
      title: "Patient situation",
      body: `
        <div class="spread"><div><b>${pt.name}</b><div class="muted">${pt.age} yrs · ${pt.years} years of care</div></div>${pt.cold ? pill("❄ cold-chain", "blue") : ""}</div>
        ${pt.signal ? note("● Signal now: " + pt.signal, "amber") : ""}
        <div class="seclabel" style="margin-top:14px">Regimen</div>
        <div class="reglist">${pt.regimen.map((r) => `<div>${r}</div>`).join("")}</div>
        <div class="seclabel" style="margin-top:14px">Adherence</div>
        <div class="hstack">${pt.adherence === "stretched" ? spark([3, 3, 6, 3], "down") : spark([4, 4, 4, 4])} <span class="muted">${pt.adherence}</span></div>
        ${pt.lateRefillDays ? `<div style="margin-top:10px" class="btn-row">${btn("Gentle nudge", { size: "sm", variant: "subtle", action: "toast:Gentle nudge queued" })}${btn("Refer this week", { size: "sm", variant: "subtle", action: "toast:Referral noted" })}</div>` : ""}`,
      foot: btn("Dispense (counter)", { variant: "primary", route: "billing" }),
    };
  };

  DRAWERS.scheme = function (p) {
    return {
      title: "Value this scheme",
      body: `
        <div><b>Pan-D 40</b> · Kynoch offer: Buy 10 + 2 free</div>
        <div class="spacer-16"></div>
        ${card({ pad: false, body: table(
          [{ k: "s", label: "Scheme" }, { k: "buy", label: "Buy", align: "center" }, { k: "free", label: "Free", align: "center" }, { k: "adj", label: "Sellable-adj" }],
          [{ s: "Kynoch 10+2", buy: 10, free: 2, adj: `<span class="t-amber">₹31.10 ⚠</span>` }, { s: "Ajanta 10+1", buy: 10, free: 1, adj: `<span class="t-green">₹30.20 ✓</span>` }]) })}
        ${note("⚠ Kynoch's sweeter deal is short-dated bait — you likely won't sell the free 2.", "amber")}
        <div class="hint" style="margin-top:8px">Landed cost per sellable strip — not per strip.</div>`,
      foot: `${btn("Refuse over-buy tier", { variant: "subtle", action: "toast:Over-buy tier refused" })}${btn("Take Ajanta at 10", { variant: "primary", action: "toast:Scheme folded into the order" })}`,
    };
  };

  /* ================================================================= MODALS */
  MODALS.register = function () {
    return {
      title: "Scheduled register (required, cannot skip)",
      wide: true,
      body: `
        ${note("«register: incomplete» — settlement is locked until this entry is confirmed.", "amber")}
        <div class="spacer-16"></div>
        <div class="formrow"><label>Patient</label><input class="input" value="Ravi Gupta"> </div>
        <div class="formrow"><label>Drug</label><input class="input" value="Amoxicillin 500 (from Rx ✓)"></div>
        <div class="formrow"><label>Quantity</label><input class="input" value="15 caps"></div>
        <div class="formrow"><label>Prescriber</label><input class="input" value="Dr S. Rao · Reg 4471 (from Rx ✓)"></div>
        <div class="formrow"><label>Date</label><input class="input" value="20 Jul 2026"></div>
        <div class="formrow"><label>Rx link</label><span>📎 retained · producible</span></div>`,
      foot: `<span class="hint">Pre-filled from the verified prescription — confirm each field.</span>${btn("Confirm entry → unlocks settle", { variant: "primary", action: "closeModal:Register made — settlement unlocked" })}`,
    };
  };

  MODALS.rx = function () {
    return {
      title: "Prescription intake",
      wide: true,
      body: `
        <div class="grid grid-2">
          <div class="rtile center" style="min-height:170px;color:var(--ink-3)">${icon("file")}<div>captured photo of Rx · retained ✓</div><div class="muted">Dr. S. Rao · Reg 4471 · patient: Ravi Gupta</div></div>
          <div>
            <div class="seclabel">Proposed reading (confirm — never auto-filled)</div>
            <div class="checkline">${dot("green")} Amoxicillin 500 · 1-1-1 × 5d ${pill("correct ✓", "green")}</div>
            <div class="checkline">${dot("green")} Pan-D 40 · 0-0-1 × 5d ${pill("correct ✓", "green")}</div>
            <div class="checkline">${dot("amber")} line 3 unreadable ${btn("Call prescriber", { size: "sm", variant: "subtle", action: "toast:Parked — calling prescriber" })}</div>
            <div class="divider"></div>
            <div class="hstack">${kv("Genuineness", '<span class="t-green">✓ real</span>')}${kv("Currency", '<span class="t-green">✓ 2 days</span>')}</div>
          </div>
        </div>
        ${note("Schedule H present → the register will be required on dispense.", "amber")}`,
      foot: `${btn("Refuse — record reason", { variant: "subtle", action: "closeModal:Refusal recorded — dignified" })}${btn("Bind → dispense", { variant: "primary", action: "closeModal:Authorisation bound to the sale" })}`,
    };
  };

  MODALS.mr = function () {
    return {
      title: "MR visit — capture, decide later",
      body: `
        <div class="formrow"><label>Rep / company</label><input class="input" value="Zoxil (Zydus)"></div>
        <div class="formrow"><label>Offer</label><input class="input" value="new brand + intro scheme 5+1"></div>
        <div class="formrow"><label>Claim</label><input class="input" value="'doctors are writing it a lot' — recorded to discount"></div>
        <div class="formrow"><label>New-brand hedge</label><div class="radio-row"><span class="radio is-on">small first order (1 box)</span><span class="radio">none</span></div></div>
        ${note("The counter is parked behind this — nothing is decided on the spot.")}`,
      foot: `${btn("Send to scheme eval", { variant: "subtle", drawer: "scheme?item=pand", action: "closeModal" })}${btn("Capture", { variant: "primary", action: "closeModal:MR offer captured for later" })}`,
    };
  };

  MODALS.stockout = function () {
    return {
      title: "Stockout — save the need and the trust",
      body: `
        <div><b>Azithral 500</b> shows 0 in stock</div>
        ${note("⚠ record says 0 — could be drift. Check the shelf before saying 'not available'.", "amber")}
        <div class="btn-row" style="margin:10px 0">${btn("Checked shelf — found 3", { size: "sm", variant: "subtle", action: "closeModal:False stockout — 3 found" })}${btn("Truly out", { size: "sm", variant: "subtle" })}</div>
        <div class="seclabel">If truly out — ranked by urgency «now»</div>
        <div class="list" style="border:1px solid var(--line);border-radius:10px">
          ${listRow({ lead: dot("green"), title: "Substitute — Azee 500 (same molecule)", sub: "✓ 8 in stock", right: btn("Substitute", { size: "sm", variant: "subtle", action: "closeModal:Substitution recorded" }) })}
          ${listRow({ lead: dot("green"), title: "Peer borrow — Sharma Medicals (200m)", sub: "has it · traceable both sides", right: btn("Borrow", { size: "sm", variant: "subtle", action: "closeModal:Borrow recorded with batch" }) })}
          ${listRow({ lead: dot("neutral"), title: "By morning — order + callback", sub: "captured, not remembered", right: btn("Promise", { size: "sm", variant: "subtle", action: "closeModal:Callback tracked · reorder seeded" }) })}
        </div>`,
      foot: `<span class="hint">A "ran out today" note will seed reorder.</span>`,
    };
  };
})();
