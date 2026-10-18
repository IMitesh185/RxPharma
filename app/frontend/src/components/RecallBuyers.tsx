import type { RecallBuyer, RecallExposureView } from "../types";

type How = "phone" | "in_person" | "returned";

const HOW: Record<string, string> = { phone: "rang them", in_person: "told in person", message: "messaged", returned: "brought it back" };

function status(b: RecallBuyer): { text: string; reached: boolean } {
  if (b.contacted) return { text: HOW[b.contacted] ?? b.contacted, reached: true };
  if (b.told === "queued") return { text: "message sent", reached: true };
  if (b.customerId && b.phone && !b.optIn) return { text: "has not agreed to messages \u2014 ring them", reached: false };
  if (b.customerId && !b.phone) return { text: "no phone on record \u2014 tell them in person", reached: false };
  if (!b.customerId) return { text: "no customer on the bill \u2014 tell people at the counter or put up a notice", reached: false };
  return { text: "not messaged yet", reached: false };
}

/** Everyone who bought a recalled batch, with how to reach them and who has been reached. Messages go only to customers
 *  who have a phone and have agreed to messages; the rest are listed for the pharmacist to ring or tell in person. */
export function RecallBuyers({ exposure, onNotify, onContacted }: {
  exposure: RecallExposureView;
  onNotify: () => void;
  onContacted: (buyer: RecallBuyer, how: How) => void;
}) {
  const s = exposure.summary;
  return (
    <div className="cmp__exposure" role="region" aria-label="Who bought it">
      <b>Who bought it</b>
      {exposure.buyers.length === 0 && <span className="muted">No buyers on record for this batch.</span>}
      {exposure.buyers.length > 0 && (
        <>
          <p className="muted" role="status">
            {s.buyers} bill{s.buyers === 1 ? "" : "s"} &middot; {s.messaged} messaged &middot; {s.toCall} to ring &middot; {s.noRecord} to tell in person
            &middot; <b>{s.unreached} still unreached</b>
          </p>
          <button className="btn btn--sm btn--primary" onClick={onNotify}>Message the customers who agreed</button>
          <table className="tbl">
            <thead><tr><th>Customer</th><th>Phone</th><th>Bill</th><th>Sold</th><th className="ta-right">Qty</th><th>Status</th><th /></tr></thead>
            <tbody>
              {exposure.buyers.map((b) => {
                const st = status(b);
                return (
                  <tr key={b.saleId}>
                    <td>{b.customerName || (b.customerId ? "(no name)" : "Walk-in")}</td>
                    <td>{b.phone ?? "\u2014"}</td>
                    <td>{b.billNo || "\u2014"}</td>
                    <td>{b.soldAt ? b.soldAt.slice(0, 10) : "\u2014"}</td>
                    <td className="ta-right">{b.qty}</td>
                    <td className={st.reached ? "" : "cmp__unreached"}>{st.text}</td>
                    <td>{!st.reached && (
                      <span className="cmp__recallbtns">
                        <button className="btn btn--sm" aria-label={`Rang ${b.customerName || "walk-in"} ${b.billNo}`} onClick={() => onContacted(b, "phone")}>Rang</button>
                        <button className="btn btn--sm" aria-label={`Told ${b.customerName || "walk-in"} ${b.billNo} in person`} onClick={() => onContacted(b, "in_person")}>Told</button>
                      </span>
                    )}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
