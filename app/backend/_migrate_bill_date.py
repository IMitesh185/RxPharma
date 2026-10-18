"""One-off: add mail_inbound.bill_date and backfill it from stored BillParsed events."""
import sqlite3

c = sqlite3.connect("rxpharma.db")
cur = c.cursor()
cols = [r[1] for r in cur.execute("PRAGMA table_info(mail_inbound)")]
if "bill_date" not in cols:
    cur.execute("ALTER TABLE mail_inbound ADD COLUMN bill_date VARCHAR NOT NULL DEFAULT ''")
    print("column added")
n = cur.execute("""
    UPDATE mail_inbound SET bill_date = COALESCE((
        SELECT json_extract(e.payload, '$.date') FROM sys_event_store e
        WHERE e.type = 'BillParsed' AND json_extract(e.payload, '$.fetchId') = mail_inbound.fetch_id
        ORDER BY e.hlc DESC LIMIT 1), '')
    WHERE bill_date = ''
""").rowcount
c.commit()
print("backfilled rows:", n)
for r in cur.execute("SELECT fetch_id, invoice_no, bill_date, status, parse_status FROM mail_inbound"):
    print(r)
c.close()
