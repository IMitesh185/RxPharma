import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { CustomerListView, CustomerRepeatPreview, DoctorView, FamilyDetailsView, HouseholdMemberView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const BLANK = { name: "", phone: "", address: "", doctorName: "", isPatient: false, remindOptIn: false };

type CustFilter = "all" | "repeatDue" | "openReq" | "udhar";

// The Customers directory — every customer with contact, address, outstanding
// udhar, doctor, and expected repeat order review. Historical purchases are a
// reference for preparing a reviewable draft, never an automatic purchase order.
export function Customers() {
  const [rows, setRows] = useState<CustomerListView[]>([]);
  const [doctors, setDoctors] = useState<DoctorView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
  const [addOpen, setAddOpen] = useState(false);
  const [filter, setFilter] = useState<CustFilter>("all");
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState<CustomerRepeatPreview | null>(null);
  const [draftStrips, setDraftStrips] = useState<Record<string, number>>({});
  const [policyCustomer, setPolicyCustomer] = useState<CustomerListView | null>(null);
  const [policyForm, setPolicyForm] = useState({
    accountType: "individual",
    creditMode: "soft_warn",
    softWarningRupees: "1500",
    allowWhenOwnerAway: true,
    ownerGuidance: "",
  });
  const [members, setMembers] = useState<HouseholdMemberView[]>([]);
  const [familyDetails, setFamilyDetails] = useState<FamilyDetailsView | null>(null);
  const [newMember, setNewMember] = useState({ name: "", relation: "Son", phone: "", canBuyOnCredit: true, canCollect: true });
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [cs, ds] = await Promise.all([
        runQuery<CustomerListView[]>({ name: "customer.list", params: {} }),
        runQuery<DoctorView[]>({ name: "doctor.list", params: {} }),
      ]);
      setRows(cs.data);
      setDoctors(ds.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  async function addCustomer() {
    if (!form.name.trim()) { setMsg("a customer needs a name"); return; }
    try {
      const docText = form.doctorName.trim();
      const matched = docText ? doctors.find((d) => d.name.toLowerCase() === docText.toLowerCase()) : undefined;
      await sendCommand({
        name: "customer.upsert",
        payload: {
          name: form.name.trim(),
          phone: form.phone.trim() || null,
          address: form.address.trim() || null,
          isPatient: form.isPatient,
          remindOptIn: form.remindOptIn,
          doctorId: matched?.doctorId || null,
          doctorName: docText || null,
        },
        correlation: newCorrelation(),
      });
      setMsg(`Added ${form.name.trim()}`);
      setForm({ ...BLANK });
      setAddOpen(false);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function openHouseholdPolicy(c: CustomerListView) {
    setPolicyCustomer(c);
    setPolicyForm({
      accountType: c.accountType || "individual",
      creditMode: c.creditMode || "soft_warn",
      softWarningRupees: String(Math.round((c.softWarningAmount ?? 0) / 100)),
      allowWhenOwnerAway: c.allowWhenOwnerAway ?? true,
      ownerGuidance: c.ownerGuidance || "",
    });
    try {
      const [r, fam] = await Promise.all([
        runQuery<HouseholdMemberView[]>({ name: "customer.getHousehold", params: { customerId: c.customerId } }),
        runQuery<FamilyDetailsView | null>({ name: "customer.getFamilyDetails", params: { customerId: c.customerId } }).catch(() => ({ data: null })),
      ]);
      setMembers(Array.isArray(r.data) ? r.data : []);
      setFamilyDetails(fam.data ?? null);
    } catch {
      setMembers([]);
      setFamilyDetails(null);
    }
  }

  async function savePolicy() {
    if (!policyCustomer) return;
    try {
      await sendCommand({
        name: "customer.upsert",
        payload: {
          customerId: policyCustomer.customerId,
          name: policyCustomer.name ?? policyCustomer.customerId,
          phone: policyCustomer.phone,
          address: policyCustomer.address,
          isPatient: policyCustomer.isPatient,
          remindOptIn: policyCustomer.optIn,
          doctorId: policyCustomer.doctorId,
          accountType: policyForm.accountType,
          creditMode: policyForm.creditMode,
          softWarningAmount: Math.max(0, Math.round((Number(policyForm.softWarningRupees) || 0) * 100)),
          allowWhenOwnerAway: policyForm.allowWhenOwnerAway,
          ownerGuidance: policyForm.ownerGuidance.trim(),
        },
        correlation: newCorrelation(),
      });
      setMsg(`Saved household & credit settings for ${policyCustomer.name ?? policyCustomer.customerId}`);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function addHouseholdMember() {
    if (!policyCustomer) return;
    const fullName = newMember.name.trim();
    const rel = newMember.relation.trim();
    if (!fullName || fullName.split(/\s+/).length < 2) {
      setMsg("Enter the family member's full name (First + Last) so two people with the same first name are never confused.");
      return;
    }
    if (!rel) {
      setMsg("Enter the relationship status (e.g. Son, Wife, Daughter).");
      return;
    }
    try {
      await sendCommand({
        name: "customer.upsertHouseholdMember",
        payload: {
          primaryCustomerId: policyCustomer.customerId,
          name: fullName,
          relation: rel,
          phone: newMember.phone.trim() || null,
          canBuyOnCredit: newMember.canBuyOnCredit,
          canCollect: newMember.canCollect,
          isBeneficiary: true,
        },
        correlation: newCorrelation(),
      });
      setNewMember({ name: "", relation: "Son", phone: "", canBuyOnCredit: true, canCollect: true });
      setMsg(`Added ${fullName} (${rel}) to ${policyCustomer.name}'s household.`);
      await openHouseholdPolicy(policyCustomer);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function removeHouseholdMember(memberId: string) {
    if (!policyCustomer) return;
    try {
      await sendCommand({
        name: "customer.removeHouseholdMember",
        payload: { primaryCustomerId: policyCustomer.customerId, memberId },
        correlation: newCorrelation(),
      });
      await openHouseholdPolicy(policyCustomer);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function openRepeatPreview(customerId: string) {
    try {
      const r = await runQuery<CustomerRepeatPreview[]>({
        name: "customer.getRepeatPreviews",
        params: { customerId },
      });
      const item = r.data?.[0] ?? null;
      setPreview(item);
      if (item) {
        const init: Record<string, number> = {};
        for (const ref of item.referenceItems) {
          init[ref.medId] = ref.lastStrips;
        }
        setDraftStrips(init);
      }
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function prepareRequestDraft() {
    if (!preview) return;
    const selected = preview.referenceItems.filter((it) => (draftStrips[it.medId] ?? 0) > 0);
    if (selected.length === 0) {
      setMsg("Select at least one medicine quantity to prepare a request draft.");
      return;
    }
    try {
      for (const it of selected) {
        const strips = draftStrips[it.medId] ?? it.lastStrips;
        const units = strips * Math.max(it.packSize || 1, 1);
        await sendCommand({
          name: "custorder.place",
          payload: {
            customerId: preview.customerId,
            customerName: preview.customerName,
            medId: it.medId,
            medName: it.brand,
            qty: units,
            neededBy: preview.expectedReviewDate || "",
            note: `Prepared from previous bill ${preview.lastBillNo} for review`,
          },
          correlation: newCorrelation(),
        });
      }
      setMsg(`Prepared ${selected.length} reviewable customer request(s) for ${preview.customerName}. Open Buying to review before ordering.`);
      await openRepeatPreview(preview.customerId);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function prepareCounterSaleDraft() {
    if (!preview) return;
    const inStockItems = preview.referenceItems.filter((it) => (draftStrips[it.medId] ?? 0) > 0 && it.usableOnHand > 0);
    if (inStockItems.length === 0) {
      setMsg("None of the selected medicines are currently in stock on your shelf — prepare a customer request instead.");
      return;
    }
    try {
      const started = await sendCommand({
        name: "sale.start",
        payload: { label: preview.customerName, customerId: preview.customerId },
        correlation: newCorrelation(),
      });
      const saleId = String(started.result.saleId);
      for (const it of inStockItems) {
        const strips = draftStrips[it.medId] ?? it.lastStrips;
        await sendCommand({
          name: "sale.addLine",
          payload: {
            saleId,
            medId: it.medId,
            qty: strips,
            unit: it.packSize > 1 ? "strip" : "unit",
          },
          correlation: newCorrelation(),
        });
      }
      setPreview(null);
      location.hash = "#/billing";
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  const repeatDueCount = rows.filter((c) => c.repeatDueSoon).length;
  const openReqCount = rows.filter((c) => (c.openRequestCount ?? 0) > 0).length;
  const udharCount = rows.filter((c) => c.balance > 0).length;

  const filtered = rows.filter((c) => {
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!(c.name || "").toLowerCase().includes(q) && !(c.phone || "").includes(q)) return false;
    }
    if (filter === "repeatDue") return Boolean(c.repeatDueSoon);
    if (filter === "openReq") return (c.openRequestCount ?? 0) > 0;
    if (filter === "udhar") return c.balance > 0;
    return true;
  });

  return (
    <div className="dir">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Customers</h1>
          <p className="page-head__sub">Contact details, expected repeat refills, and Udhaar balances.</p>
        </div>
        <div className="page-head__acts">
          {msg && <span className="status">{msg}</span>}
          <button className="btn btn--primary" onClick={() => setAddOpen((o) => !o)}>
            {addOpen ? "Close" : "+ Add customer"}
          </button>
        </div>
      </header>

      {addOpen && (
        <section className="pane dir__editor">
          <h3>Add a customer</h3>
          <div className="dir__form">
            <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Full name" autoFocus /></label>
            <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="10-digit mobile" /></label>
            <label>Address<input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} placeholder="House, area, city" /></label>
            <label>Doctor
              <input
                type="text"
                list="rx-dir-doctors"
                value={form.doctorName}
                onChange={(e) => setForm({ ...form, doctorName: e.target.value })}
                placeholder="Type doctor name (optional)"
              />
              <datalist id="rx-dir-doctors">
                {doctors.map((d) => <option key={d.doctorId} value={d.name} />)}
              </datalist>
            </label>
            <label className="dir__check"><input type="checkbox" checked={form.isPatient} onChange={(e) => setForm({ ...form, isPatient: e.target.checked })} />Patient</label>
            <label className="dir__check"><input type="checkbox" checked={form.remindOptIn} onChange={(e) => setForm({ ...form, remindOptIn: e.target.checked })} />Reminder opt-in</label>
            <button className="btn btn--primary" onClick={addCustomer}>Save customer</button>
          </div>
        </section>
      )}

      <section className="pane dir__list">
        <h3>Customers <span className="muted">({filtered.length})</span></h3>
        <div className="dir__toolbar">
          <input
            className="dir__search"
            placeholder="Find by name or phone…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="dir__filtergroup">
            <button className={"btn btn--sm " + (filter === "all" ? "btn--primary" : "btn--ghost")} onClick={() => setFilter("all")}>All</button>
            <button className={"btn btn--sm " + (filter === "repeatDue" ? "btn--primary" : "btn--ghost")} onClick={() => setFilter(filter === "repeatDue" ? "all" : "repeatDue")}>
              Repeat expected in 7d {repeatDueCount > 0 ? `(${repeatDueCount})` : ""}
            </button>
            <button className={"btn btn--sm " + (filter === "openReq" ? "btn--primary" : "btn--ghost")} onClick={() => setFilter(filter === "openReq" ? "all" : "openReq")}>
              Open requests {openReqCount > 0 ? `(${openReqCount})` : ""}
            </button>
            <button className={"btn btn--sm " + (filter === "udhar" ? "btn--primary" : "btn--ghost")} onClick={() => setFilter(filter === "udhar" ? "all" : "udhar")}>
              Has Udhaar {udharCount > 0 ? `(${udharCount})` : ""}
            </button>
          </div>
        </div>
        <div className="dir__tablewrap"><table className="tbl">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Last Visit</th>
              <th className="ta-right">Udhaar</th>
              <th className="ta-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((c) => (
              <tr key={c.customerId}>
                <td>
                  <div>
                    <b>{c.name ?? c.customerId}</b>
                    {c.isPatient ? <span className="dir__pt">patient</span> : null}
                    {" · "}
                    {c.phone ? <span className="mono">{c.phone}{c.optIn ? " \u2713" : ""}</span> : <span className="tag" style={{ whiteSpace: "nowrap" }}>no phone</span>}
                  </div>
                  <div className="muted" style={{ fontSize: "0.8rem" }}>
                    {[c.address, c.doctorName].filter(Boolean).join(" · ") || "—"}
                  </div>
                </td>
                <td style={{ whiteSpace: "nowrap" }}>
                  {c.lastPurchaseDate ? (
                    <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                      <span>{c.lastPurchaseDate}</span>
                      {c.repeatDueSoon && <span className="pill pill--short_dated">Repeat due</span>}
                    </div>
                  ) : (
                    <span className="muted">No bills yet</span>
                  )}
                  {(c.openRequestCount ?? 0) > 0 && (
                    <div><small className="ok">{c.openRequestCount} open request{c.openRequestCount === 1 ? "" : "s"}</small></div>
                  )}
                </td>
                <td className={"ta-right" + (c.balance > 0 ? " dir__due" : "")} style={{ whiteSpace: "nowrap" }}>{c.balance > 0 ? money(c.balance) : "\u2014"}</td>
                <td className="ta-right">
                  <div style={{ display: "inline-flex", gap: "6px", flexWrap: "nowrap", justifyContent: "flex-end" }}>
                    <button className="btn btn--sm" style={{ whiteSpace: "nowrap" }} onClick={() => openHouseholdPolicy(c)}>
                      Family{(c.householdCount ?? 0) > 0 ? ` (${c.householdCount})` : ""}
                    </button>
                    <button className="btn btn--sm" style={{ whiteSpace: "nowrap" }} onClick={() => openRepeatPreview(c.customerId)}>
                      Orders
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && <tr><td colSpan={4} className="muted">No customers in this view.</td></tr>}
          </tbody>
        </table></div>
      </section>

      {preview && (
        <>
          <div className="dist__overlay" onClick={() => setPreview(null)} />
          <aside className="drawer drawer--wide" role="dialog" aria-label={`Repeat order review for ${preview.customerName}`}>
            <div className="drawer__head">
              <div>
                <b>{preview.customerName} &middot; Previous Order &amp; Repeat Review</b>
                <div className="muted">
                  Last purchase: {preview.lastPurchaseDate || "none"}{preview.lastBillNo ? ` (Bill ${preview.lastBillNo})` : ""}
                  {preview.expectedReviewDate ? ` · Expected review date: ${preview.expectedReviewDate}` : ""}
                </div>
              </div>
              <button className="btn btn--sm btn--ghost" onClick={() => setPreview(null)}>Close</button>
            </div>
            <div className="drawer__body">
              <div style={{ padding: "8px 12px", background: "var(--surface-2, #f8f6f0)", borderRadius: "6px", marginBottom: "12px", fontSize: "0.88rem" }}>
                <b>Reviewable reference only:</b> Past purchases do not automatically place purchase orders. Confirm with the customer and prepare either a Counter Sale draft (for in-stock items) or a Customer Request draft (for Buying review).
              </div>

              {preview.referenceItems.length === 0 ? (
                <div className="muted">No previous bill items recorded for this customer yet.</div>
              ) : (
                <>
                  <h4>Medicines from previous order ({preview.lastBillNo})</h4>
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>Medicine</th>
                        <th className="ta-center">Last bought</th>
                        <th className="ta-center">Usable stock</th>
                        <th className="ta-center">Incoming PO</th>
                        <th className="ta-center">Open request</th>
                        <th className="ta-center">Draft strips</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.referenceItems.map((it) => {
                        const pack = Math.max(it.packSize || 1, 1);
                        const usableStrips = Math.floor(it.usableOnHand / pack);
                        const incomingStrips = Math.ceil(it.onOrder / pack);
                        const reqStrips = Math.ceil(it.openRequestQty / pack);
                        return (
                          <tr key={it.medId}>
                            <td>
                              <b>{it.brand}</b>
                              {it.strength ? <small className="muted"> {it.strength}</small> : null}
                            </td>
                            <td className="ta-center">{it.lastStrips} {pack > 1 ? "strip(s)" : "unit(s)"}</td>
                            <td className="ta-center">
                              <span className={usableStrips > 0 ? "ok" : "bad"}>
                                {usableStrips} {pack > 1 ? "strip(s)" : "unit(s)"}
                              </span>
                            </td>
                            <td className="ta-center">{incomingStrips > 0 ? `${incomingStrips} strip(s)` : "—"}</td>
                            <td className="ta-center">{reqStrips > 0 ? `${reqStrips} strip(s)` : "—"}</td>
                            <td className="ta-center">
                              <input
                                type="number"
                                min={0}
                                value={draftStrips[it.medId] ?? it.lastStrips}
                                onChange={(e) => setDraftStrips({ ...draftStrips, [it.medId]: Math.max(0, Number(e.target.value) || 0) })}
                                style={{ width: "64px", textAlign: "center" }}
                              />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "12px" }}>
                    <button className="btn btn--sm btn--primary" onClick={prepareCounterSaleDraft}>
                      Prepare Counter Sale draft (in-stock items)
                    </button>
                    <button className="btn btn--sm" onClick={prepareRequestDraft}>
                      Add as Customer Request (for Buying review)
                    </button>
                  </div>
                </>
              )}

              {preview.openRequests.length > 0 && (
                <div style={{ marginTop: "16px" }}>
                  <h4>Unresolved customer requests ({preview.openRequests.length})</h4>
                  <table className="tbl">
                    <thead>
                      <tr><th>Medicine</th><th>Qty</th><th>Status</th><th>Needed by / Note</th></tr>
                    </thead>
                    <tbody>
                      {preview.openRequests.map((r) => (
                        <tr key={r.orderId}>
                          <td><b>{r.medName}</b></td>
                          <td>{r.qty} units</td>
                          <td><span className={"pill pill--" + r.status}>{r.status}</span></td>
                          <td>{[r.neededBy, r.note].filter(Boolean).join(" · ") || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </aside>
        </>
      )}

      {policyCustomer && (
        <>
          <div className="dist__overlay" onClick={() => setPolicyCustomer(null)} />
          <aside className="drawer drawer--wide" role="dialog" aria-label={`Household & Credit Policy for ${policyCustomer.name ?? policyCustomer.customerId}`}>
            <div className="drawer__head">
              <div>
                <b>{policyCustomer.name ?? policyCustomer.customerId} &middot; Household &amp; Credit Policy</b>
                <div className="muted">
                  Balance: {policyCustomer.balance > 0 ? money(policyCustomer.balance) : "Clear"}
                  {policyCustomer.phone ? ` · ${policyCustomer.phone}` : ""}
                </div>
              </div>
              <button className="btn btn--sm btn--ghost" onClick={() => setPolicyCustomer(null)}>Close</button>
            </div>
            <div className="drawer__body" style={{ display: "grid", gap: "16px" }}>
              <div style={{ display: "grid", gap: "10px", padding: "12px", background: "var(--surface-2, #f8f6f0)", borderRadius: "8px" }}>
                <b>Credit Rules (Owner Controls)</b>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "10px" }}>
                  <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                    Account Type
                    <select value={policyForm.accountType} onChange={(e) => setPolicyForm({ ...policyForm, accountType: e.target.value })}>
                      <option value="individual">Individual account</option>
                      <option value="shared_household">Shared household account</option>
                    </select>
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                    Udhaar Rule
                    <select value={policyForm.creditMode} onChange={(e) => setPolicyForm({ ...policyForm, creditMode: e.target.value })}>
                      <option value="open">Open Udhaar (trusted)</option>
                      <option value="soft_warn">Soft warning (staff decides)</option>
                      <option value="owner_only">Owner approval only (WhatsApp)</option>
                    </select>
                  </label>
                  <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                    Soft Warning Amount (₹)
                    <input
                      type="number"
                      min={0}
                      value={policyForm.softWarningRupees}
                      onChange={(e) => setPolicyForm({ ...policyForm, softWarningRupees: e.target.value })}
                    />
                  </label>
                </div>
                <label style={{ display: "flex", gap: "8px", alignItems: "center", fontSize: "0.88rem" }}>
                  <input
                    type="checkbox"
                    checked={policyForm.allowWhenOwnerAway}
                    onChange={(e) => setPolicyForm({ ...policyForm, allowWhenOwnerAway: e.target.checked })}
                  />
                  Allow trusted staff to give medicines on Udhaar when Owner is Away
                </label>
                <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                  Guidance Note for Counter Staff
                  <input
                    type="text"
                    placeholder="e.g. Regular heart patient; always give urgent medicines and note for evening review"
                    value={policyForm.ownerGuidance}
                    onChange={(e) => setPolicyForm({ ...policyForm, ownerGuidance: e.target.value })}
                  />
                </label>
                <div>
                  <button className="btn btn--sm btn--primary" onClick={() => void savePolicy()}>Save Credit Policy</button>
                </div>
              </div>

              <div style={{ display: "grid", gap: "10px" }}>
                <div>
                  <b>Authorized Household Members ({members.length})</b>
                  <div className="muted" style={{ fontSize: "0.84rem" }}>
                    Family members listed here can buy or collect medicines under {policyCustomer.name}&apos;s account without creating duplicate customer accounts.
                  </div>
                </div>
                <table className="tbl">
                  <thead>
                    <tr><th>Name</th><th>Relation</th><th>Phone</th><th>Can use Udhaar</th><th className="ta-right">Udhaar</th><th></th></tr>
                  </thead>
                  <tbody>
                    {members.map((m) => {
                      const bal = familyDetails?.members.find((fm) => fm.memberId === m.memberId || fm.name === m.name)?.udhaar ?? 0;
                      return (
                        <tr key={m.memberId}>
                          <td><b>{m.name}</b></td>
                          <td>{m.relation || "Family"}</td>
                          <td className="mono">{m.phone || "—"}</td>
                          <td>{m.canBuyOnCredit ? <span className="ok">Yes</span> : <span className="muted">Cash / UPI only</span>}</td>
                          <td className={"ta-right" + (bal > 0 ? " bad" : "")}><b>{bal > 0 ? money(bal) : "0"}</b></td>
                          <td className="ta-right">
                            <button className="btn btn--sm btn--ghost" onClick={() => void removeHouseholdMember(m.memberId)}>Remove</button>
                          </td>
                        </tr>
                      );
                    })}
                    {members.length === 0 && (
                      <tr><td colSpan={6} className="muted">No household members linked yet.</td></tr>
                    )}
                  </tbody>
                </table>
                <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr 1fr auto auto", gap: "8px", alignItems: "center" }}>
                  <input
                    placeholder="Full name (First + Last, e.g. Amit Sharma)"
                    value={newMember.name}
                    onChange={(e) => setNewMember({ ...newMember, name: e.target.value })}
                  />
                  <input
                    placeholder="Relation (Son, Wife...)"
                    value={newMember.relation}
                    onChange={(e) => setNewMember({ ...newMember, relation: e.target.value })}
                  />
                  <input
                    placeholder="Phone (optional)"
                    value={newMember.phone}
                    onChange={(e) => setNewMember({ ...newMember, phone: e.target.value })}
                  />
                  <label style={{ display: "flex", gap: "5px", alignItems: "center", fontSize: "0.84rem", whiteSpace: "nowrap" }}>
                    <input
                      type="checkbox"
                      checked={newMember.canBuyOnCredit}
                      onChange={(e) => setNewMember({ ...newMember, canBuyOnCredit: e.target.checked })}
                    />
                    Use Udhaar
                  </label>
                  <button className="btn btn--sm btn--primary" onClick={() => void addHouseholdMember()}>+ Add Member</button>
                </div>
                {msg && <div className="status">{msg}</div>}
              </div>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}

