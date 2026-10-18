"""When goods are accepted, set aside what customers asked for and tell them (task 7.2).

A customer who asked the shop to procure a medicine (``custorder.place``) is waiting. When a bill that
carries that medicine is accepted into stock, the first waiting orders for it (oldest first) get their
quantity set aside in the batch that arrived, and the customer is told: by WhatsApp when they have a
phone and have agreed to messages, otherwise the screen says to tell them in person.

Setting aside is a note, not a lock: the counter still sells from that batch if the pharmacist chooses
(plan D4). The order stays on the list until it is marked collected or cancelled.
"""
from __future__ import annotations

from ...kernel.buses import HandlerContext
from ...kernel.event_store import NewEvent

_CUSTORDER = "customerorder"


def _body(name: str, medicine: str, packs: int) -> str:
    who = f"Hello {name}, y" if name else "Y"
    strips = f"{packs} strip{'s' if packs != 1 else ''}" if packs else "the quantity you asked for"
    return f"{who}our {medicine} ({strips}) has arrived at the pharmacy. Please collect it when convenient."


def customer_arrivals(ctx: HandlerContext, batches: list[dict]) -> list[NewEvent]:
    """`batches` are the lots just accepted: {batchId, batchNo, medId, qty (base units), packSize}."""
    if not batches:
        return []
    awaiting = ctx.query("custorder.getAwaiting", {}) or []
    if not awaiting:
        return []
    pools: dict[str, list[dict]] = {}
    for b in batches:
        pools.setdefault(b["medId"], []).append({**b, "left": int(b["qty"])})
    events: list[NewEvent] = []
    for order in awaiting:
        pool = [b for b in pools.get(order["medId"] or "", []) if b["left"] > 0]
        if not pool:
            continue
        pack = max(int(pool[0].get("packSize") or 1), 1)
        needed = int(order["qty"])                      # a customer order is counted in base units, like stock
        # one batch holds the whole order when any can; otherwise the biggest share of it
        batch = next((b for b in pool if b["left"] >= needed), max(pool, key=lambda b: b["left"]))
        units = min(batch["left"], needed)
        batch["left"] -= units

        customer = ctx.query("customer.get", {"id": order["customerId"]}) if order.get("customerId") else None
        outcome, phone, body = "in_person", None, ""
        if customer and customer.get("phone"):
            if customer.get("optIn"):
                outcome, phone = "queued", customer["phone"]
                body = _body(customer.get("name") or order.get("customerName") or "", order["medName"], units // pack)
            else:
                outcome = "not_opted_in"
        events.append(NewEvent(_CUSTORDER, order["orderId"], "CustomerOrderArrived", {
            "orderId": order["orderId"], "medId": order["medId"], "units": units, "wanted": needed,
            "batchId": batch["batchId"], "batchNo": batch.get("batchNo", ""),
            "customerId": order.get("customerId") or "", "outcome": outcome, "phone": phone,
            "body": body, "kind": "order_arrived",
        }))
    return events
