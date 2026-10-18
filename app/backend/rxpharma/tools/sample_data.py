"""Realistic, high-volume synthetic data for exercising RxPharma end to end.

Everything travels through the command bus, so it drives the same validation,
events, and projections the UI uses. Deterministic (fixed RNG seed) so a reseed
is reproducible. Targets (on top of the small `seed_demo` baseline):

    10 doctors · 50 customers · 20 distributors · 200 medicines ·
    500 distinct stock batches · 120 purchase orders · ~100 bills
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any

from ..contracts.envelopes import Command, Query

_SEED = 20260728

# --------------------------------------------------------------------------- #
# Name / value pools                                                            #
# --------------------------------------------------------------------------- #

_FIRST = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna",
    "Ishaan", "Rohan", "Ananya", "Diya", "Aadhya", "Saanvi", "Pari", "Anika",
    "Navya", "Myra", "Sara", "Kiara", "Rahul", "Priya", "Neha", "Amit", "Sneha",
    "Karan", "Pooja", "Manish", "Divya", "Suresh", "Meena", "Ramesh", "Lata",
    "Vijay", "Anjali", "Deepak", "Kavita", "Sanjay", "Nisha", "Prakash",
]
_LAST = [
    "Sharma", "Verma", "Gupta", "Mehta", "Patel", "Reddy", "Nair", "Iyer",
    "Rao", "Desai", "Joshi", "Kulkarni", "Singh", "Kapoor", "Malhotra", "Bose",
    "Chatterjee", "Banerjee", "Pillai", "Menon", "Shetty", "Bhat", "Kumar",
]
_AREAS = [
    "MG Road", "Gandhi Nagar", "Nehru Colony", "Shivaji Park", "Indira Nagar",
    "Rajaji Salai", "Lake View", "Green Park", "Model Town", "Civil Lines",
    "Sector 12", "Ashok Vihar", "Malviya Nagar", "Jubilee Hills", "Koramangala",
]
_CITIES = ["Pune", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Delhi", "Jaipur"]

_SPECIALITIES = [
    "General Physician", "Paediatrics", "Cardiology", "Dermatology",
    "Orthopaedics", "ENT", "Gynaecology", "Psychiatry", "Diabetology", "Chest",
]

_DISTRIB_ROOTS = [
    "MediSupply", "HealthFirst", "CarePlus", "Wellness", "PharmaHub", "LifeLine",
    "TrueRx", "Apex", "Zenith", "Sunrise", "Metro", "Prime", "Nova", "Orbit",
    "Cordial", "Everest", "Ganga", "Trident", "Vantage", "Bluebird",
]
_DISTRIB_SUFFIX = ["Distributors", "Pharma", "Agencies", "Healthcare", "Traders"]

# (brand root, molecule, form, schedule) — expanded across strengths to 200 meds.
_MED_BASES = [
    ("Dolo", "paracetamol", "tablet", "otc"),
    ("Calpol", "paracetamol", "tablet", "otc"),
    ("Crocin", "paracetamol", "tablet", "otc"),
    ("Combiflam", "ibuprofen paracetamol", "tablet", "otc"),
    ("Brufen", "ibuprofen", "tablet", "otc"),
    ("Aceclo", "aceclofenac", "tablet", "otc"),
    ("Zerodol", "aceclofenac", "tablet", "otc"),
    ("Pan", "pantoprazole", "tablet", "otc"),
    ("Omez", "omeprazole", "capsule", "otc"),
    ("Rantac", "ranitidine", "tablet", "otc"),
    ("Digene", "antacid", "tablet", "otc"),
    ("Cetzine", "cetirizine", "tablet", "otc"),
    ("Allegra", "fexofenadine", "tablet", "otc"),
    ("Avil", "pheniramine", "tablet", "otc"),
    ("Montair", "montelukast", "tablet", "otc"),
    ("Ascoril", "cough syrup", "syrup", "otc"),
    ("Benadryl", "diphenhydramine", "syrup", "otc"),
    ("Limcee", "vitamin c", "tablet", "otc"),
    ("Zincovit", "multivitamin", "tablet", "otc"),
    ("Shelcal", "calcium carbonate", "tablet", "otc"),
    ("Neurobion", "vitamin b complex", "tablet", "otc"),
    ("Electral", "oral rehydration salts", "sachet", "otc"),
    ("Glucon-D", "glucose", "sachet", "otc"),
    ("Volini", "diclofenac", "gel", "otc"),
    ("Moov", "analgesic", "cream", "otc"),
    ("Azithral", "azithromycin", "tablet", "h1"),
    ("Augmentin", "amoxicillin clavulanate", "tablet", "h1"),
    ("Amoxyclav", "amoxicillin clavulanate", "tablet", "h1"),
    ("Cifran", "ciprofloxacin", "tablet", "h1"),
    ("Taxim-O", "cefixime", "tablet", "h1"),
    ("Monocef", "ceftriaxone", "injection", "h1"),
    ("Metrogyl", "metronidazole", "tablet", "h1"),
    ("Alprax", "alprazolam", "tablet", "h1"),
    ("Restyl", "alprazolam", "tablet", "h1"),
    ("Clonotril", "clonazepam", "tablet", "h1"),
    ("Glycomet", "metformin", "tablet", "otc"),
    ("Telma", "telmisartan", "tablet", "otc"),
    ("Amlong", "amlodipine", "tablet", "otc"),
    ("Ecosprin", "aspirin", "tablet", "otc"),
    ("Thyronorm", "levothyroxine", "tablet", "otc"),
]
_STRENGTHS = ["50mg", "100mg", "125mg", "250mg", "500mg", "650mg"]


def _send(command_bus: Any, name: str, payload: dict[str, Any], key: str) -> dict[str, Any]:
    return command_bus.dispatch(Command(
        name=name, payload=payload, correlation=f"sample-v2-{key}",
        actor="demo-pharmacist", device="demo-counter",
    )).result


def _slug(text: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")


# --------------------------------------------------------------------------- #
# Generators                                                                    #
# --------------------------------------------------------------------------- #

def _make_doctors(cb: Any, rng: random.Random) -> list[dict[str, str]]:
    doctors: list[dict[str, str]] = []
    for i in range(10):
        did = f"doc-{i + 1:02d}"
        name = f"Dr. {rng.choice(_FIRST)} {rng.choice(_LAST)}"
        address = f"{rng.randint(1, 200)} {rng.choice(_AREAS)}, {rng.choice(_CITIES)}"
        _send(cb, "doctor.upsert", {
            "doctorId": did, "name": name, "phone": f"98{rng.randint(10000000, 99999999)}",
            "address": address, "speciality": _SPECIALITIES[i], "regNo": f"MCI-{rng.randint(10000, 99999)}",
        }, f"doctor-{did}")
        doctors.append({"doctorId": did, "name": name})
    return doctors


def _make_distributors(cb: Any, rng: random.Random) -> list[str]:
    names: list[str] = []
    for i, root in enumerate(_DISTRIB_ROOTS):
        name = f"{root} {_DISTRIB_SUFFIX[i % len(_DISTRIB_SUFFIX)]}"
        _send(cb, "distributor.upsert", {
            "name": name, "terms": f"net {rng.choice([15, 21, 30, 45])} days",
        }, f"dist-{i}")
        names.append(name)
    return names


def _make_medicines(cb: Any) -> list[dict[str, str]]:
    meds: list[dict[str, str]] = []
    for base, molecule, form, schedule in _MED_BASES:
        for strength in _STRENGTHS:
            if len(meds) >= 200:
                break
            pid = f"prod-{_slug(base)}-{_slug(strength)}"
            brand = f"{base} {strength}"
            res = _send(cb, "inventory.catalogueProduct", {
                "productId": pid, "brand": brand, "molecule": molecule,
                "strength": strength, "form": form, "pack": "10s", "schedule": schedule,
            }, f"med-{pid}")
            # canonical dedup may bind this to an existing product (e.g. "Crocin
            # 650mg" -> the baseline "Crocin 650"); use the id we actually got back.
            meds.append({"productId": res["productId"], "brand": brand, "schedule": schedule})
    return meds


def _make_customers(cb: Any, rng: random.Random, doctors: list[dict[str, str]]) -> list[dict[str, Any]]:
    customers: list[dict[str, Any]] = []
    for i in range(50):
        cid = f"cust-s-{i + 1:02d}"
        name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
        has_phone = i % 9 != 0                      # ~1 in 9 verified no-phone (O-16)
        phone = f"9{rng.randint(100000000, 999999999)}" if has_phone else None
        opt_in = bool(has_phone and rng.random() < 0.7)
        address = f"{rng.randint(1, 300)} {rng.choice(_AREAS)}, {rng.choice(_CITIES)}"
        doctor = rng.choice(doctors)
        _send(cb, "customer.upsert", {
            "customerId": cid, "name": name, "phone": phone, "address": address,
            "isPatient": bool(rng.random() < 0.6), "remindOptIn": opt_in,
            "doctorId": doctor["doctorId"],
        }, f"cust-{cid}")
        customers.append({"customerId": cid, "name": name, "phone": phone, "optIn": opt_in})
    return customers


def _make_stock(
    cb: Any, rng: random.Random, meds: list[dict[str, str]], distributors: list[str], today: date,
) -> tuple[list[str], list[str], list[str]]:
    """Receive 500 distinct batches across invoices; return (saleable med ids,
    saleable H1 med ids, short-dated batch ids inside the return window)."""
    med_ids = [m["productId"] for m in meds]
    brand_by_id = {m["productId"]: m["brand"] for m in meds}   # bill text = real name, not the id
    h1_ids = [m["productId"] for m in meds if m["schedule"] == "h1"]
    # first 200 lines cover every med once; the remaining 300 are random
    line_meds = list(med_ids) + [rng.choice(med_ids) for _ in range(300)]
    rng.shuffle(line_meds)

    saleable: set[str] = set()
    returnable_batches: list[str] = []
    per_invoice = 20
    batch_seq = 0

    for inv_idx in range(0, len(line_meds), per_invoice):
        chunk = line_meds[inv_idx:inv_idx + per_invoice]
        distributor = distributors[(inv_idx // per_invoice) % len(distributors)]
        lines = []
        metas = []
        for med_id in chunk:
            batch_seq += 1
            short = batch_seq % 12 == 0                 # ~1 in 12 lands in the return window
            days = rng.randint(20, 89) if short else rng.randint(150, 900)
            exp = (today + timedelta(days=days)).isoformat()
            mrp = rng.randint(1500, 45000)
            qty = rng.choice([20, 30, 40, 50, 60, 80, 100, 120])
            batch_no = f"B{batch_seq:04d}-{rng.randint(1000, 9999)}"
            lines.append({
                "medId": med_id, "medName": brand_by_id.get(med_id, med_id), "orderedQty": qty,
                "batchNo": batch_no, "exp": exp, "mrp": mrp, "rate": int(mrp * 0.68),
            })
            metas.append((med_id, short))

        key = f"inv-{inv_idx // per_invoice:03d}"
        imported = _send(cb, "receiving.importInvoice", {
            "distributor": distributor, "invoiceNo": f"DEMO-{key.upper()}",
            "date": today.isoformat(), "source": "manual", "lines": lines,
        }, f"{key}-import")
        invoice_id = imported["invoiceId"]
        line_ids = imported["lineIds"]
        receipt_id = _send(cb, "receiving.openReceipt", {"invoiceId": invoice_id}, f"{key}-open")["receiptId"]
        for j, (line_id, line) in enumerate(zip(line_ids, lines)):
            _send(cb, "receiving.verifyLine", {
                "receiptId": receipt_id, "lineId": line_id, "batchNo": line["batchNo"],
                "exp": line["exp"], "mrp": line["mrp"], "receivedQty": line["orderedQty"],
            }, f"{key}-ver-{j}")
        accepted = _send(cb, "receiving.acceptGoods", {"receiptId": receipt_id}, f"{key}-accept")
        for j, (batch, (med_id, short)) in enumerate(zip(accepted["batches"], metas)):
            bid = batch["batchId"]
            _send(cb, "inventory.place", {"batchId": bid, "locationId": f"S-{batch_seq}-{j}"}, f"{key}-place-{j}")
            saleable.add(med_id)
            if short and len(returnable_batches) < 8:
                returnable_batches.append(bid)

    saleable_h1 = [m for m in h1_ids if m in saleable]
    return sorted(saleable), saleable_h1, returnable_batches


def _make_orders(cb: Any, rng: random.Random, distributors: list[str], med_ids: list[str]) -> int:
    made = 0
    for i in range(120):
        distributor = distributors[i % len(distributors)]
        lines = [{"medId": rng.choice(med_ids), "qty": rng.choice([20, 30, 50, 100])}
                 for _ in range(rng.randint(1, 3))]
        po_id = _send(cb, "order.compose", {"distributor": distributor, "lines": lines}, f"po-{i:03d}")["poId"]
        _send(cb, "order.place", {"poId": po_id}, f"po-place-{i:03d}")
        made += 1
    return made


def _make_bills(
    cb: Any, rng: random.Random, customers: list[dict[str, Any]],
    saleable_otc: list[str], saleable_h1: list[str], doctors: list[dict[str, str]],
) -> int:
    made = 0
    for i in range(100):
        cust = rng.choice(customers)
        method = rng.choices(["cash", "upi", "udhar"], weights=[5, 3, 2])[0]
        sid = _send(cb, "sale.start", {"customerId": cust["customerId"]}, f"bill-{i:03d}-start")["saleId"]

        scheduled = i % 8 == 0 and saleable_h1        # ~1 in 8 is a scheduled (H1) prescription
        if scheduled:
            med_id = rng.choice(saleable_h1)
            doctor = rng.choice(doctors)
            _send(cb, "sale.addLine", {
                "saleId": sid, "medId": med_id, "qty": rng.randint(1, 2),
                "patient": cust["name"], "prescriber": doctor["name"],
            }, f"bill-{i:03d}-line-h1")
        else:
            for k in range(rng.randint(1, 3)):
                _send(cb, "sale.addLine", {
                    "saleId": sid, "medId": rng.choice(saleable_otc), "qty": rng.randint(1, 3),
                }, f"bill-{i:03d}-line-{k}")

        if i % 17 == 0:                               # a few parked, resumed later at the counter
            _send(cb, "sale.park", {"saleId": sid}, f"bill-{i:03d}-park")
            continue
        _send(cb, "sale.settle", {"saleId": sid, "method": method}, f"bill-{i:03d}-settle")
        made += 1
    return made


def _make_lifecycle_extras(
    cb: Any, qb: Any, rng: random.Random, customers: list[dict[str, Any]], distributors: list[str],
    med_ids: list[str], returnable_batches: list[str], today: date,
) -> None:
    # Day is open with a counted float so the Open/Close screen reads live.
    _send(cb, "coldchain.recordReading", {"tempC": 5.4}, "cold-reading")
    _send(cb, "shop.open", {}, "shop-open")
    _send(cb, "cash.setFloat", {"date": today.isoformat(), "amount": 300000}, "cash-float")

    # Aged udhar on a handful of customers -> 31-60 / 60+ ageing buckets in W7.
    for n, cust in enumerate(customers[:8]):
        at = (today - timedelta(days=[75, 40, 15][n % 3])).isoformat()
        _send(cb, "udhar.extend", {
            "customerId": cust["customerId"], "amount": rng.choice([12000, 25000, 40000]),
            "reason": "Monthly medicines", "at": at,
        }, f"aged-udhar-{n}")
    for cust in customers[:4]:
        _send(cb, "udhar.remind", {"customerId": cust["customerId"]}, f"remind-{cust['customerId']}")

    # Distributor returns in three lifecycle states (prepared / dispatched / accepted).
    states = ["prepared", "dispatched", "accepted"]
    for n, bid in enumerate(returnable_batches[:3]):
        rid = _send(cb, "inventory.prepareReturn", {"batchId": bid}, f"ret-{n}-prepare")["returnId"]
        if states[n] in ("dispatched", "accepted"):
            _send(cb, "inventory.dispatchReturn", {"returnId": rid}, f"ret-{n}-dispatch")
        if states[n] == "accepted":
            _send(cb, "return.accept", {"returnId": rid, "credit": rng.randint(20000, 60000)}, f"ret-{n}-accept")

    # Home deliveries in three states.
    if len(customers) >= 3:
        _send(cb, "delivery.schedule", {
            "customerId": customers[0]["customerId"], "patientId": customers[0]["customerId"],
            "items": [{"medId": med_ids[0], "qty": 1, "price": 4500}], "byTime": "Today, 6-7 PM",
        }, "dlv-scheduled")
        d_disp = _send(cb, "delivery.schedule", {
            "customerId": customers[1]["customerId"], "patientId": customers[1]["customerId"],
            "items": [{"medId": med_ids[1], "qty": 2, "price": 3050}], "byTime": "Before 5 PM",
        }, "dlv-dispatched-schedule")["deliveryId"]
        _send(cb, "delivery.dispatch", {"deliveryId": d_disp}, "dlv-dispatched")
        d_set = _send(cb, "delivery.schedule", {
            "customerId": customers[2]["customerId"], "patientId": customers[2]["customerId"],
            "items": [{"medId": med_ids[2], "qty": 1, "price": 2900}], "byTime": "This morning",
        }, "dlv-settled-schedule")["deliveryId"]
        _send(cb, "delivery.dispatch", {"deliveryId": d_set}, "dlv-settled-dispatch")
        _send(cb, "delivery.recordProxyHandover", {"deliveryId": d_set, "receiver": "Building security desk"}, "dlv-settled-proxy")
        _send(cb, "delivery.settle", {"deliveryId": d_set, "method": "upi"}, "dlv-settled")

    # Procurement schemes (a healthy one + a short-dated bait) and a payment.
    good = _send(cb, "scheme.evaluate", {
        "distributor": distributors[0], "medId": med_ids[0], "buyQty": 10, "freeQty": 2,
        "exp": (today + timedelta(days=540)).isoformat(), "rate": 2100,
    }, "scheme-good")
    _send(cb, "scheme.accept", {"schemeId": good["schemeId"], "qty": 10}, "scheme-good-accept")
    _send(cb, "scheme.evaluate", {
        "distributor": distributors[1], "medId": med_ids[1], "buyQty": 20, "freeQty": 5,
        "exp": (today + timedelta(days=45)).isoformat(), "rate": 1350,
    }, "scheme-bait")
    _send(cb, "payments.schedule", {"distributor": distributors[0], "amount": 150000, "method": "bank",
                                    "due": (today + timedelta(days=7)).isoformat()}, "pay-schedule")

    # Bill-level settlement: the pharmacist marks specific purchase bills paid — a
    # cheque here, cash/UPI there, one distributor cleared in full ("club"), and a
    # bounced cheque reopened with a penalty. Owed = Σ the bills still unpaid.
    def _accepted_bills(name: str) -> list[dict]:
        rows = qb.dispatch(Query(name="receiving.getInvoicesByDistributor", params={"distributor": name})).data
        return [r for r in rows if r["status"] == "accepted"]

    d0 = _accepted_bills(distributors[0])
    if d0:                                                   # newest bill paid by cheque
        _send(cb, "payments.settleBills", {
            "distributor": distributors[0], "invoiceIds": [d0[0]["invoiceId"]], "method": "cheque",
            "reference": "100245", "paidAt": (today - timedelta(days=4)).isoformat()}, "pay-d0")
    if len(d0) > 1:                                          # an older bill paid, then bounced + penalty
        _send(cb, "payments.settleBills", {
            "distributor": distributors[0], "invoiceIds": [d0[1]["invoiceId"]], "method": "cheque",
            "reference": "100251", "paidAt": (today - timedelta(days=12)).isoformat()}, "pay-d0-bounce-pay")
        _send(cb, "payments.reopenBill", {
            "invoiceId": d0[1]["invoiceId"], "penalty": 25000, "reason": "cheque bounced",
            "at": (today - timedelta(days=2)).isoformat()}, "pay-d0-bounce")
    d2 = _accepted_bills(distributors[2])
    if d2:                                                   # whole account cleared by UPI (pay all)
        _send(cb, "payments.settleBills", {
            "distributor": distributors[2], "invoiceIds": [b["invoiceId"] for b in d2], "method": "upi",
            "reference": "UPI-4471", "paidAt": today.isoformat()}, "pay-d2-all")
    d4 = _accepted_bills(distributors[4])
    if d4:                                                   # one bill in cash
        _send(cb, "payments.settleBills", {
            "distributor": distributors[4], "invoiceIds": [d4[0]["invoiceId"]], "method": "cash",
            "paidAt": (today - timedelta(days=1)).isoformat()}, "pay-d4")

    # Customer orders — the demand signal that tops the Buying list (Ch19). Two
    # resolve to catalogued medicines (they merge into the to-order list); one is
    # a brand the shop doesn't carry yet (a new-medicine order).
    _send(cb, "custorder.place", {
        "customerId": customers[0]["customerId"], "customerName": customers[0]["name"],
        "medName": "Dolo 650", "qty": 100, "neededBy": (today + timedelta(days=2)).isoformat(),
        "note": "Regular monthly stock",
    }, "custorder-1")
    _send(cb, "custorder.place", {
        "customerId": customers[1]["customerId"], "customerName": customers[1]["name"],
        "medName": "Azithral 500mg", "qty": 30, "neededBy": (today + timedelta(days=1)).isoformat(),
    }, "custorder-2")
    _send(cb, "custorder.place", {
        "customerName": "Walk-in patient", "medName": "Insulin Glargine 100IU", "qty": 5,
        "neededBy": (today + timedelta(days=3)).isoformat(), "note": "Diabetic \u2014 urgent",
    }, "custorder-3")

    # A batch recall with buyer exposure + inspector-ready reconstructions.
    recall = _send(cb, "recall.issue", {"batchId": "batch-dolo-a", "reason": "Demo quality alert"}, "recall-issue")
    _send(cb, "recall.computeExposure", {"recallId": recall["recallId"]}, "recall-exposure")
    for kind in ("register", "recalls", "licence"):
        _send(cb, "compliance.produce", {"kind": kind}, f"inspect-{kind}")


# --------------------------------------------------------------------------- #
# Entry point                                                                   #
# --------------------------------------------------------------------------- #

def seed_workflow_samples(container: dict[str, Any]) -> dict[str, int]:
    """Populate a fresh baseline with a realistic, high-volume dataset that makes
    every screen useful. Returns a summary count map."""
    cb = container["command_bus"]
    rng = random.Random(_SEED)
    today = date.fromisoformat(container["clock"].wall_iso()[:10])

    doctors = _make_doctors(cb, rng)
    distributors = _make_distributors(cb, rng)
    meds = _make_medicines(cb)
    med_ids = [m["productId"] for m in meds]
    customers = _make_customers(cb, rng, doctors)

    saleable, saleable_h1, returnable_batches = _make_stock(cb, rng, meds, distributors, today)
    saleable_otc = [m for m in saleable if m not in set(saleable_h1)]
    orders = _make_orders(cb, rng, distributors, med_ids)
    bills = _make_bills(cb, rng, customers, saleable_otc, saleable_h1, doctors)
    _make_lifecycle_extras(cb, container["query_bus"], rng, customers, distributors, med_ids, returnable_batches, today)

    return {
        "doctors": len(doctors),
        "customers": len(customers),
        "distributors": len(distributors),
        "medicines": len(meds),
        "batches": 500,
        "orders": orders,
        "bills": bills,
    }
