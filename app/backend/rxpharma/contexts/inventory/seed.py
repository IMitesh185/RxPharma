"""M1/M2 dev/test seed — now **invoice-backed**: it emits the immutable purchase
invoice the demo lots arrived on (so every batch has a real `source_invoice_id`
and U2 provenance resolves), then the `BatchLotReceived`/`BatchMarkedSaleable`
facts and a customer, then rebuilds the read models. The real Receiving command
path (Module 01) is what the shop uses; this stays a fast, deterministic fixture
with fixed ids the M1 suite depends on.
"""
from __future__ import annotations

from ...kernel.event_store import NewEvent
from .identity import display_name, pack_size

# (productId, brand, molecule, strength, form, schedule, pack)
_PRODUCTS = [
    ("prod-dolo", "Dolo 650", "paracetamol", "650mg", "tablet", "otc", "10s"),
    ("prod-crocin", "Crocin 650", "paracetamol", "650mg", "tablet", "otc", "30s"),
    ("prod-calpol", "Calpol 650", "paracetamol", "650mg", "tablet", "otc", "10s"),
    ("prod-alprax", "Alprax 0.5", "alprazolam", "0.5mg", "tablet", "h1", "10s"),
]
_BRAND = {p[0]: p[1] for p in _PRODUCTS}

# (batchId, productId, batchNo, exp, mrp_paise, qty)  — MRP in paise
_BATCHES = [
    ("batch-dolo-a", "prod-dolo", "DL650-2405", "2026-05-31", 3050, 100),
    ("batch-dolo-b", "prod-dolo", "DL650-2411", "2027-01-31", 3050, 200),   # later expiry
    ("batch-alprax", "prod-alprax", "AX05-2406", "2026-12-31", 8500, 50),
    # Crocin & Calpol are catalogued but NOT stocked -> substitution target (O-6)
]

_INVOICE_ID = "inv-seed"
_INVOICE_NO = "MS-2405-0012"
_INVOICE_DATE = "2024-05-20"
_DISTRIBUTOR = "MediSupply Distributors"


def seed_demo(container: dict, with_udhar: bool = False) -> None:
    db = container["db"]
    es = container["event_store"]
    projections = container["projections"]

    with db.begin() as s:
        for (pid, brand, mol, strength, form, sch, pack) in _PRODUCTS:
            es.append(s, [NewEvent("product", pid, "ProductCatalogued", {
                "productId": pid, "brand": display_name(brand, strength), "molecule": mol,
                "strength": strength, "form": form, "pack": pack, "schedule": sch,
                "packSize": pack_size(form, pack),
            })], correlation=f"seed-prod-{pid}")

        # The immutable purchase invoice these lots came in on (U2 provenance root).
        inv_lines = [
            {
                "lineId": f"line-{bid}", "medId": pid, "medName": _BRAND[pid], "orderedQty": qty,
                "batchNo": bno, "exp": exp, "mrp": mrp, "rate": int(mrp * 0.7), "confidence": 1.0,
            }
            for (bid, pid, bno, exp, mrp, qty) in _BATCHES
        ]
        es.append(s, [NewEvent("invoice", _INVOICE_ID, "InvoiceImported", {
            "invoiceId": _INVOICE_ID, "distributor": _DISTRIBUTOR, "invoiceNo": _INVOICE_NO,
            "date": _INVOICE_DATE, "source": "manual",
            "amount": sum(l["rate"] * l["orderedQty"] for l in inv_lines), "lines": inv_lines,
        })], correlation="seed-invoice")

        for (bid, pid, bno, exp, mrp, qty) in _BATCHES:
            es.append(s, [NewEvent("batchlot", bid, "BatchLotReceived", {
                "batchId": bid, "productId": pid, "batchNo": bno, "mfg": "", "exp": exp, "mrp": mrp, "qty": qty,
                "sourceInvoiceId": _INVOICE_ID, "distributor": _DISTRIBUTOR,
                "invoiceNo": _INVOICE_NO, "invoiceDate": _INVOICE_DATE,
            })], correlation=f"seed-recv-{bid}")
            es.append(s, [NewEvent("batchlot", bid, "BatchMarkedSaleable", {
                "batchId": bid, "locationId": "shelf-A",
            })], correlation=f"seed-sale-{bid}")

        es.append(s, [NewEvent("customer", "cust-mehta", "CustomerUpserted", {
            "customerId": "cust-mehta", "name": "Mrs. Mehta", "phone": "9990001111",
            "isPatient": True, "remindOptIn": True,
        })], correlation="seed-cust-mehta")

        # an opted-in regular (carries aged udhar when with_udhar) and a no-phone
        # regular whose courier is skipped honestly, reminded in person (O-16).
        es.append(s, [NewEvent("customer", "cust-verma", "CustomerUpserted", {
            "customerId": "cust-verma", "name": "Mr. Verma", "phone": "9990002222",
            "isPatient": True, "remindOptIn": True,
        })], correlation="seed-cust-verma")
        es.append(s, [NewEvent("customer", "cust-ranga", "CustomerUpserted", {
            "customerId": "cust-ranga", "name": "Ranga", "phone": None,
            "isPatient": True, "remindOptIn": False,
        })], correlation="seed-cust-ranga")

        # W7 ageing demo — kept OUT of the shared test baseline (with_udhar=False) so
        # the four-knots crash/settle suites see a clean event log; the CLI enables it.
        if with_udhar:
            for (at, amount, balance) in (
                ("2026-04-05", 60000, 60000),    # 60+ days
                ("2026-06-18", 40000, 100000),   # 31-60 days
                ("2026-07-19", 25000, 125000),   # 0-30 days
            ):
                es.append(s, [NewEvent("customer_udhar", "cust-verma", "UdharExtended", {
                    "customerId": "cust-verma", "amount": amount, "balance": balance, "at": at,
                })], correlation=f"seed-udhar-verma-{at}")

        # a drug licence on record (W9 readiness / inspector produce)
        es.append(s, [NewEvent("licence", "DL-KA-12345", "LicenceStatusChecked", {
            "number": "DL-KA-12345", "holder": "RxPharma Medicals", "validTill": "2027-03-31", "status": "valid",
        })], correlation="seed-licence")

        # the distributor master (W4/W5)
        es.append(s, [NewEvent("distributor", _DISTRIBUTOR, "DistributorUpserted", {
            "name": _DISTRIBUTOR, "terms": "net 30 days",
        })], correlation="seed-distributor")

    # rebuild every read model from the seeded events (receiving before inventory,
    # so the batch->invoice FK is satisfied during the rebuild)
    with db.begin() as s:
        for p in projections.projectors:
            projections.rebuild(s, p)
