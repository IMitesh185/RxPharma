"""Phase 1 Operating Intelligence tests:
1. Owner Present/Away + Staff role + WhatsApp Yes/No approval for owner_only Udhaar.
2. Soft warning vs. restriction (soft warning never blocks; logs to Owner Review Queue).
3. Shared Household accounts + zero duplicate customers + buyer/patient/collector/payer roles.
4. Customer Purchase Memory recall (brand, salt, doctor, informal visual/usage clues).
5. CCTV Phase 1 local timestamp + camera-channel indexing.
6. Local SQLite VACUUM INTO backup & integrity restore drill.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode


def _seed_stock(cb, pid="prod-aml", brand="Amlong 5", mol="amlodipine", clues="pink BP tablet"):
    cb.dispatch(Command(name="inventory.catalogueProduct", payload={
        "productId": pid, "brand": brand, "molecule": mol, "strength": "5mg",
        "form": "tablet", "pack": "10s", "informalClues": clues,
    }, correlation=f"cat-{pid}"))
    imp = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": "Medico", "invoiceNo": f"INV-{pid}", "date": "2026-07-01",
        "lines": [{"medId": pid, "orderedQty": 10, "batchNo": "B-101", "exp": "2028-06-30", "mrp": 5000, "rate": 3500}],
    }, correlation=f"imp-{pid}")).result
    rcpt = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": imp["invoiceId"]}, correlation=f"op-{pid}")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyAllAsBilled", payload={"receiptId": rcpt}, correlation=f"ver-{pid}"))
    cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rcpt}, correlation=f"acc-{pid}"))


def test_soft_warning_and_overdue_do_not_block_and_flag_owner_review(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb)
    # Create customer Rajesh with soft warning Rs 1500 (150000p) and guidance
    cid = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Rajesh Sharma", "phone": "9811112222", "accountType": "shared_household",
        "creditMode": "soft_warn", "softWarningAmount": 150000, "allowWhenOwnerAway": True,
        "ownerGuidance": "Settles every 1st of month",
    }, correlation="cust-raj")).result["customerId"]
    old = (date.fromisoformat(container["clock"].wall_iso()[:10]) - timedelta(days=45)).isoformat()
    cb.dispatch(Command(name="udhar.extend", payload={"customerId": cid, "amount": 180000, "at": old}, correlation="old-bal"))

    # Owner marks Away & Staff is operating
    cb.dispatch(Command(name="admin.setShopState", payload={
        "ownerPresent": False, "operatorRole": "staff", "operatorName": "Ramesh",
    }, correlation="st-away"))

    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": cid}, correlation="s1")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-aml", "qty": 1, "unit": "strip"}, correlation="s1-add"))
    settled = cb.dispatch(Command(name="sale.settle", payload={
        "saleId": sid, "method": "udhar", "buyerName": "Rajesh Sharma",
    }, correlation="s1-set")).result
    # Never blocks: total 1800 + 50 = 1850 Rs
    assert settled["udharBalance"] == 185000

    reviews = qb.dispatch(Query(name="udhar.getReviewQueue", params={})).data
    assert len(reviews) == 1
    assert reviews[0]["kind"] == "review" and "overdue" in reviews[0]["reason"] and "soft guide" in reviews[0]["reason"]
    assert reviews[0]["staffName"] == "Ramesh"

    # CCTV Phase 1 automatically indexed the Udhaar transaction timestamp
    refs = qb.dispatch(Query(name="cctv.getReferences", params={"eventType": "UdharExtended"})).data
    assert len(refs) >= 1 and refs[0]["cameraLabel"] == "Counter 1"


def test_household_member_uses_primary_without_duplicate_and_unregistered_needs_upfront(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb)
    cid = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Rajesh Sharma", "phone": "9811112222", "accountType": "shared_household", "creditMode": "open",
    }, correlation="c-raj")).result["customerId"]
    cb.dispatch(Command(name="customer.upsertHouseholdMember", payload={
        "primaryCustomerId": cid, "name": "Amit Sharma", "relation": "Son", "canBuyOnCredit": True, "canCollect": True,
    }, correlation="hh-amit"))

    # Searching "Amit" finds Rajesh's account via matchedMember
    hits = qb.dispatch(Query(name="customer.searchWithHousehold", params={"q": "Amit"})).data
    assert len(hits) == 1 and hits[0]["customerId"] == cid and hits[0]["matchedMember"]["name"] == "Amit Sharma"

    cb.dispatch(Command(name="admin.setShopState", payload={"ownerPresent": False, "operatorRole": "staff"}, correlation="away1"))

    # Registered son Amit buys for father Rajesh -> succeeds on Rajesh's account, 0 duplicate customers
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="s-amit")).result["saleId"]
    cb.dispatch(Command(name="sale.setCustomer", payload={
        "saleId": sid, "customerId": cid, "buyerName": "Amit Sharma", "patientName": "Rajesh Sharma", "collectorName": "Amit Sharma",
    }, correlation="s-cust"))
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-aml", "qty": 1, "unit": "strip"}, correlation="s-add"))
    res = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "udhar"}, correlation="s-set")).result
    assert res["udharBalance"] == 5000
    assert len(qb.dispatch(Query(name="customer.list", params={})).data) == 1  # zero duplicate customer created

    # Unregistered relative tries to use Rajesh's Udhaar while owner away -> refused unless upfront Paid
    sid2 = cb.dispatch(Command(name="sale.start", payload={}, correlation="s-unreg")).result["saleId"]
    cb.dispatch(Command(name="sale.setCustomer", payload={
        "saleId": sid2, "customerId": cid, "buyerName": "Unlisted Cousin",
    }, correlation="s-cust2"))
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid2, "medId": "prod-aml", "qty": 1, "unit": "strip"}, correlation="s-add2"))
    with pytest.raises(DomainRejection) as err:
        cb.dispatch(Command(name="sale.settle", payload={"saleId": sid2, "method": "udhar"}, correlation="s-set2"))
    assert err.value.code == ErrorCode.PERMISSION_DENIED

    # Karka Bhugtan repayment tracks who paid
    cb.dispatch(Command(name="udhar.settle", payload={
        "customerId": cid, "amount": 2000, "paidBy": "Amit Sharma", "method": "upi",
    }, correlation="repay-amit"))
    assert qb.dispatch(Query(name="customer.get", params={"id": cid})).data["udharBalance"] == 3000


def test_owner_only_whatsapp_approval_flow_and_purchase_recall(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb)
    cb.dispatch(Command(name="admin.setShopState", payload={
        "ownerPresent": False, "operatorRole": "staff", "operatorName": "Sita", "ownerPhone": "9900001111",
    }, correlation="cfg"))
    cid = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Meena Devi", "creditMode": "owner_only", "allowWhenOwnerAway": False,
    }, correlation="c-meena")).result["customerId"]

    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": cid}, correlation="sm")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-aml", "qty": 1, "unit": "strip"}, correlation="sm-add"))
    with pytest.raises(DomainRejection) as err:
        cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "udhar"}, correlation="sm-fail"))
    assert err.value.code == ErrorCode.PERMISSION_DENIED

    # Staff requests WhatsApp approval from owner
    req = cb.dispatch(Command(name="udhar.requestApproval", payload={
        "customerId": cid, "saleId": sid, "amount": 5000, "buyerName": "Meena Devi",
    }, correlation="req-appr")).result
    assert req["outcome"] == "queued"
    jobs = qb.dispatch(Query(name="messaging.getJobs", params={})).data
    assert any(j["to"] == "9900001111" and "Approval Needed" in j["body"] for j in jobs)

    # Owner approves -> settle succeeds with approvalId
    cb.dispatch(Command(name="udhar.decideApproval", payload={
        "approvalId": req["approvalId"], "decision": "approved", "note": "OK per WhatsApp",
    }, correlation="dec-appr"))
    res = cb.dispatch(Command(name="sale.settle", payload={
        "saleId": sid, "method": "udhar", "approvalId": req["approvalId"],
    }, correlation="sm-ok")).result
    assert res["udharBalance"] == 5000

    # Purchase recall finds the verified medicine by informal clue ("pink BP") or salt ("amlodipine")
    recall_clue = qb.dispatch(Query(name="customer.searchPurchaseHistory", params={"customerId": cid, "q": "pink BP"})).data
    recall_salt = qb.dispatch(Query(name="customer.searchPurchaseHistory", params={"customerId": cid, "q": "amlodipine"})).data
    assert len(recall_clue) == 1 and recall_clue[0]["brand"] == "Amlong 5"
    assert len(recall_salt) == 1 and recall_salt[0]["medId"] == "prod-aml"


def test_backup_and_restore_verification_drill(tmp_path):
    from rxpharma.api import build_container
    db_path = tmp_path / "live.db"
    bkp_dir = tmp_path / "backups"
    c = build_container(f"sqlite:///{db_path.as_posix()}")
    cb, qb = c["command_bus"], c["query_bus"]
    cb.dispatch(Command(name="admin.ping", payload={"note": "backup-check"}, correlation="p1"))
    bkp = cb.dispatch(Command(name="admin.backupNow", payload={"backupDir": str(bkp_dir)}, correlation="b1")).result
    assert bkp["restoreOk"] is True and Path(bkp["path"]).exists()
    ver = cb.dispatch(Command(name="admin.verifyBackup", payload={"path": bkp["path"]}, correlation="v1")).result
    assert ver["ok"] is True and ver["eventCount"] >= 1
    state = qb.dispatch(Query(name="admin.getShopState", params={})).data
    assert state["lastRestoreOk"] is True and state["lastBackupPath"] == bkp["path"]


def test_recall_without_linked_customer_and_loose_tablet_returnability(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb, "prod-zero", "Zerodol 250", "Aceclofenac", "pain killer")

    # Save a paid bill with label "kiara" (no linked customer record) for 1 strip (10 tabs)
    sid = cb.dispatch(Command(name="sale.start", payload={"label": "kiara", "counter": 1}, correlation="sk1")).result["saleId"]
    lid = cb.dispatch(Command(name="sale.addLine", payload={
        "saleId": sid, "medId": "prod-zero", "qty": 1, "unit": "strip",
    }, correlation="skl1")).result["lineId"]
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "paid", "customerName": "kiara"}, correlation="sks1"))

    # Recall with blank customerId + query "kiara" or "zerodol" finds it immediately
    hits = qb.dispatch(Query(name="customer.searchPurchaseHistory", params={"customerId": "", "q": "kiara zerodol"})).data
    assert len(hits) == 1 and "Zerodol 250" in hits[0]["brand"]

    # Returning 5 loose tablets when NO prior loose sales exist -> caution + requires overrideCaution
    chk1 = qb.dispatch(Query(name="sale.checkReturnability", params={"saleId": sid, "lineId": lid, "qty": 5, "unit": "tab"})).data
    assert chk1["line"]["returnabilityStatus"] == "caution"
    assert chk1["line"]["looseDemandCount"] == 0

    with pytest.raises(DomainRejection) as exc:
        cb.dispatch(Command(name="sale.returnLine", payload={
            "saleId": sid, "lineId": lid, "qty": 5, "unit": "tab", "overrideCaution": False,
        }, correlation="ret-fail"))
    assert exc.value.code == ErrorCode.VALIDATION_FAILED and exc.value.rule == "RETURN_CAUTION"

    # Now record another sale where a customer explicitly buys 4 loose tablets of Zerodol 250
    sid2 = cb.dispatch(Command(name="sale.start", payload={"counter": 2}, correlation="sk2")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={
        "saleId": sid2, "medId": "prod-zero", "qty": 4, "unit": "tab",
    }, correlation="skl2"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid2, "method": "paid"}, correlation="sks2"))

    # Now Kiara returning 5 loose tablets is automatically marked returnable!
    chk2 = qb.dispatch(Query(name="sale.checkReturnability", params={"saleId": sid, "lineId": lid, "qty": 5, "unit": "tab"})).data
    assert chk2["line"]["returnabilityStatus"] == "returnable"
    assert chk2["line"]["looseDemandCount"] >= 1

    ret = cb.dispatch(Command(name="sale.returnLine", payload={
        "saleId": sid, "lineId": lid, "qty": 5, "unit": "tab", "restock": True, "reason": "extra tablets",
    }, correlation="ret-ok")).result
    assert ret["restocked"] is True and ret["remainingBaseQty"] == 5
    batches = qb.dispatch(Query(name="inventory.getProductBatches", params={"medId": "prod-zero"})).data
    # Started 100 (10 strips), sold 10, sold 4 -> 86, returned +5 -> 91
    assert sum(b["qty"] for b in batches) == 91


def test_household_self_learning_and_same_first_name_disambiguation(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb, "prod-dolo", "Dolo 650", "Paracetamol", "fever")

    # Rajesh Sharma (primary customer) + an unrelated Amit Nair (own account)
    rajesh_id = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Rajesh Sharma", "accountType": "shared_household", "creditMode": "soft_warn",
    }, correlation="c-raj")).result["customerId"]
    amit_nair_id = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Amit Nair", "accountType": "individual",
    }, correlation="c-amit-nair")).result["customerId"]

    # Settle a bill for Rajesh where "Amit Sharma" (Son) buys -> system learns Amit Sharma automatically
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": rajesh_id, "counter": 1}, correlation="s-learn")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1, "unit": "strip"}, correlation="sl-learn"))
    cb.dispatch(Command(name="sale.settle", payload={
        "saleId": sid, "method": "udhar", "buyerName": "Amit Sharma", "buyerRelation": "Son", "learnHouseholdMember": True,
    }, correlation="ss-learn"))

    hh = qb.dispatch(Query(name="customer.getHousehold", params={"customerId": rajesh_id})).data
    assert any(m["name"] == "Amit Sharma" and m["relation"] == "Son" for m in hh)

    # Searching "Amit" shows BOTH Amit Nair (own account) AND Amit Sharma (Son of Rajesh Sharma) distinctly
    hits = qb.dispatch(Query(name="customer.searchWithHousehold", params={"q": "Amit"})).data
    assert any(h["customerId"] == amit_nair_id and h["matchedMember"] is None for h in hits)
    assert any(h["customerId"] == rajesh_id and h["matchedMember"] and h["matchedMember"]["name"] == "Amit Sharma" for h in hits)


def test_owner_presence_toggle_is_logged_in_cctv_security_refs(container):
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="admin.setShopState", payload={"ownerPresent": False}, correlation="op-away"))
    refs = qb.dispatch(Query(name="cctv.getReferences", params={})).data
    assert any(r["eventType"] == "ShopStateUpdated" and "Away" in r["summary"] for r in refs)


def test_household_rejects_existing_account_and_shortfall_request_survives_settle(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb, "prod-shel", "Shelcal 500", "Calcium", "silver strip white yellow")
    mitesh_id = cb.dispatch(Command(name="customer.upsert", payload={"name": "Mitesh Shah"}, correlation="c-mitesh")).result["customerId"]
    cb.dispatch(Command(name="customer.upsert", payload={"name": "Pinky Shah", "phone": "9820011223"}, correlation="c-pinky"))

    # Pinky Shah already has her own account -> cannot be added as Mitesh's dependent household member
    with pytest.raises(DomainRejection) as err:
        cb.dispatch(Command(name="customer.upsertHouseholdMember", payload={
            "primaryCustomerId": mitesh_id, "name": "Pinky Shah", "relation": "Mother",
        }, correlation="hh-dup"))
    assert err.value.rule == "customer.already_exists"

    # Relative without their own account can be added, and patientName / relation is searchable
    cb.dispatch(Command(name="customer.upsertHouseholdMember", payload={
        "primaryCustomerId": mitesh_id, "name": "Sunita Shah", "relation": "Mother",
    }, correlation="hh-sunita"))

    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": mitesh_id, "counter": 1}, correlation="s-sh")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-shel", "qty": 2, "unit": "strip"}, correlation="s-sh-add"))

    # Place a shortfall request from this counter sale before settling -> must remain open after settle
    req_id = cb.dispatch(Command(name="custorder.place", payload={
        "customerId": mitesh_id, "customerName": "Mitesh Shah", "medId": "prod-shel",
        "medName": "Shelcal 500", "qty": 30, "sourceSaleId": sid,
    }, correlation="req-short")).result["orderId"]

    cb.dispatch(Command(name="sale.settle", payload={
        "saleId": sid, "method": "paid", "customerName": "Mitesh Shah", "patientName": "Sunita Shah",
    }, correlation="s-sh-settle"))

    open_orders = qb.dispatch(Query(name="custorder.getOpen", params={})).data
    assert any(o["orderId"] == req_id and o["status"] == "open" for o in open_orders)

    hits = qb.dispatch(Query(name="customer.searchPurchaseHistory", params={"customerId": mitesh_id, "q": "white yellow"})).data
    assert len(hits) == 1 and hits[0]["patientRelation"] == "Mother" and hits[0]["patientName"] == "Sunita Shah"


def test_family_details_per_member_udhaar_and_household_settlement(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb, "prod-aml", "Amlong 5", "amlodipine")
    doc_id = cb.dispatch(Command(name="doctor.upsert", payload={
        "name": "Dr. Mehta", "phone": "9810010000", "address": "Clinic", "speciality": "Cardiology",
    }, correlation="doc-m")).result["doctorId"]
    rajesh_id = cb.dispatch(Command(name="customer.upsert", payload={
        "name": "Rajesh Sharma", "phone": "9820099999",
        "address": "Shanti Niketan, 14 MG Road, Mumbai", "doctorId": doc_id,
        "accountType": "shared_household", "creditMode": "open",
    }, correlation="c-raj-fam")).result["customerId"]
    cb.dispatch(Command(name="customer.upsertHouseholdMember", payload={
        "primaryCustomerId": rajesh_id, "name": "Rohini Sharma", "relation": "Mother", "canBuyOnCredit": True,
    }, correlation="hh-rohini"))
    cb.dispatch(Command(name="customer.upsertHouseholdMember", payload={
        "primaryCustomerId": rajesh_id, "name": "Sukesh Sharma", "relation": "Brother", "canBuyOnCredit": True,
    }, correlation="hh-sukesh"))

    # Rohini buys 1 strip paid (Rs 50); Sukesh buys 2 strips on Udhaar (Rs 100)
    s1 = cb.dispatch(Command(name="sale.start", payload={"customerId": rajesh_id}, correlation="s-roh")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": s1, "medId": "prod-aml", "qty": 1, "unit": "strip"}, correlation="s-roh-l"))
    cb.dispatch(Command(name="sale.settle", payload={
        "saleId": s1, "method": "paid", "buyerName": "Rohini Sharma", "patientName": "Rohini Sharma",
    }, correlation="s-roh-x"))

    s2 = cb.dispatch(Command(name="sale.start", payload={"customerId": rajesh_id}, correlation="s-suk")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": s2, "medId": "prod-aml", "qty": 2, "unit": "strip"}, correlation="s-suk-l"))
    cb.dispatch(Command(name="sale.settle", payload={
        "saleId": s2, "method": "udhar", "buyerName": "Sukesh Sharma", "patientName": "Sukesh Sharma",
    }, correlation="s-suk-x"))

    fam = qb.dispatch(Query(name="customer.getFamilyDetails", params={"customerId": rajesh_id})).data
    assert fam["buildingName"] == "Shanti Niketan"
    assert fam["doctorName"] == "Dr. Mehta"
    assert fam["totalUdhaar"] == 10000
    by_name = {m["name"]: m for m in fam["members"]}
    assert by_name["Rohini Sharma"]["relation"] == "Mother" and by_name["Rohini Sharma"]["udhaar"] == 0
    assert by_name["Sukesh Sharma"]["relation"] == "Brother" and by_name["Sukesh Sharma"]["udhaar"] == 10000

    # Clicking Rohini filters strictly to Rohini's purchased medicines with category & MRP
    rohini_meds = qb.dispatch(Query(name="customer.searchPurchaseHistory", params={
        "customerId": rajesh_id, "memberName": "Rohini Sharma",
    })).data
    assert len(rohini_meds) == 1
    assert rohini_meds[0]["brand"] == "Amlong 5" and rohini_meds[0]["molecule"] == "amlodipine"
    assert rohini_meds[0]["category"] == "General" and rohini_meds[0]["mrp"] == 5000

    # Settle at household level (omitting memberName) clears Sukesh's balance FIFO
    cb.dispatch(Command(name="udhar.settle", payload={
        "customerId": rajesh_id, "amount": 4000, "method": "cash",
    }, correlation="settle-hh"))
    fam2 = qb.dispatch(Query(name="customer.getFamilyDetails", params={"customerId": rajesh_id})).data
    assert fam2["totalUdhaar"] == 6000
    assert next(m for m in fam2["members"] if m["name"] == "Sukesh Sharma")["udhaar"] == 6000


def test_customer_request_upfront_payment_and_floating_bill_revised_mrp(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _seed_stock(cb, "prod-tel", "Telma 40", "telmisartan")  # existing MRP = 5000 paise/strip

    # Customer requests 2 strips and pays existing MRP (Rs 100) upfront
    req_id = cb.dispatch(Command(name="custorder.place", payload={
        "customerName": "Rajesh Sharma", "medId": "prod-tel", "medName": "Telma 40",
        "qty": 20, "unit": "strip", "packSize": 10, "displayQty": 2,
        "estimatedMrp": 5000, "upfrontPaid": True, "paidAmount": 10000, "kind": "customer",
    }, correlation="req-upfront")).result["orderId"]

    # A new floating/unverified mail bill arrives with revised MRP = 6500 paise/strip
    cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": "Medico", "invoiceNo": "MAIL-999", "date": "2026-11-22", "source": "mail",
        "lines": [{"medId": "prod-tel", "medName": "Telma 40", "orderedQty": 5, "batchNo": "T-NEW",
                   "exp": "2028-12-31", "mrp": 6500, "rate": 4500}],
    }, correlation="imp-float"))

    reqs = qb.dispatch(Query(name="custorder.getRequests", params={})).data
    row = next(r for r in reqs if r["orderId"] == req_id)
    assert row["upfrontPaid"] is True and row["paidAmount"] == 10000
    assert row["revisedMrp"] == 6500 and row["revisedTotal"] == 13000
    assert row["mrpDelta"] == 3000  # customer owes Rs 30 more
    assert row["checkFloatingBill"] is True and row["floatingInvoiceNo"] == "MAIL-999"


