import { MailImport } from "./MailImport";

// W3 · Receiving — now shows only the auto-downloaded bills from Email & WhatsApp
// (MailImport). The manual "Import an invoice" workflow is preserved in
// ImportInvoice.tsx and can be re-rendered here when it's needed again.
export function Receiving() {
  return (
    <div className="recv">
      <MailImport />
    </div>
  );
}
