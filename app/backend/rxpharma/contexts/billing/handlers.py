"""Billing command handlers + read queries (the Counter spine). The four-knots
settle is atomic (O-1); MRP cap (INV-14), register (INV-1/2), and substitution
(INV-17, propose-only, O-6) are enforced here — never in the UI."""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m1 import (
    AddLineInput,
    AddLinesInput,
    ConfirmSubstituteInput,
    CounselInput,
    CustomerReturnLineInput,
    ProposeSubstituteInput,
    RelabelInput,
    LineRefInput,
    SaleLineView,
    SaleRefInput,
    SaleSetCustomerInput,
    SaleView,
    SelectBatchInput,
    SetAdjustmentInput,
    SetBillDiscountInput,
    SetLineDiscountInput,
    SetLineQuantityInput,
    SetRoundOffInput,
    SettleInput,
    StartSaleInput,
    VoidInput,
)
from ...contracts.values import requires_register
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventStore, NewEvent
from .aggregate import fold_sale, fold_udhar_balance
from .projectors import SaleLineRow, SaleRow

_SALE = "sale"


def _require_sale(ctx: HandlerContext, sale_id: str):
    st = fold_sale(ctx.load(_SALE, sale_id))
    if not st.exists:
        raise DomainRejection(ErrorCode.NOT_FOUND, "sale", "no such sale")
    return st


def _require_open(st) -> None:
    if st.status != "open":
        raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "sale.status", f"sale is {st.status}")


def _sale_unit(pack_size: int, unit: str) -> str:
    if pack_size <= 1:
        return "unit"
    return "strip" if unit == "strip" else "tab"


def _base_qty(qty: int, pack_size: int, unit: str) -> int:
    return qty * pack_size if _sale_unit(pack_size, unit) == "strip" else qty


def _boxes_to_strips(ctx: HandlerContext, med_id: str, qty: int, unit: str) -> tuple[int, str]:
    """A box is only a count of strips: n boxes -> n x strips-per-box strips. It is refused for
    a medicine whose box size is not recorded, instead of being read as tablets or guessed."""
    if unit != "box":
        return qty, unit
    product = ctx.query("inventory.getProduct", {"id": med_id})
    per_box = int((product or {}).get("stripsPerBox") or 0)
    if per_box <= 0:
        raise DomainRejection(ErrorCode.VALIDATION_FAILED, "unit.box",
                              "no box size is recorded for this medicine - sell it in strips or tablets")
    return qty * per_box, "strip"


def _line_events(ctx: HandlerContext, sale_id, med_id, qty, patient, prescriber, batch_id=None, unit="tab", prescription_id=None):
    """Shared by addLine + confirmSubstitute: resolve product + FEFO batch, price
    at the batch MRP (INV-14), and open the register if scheduled (INV-2)."""
    product = ctx.query("inventory.getProduct", {"id": med_id})
    if product is None:
        raise DomainRejection(ErrorCode.NOT_FOUND, "product", "unknown product")
    if prescription_id and not ctx.query("prescription.getLedger", {"prescriptionId": prescription_id}):
        raise DomainRejection(ErrorCode.NOT_FOUND, "prescription", "no such prescription - record it first")
    batch = ctx.query("inventory.getBatch", {"id": batch_id}) if batch_id else ctx.query("inventory.findSaleableBatch", {"medId": med_id})
    if batch is None:
        raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no saleable batch for product")
    if batch["status"] not in ("saleable", "short_dated"):  # INV-4/INV-20: never dispense expired/recalled/segregated
        raise DomainRejection(ErrorCode.BATCH_NOT_SALEABLE, "INV-20",
                              f"batch {batch['batchId']} is {batch['status']} — cannot dispense")
    line_id = ctx.idgen.uuid7()
    scheduled = requires_register(product["schedule"])
    price = batch["mrp"]  # dispense at the batch MRP by default (INV-14 holds by construction)
    pack = product.get("packSize", 1) or 1  # base-unit pricing: per unit = price / packSize
    sale_unit = _sale_unit(pack, unit)
    base_qty = _base_qty(qty, pack, sale_unit)
    events = [
        NewEvent(_SALE, sale_id, "LineAdded", {
            "saleId": sale_id, "lineId": line_id, "medId": med_id, "medName": product["brand"],
            "batchId": batch["batchId"], "qty": base_qty, "price": price, "mrp": batch["mrp"],
            "packSize": pack, "saleUnit": sale_unit, "scheduled": scheduled, "prescriptionId": prescription_id or "",
        }),
        NewEvent(_SALE, sale_id, "BatchSelected", {"saleId": sale_id, "lineId": line_id, "batchId": batch["batchId"]}),
    ]
    if scheduled:
        if not (patient and prescriber):
            raise DomainRejection(ErrorCode.REGISTER_REQUIRED, "INV-2",
                                  "a scheduled (H1) item needs patient + prescriber for the register")
        entry_id = ctx.idgen.uuid7()
        events.append(NewEvent(_SALE, sale_id, "ScheduledRegisterEntryOpened", {
            "entryId": entry_id, "saleId": sale_id, "patient": patient, "drug": product["brand"],
            "qty": base_qty, "prescriber": prescriber, "date": ctx.clock.wall_iso()[:10],
        }))
    return events, line_id


def _line_total(price: int, pack_size: int, qty: int) -> int:
    """Line total in paise. `price` is the per-PACK price (MRP); a base unit costs
    price / packSize and the total is rounded to the paisa -- sell 3 tablets of a
    30-strip at MRP 3050 -> round(3 * 3050 / 30) = 305 (Rs 3.05). packSize 1 (whole
    packs, syrups, injections) keeps the old behaviour: qty * price."""
    return round(qty * price / max(pack_size or 1, 1))


def _pricing(st) -> dict:
    lines = []
    for line in st.lines:
        line_gross = _line_total(line.price, line.packSize, line.qty)
        amount = ((line_gross * line.discount_value + 5000) // 10000
                  if line.discount_mode == "percent" else min(line.discount, line_gross))
        lines.append({"gross": line_gross, "itemDiscount": amount, "billDiscount": 0,
                      "discountable": line_gross - amount if line.discount_mode in ("inherit", "legacy") else 0})
    gross = sum(line["gross"] for line in lines)
    item_discount = sum(line["itemDiscount"] for line in lines)
    discountable = sum(line["discountable"] for line in lines)
    if st.bill_discount_mode == "percent":
        bill_discount = round(discountable * min(st.bill_discount_value, 10000) / 10000)
    else:
        bill_discount = min(st.bill_discount_value, discountable)
    if discountable:
        portions = [divmod(bill_discount * line["discountable"], discountable) for line in lines]
        for line, (amount, _) in zip(lines, portions):
            line["billDiscount"] = amount
        remainder = bill_discount - sum(amount for amount, _ in portions)
        for index in sorted(range(len(lines)), key=lambda index: (-portions[index][1], index))[:remainder]:
            lines[index]["billDiscount"] += 1
    for line in lines:
        line["discount"] = line["itemDiscount"] + line["billDiscount"]
        line["total"] = line["gross"] - line["discount"]
    after_discount = gross - item_discount - bill_discount
    if st.round_to:
        rounded = ((after_discount + st.round_to // 2) // st.round_to) * st.round_to
    else:
        rounded = after_discount
    if st.adjustment > rounded:
        raise DomainRejection(ErrorCode.VALIDATION_FAILED, "adjustment",
                              "Adjust amount exceeds the bill. Reduce it first.")
    return {
        "gross": gross,
        "itemDiscount": item_discount,
        "billDiscount": bill_discount,
        "discountTotal": item_discount + bill_discount,
        "discountable": discountable,
        "lines": lines,
        "adjustment": st.adjustment,
        "roundOff": rounded - after_discount,
        "total": rounded - st.adjustment,
    }


class StartSaleHandler:
    name = "sale.start"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = StartSaleInput(**(payload or {}))
        sale_id = ctx.idgen.uuid7()
        ev = NewEvent(_SALE, sale_id, "SaleStarted", {
            "saleId": sale_id, "customerId": data.customerId, "patientId": data.patientId,
            "label": data.label, "counter": data.counter,
        })
        return HandlerResult(events=[ev], result={"saleId": sale_id})


def _add_line(ctx: HandlerContext, st, data: AddLineInput) -> HandlerResult:
    qty, unit = _boxes_to_strips(ctx, data.medId, data.qty, data.unit)
    if data.batchId:
        selected_batch = ctx.query("inventory.getBatch", {"id": data.batchId})
        if selected_batch is None or selected_batch["productId"] != data.medId:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "batch.product",
                                  "the selected batch does not belong to this medicine")
        if (selected_batch["status"] not in ("saleable", "short_dated")
                or selected_batch["exp"] < ctx.clock.wall_iso()[:10]):
            raise DomainRejection(ErrorCode.BATCH_NOT_SALEABLE, "INV-20",
                                  "the selected batch is expired or not saleable")
    # The same OTC medicine added again bumps the existing row's quantity
    # rather than splitting into a second line (one row per medicine, POS-style).
    # Scheduled (H1) items keep a line each -- every dispensing is its own
    # register entry, so they must not merge. A line dispensed against a prescription does not merge either:
    # its quantity is that prescription's fill.
    product = ctx.query("inventory.getProduct", {"id": data.medId})
    if product is not None and not requires_register(product["schedule"]) and not data.prescriptionId:
        pack = product.get("packSize", 1) or 1
        sale_unit = _sale_unit(pack, unit)
        add_qty = _base_qty(qty, pack, sale_unit)
        batch = (ctx.query("inventory.getBatch", {"id": data.batchId}) if data.batchId
                 else ctx.query("inventory.findSaleableBatch", {"medId": data.medId}))
        batch_id = batch["batchId"] if batch else None
        if batch_id is not None:
            for ln in st.lines:
                if not ln.scheduled and ln.medId == data.medId and ln.batchId == batch_id:
                    ev = NewEvent(_SALE, data.saleId, "LineQuantityIncreased", {
                        "saleId": data.saleId, "lineId": ln.lineId, "addQty": add_qty,
                        "saleUnit": sale_unit if ln.saleUnit == sale_unit else "tab",
                    })
                    return HandlerResult(events=[ev], result={"lineId": ln.lineId, "merged": True})
    events, line_id = _line_events(
        ctx, data.saleId, data.medId, qty, data.patient, data.prescriber, data.batchId, unit, data.prescriptionId,
    )
    return HandlerResult(events=events, result={"lineId": line_id})


class AddLineHandler:
    name = "sale.addLine"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AddLineInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        return _add_line(ctx, st, data)


class AddLinesHandler:
    """`sale.addLines` -- one request that names several batches of a medicine ("five from ABC123,
    five from ABC124"). Every line is added or none is: a rejection on the second leaves the bill
    untouched. Each batch may appear once."""
    name = "sale.addLines"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AddLinesInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        seen: set[tuple[str, str | None]] = set()
        events: list[NewEvent] = []
        results: list[dict] = []
        for line in data.lines:
            key = (line.medId, line.batchId)
            if key in seen:
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "lines.duplicate",
                                      "the same batch appears twice - give one quantity for it")
            seen.add(key)
            one = _add_line(ctx, st, AddLineInput(saleId=data.saleId, **line.model_dump()))
            events.extend(one.events)
            results.append(one.result)
        return HandlerResult(events=events, result={"lines": results})


class SetLineQuantityHandler:
    name = "sale.setLineQuantity"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetLineQuantityInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        line = next((ln for ln in st.lines if ln.lineId == data.lineId), None)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line")
        if line.scheduled:
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "line", "scheduled line quantity is fixed by its register entry")
        sale_unit = _sale_unit(line.packSize, data.unit)
        qty = _base_qty(data.qty, line.packSize, sale_unit)
        line.qty = qty
        _pricing(st)
        ev = NewEvent(_SALE, data.saleId, "LineQuantitySet", {
            "saleId": data.saleId, "lineId": data.lineId, "qty": qty, "saleUnit": sale_unit,
        })
        return HandlerResult(events=[ev], result={"qty": qty, "saleUnit": sale_unit})


class RemoveLineHandler:
    name = "sale.removeLine"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = LineRefInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        line = next((ln for ln in st.lines if ln.lineId == data.lineId), None)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line")
        if line.scheduled:
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "line", "scheduled line cannot be removed after register capture")
        st.lines = [remaining for remaining in st.lines if remaining.lineId != data.lineId]
        _pricing(st)
        ev = NewEvent(_SALE, data.saleId, "LineRemoved", {"saleId": data.saleId, "lineId": data.lineId})
        return HandlerResult(events=[ev], result={"ok": True})


class SetLineDiscountHandler:
    name = "sale.setLineDiscount"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetLineDiscountInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        line = next((ln for ln in st.lines if ln.lineId == data.lineId), None)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line")
        if data.mode == "percent" and data.value > 10000:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "value", "percentage discount cannot exceed 100%")
        gross = _line_total(line.price, line.packSize, line.qty)
        amount = ((gross * data.value + 5000) // 10000 if data.mode == "percent"
                  else 0 if data.mode == "inherit" else data.amount)
        if amount > gross:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "amount", "line discount exceeds line amount")
        line.discount = amount
        line.discount_mode = data.mode
        line.discount_value = data.value if data.mode == "percent" else amount
        _pricing(st)
        ev = NewEvent(_SALE, data.saleId, "LineDiscountSet", {
            "saleId": data.saleId, "lineId": data.lineId, "amount": amount,
            "mode": data.mode, "value": data.value if data.mode == "percent" else amount,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class SetBillDiscountHandler:
    name = "sale.setBillDiscount"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetBillDiscountInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        if data.mode == "percent" and data.value > 10000:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "value", "percentage discount cannot exceed 100%")
        available = _pricing(st)["discountable"]
        if data.mode == "amount" and data.value > available:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "value", "bill discount exceeds the amount without medicine overrides")
        st.bill_discount_mode = data.mode
        st.bill_discount_value = data.value
        _pricing(st)
        ev = NewEvent(_SALE, data.saleId, "BillDiscountSet", {
            "saleId": data.saleId, "mode": data.mode, "value": data.value,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class SetRoundOffHandler:
    name = "sale.setRoundOff"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetRoundOffInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        st.round_to = data.increment
        _pricing(st)
        ev = NewEvent(_SALE, data.saleId, "RoundOffSet", {
            "saleId": data.saleId, "increment": data.increment,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class SetAdjustmentHandler:
    name = "sale.setAdjustment"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        try:
            data = SetAdjustmentInput(**payload)
        except ValueError as error:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "adjustment",
                                  "Enter an adjust amount of 0 or more.") from error
        state = _require_sale(ctx, data.saleId)
        _require_open(state)
        state.adjustment = data.amount
        pricing = _pricing(state)
        event = NewEvent(_SALE, data.saleId, "BillAdjustmentSet", {
            "saleId": data.saleId, "amount": data.amount,
        })
        return HandlerResult(events=[event], result={"adjustment": data.amount, "total": pricing["total"]})


class ProposeSubstituteHandler:
    name = "sale.proposeSubstitute"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ProposeSubstituteInput(**payload)
        _require_sale(ctx, data.saleId)
        resolved = ctx.query("search.resolve", {"q": data.brandQuery})
        sub = resolved.get("substitute") if resolved else None
        molecule = sub["molecule"] if sub else ""
        ev = NewEvent(_SALE, data.saleId, "SubstitutionProposed", {
            "saleId": data.saleId, "brand": data.brandQuery, "molecule": molecule,
        })
        return HandlerResult(events=[ev], result={"substitute": sub})


class ConfirmSubstituteHandler:
    name = "sale.confirmSubstitute"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ConfirmSubstituteInput(**payload)
        _require_open(_require_sale(ctx, data.saleId))
        product = ctx.query("inventory.getProduct", {"id": data.equivMedId})
        if product is None:
            raise DomainRejection(ErrorCode.NOT_EQUIVALENT, "INV-17", "equivalent product not found")
        confirm = NewEvent(_SALE, data.saleId, "SubstitutionConfirmed", {
            "saleId": data.saleId, "equivMedId": data.equivMedId,
        })
        line_events, line_id = _line_events(ctx, data.saleId, data.equivMedId, data.qty, data.patient, data.prescriber)
        return HandlerResult(events=[confirm, *line_events], result={"lineId": line_id})


class SelectBatchHandler:
    name = "sale.selectBatch"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SelectBatchInput(**payload)
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        if not any(ln.lineId == data.lineId for ln in st.lines):
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line")
        batch = ctx.query("inventory.getBatch", {"id": data.batchId})
        if batch is None or batch["status"] not in ("saleable", "short_dated"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "batch", "batch not saleable")
        ev = NewEvent(_SALE, data.saleId, "BatchSelected", {
            "saleId": data.saleId, "lineId": data.lineId, "batchId": data.batchId,
            "mrp": batch["mrp"], "price": batch["mrp"],
        })
        return HandlerResult(events=[ev], result={"ok": True})


class CounselHandler:
    name = "sale.counsel"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CounselInput(**payload)
        _require_sale(ctx, data.saleId)
        ev = NewEvent(_SALE, data.saleId, "CounselGiven", {"saleId": data.saleId, "note": data.note})
        return HandlerResult(events=[ev], result={"ok": True})


class ParkHandler:
    name = "sale.park"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SaleRefInput(**payload)
        _require_open(_require_sale(ctx, data.saleId))
        ev = NewEvent(_SALE, data.saleId, "SaleParked", {"saleId": data.saleId})
        return HandlerResult(events=[ev], result={"ok": True})


class RelabelHandler:
    name = "sale.relabel"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RelabelInput(**payload)
        _require_sale(ctx, data.saleId)
        ev = NewEvent(_SALE, data.saleId, "SaleRelabeled", {"saleId": data.saleId, "label": data.label})
        return HandlerResult(events=[ev], result={"ok": True})


class SetCustomerHandler:
    name = "sale.setCustomer"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SaleSetCustomerInput(**(payload or {}))
        _require_open(_require_sale(ctx, data.saleId))
        label: str | None = None
        if data.customerId:
            cust = ctx.query("customer.get", {"id": data.customerId})
            if cust is None:
                raise DomainRejection(ErrorCode.NOT_FOUND, "customer", "no such customer")
            label = cust.get("name") or ""
        else:
            label = data.buyerName.strip() or ""
        ev = NewEvent(_SALE, data.saleId, "SaleCustomerSet", {
            "saleId": data.saleId,
            "customerId": data.customerId,
            "buyerName": data.buyerName.strip(),
            "patientName": data.patientName.strip(),
            "collectorName": data.collectorName.strip(),
            "payerName": data.payerName.strip(),
            "label": label,
        })
        return HandlerResult(events=[ev], result={"ok": True, "customerId": data.customerId, "label": label})


class ResumeHandler:
    name = "sale.resume"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SaleRefInput(**payload)
        st = _require_sale(ctx, data.saleId)
        if st.status != "parked":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "sale.status", f"sale is {st.status}")
        ev = NewEvent(_SALE, data.saleId, "SaleResumed", {"saleId": data.saleId})
        return HandlerResult(events=[ev], result={"ok": True})


class VoidHandler:
    name = "sale.void"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = VoidInput(**payload)
        st = _require_sale(ctx, data.saleId)
        if st.status == "settled":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "sale.status", "cannot void a settled sale")
        ev = NewEvent(_SALE, data.saleId, "SaleVoided", {"saleId": data.saleId, "reason": data.reason})
        return HandlerResult(events=[ev], result={"ok": True})


class SettleHandler:
    name = "sale.settle"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SettleInput(**payload)
        if data.method not in ("paid", "udhar", "cash", "upi"):
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "method", "method must be paid|udhar")
        st = _require_sale(ctx, data.saleId)
        _require_open(st)
        if not st.lines:
            raise DomainRejection(ErrorCode.NOTHING_TO_SETTLE, "settle", "the cart is empty")
        for ln in st.lines:  # INV-14 (defensive; price == mrp by construction)
            if ln.price > ln.mrp:
                raise DomainRejection(ErrorCode.PRICE_ABOVE_MRP, "INV-14", f"line {ln.lineId}: price exceeds batch MRP")
        scheduled = any(ln.scheduled for ln in st.lines)
        if scheduled and not st.register_open:  # INV-2
            raise DomainRejection(ErrorCode.REGISTER_REQUIRED, "INV-2", "a scheduled sale needs a register entry")

        pricing = _pricing(st)
        total = pricing["total"]
        from .documents import issue_document
        st.method = data.method

        resolved_cid = st.customerId
        cust_name = (data.customerName or st.label or "").strip()
        buyer_name = (data.buyerName or st.buyer_name or cust_name).strip()
        patient_name = (data.patientName or st.patient_name or "").strip()
        collector_name = (data.collectorName or st.collector_name or buyer_name).strip()
        payer_name = (data.payerName or st.payer_name or buyer_name).strip()

        from ..customer.projectors import CustCreditReviewRow, CustHouseholdMemberRow, CustUdharRow
        from ...kernel.names import party_key
        pre_events: list[NewEvent] = []
        matched_member: CustHouseholdMemberRow | None = None
        if not resolved_cid and cust_name:
            ckey = party_key(cust_name)
            for crow in ctx.session.execute(select(CustUdharRow)).scalars():
                if crow.customer_id == cust_name or (crow.name and party_key(crow.name) == ckey):
                    resolved_cid = crow.customer_id
                    break
            if not resolved_cid:
                for mrow in ctx.session.execute(select(CustHouseholdMemberRow)).scalars():
                    if party_key(mrow.name) == ckey:
                        matched_member = mrow
                        resolved_cid = mrow.primary_customer_id
                        break
            if not resolved_cid and data.method == "udhar":
                resolved_cid = f"cust-{ckey[:24] or ctx.idgen.uuid7()[:8]}"
                pre_events.append(NewEvent("customer", resolved_cid, "CustomerUpserted", {
                    "customerId": resolved_cid, "name": cust_name, "phone": None,
                    "address": data.customerAddress.strip() or None, "isPatient": False,
                    "remindOptIn": False, "doctorId": None,
                }))
        if resolved_cid and not st.customerId:
            st.customerId = resolved_cid

        cust_row = ctx.session.get(CustUdharRow, resolved_cid) if resolved_cid else None
        if matched_member is None and cust_row is not None and buyer_name and cust_row.name and party_key(buyer_name) != party_key(cust_row.name):
            bkey = party_key(buyer_name)
            for mrow in ctx.session.execute(
                select(CustHouseholdMemberRow).where(CustHouseholdMemberRow.primary_customer_id == resolved_cid)
            ).scalars():
                if party_key(mrow.name) == bkey:
                    matched_member = mrow
                    break

        shop_state = ctx.query("admin.getShopState", {}) or {}
        bkey = party_key(buyer_name) if buyer_name else ""
        existing_standalone_buyer = False
        if bkey and cust_row is not None and party_key(cust_row.name or "") != bkey:
            for crow in ctx.session.execute(select(CustUdharRow).where(CustUdharRow.customer_id != resolved_cid)).scalars():
                if party_key(crow.name or "") == bkey:
                    existing_standalone_buyer = True
                    break
        if (
            matched_member is None
            and not existing_standalone_buyer
            and cust_row is not None
            and data.learnHouseholdMember
            and data.buyerRelation.strip()
            and len(buyer_name.split()) >= 2
            and cust_row.name
            and party_key(buyer_name) != party_key(cust_row.name)
        ):
            can_learn_credit = bool(
                shop_state.get("operatorRole") == "owner"
                or shop_state.get("ownerPresent")
                or cust_row.account_type == "shared_household"
            )
            learned_mid = f"mem-{ctx.idgen.uuid7().replace('-', '')[:20]}"
            pre_events.append(NewEvent("customer", resolved_cid, "HouseholdMemberUpserted", {
                "memberId": learned_mid,
                "primaryCustomerId": resolved_cid,
                "name": buyer_name,
                "relation": data.buyerRelation.strip(),
                "phone": None,
                "canBuyOnCredit": can_learn_credit and (data.method == "udhar" or cust_row.account_type == "shared_household"),
                "canCollect": True,
                "isBeneficiary": True,
            }))
            if can_learn_credit:
                matched_member = CustHouseholdMemberRow(
                    member_id=learned_mid,
                    primary_customer_id=resolved_cid,
                    name=buyer_name,
                    relation=data.buyerRelation.strip(),
                    can_buy_on_credit=(data.method == "udhar" or cust_row.account_type == "shared_household"),
                    can_collect=True,
                    is_beneficiary=True,
                )

        document = issue_document(ctx, st, pricing, data.model_dump())

        # --- the four knots, appended atomically in ONE transaction (O-1) ---
        events = [*pre_events, NewEvent(_SALE, data.saleId, "SaleSettled", {
            "saleId": data.saleId, "method": data.method, "total": total, "scheduled": scheduled,
            "billNo": document["billNo"], "document": document, "deferPrint": data.saveOnly,
            "customerId": resolved_cid,
            "buyerName": buyer_name, "patientName": patient_name,
            "collectorName": collector_name, "payerName": payer_name,
            "gross": pricing["gross"], "itemDiscount": pricing["itemDiscount"],
            "billDiscount": pricing["billDiscount"], "roundOff": pricing["roundOff"],
            "adjustment": pricing["adjustment"],
            "lines": [
                {"lineId": ln.lineId, "medId": ln.medId, "medName": ln.medName, "batchId": ln.batchId,
                 "qty": ln.qty, "price": ln.price, "discount": amounts["discount"], "saleUnit": ln.saleUnit}
                for ln, amounts in zip(st.lines, pricing["lines"])
            ],
        })]
        for ln in st.lines:  # knot 2: stock down (Billing -> Inventory, same tx)
            if ln.batchId:
                events.append(NewEvent("batchlot", ln.batchId, "StockDecremented", {"batchId": ln.batchId, "qty": ln.qty}))
        if scheduled and st.register_entry_id:  # knot 3: close the register entry
            events.append(NewEvent(_SALE, data.saleId, "ScheduledRegisterEntryClosed", {
                "entryId": st.register_entry_id, "saleId": data.saleId,
            }))

        # If this sale is for a named customer who had an open/ordered/arrived request for any of these medicines,
        # mark that request collected in the same transaction so reservations and request status stay consistent.
        if resolved_cid or cust_name:
            from ..procurement import ProcCustomerOrderRow
            from ...kernel.names import party_key
            ckey = party_key(cust_name) if cust_name else ""
            sold_meds = {ln.medId for ln in st.lines if ln.medId}
            open_reqs = ctx.session.execute(
                select(ProcCustomerOrderRow).where(
                    ProcCustomerOrderRow.status.in_(("open", "ordered", "arrived")),
                    ProcCustomerOrderRow.med_id.in_(sold_meds),
                )
            ).scalars().all() if sold_meds else []
            for req in open_reqs:
                if getattr(req, "source_sale_id", "") == data.saleId:
                    continue
                if (resolved_cid and req.customer_id == resolved_cid) or (ckey and party_key(req.customer_name or "") == ckey):
                    events.append(NewEvent("customerorder", req.order_id, "CustomerOrderClosed", {
                        "orderId": req.order_id, "outcome": "collected",
                    }))

        result = {"billId": data.saleId, "billNo": document["billNo"], "total": total}
        # Stock on sale from a bill line nobody has checked against the goods yet: the bill is made
        # regardless, but the counter says so, so a customer who wants a printed bill can have it
        # verified first.
        unverified = []
        for ln in st.lines:
            batch = ctx.query("inventory.getBatch", {"id": ln.batchId}) if ln.batchId else None
            if batch and batch.get("provisional"):
                unverified.append({"medName": ln.medName, "batchNo": batch["batchNo"], "batchId": ln.batchId})
        if unverified:
            result["unverified"] = unverified
        if data.method == "udhar":  # knot 4: extend udhar (Billing -> Customer, same tx)
            if not resolved_cid:
                raise DomainRejection(ErrorCode.NO_ACCOUNT, "udhar", "udhar settlement needs a customer")
            # Enforce household authorization if buyer is not the primary customer
            if cust_row is not None and buyer_name and cust_row.name and party_key(buyer_name) != party_key(cust_row.name):
                if matched_member is None:
                    # Unregistered relative/friend: requires owner present or approved request; default is upfront payment
                    shop = ctx.query("admin.getShopState", {}) or {}
                    appr = ctx.session.get(CustCreditReviewRow, data.approvalId) if data.approvalId else None
                    approved = bool(appr and appr.customer_id == resolved_cid and appr.status == "approved")
                    if not (shop.get("operatorRole") == "owner" or shop.get("ownerPresent") or approved):
                        raise DomainRejection(
                            ErrorCode.PERMISSION_DENIED,
                            "HOUSEHOLD_AUTH_REQUIRED",
                            f"{buyer_name} is not registered on {cust_row.name}'s household. Collect payment upfront or request owner approval.",
                        )
                elif cust_row.account_type != "shared_household" or not matched_member.can_buy_on_credit:
                    shop = ctx.query("admin.getShopState", {}) or {}
                    appr = ctx.session.get(CustCreditReviewRow, data.approvalId) if data.approvalId else None
                    approved = bool(appr and appr.customer_id == resolved_cid and appr.status == "approved")
                    if not (shop.get("operatorRole") == "owner" or shop.get("ownerPresent") or approved):
                        raise DomainRejection(
                            ErrorCode.PERMISSION_DENIED,
                            "HOUSEHOLD_CREDIT_DISABLED",
                            f"{matched_member.name} does not have shared household Udhaar permission. Collect upfront or request owner approval.",
                        )

            pre_bal = fold_udhar_balance(ctx.load("customer_udhar", resolved_cid))
            balance = pre_bal + total
            if cust_row is not None:
                shop = ctx.query("admin.getShopState", {}) or {}
                owner_present = bool(shop.get("ownerPresent", True))
                op_role = str(shop.get("operatorRole") or "owner")
                staff_name = str(shop.get("operatorName") or "Staff")
                mode = cust_row.credit_mode or "open"
                appr = ctx.session.get(CustCreditReviewRow, data.approvalId) if data.approvalId else None
                approved = bool(appr and appr.customer_id == resolved_cid and appr.status == "approved")
                if (mode == "owner_only" or (not cust_row.allow_when_owner_away and not owner_present)) and op_role == "staff" and not owner_present and not approved:
                    raise DomainRejection(
                        ErrorCode.PERMISSION_DENIED,
                        "OWNER_APPROVAL_REQUIRED",
                        f"Owner approval required for Udhaar on {cust_row.name or resolved_cid}. Send WhatsApp approval request or take payment.",
                    )
                # Soft warning & overdue never block — they flag into Owner Review Queue
                from ..customer.udhar import fold_ageing
                oldest_days = fold_ageing(ctx.load("customer_udhar", resolved_cid), ctx.clock.wall_iso()[:10]).oldest_days if pre_bal > 0 else 0
                exceeded_soft = bool(cust_row.soft_warning_amount > 0 and balance > cust_row.soft_warning_amount)
                was_overdue = oldest_days > 30
                if exceeded_soft or was_overdue or data.discretionNote.strip() or (op_role == "staff" and not owner_present):
                    reasons = []
                    if was_overdue:
                        reasons.append(f"overdue {oldest_days}d")
                    if exceeded_soft:
                        reasons.append(f"above soft guide ₹{cust_row.soft_warning_amount / 100:.0f}")
                    if data.discretionNote.strip():
                        reasons.append(data.discretionNote.strip())
                    if not reasons:
                        reasons.append("delegated credit while owner away")
                    events.append(NewEvent("customer_udhar", resolved_cid, "CreditReviewFlagged", {
                        "reviewId": f"rev-{ctx.idgen.uuid7().replace('-', '')[:18]}",
                        "customerId": resolved_cid,
                        "customerName": cust_row.name or resolved_cid,
                        "saleId": data.saleId,
                        "billNo": document["billNo"],
                        "amount": total,
                        "balanceBefore": pre_bal,
                        "balanceAfter": balance,
                        "oldestDays": oldest_days,
                        "buyerName": buyer_name,
                        "staffName": staff_name,
                        "reason": " · ".join(reasons),
                    }))

            events.append(NewEvent("customer_udhar", resolved_cid, "UdharExtended", {
                "customerId": resolved_cid, "amount": total, "balance": balance,
                "buyerName": buyer_name, "patientName": patient_name,
            }))
            result["udharBalance"] = balance

        return HandlerResult(events=events, result=result)


# --------------------------------------------------------------------------- #
# Queries                                                                       #
# --------------------------------------------------------------------------- #

def _sale_view(session: Session, sale_id: str) -> dict | None:
    st = fold_sale(EventStore.stream(session, _SALE, sale_id))
    if not st.exists:
        return None
    pricing = _pricing(st)
    line_views = []
    for line, amounts in zip(st.lines, pricing["lines"]):
        gross = amounts["gross"]
        display_qty = line.qty // line.packSize if line.saleUnit == "strip" else line.qty
        line_views.append(SaleLineView(
            lineId=line.lineId, medId=line.medId, medName=line.medName, batchId=line.batchId,
            qty=line.qty, price=line.price, mrp=line.mrp, packSize=line.packSize,
            saleUnit=line.saleUnit, displayQty=display_qty, lineDiscount=amounts["discount"],
            discountMode=line.discount_mode, discountValue=line.discount_value,
            effectiveDiscountBps=round(amounts["discount"] * 10000 / gross) if gross else 0,
            lineTotal=amounts["total"], scheduled=line.scheduled,
        ))
    return SaleView(
        saleId=st.saleId, billNo=st.bill_no, status=st.status, customerId=st.customerId, patientId=st.patientId,
        label=st.label, buyerName=st.buyer_name, patientName=st.patient_name,
        collectorName=st.collector_name, payerName=st.payer_name,
        counter=st.counter, method=st.method,
        scheduled=any(line.scheduled for line in st.lines), lines=line_views,
        gross=pricing["gross"], itemDiscount=pricing["itemDiscount"],
        billDiscountMode=st.bill_discount_mode, billDiscountValue=st.bill_discount_value,
        billDiscount=pricing["billDiscount"], discountTotal=pricing["discountTotal"],
        adjustment=pricing["adjustment"],
        roundTo=st.round_to, roundOff=pricing["roundOff"],
        total=pricing["total"],
    ).model_dump()


class GetActiveQuery:
    name = "sale.getActive"

    def read(self, params: dict, session: Session) -> dict | None:
        sale_id = params.get("saleId")
        if sale_id:
            return _sale_view(session, sale_id)
        row = session.execute(
            select(SaleRow).where(SaleRow.status == "open").order_by(SaleRow.started_hlc.desc())
        ).scalars().first()
        return _sale_view(session, row.sale_id) if row is not None else None


class GetParkedQuery:
    name = "sale.getParked"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(SaleRow).where(SaleRow.status == "parked").order_by(SaleRow.started_hlc)
        ).scalars()
        return [v for v in (_sale_view(session, r.sale_id) for r in rows) if v is not None]


class GetSaleQuery:
    name = "sale.getSale"

    def read(self, params: dict, session: Session) -> dict | None:
        return _sale_view(session, params["id"])


class GetCountersQuery:
    """`sale.getCounters` — the counter board: every in-flight order (open or
    parked) as a light row {counter, label, itemCount, total} so the pharmacist
    sees who is at each counter at a glance (recognition, not recall)."""
    name = "sale.getCounters"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = list(session.execute(
            select(SaleRow).where(SaleRow.status.in_(("open", "parked"))).order_by(SaleRow.started_hlc)
        ).scalars())
        out: list[dict] = []
        for r in rows:
            view = _sale_view(session, r.sale_id)
            if view is None:
                continue
            out.append({
                "saleId": r.sale_id, "counter": r.counter, "label": r.label, "status": r.status,
                "customerId": r.customer_id, "itemCount": sum(line["qty"] for line in view["lines"]),
                "total": view["total"],
            })
        return out


# --------------------------------------------------------------------------- #
# Customer Returns & Loose-Unit Returnability Check                           #
# --------------------------------------------------------------------------- #

def _loose_history_for_med(session: Session, med_ids: set[str]) -> dict[str, dict]:
    """Scan settled sales to learn whether each medicine is actually demanded and
    sold in loose tablets/pieces in this pharmacy."""
    from ...kernel.event_store import EventRow
    from ..inventory.projectors import BatchLotRow, ProductRow

    if not med_ids:
        return {}
    products = {
        p.product_id: p
        for p in session.execute(select(ProductRow).where(ProductRow.product_id.in_(med_ids))).scalars()
    }
    batch_to_prod = {
        b.batch_id: b.product_id
        for b in session.execute(select(BatchLotRow).where(BatchLotRow.product_id.in_(med_ids))).scalars()
    }
    stats: dict[str, dict] = {
        mid: {"looseDemandCount": 0, "looseUnitsSold": 0, "lastLooseSaleDate": ""}
        for mid in med_ids
    }
    for ev in session.execute(
        select(EventRow).where(EventRow.type == "SaleSettled").order_by(EventRow.seq.desc())
    ).scalars():
        p = json.loads(ev.payload)
        doc_lines = {dl.get("lineId"): dl for dl in (p.get("document") or {}).get("lines", []) if dl.get("lineId")}
        for ln in p.get("lines", []):
            dl = doc_lines.get(ln.get("lineId") or "", {})
            pid = ln.get("medId") or dl.get("productId") or batch_to_prod.get(ln.get("batchId") or "", "")
            if pid not in stats:
                continue
            pr = products.get(pid)
            pack = max(int((pr.pack_size if pr else dl.get("packSize")) or 1), 1)
            qty = int(ln.get("qty") or 0)
            unit = ln.get("saleUnit") or dl.get("unit") or "tab"
            if pack > 1 and (unit == "tab" or qty % pack != 0):
                s = stats[pid]
                s["looseDemandCount"] += 1
                s["looseUnitsSold"] += qty
                if not s["lastLooseSaleDate"]:
                    s["lastLooseSaleDate"] = ev.wall[:10]
    return stats


def _evaluate_line_returnability(
    doc_line: dict,
    returned_qty: int,
    desired_return_qty: int,
    product,
    loose_stat: dict,
) -> dict:
    pack = max(int(doc_line.get("packSize") or (product.pack_size if product else 1) or 1), 1)
    form = str((product.form if product else "") or doc_line.get("pack") or "").lower()
    schedule = str((product.schedule if product else "") or "otc").lower()
    sold_base = int(doc_line.get("baseQty") or doc_line.get("qty") or 0)
    remaining = max(0, sold_base - returned_qty)
    check_qty = desired_return_qty if desired_return_qty > 0 else min(remaining, max(1, pack // 2 if pack > 1 else 1))
    loose_count = int(loose_stat.get("looseDemandCount") or 0)
    loose_units = int(loose_stat.get("looseUnitsSold") or 0)
    last_loose = str(loose_stat.get("lastLooseSaleDate") or "")

    is_loose = pack > 1 and (check_qty % pack != 0)
    is_solid_piece_form = any(w in form for w in ("tab", "cap", "pill", "lozenge")) or pack > 1
    can_sell_loose = bool(pack > 1 and (loose_count > 0 or is_solid_piece_form))

    if remaining <= 0:
        status = "non_returnable"
        reason = "All billed units from this line have already been returned."
    elif schedule == "h1":
        status = "caution"
        reason = "Schedule H1 medicine — verify original bill, seal, and register entry before taking back."
    elif pack <= 1:
        status = "caution"
        reason = f"Whole pack ({form or 'unit'}) — only accept & restock if the factory seal is completely unopened."
    elif not is_loose:
        status = "returnable"
        reason = "Full unopened strip(s) — safe to take back and restock."
    elif loose_count > 0:
        status = "returnable"
        reason = (
            f"Returnable in loose: sold in loose {loose_count} time(s) before "
            f"({loose_units} tabs, last {last_loose}). Cut strip can be resold in loose pieces."
        )
    else:
        status = "caution"
        reason = (
            "Caution: no prior loose-tablet sales recorded for this medicine. "
            "Check that the cut blister strip is clean, intact, and sellable before accepting."
        )

    return {
        "packSize": pack,
        "form": form,
        "schedule": schedule,
        "soldBaseQty": sold_base,
        "alreadyReturnedBaseQty": returned_qty,
        "remainingBaseQty": remaining,
        "isLooseReturn": is_loose,
        "canSellLoose": can_sell_loose,
        "looseDemandCount": loose_count,
        "looseUnitsSold": loose_units,
        "lastLooseSaleDate": last_loose,
        "returnabilityStatus": status,
        "returnabilityReason": reason,
    }


def _bill_return_summary(session: Session, row) -> dict:
    from .documents import SavedBillRow
    from ..inventory.projectors import ProductRow

    doc = json.loads(row.document_json)
    events = EventStore.stream(session, _SALE, row.sale_id)
    settled_payload: dict = {}
    returned_by_line: dict[str, int] = {}
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "SaleSettled":
            settled_payload = p
        elif ev.type == "CustomerReturnRecorded":
            lid = p.get("lineId") or ""
            returned_by_line[lid] = returned_by_line.get(lid, 0) + int(p.get("qty") or 0)

    doc_lines = doc.get("lines") or []
    med_ids = {str(ln.get("productId") or "") for ln in doc_lines if ln.get("productId")}
    products = {
        pr.product_id: pr
        for pr in (session.execute(select(ProductRow).where(ProductRow.product_id.in_(med_ids))).scalars() if med_ids else [])
    }
    loose_map = _loose_history_for_med(session, med_ids)
    out_lines = []
    for ln in doc_lines:
        lid = str(ln.get("lineId") or "")
        pid = str(ln.get("productId") or "")
        ret_qty = returned_by_line.get(lid, 0)
        ev_info = _evaluate_line_returnability(ln, ret_qty, 0, products.get(pid), loose_map.get(pid, {}))
        out_lines.append({
            "lineId": lid,
            "medId": pid,
            "medName": ln.get("name") or "",
            "batchId": ln.get("batchId") or "",
            "batchNo": ln.get("batch") or "",
            "soldQty": int(ln.get("qty") or 0),
            "soldUnit": ln.get("unit") or "tab",
            "mrp": int(ln.get("mrp") or 0),
            "netAmount": int(ln.get("amount") or 0),
            **ev_info,
        })
    return {
        "saleId": row.sale_id,
        "billNo": row.bill_no,
        "issuedAt": row.issued_at,
        "customerId": settled_payload.get("customerId") or None,
        "customerName": row.customer_name or "Walk-in",
        "buyerName": settled_payload.get("buyerName") or row.customer_name or "",
        "method": settled_payload.get("method") or doc.get("payment") or "paid",
        "total": row.total,
        "lines": out_lines,
    }


class ListReturnableBillsQuery:
    """`sale.listReturnableBills {q?}` — search settled bills by bill number,
    customer name, or medicine name so any sold item can be recalled & checked
    for returnability."""
    name = "sale.listReturnableBills"

    def read(self, params: dict, session: Session) -> list[dict]:
        from .documents import SavedBillRow
        q = str((params or {}).get("q") or "").strip().lower()
        rows = list(session.execute(
            select(SavedBillRow).order_by(SavedBillRow.issued_at.desc(), SavedBillRow.bill_no.desc()).limit(250)
        ).scalars())
        out: list[dict] = []
        tokens = [t for t in q.split() if t]
        for r in rows:
            doc = json.loads(r.document_json)
            line_names = " ".join(str(ln.get("name") or "") for ln in doc.get("lines", []))
            hay = f"{r.bill_no} {r.customer_name} {r.issued_at[:10]} {line_names}".lower()
            if tokens and not all(tok in hay for tok in tokens):
                continue
            out.append(_bill_return_summary(session, r))
            if len(out) >= 25:
                break
        return out


class CheckReturnabilityQuery:
    """`sale.checkReturnability {saleId, lineId?, qty?, unit?}` — inspects a sold
    line against loose-tablet demand history, pack rules, and schedule."""
    name = "sale.checkReturnability"

    def read(self, params: dict, session: Session) -> dict | None:
        from .documents import SavedBillRow
        from ..inventory.projectors import ProductRow
        sale_id = str((params or {}).get("saleId") or "").strip()
        line_id = str((params or {}).get("lineId") or "").strip()
        if not sale_id:
            return None
        row = session.get(SavedBillRow, sale_id)
        if row is None:
            row = session.execute(select(SavedBillRow).where(SavedBillRow.bill_no == sale_id)).scalars().first()
        if row is None:
            return None
        summary = _bill_return_summary(session, row)
        if not line_id:
            return summary
        target = next((ln for ln in summary["lines"] if ln["lineId"] == line_id), None)
        if target is None:
            return summary
        req_qty = int((params or {}).get("qty") or 0)
        req_unit = str((params or {}).get("unit") or "tab")
        pack = max(int(target.get("packSize") or 1), 1)
        desired_base = req_qty * pack if (req_qty > 0 and req_unit == "strip" and pack > 1) else req_qty
        if desired_base > 0:
            doc = json.loads(row.document_json)
            doc_line = next((dl for dl in doc.get("lines", []) if dl.get("lineId") == line_id), {})
            pr = session.get(ProductRow, target["medId"]) if target.get("medId") else None
            loose_map = _loose_history_for_med(session, {target["medId"]}) if target.get("medId") else {}
            ev_info = _evaluate_line_returnability(
                doc_line, target["alreadyReturnedBaseQty"], desired_base, pr, loose_map.get(target["medId"], {})
            )
            target.update(ev_info)
        return {"bill": summary, "line": target}


class ReturnSaleLineHandler:
    """`sale.returnLine` — records a customer medicine return, checks remaining
    billed quantity & loose-return policy, restores saleable stock when restocked,
    and credits Udhaar when the original bill was on Udhaar."""
    name = "sale.returnLine"
    context = "billing"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from .documents import SavedBillRow
        from ..inventory.projectors import BatchLotRow, ProductRow

        data = CustomerReturnLineInput(**(payload or {}))
        row = ctx.session.get(SavedBillRow, data.saleId)
        if row is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "sale", "saved bill not found")
        doc = json.loads(row.document_json)
        doc_line = next((dl for dl in doc.get("lines", []) if dl.get("lineId") == data.lineId), None)
        if doc_line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "medicine line not found on bill")

        events = ctx.load(_SALE, data.saleId)
        settled_payload: dict = {}
        already_returned = 0
        for ev in events:
            p = json.loads(ev.payload)
            if ev.type == "SaleSettled":
                settled_payload = p
            elif ev.type == "CustomerReturnRecorded" and p.get("lineId") == data.lineId:
                already_returned += int(p.get("qty") or 0)

        med_id = str(doc_line.get("productId") or "")
        pr = ctx.session.get(ProductRow, med_id) if med_id else None
        pack = max(int(doc_line.get("packSize") or (pr.pack_size if pr else 1) or 1), 1)
        return_base = data.qty * pack if (data.unit == "strip" and pack > 1) else data.qty
        sold_base = int(doc_line.get("baseQty") or doc_line.get("qty") or 0)
        remaining = sold_base - already_returned
        if return_base <= 0 or return_base > remaining:
            raise DomainRejection(
                ErrorCode.VALIDATION_FAILED,
                "return_qty",
                f"Cannot return {return_base} unit(s); only {remaining} remaining from this bill.",
            )

        loose_map = _loose_history_for_med(ctx.session, {med_id}) if med_id else {}
        check = _evaluate_line_returnability(doc_line, already_returned, return_base, pr, loose_map.get(med_id, {}))
        if check["returnabilityStatus"] != "returnable" and not data.overrideCaution:
            raise DomainRejection(
                ErrorCode.VALIDATION_FAILED,
                "RETURN_CAUTION",
                check["returnabilityReason"],
            )

        net_paid = int(doc_line.get("amount") or 0)
        refund_amount = round(net_paid * return_base / sold_base) if sold_base > 0 else 0
        batch_id = str(doc_line.get("batchId") or "")
        batch_row = ctx.session.get(BatchLotRow, batch_id) if batch_id else None
        can_restock = bool(data.restock and batch_id and (batch_row is None or batch_row.status in ("saleable", "short_dated")))

        rid = f"cret-{ctx.idgen.uuid7().replace('-', '')[:18]}"
        cust_id = settled_payload.get("customerId") or None
        cust_name = row.customer_name or settled_payload.get("buyerName") or ""
        out_events = [NewEvent(_SALE, data.saleId, "CustomerReturnRecorded", {
            "returnId": rid,
            "saleId": data.saleId,
            "billNo": row.bill_no,
            "lineId": data.lineId,
            "medId": med_id,
            "medName": doc_line.get("name") or "",
            "batchId": batch_id,
            "qty": return_base,
            "refundAmount": refund_amount,
            "restock": can_restock,
            "reason": data.reason.strip(),
            "customerId": cust_id,
            "customerName": cust_name,
            "looseReturn": check["isLooseReturn"],
            "looseDemandCount": check["looseDemandCount"],
        })]
        if can_restock:
            out_events.append(NewEvent("batchlot", batch_id, "InventoryAdjusted", {
                "batchId": batch_id,
                "delta": return_base,
                "reason": f"Customer return ({row.bill_no})",
            }))
        udhar_credited = 0
        method = settled_payload.get("method") or doc.get("payment") or "paid"
        if method == "udhar" and cust_id and refund_amount > 0:
            bal = fold_udhar_balance(ctx.load("customer_udhar", cust_id))
            credit = min(refund_amount, bal)
            if credit > 0:
                udhar_credited = credit
                out_events.append(NewEvent("customer_udhar", cust_id, "UdharSettled", {
                    "customerId": cust_id,
                    "amount": credit,
                    "balance": bal - credit,
                    "method": "return_credit",
                    "note": f"Returned {doc_line.get('name') or 'medicine'} ({row.bill_no})",
                }))

        return HandlerResult(events=out_events, result={
            "returnId": rid,
            "refundAmount": refund_amount,
            "restocked": can_restock,
            "udharCredited": udhar_credited,
            "remainingBaseQty": remaining - return_base,
        })

