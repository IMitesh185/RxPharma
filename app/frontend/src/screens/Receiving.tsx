import { MailImport } from "./MailImport";
import "./Receiving.css";

// W3 · Receiving — now shows only the auto-downloaded bills from Email & WhatsApp
// (MailImport). The manual "Import an invoice" workflow is preserved in
// ImportInvoice.tsx and can be re-rendered here when it's needed again.
export function Receiving() {
  return (
    <div className="recv">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Receiving</h1>
          <p className="page-head__sub">Verify distributor bills against physical cartons before adding them to stock.</p>
        </div>
      </header>
      <MailImport />
    </div>
  );
}
