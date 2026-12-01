import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { CreditReviewItem, FamilyDetailsView, MessageView, ReceivableView } from "../types";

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
  in_person: "No phone on file — remind in person.",
  not_opted_in: "Not opted in — ask consent before sending.",
};

// W7 · Udhar — the shadow notebook made lawful. Who owes, how much, how old —
// with reminders that preserve face (private, opt-in, never public dunning) and
// forgiveness as a conscious choice (Ch17). A no-phone customer is reminded in
// person, never faked (O-16). The WhatsApp outbox queues offline and sends later.
export function Udhar() {
  const [rows, setRows] = useState<ReceivableView[]>([]);
  const [messages, setMessages] = useState<MessageView[]>([]);
  const [reviews, setReviews] = useState<CreditReviewItem[]>([]);
  const [tab, setTab] = useState<"receivables" | "reviews" | "outbox">("receivables");
  const [payTarget, setPayTarget] = useState<ReceivableView | null>(null);
  const [payFamily, setPayFamily] = useState<FamilyDetailsView | null>(null);
  const [payMemberKey, setPayMemberKey] = useState<string>("");
  const [payRupees, setPayRupees] = useState("");
  const [payBy, setPayBy] = useState("");
  const [payMethod, setPayMethod] = useState("cash");
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [rec, out, rev] = await Promise.all([
        runQuery<ReceivableView[]>({ name: "customer.getReceivables", params: {} }),
        runQuery<MessageView[]>({ name: "messaging.getJobs", params: {} }),
        runQuery<CreditReviewItem[]>({ name: "udhar.getReviewQueue", params: {} }),
      ]);
      setRows(rec.data);
      setMessages(out.data);
      setReviews(Array.isArray(rev.data) ? rev.data : []);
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

  async function openPayModal(r: ReceivableView) {
    setPayTarget(r);
    setPayMemberKey("");
    setPayRupees((r.balance / 100).toFixed(2));
    setPayBy("");
    setPayMethod("cash");
    setPayFamily(null);
    try {
      const fam = await runQuery<FamilyDetailsView | null>({
        name: "customer.getFamilyDetails",
        params: { customerId: r.customerId },
      });
      setPayFamily(fam.data ?? null);
    } catch {
      setPayFamily(null);
    }
  }

  async function submitRepay() {
    if (!payTarget) return;
    const rupees = Number(payRupees || 0);
    if (rupees <= 0) { setMsg("enter an amount to record"); return; }
    const chosenMember = payFamily?.members.find((m) => m.name === payMemberKey);
    await run(
      "udhar.settle",
      {
        customerId: payTarget.customerId,
        amount: Math.round(rupees * 100),
        paidBy: payBy.trim() || chosenMember?.name || "",
        method: payMethod,
        memberId: chosenMember?.memberId || "",
        memberName: chosenMember?.name || "",
      },
      `Payment of ₹${rupees.toFixed(2)} recorded for ${chosenMember ? `${chosenMember.name} (${payTarget.name ?? payTarget.customerId})` : (payTarget.name ?? payTarget.customerId)} — oldest cleared first`
    );
    setPayTarget(null);
    setPayFamily(null);
    setPayMemberKey("");
    setPayRupees("");
    setPayBy("");
  }

  const pendingReviews = reviews.filter((r) => r.status === "pending");

  return (
    <div className="udhar">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Udhaar</h1>
          <p className="page-head__sub">Customer credit balances, Karka Bhugtan repayments, and owner review.</p>
        </div>
        <div className="seg-tabs" role="tablist" aria-label="Udhaar sections">
          <button role="tab" aria-selected={tab === "receivables"} className={"seg-tab" + (tab === "receivables" ? " is-active" : "")} onClick={() => setTab("receivables")}>
            Receivables ({rows.length})
          </button>
          <button role="tab" aria-selected={tab === "reviews"} className={"seg-tab" + (tab === "reviews" ? " is-active" : "")} onClick={() => setTab("reviews")}>
            Owner Review{pendingReviews.length > 0 ? ` (${pendingReviews.length})` : ""}
          </button>
          <button role="tab" aria-selected={tab === "outbox"} className={"seg-tab" + (tab === "outbox" ? " is-active" : "")} onClick={() => setTab("outbox")}>
            WhatsApp Outbox ({messages.length})
          </button>
        </div>
      </header>

      <div className="rx-singlepane">
        <section className="pane">
          {tab === "receivables" && (
            <>
              <table className="tbl" style={{ marginTop: 0 }}>
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th className="ta-right">0–30d</th>
                    <th className="ta-right">31–60d</th>
                    <th className="ta-right">60+d</th>
                    <th className="ta-right">Balance</th>
                    <th className="ta-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.customerId}>
                      <td>
                        <b>{r.name ?? r.customerId}</b>
                        {r.phone
                          ? <span className="muted"> · {r.phone}{r.optIn ? " ✓" : ""}</span>
                          : <span className="tag" style={{ marginLeft: "6px", whiteSpace: "nowrap" }}>no phone</span>}
                        {r.creditMode && r.creditMode !== "open" && (
                          <span className="tag" style={{ marginLeft: "6px" }}>
                            {r.creditMode === "owner_only" ? "Owner approval" : "Soft warn"}
                          </span>
                        )}
                        <div className="muted" style={{ fontSize: "0.8rem" }}>oldest {r.oldestDays}d</div>
                      </td>
                      <td className="ta-right">{r.bucket0_30 ? money(r.bucket0_30) : "—"}</td>
                      <td className="ta-right">{r.bucket31_60 ? money(r.bucket31_60) : "—"}</td>
                      <td className={"ta-right" + (r.bucket60plus ? " udhar__old60" : "")}>{r.bucket60plus ? money(r.bucket60plus) : "—"}</td>
                      <td className="ta-right"><b>{money(r.balance)}</b></td>
                      <td className="ta-right">
                        <div style={{ display: "inline-flex", gap: "6px", flexWrap: "nowrap" }}>
                          <button
                            type="button"
                            className="btn btn--sm btn--primary"
                            style={{ whiteSpace: "nowrap" }}
                            onClick={() => void openPayModal(r)}
                          >
                            Pay
                          </button>
                          <button type="button" className="btn btn--sm" onClick={() => remind(r.customerId)}>Remind</button>
                          <button
                            type="button"
                            className="btn btn--sm btn--ghost"
                            title="Write off as bad debt"
                            onClick={() => run("udhar.markBadDebt", { customerId: r.customerId, amount: r.balance }, "written off — forgiven with dignity")}
                          >
                            Forgive
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {rows.length === 0 && <tr><td colSpan={6} className="muted">No open receivables.</td></tr>}
                </tbody>
              </table>
            </>
          )}

          {tab === "reviews" && (
            <>
              <span className="muted">Pending owner-only approvals and staff discretion events for evening review.</span>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th>Type</th>
                    <th className="ta-right">Sale / Balance</th>
                    <th>Staff &amp; Note</th>
                    <th>Status</th>
                    <th className="ta-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {reviews.map((rv) => (
                    <tr key={rv.reviewId}>
                      <td>
                        <b>{rv.customerName}</b>
                        {rv.buyerName ? <div className="muted" style={{ fontSize: "0.82rem" }}>Buyer: {rv.buyerName}</div> : null}
                        {rv.billNo ? <div className="muted" style={{ fontSize: "0.82rem" }}>Bill {rv.billNo}</div> : null}
                      </td>
                      <td>
                        <span className={"pill " + (rv.kind === "approval" ? "pill--short_dated" : "")}>
                          {rv.kind === "approval" ? "WhatsApp Approval" : "Discretion Review"}
                        </span>
                      </td>
                      <td className="ta-right">
                        <b>{money(rv.amount)}</b>
                        <div className="muted" style={{ fontSize: "0.8rem" }}>After: {money(rv.balanceAfter)}</div>
                      </td>
                      <td>
                        <div>{rv.staffName || "Staff"}</div>
                        <div className="muted" style={{ fontSize: "0.82rem" }}>{rv.reason || "—"}</div>
                      </td>
                      <td><span className={"pill pill--" + rv.status}>{rv.status}</span></td>
                      <td className="ta-right">
                        {rv.kind === "approval" && rv.status === "pending" ? (
                          <div style={{ display: "inline-flex", gap: "6px" }}>
                            <button className="btn btn--sm btn--primary"
                              onClick={() => run("udhar.decideApproval", { reviewId: rv.reviewId, decision: "approved" }, "Approved via Owner check")}>
                              Approve (Yes)
                            </button>
                            <button className="btn btn--sm btn--ghost"
                              onClick={() => run("udhar.decideApproval", { reviewId: rv.reviewId, decision: "declined" }, "Declined")}>
                              Decline (No)
                            </button>
                          </div>
                        ) : rv.status === "pending" ? (
                          <button className="btn btn--sm"
                            onClick={() => run("udhar.markReviewed", { reviewId: rv.reviewId }, "Marked reviewed")}>
                            Mark reviewed
                          </button>
                        ) : (
                          <span className="muted">Done</span>
                        )}
                      </td>
                    </tr>
                  ))}
                  {reviews.length === 0 && <tr><td colSpan={6} className="muted">No credit exceptions or pending approvals.</td></tr>}
                </tbody>
              </table>
            </>
          )}

          {tab === "outbox" && (
            <>
              <span className="muted">Private opt-in WhatsApp messages queued offline; sent automatically on reconnect.</span>
              <div className="udhar__out" style={{ marginTop: "0.75rem" }}>
                {messages.length === 0 && <span className="muted">No messages queued.</span>}
                {messages.map((m) => (
                  <div key={m.jobId} className={"udhar__msg udhar__msg--" + m.status}>
                    <div className="udhar__msghead">
                      <span className="mono">{m.to || "In-person"}</span>
                      <span className={"pill pill--" + m.status}>{m.status}</span>
                    </div>
                    <div className="udhar__msgbody">{m.body}</div>
                  </div>
                ))}
              </div>
            </>
          )}

          {msg && <div className="status" style={{ marginTop: "0.75rem" }}>{msg}</div>}
        </section>
      </div>

      {payTarget && (
        <div className="rx-modal-backdrop" onClick={(e) => { if (e.target === e.currentTarget) setPayTarget(null); }}>
          <section
            className="rx-modal"
            style={{ width: "min(30rem, 94vw)" }}
            role="dialog"
            aria-modal="true"
            aria-label={`Record repayment for ${payTarget.name ?? payTarget.customerId}`}
            onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setPayTarget(null); } }}
          >
            <header className="rx-modal__head">
              <h3>Karka Bhugtan · {payTarget.name ?? payTarget.customerId}</h3>
              <button type="button" className="btn btn--sm btn--ghost" onClick={() => setPayTarget(null)}>Close</button>
            </header>
            <div className="muted">Household balance: <b>{money(payTarget.balance)}</b> (oldest {payTarget.oldestDays}d)</div>
            {payFamily && payFamily.members.length > 1 && (
              <label style={{ display: "grid", gap: "4px", fontSize: "0.88rem" }}>
                Settle for
                <select
                  className="cmp__filter"
                  value={payMemberKey}
                  onChange={(e) => {
                    const next = e.target.value;
                    setPayMemberKey(next);
                    const member = payFamily.members.find((m) => m.name === next);
                    const amt = member ? member.udhaar : payTarget.balance;
                    if (amt > 0) setPayRupees((amt / 100).toFixed(2));
                  }}
                >
                  <option value="">Household level (all members · {money(payTarget.balance)})</option>
                  {payFamily.members.map((m) => (
                    <option key={`${m.memberId}-${m.name}`} value={m.name}>
                      {m.name} ({m.relation}) — {m.udhaar > 0 ? money(m.udhaar) : "₹0.00"}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label style={{ display: "grid", gap: "4px", fontSize: "0.88rem" }}>
              Amount received (₹)
              <input
                autoFocus
                type="number"
                step="0.01"
                className="cmp__filter"
                value={payRupees}
                onChange={(e) => setPayRupees(e.target.value)}
              />
            </label>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
              <label style={{ display: "grid", gap: "4px", fontSize: "0.88rem" }}>
                Paid by (name, optional)
                <input
                  className="cmp__filter"
                  placeholder="e.g. Amit Sharma"
                  value={payBy}
                  onChange={(e) => setPayBy(e.target.value)}
                />
              </label>
              <label style={{ display: "grid", gap: "4px", fontSize: "0.88rem" }}>
                Payment mode
                <select className="cmp__filter" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                  <option value="cash">Cash</option>
                  <option value="upi">UPI</option>
                </select>
              </label>
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" className="btn btn--ghost" onClick={() => setPayTarget(null)}>Cancel</button>
              <button type="button" className="btn btn--primary" onClick={() => void submitRepay()}>Save Payment</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
