"""Billing command handlers + read queries (the Counter spine). The four-knots
settle is atomic (O-1); MRP cap (INV-14), register (INV-1/2), and substitution
(INV-17, propose-only, O-6) are enforced here — never in the UI."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m1 import (
    AddLineInput,
    AddLinesInput,
    ConfirmSubstituteInput,
    CounselInput,
    ProposeSubstituteInput,
    RelabelInput,
    LineRefInput,
    SaleLineView,
    SaleRefInput,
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
        if batch is None or batch["status"] != "saleable":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "batch", "batch not saleable")
        ev = NewEvent(_SALE, data.saleId, "BatchSelected", {
            "saleId": data.saleId, "lineId": data.lineId, "batchId": data.batchId,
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
        document = issue_document(ctx, st, pricing, data.model_dump())

        # --- the four knots, appended atomically in ONE transaction (O-1) ---
        events = [NewEvent(_SALE, data.saleId, "SaleSettled", {
            "saleId": data.saleId, "method": data.method, "total": total, "scheduled": scheduled,
            "billNo": document["billNo"], "document": document, "deferPrint": data.saveOnly,
            "customerId": st.customerId,
            "gross": pricing["gross"], "itemDiscount": pricing["itemDiscount"],
            "billDiscount": pricing["billDiscount"], "roundOff": pricing["roundOff"],
            "adjustment": pricing["adjustment"],
            "lines": [
                {"lineId": ln.lineId, "batchId": ln.batchId, "qty": ln.qty, "price": ln.price,
                 "discount": amounts["discount"], "saleUnit": ln.saleUnit}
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
            if not st.customerId:
                raise DomainRejection(ErrorCode.NO_ACCOUNT, "udhar", "udhar settlement needs a customer")
            balance = fold_udhar_balance(ctx.load("customer_udhar", st.customerId)) + total
            events.append(NewEvent("customer_udhar", st.customerId, "UdharExtended", {
                "customerId": st.customerId, "amount": total, "balance": balance,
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
        label=st.label, counter=st.counter, method=st.method,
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
