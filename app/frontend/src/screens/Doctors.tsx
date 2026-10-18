import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { DoctorView } from "../types";

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const BLANK = { name: "", speciality: "", phone: "", regNo: "", address: "" };

// The Doctor master (prescriber directory). A first-class record so a scheduled
// sale can name a real prescriber and a customer can be linked to the doctor
// they visit.
export function Doctors() {
  const [rows, setRows] = useState<DoctorView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const ds = await runQuery<DoctorView[]>({ name: "doctor.list", params: {} });
      setRows(ds.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  async function addDoctor() {
    if (!form.name.trim()) { setMsg("a doctor needs a name"); return; }
    try {
      await sendCommand({
        name: "doctor.upsert",
        payload: {
          name: form.name.trim(),
          speciality: form.speciality.trim(),
          phone: form.phone.trim() || null,
          regNo: form.regNo.trim(),
          address: form.address.trim() || null,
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
        <h3>Add a doctor</h3>
        <div className="dir__form">
          <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Dr. Full Name" /></label>
          <label>Speciality<input value={form.speciality} onChange={(e) => setForm({ ...form, speciality: e.target.value })} placeholder="e.g. Paediatrics" /></label>
          <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="Contact number" /></label>
          <label>Reg. no<input value={form.regNo} onChange={(e) => setForm({ ...form, regNo: e.target.value })} placeholder="Medical registration" /></label>
          <label>Address<input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} placeholder="Clinic address" /></label>
          <button className="btn btn--primary" onClick={addDoctor}>Add doctor</button>
        </div>
        <span className="status">{msg}</span>
      </section>

      <section className="pane dir__list">
        <h3>Doctors <span className="muted">({rows.length})</span></h3>
        <div className="dir__tablewrap"><table className="tbl">
          <thead>
            <tr>
              <th>name</th>
              <th>speciality</th>
              <th>phone</th>
              <th>reg. no</th>
              <th>address</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.doctorId}>
                <td><b>{d.name}</b></td>
                <td>{d.speciality || "\u2014"}</td>
                <td>{d.phone ? <span className="mono">{d.phone}</span> : "\u2014"}</td>
                <td>{d.regNo || "\u2014"}</td>
                <td className="dir__addr">{d.address ?? "\u2014"}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={5} className="muted">No doctors yet.</td></tr>}
          </tbody>
        </table></div>
      </section>
    </div>
  );
}
