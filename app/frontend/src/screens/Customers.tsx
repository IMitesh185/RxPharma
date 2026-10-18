import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { CustomerListView, DoctorView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const BLANK = { name: "", phone: "", address: "", doctorId: "", isPatient: false, remindOptIn: false };

// The Customers directory — every customer with contact, address, outstanding
// udhar, and the doctor they visit (resolved from the Doctor master). A base to
// build on: reminders, regimens, follow-ups, referrals.
export function Customers() {
  const [rows, setRows] = useState<CustomerListView[]>([]);
  const [doctors, setDoctors] = useState<DoctorView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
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
      await sendCommand({
        name: "customer.upsert",
        payload: {
          name: form.name.trim(),
          phone: form.phone.trim() || null,
          address: form.address.trim() || null,
          isPatient: form.isPatient,
          remindOptIn: form.remindOptIn,
          doctorId: form.doctorId || null,
        },
        correlation: newCorrelation(),
      });
      setMsg(`added ${form.name.trim()}`);
      setForm({ ...BLANK });
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  return (
    <div className="dir">
      <section className="pane dir__editor">
        <h3>Add a customer</h3>
        <div className="dir__form">
          <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Full name" /></label>
          <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="10-digit (blank = no phone)" /></label>
          <label>Address<input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} placeholder="House, area, city" /></label>
          <label>Doctor
            <select value={form.doctorId} onChange={(e) => setForm({ ...form, doctorId: e.target.value })}>
              <option value="">— none —</option>
              {doctors.map((d) => <option key={d.doctorId} value={d.doctorId}>{d.name}{d.speciality ? ` · ${d.speciality}` : ""}</option>)}
            </select>
          </label>
          <label className="dir__check"><input type="checkbox" checked={form.isPatient} onChange={(e) => setForm({ ...form, isPatient: e.target.checked })} />Patient</label>
          <label className="dir__check"><input type="checkbox" checked={form.remindOptIn} onChange={(e) => setForm({ ...form, remindOptIn: e.target.checked })} />Reminder opt-in</label>
          <button className="btn btn--primary" onClick={addCustomer}>Add customer</button>
        </div>
        <span className="status">{msg}</span>
      </section>

      <section className="pane dir__list">
        <h3>Customers <span className="muted">({rows.length})</span></h3>
        <div className="dir__tablewrap"><table className="tbl">
          <thead>
            <tr>
              <th>name</th>
              <th>phone</th>
              <th>address</th>
              <th className="ta-right">outstanding</th>
              <th>doctor</th>
              <th>doctor address</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.customerId}>
                <td>
                  <b>{c.name ?? c.customerId}</b>
                  {c.isPatient ? <span className="dir__pt">patient</span> : null}
                </td>
                <td>{c.phone ? <span className="mono">{c.phone}{c.optIn ? " \u2713" : ""}</span> : <span className="tag">no phone</span>}</td>
                <td className="dir__addr">{c.address ?? "\u2014"}</td>
                <td className={"ta-right" + (c.balance > 0 ? " dir__due" : "")}>{c.balance > 0 ? money(c.balance) : "\u2014"}</td>
                <td>{c.doctorName ?? "\u2014"}</td>
                <td className="dir__addr">{c.doctorAddress ?? "\u2014"}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={6} className="muted">No customers yet.</td></tr>}
          </tbody>
        </table></div>
      </section>
    </div>
  );
}
