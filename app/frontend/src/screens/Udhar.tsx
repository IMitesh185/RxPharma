import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { MessageView, ReceivableView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const OUTCOME: Record<string, string> = {
  queued: "WhatsApp reminder queued — private, one-to-one.",
  in_person: "No phone on file — remind in person (O-16). Courier skipped honestly.",
  not_opted_in: "Not opted in — ask consent before sending.",
};

// W7 · Udhar — the shadow notebook made lawful. Who owes, how much, how old —
// with reminders that preserve face (private, opt-in, never public dunning) and
// forgiveness as a conscious choice (Ch17). A no-phone customer is reminded in
// person, never faked (O-16). The WhatsApp outbox queues offline and sends later.
export function Udhar() {
  const [rows, setRows] = useState<ReceivableView[]>([]);
  const [messages, setMessages] = useState<MessageView[]>([]);
  const [repay, setRepay] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [rec, out] = await Promise.all([
        runQuery<ReceivableView[]>({ name: "customer.getReceivables", params: {} }),
        runQuery<MessageView[]>({ name: "messaging.getJobs", params: {} }),
      ]);
      setRows(rec.data);
      setMessages(out.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 4000);
    return () => clearInterval(t);
  }, [refresh]);

  async function run(name: string, payload: Record<string, unknown>, ok: string) {
    try {
      await sendCommand({ name, payload, correlation: newCorrelation() });
      setMsg(ok);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function remind(customerId: string) {
    try {
      const r = await sendCommand({ name: "udhar.remind", payload: { customerId }, correlation: newCorrelation() });
      setMsg(OUTCOME[r.result.outcome as string] ?? String(r.result.outcome));
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function doRepay(customerId: string) {
    const rupees = Number(repay[customerId] || 0);
    if (rupees <= 0) { setMsg("enter an amount to record"); return; }
    run("udhar.settle", { customerId, amount: Math.round(rupees * 100) }, "repayment recorded — oldest cleared first");
    setRepay({ ...repay, [customerId]: "" });
  }

  return (
    <div className="udhar">
      <div className="udhar__grid">
        <section className="pane">
          <h3>Receivables</h3>
          <span className="muted">Who owes, how much, how old. Reminders are private — never public dunning (Ch17).</span>

          <table className="tbl udhar__tbl">
            <thead>
              <tr>
                <th>customer</th>
                <th className="ta-right">0–30</th>
                <th className="ta-right">31–60</th>
                <th className="ta-right">60+</th>
                <th className="ta-right">balance</th>
                <th>reminder</th>
                <th>repay</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.customerId}>
                  <td>
                    <b>{r.name ?? r.customerId}</b>
                    {r.phone
                      ? <span className="muted"> · {r.phone}{r.optIn ? " ✓" : ""}</span>
                      : <span className="tag">no phone</span>}
                    <div className="muted udhar__old">oldest {r.oldestDays}d</div>
                  </td>
                  <td className="ta-right">{r.bucket0_30 ? money(r.bucket0_30) : "—"}</td>
                  <td className="ta-right">{r.bucket31_60 ? money(r.bucket31_60) : "—"}</td>
                  <td className={"ta-right" + (r.bucket60plus ? " udhar__old60" : "")}>{r.bucket60plus ? money(r.bucket60plus) : "—"}</td>
                  <td className="ta-right"><b>{money(r.balance)}</b></td>
                  <td>
                    <button className="btn btn--sm" onClick={() => remind(r.customerId)}>Remind</button>
                    <button className="btn btn--sm btn--ghost" title="forgive as bad debt"
                      onClick={() => run("udhar.markBadDebt", { customerId: r.customerId, amount: r.balance }, "written off — forgiven with dignity")}>Forgive</button>
                  </td>
                  <td>
                    <div className="udhar__repay">
                      <input type="number" placeholder="₹" value={repay[r.customerId] ?? ""}
                        onChange={(e) => setRepay({ ...repay, [r.customerId]: e.target.value })} />
                      <button className="btn btn--sm btn--primary" onClick={() => doRepay(r.customerId)}>Record</button>
                    </div>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={7} className="muted">No open receivables.</td></tr>}
            </tbody>
          </table>
          <span className="status">{msg}</span>
        </section>

        <section className="pane">
          <h3>WhatsApp outbox</h3>
          <span className="muted">Opt-in, one-to-one, queued offline — sends on reconnect (ADR-019).</span>
          <div className="udhar__out">
            {messages.length === 0 && <span className="muted">No messages queued.</span>}
            {messages.map((m) => (
              <div key={m.jobId} className={"udhar__msg udhar__msg--" + m.status}>
                <div className="udhar__msghead">
                  <span className="mono">{m.to}</span>
                  <span className={"pill pill--" + m.status}>{m.status}</span>
                </div>
                <div className="udhar__msgbody">{m.body}</div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
