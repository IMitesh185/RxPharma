"""Growing the catalogue from what the shop actually buys and is asked for (task 10.3, plan D18).

There is no scraped master list. Every medicine name that turns up on an imported bill, or on a customer's order, and is
not in the catalogue lands here as a *name to confirm*, with a draft product worked out from the name and the existing
products it looks like. The pharmacist decides each one:

* **new**    - add it to the catalogue (they check the draft), and remember this spelling for it
* **same**   - it is an existing product spelt differently: remember the spelling, so the next bill lands on it by itself
* **ignore** - not a medicine to stock (a freight line, a deposit...): stop listing it

Nothing is decided for them: a near match is only a suggestion. Once a spelling is confirmed, bill lines that were
waiting on it (on bills not yet accepted) and customer orders for it are bound to the product, and later bills match it
at import. Spellings seen from several distributors collapse into one name to confirm.
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field
from sqlalchemy import String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent
from ...kernel.names import party_key
from ..inventory.identity import brand_root, rank, strengths
from ..inventory.projectors import ProductRow

_AGG = "catalogue"
_AGG_ID = "names"

_FORMS = {
    "tab": "tablet", "tabs": "tablet", "tablet": "tablet", "tablets": "tablet",
    "cap": "capsule", "caps": "capsule", "capsule": "capsule", "capsules": "capsule",
    "syp": "syrup", "syrup": "syrup", "susp": "syrup", "suspension": "syrup",
    "inj": "injection", "injection": "injection",
    "oint": "ointment", "ointment": "ointment", "cream": "cream", "gel": "gel", "lotion": "lotion",
    "drop": "drops", "drops": "drops", "powder": "powder", "sachet": "sachet", "spray": "spray",
}
_PACK = re.compile(r"\b\d+\s*(?:'?s|x\s*\d+)\b", re.IGNORECASE)
_NEAR = 0.6                       # a catalogue product the strict matcher scores this high is offered as "maybe the same"
_LOOSE = 0.72                     # ...or whose brand is this similar, spelling aside


def name_key(name: str) -> str:
    """A spelling compared on letters and digits only, so `Crocin 650 Tab.` and `CROCIN-650 TAB` are one."""
    return party_key(name)


def _without_pack(name: str) -> str:
    return _PACK.sub(" ", name or "")


def draft_from_name(name: str) -> dict:
    """A starting point for a new product, read from the name. The pharmacist corrects it: nothing here is final."""
    words = re.findall(r"[A-Za-z0-9.']+", name or "")
    form = next((_FORMS[w.lower()] for w in words if w.lower() in _FORMS), "")
    bare = _without_pack(name)
    found = sorted(strengths(bare), key=lambda s: float(re.match(r"[\d.]+", s).group()))
    pack = (_PACK.search(name) or [None])[0]
    return {"brand": brand_root(bare).title(), "strength": "+".join(found), "form": form, "pack": (pack or "").replace(" ", ""),
            "molecule": "", "schedule": "otc"}


def similar_products(name: str, products: list) -> list[dict]:
    """Catalogue products this name might be a spelling of, best first. The strict matcher the bill import uses refuses
    a misspelling on purpose (a wrong bind is worse than none); a person looking at a list can be shown a looser guess."""
    from difflib import SequenceMatcher

    bare = _without_pack(name)
    root, have = brand_root(bare), strengths(bare)
    found: dict[str, dict] = {}
    for m in rank(name, products):
        if m.score >= _NEAR:
            found[m.productId] = {"productId": m.productId, "brand": m.brand, "strength": m.strength, "form": m.form, "score": round(m.score, 3)}
    for p in products:
        theirs = strengths(p.strength) | strengths(p.brand)
        ratio = SequenceMatcher(None, root, brand_root(p.brand)).ratio() if root else 0.0
        if ratio >= _LOOSE and p.product_id not in found:
            score = ratio * (1.0 if not have or not theirs or have & theirs else 0.85)
            found[p.product_id] = {"productId": p.product_id, "brand": p.brand, "strength": p.strength, "form": p.form, "score": round(score, 3)}
    return sorted(found.values(), key=lambda s: (-s["score"], s["productId"]))[:3]


class AliasRow(Base):
    """A spelling the pharmacist has settled: it means this product (or, ignored, nothing to stock)."""
    __tablename__ = "ldg_name_aliases"

    name_key: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, default="")
    product_id: Mapped[str] = mapped_column(String, index=True, default="")
    action: Mapped[str] = mapped_column(String, default="same")            # new | same | ignore
    at: Mapped[str] = mapped_column(String, default="")


class ConfirmNameInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    action: str = Field(pattern="^(new|same|ignore)$")
    productId: str = Field(default="", max_length=64)                       # same: which product it is
    brand: str = Field(default="", max_length=120)                          # new: the draft, as corrected
    molecule: str = Field(default="", max_length=120)
    strength: str = Field(default="", max_length=60)
    form: str = Field(default="", max_length=40)
    pack: str = Field(default="", max_length=40)
    schedule: str = Field(default="otc", max_length=10)


def _bind_waiting(ctx: HandlerContext, key: str, product_id: str) -> tuple[list[NewEvent], int, int]:
    """Bind everything that was waiting on this name to the product: lines on bills not yet accepted, and customers' orders."""
    from ..procurement import ProcCustomerOrderRow
    from ..receiving.handlers import BindLineHandler
    from ..receiving.projectors import InvoiceRow
    from . import PurchaseLineRow

    events: list[NewEvent] = []
    bound = matched = 0
    for line in ctx.session.execute(select(PurchaseLineRow).where(PurchaseLineRow.med_id == "")).scalars():
        invoice = ctx.session.get(InvoiceRow, line.invoice_id)
        if name_key(line.med_name) != key or invoice is None or invoice.status == "accepted":
            continue
        events.extend(BindLineHandler().handle({"invoiceId": line.invoice_id, "lineId": line.line_id, "medId": product_id}, ctx).events)
        bound += 1
    for order in ctx.session.execute(select(ProcCustomerOrderRow).where(
            ProcCustomerOrderRow.med_id == "", ProcCustomerOrderRow.status.in_(("open", "ordered")))).scalars():
        if name_key(order.med_name) == key:
            events.append(NewEvent("customerorder", order.order_id, "CustomerOrderMatched", {"orderId": order.order_id, "medId": product_id}))
            matched += 1
    return events, bound, matched


class ConfirmNameHandler:
    """`catalogue.confirmName` - settle one name. For "same" the waiting lines and orders are bound at once. For "new" the
    product is only just being created, so what was waiting is bound by `catalogue.bindWaiting` straight after
    (the screen does both); a bill imported meanwhile already matches the new spelling."""
    name = "catalogue.confirmName"
    context = "ledger"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from ..inventory.handlers import CatalogueProductHandler

        data = ConfirmNameInput(**(payload or {}))
        key = name_key(data.name)
        if not key:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "catalogue.name", "there is no name to confirm")
        events: list[NewEvent] = []
        product_id = ""
        created = False
        if data.action == "same":
            if ctx.query("inventory.getProduct", {"id": data.productId}) is None:
                raise DomainRejection(ErrorCode.NOT_FOUND, "product", "say which existing medicine this is")
            product_id = data.productId
        elif data.action == "new":
            missing = [label for label, value in (("brand", data.brand), ("strength", data.strength), ("form", data.form)) if not value.strip()]
            if missing:
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "catalogue.product", f"fill in: {', '.join(missing)}")
            made = CatalogueProductHandler().handle({
                "brand": data.brand.strip(), "molecule": data.molecule.strip(), "strength": data.strength.strip(),
                "form": data.form.strip(), "pack": data.pack.strip(), "schedule": data.schedule}, ctx)
            product_id = made.result["productId"]
            created = bool(made.events)
            events.extend(made.events)
        events.append(NewEvent(_AGG, _AGG_ID, "ProductNameConfirmed", {
            "name": data.name.strip(), "nameKey": key, "action": data.action, "productId": product_id}))
        bound = matched = 0
        if product_id and not created:               # the product exists already: bind now
            more, bound, matched = _bind_waiting(ctx, key, product_id)
            events.extend(more)
        return HandlerResult(events=events, result={"productId": product_id, "action": data.action, "billLines": bound,
                                                    "orders": matched, "bindWaiting": created})


class BindWaitingHandler:
    """`catalogue.bindWaiting {name}` - bind the bill lines and orders still waiting on a name that has been confirmed.
    Safe to repeat: lines that are already bound are not touched."""
    name = "catalogue.bindWaiting"
    context = "ledger"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        name = str((payload or {}).get("name") or "")
        row = ctx.session.get(AliasRow, name_key(name))
        if row is None or not row.product_id:
            raise DomainRejection(ErrorCode.NOT_FOUND, "catalogue.name", "that name has not been confirmed as a medicine")
        events, bound, matched = _bind_waiting(ctx, row.name_key, row.product_id)
        return HandlerResult(events=events, result={"productId": row.product_id, "billLines": bound, "orders": matched})


class AliasProjector:
    name = "ldg_name_aliases"
    context = "ledger"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "ProductNameConfirmed"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(AliasRow, p["nameKey"])
        if row is None:
            row = AliasRow(name_key=p["nameKey"])
            session.add(row)
        row.name, row.product_id, row.action, row.at = p["name"], p.get("productId", ""), p["action"], ev.wall

    def reset(self, session: Session) -> None:
        session.execute(delete(AliasRow))


class ResolveNameQuery:
    """`ledger.resolveName {name}` - the product a confirmed spelling stands for, or None (also None for an ignored one)."""
    name = "ledger.resolveName"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(AliasRow, name_key(params.get("name", "")))
        return {"productId": row.product_id, "action": row.action} if row is not None and row.product_id else None


class GetNameVariantsQuery:
    """`ledger.getNameVariants {productId?}` - the spellings confirmed for a product (or for all of them)."""
    name = "ledger.getNameVariants"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(AliasRow).where(AliasRow.product_id != "")
        if params.get("productId"):
            stmt = stmt.where(AliasRow.product_id == params["productId"])
        return [{"name": r.name, "productId": r.product_id, "action": r.action, "at": r.at}
                for r in session.execute(stmt.order_by(AliasRow.name)).scalars()]


def names_to_confirm(session: Session) -> list[dict]:
    """Names seen on bills and orders that no product and no confirmed spelling accounts for, most-seen first."""
    from ..procurement import ProcCustomerOrderRow
    from . import PurchaseLineRow

    settled = {r.name_key for r in session.execute(select(AliasRow)).scalars()}
    seen: dict[str, dict] = {}
    for l in session.execute(select(PurchaseLineRow).where(PurchaseLineRow.med_id == "").order_by(PurchaseLineRow.invoice_date.desc())).scalars():
        key = name_key(l.med_name)
        if not key or key in settled:
            continue
        row = seen.setdefault(key, {
            "name": l.med_name, "distributor": l.distributor, "distributors": [], "productCode": l.product_code, "hsn": l.hsn,
            "mfr": l.mfr, "lastRate": l.rate, "lastMrp": l.mrp, "lastSeen": l.invoice_date, "bills": 0, "orders": 0, "sources": []})
        row["bills"] += 1
        if l.distributor and l.distributor not in row["distributors"]:
            row["distributors"].append(l.distributor)
        if "bill" not in row["sources"]:
            row["sources"].append("bill")
        row["productCode"] = row["productCode"] or l.product_code
        row["mfr"] = row["mfr"] or l.mfr
    for o in session.execute(select(ProcCustomerOrderRow).where(ProcCustomerOrderRow.med_id == "",
                                                                 ProcCustomerOrderRow.status.in_(("open", "ordered")))).scalars():
        key = name_key(o.med_name)
        if not key or key in settled:
            continue
        row = seen.setdefault(key, {
            "name": o.med_name, "distributor": "", "distributors": [], "productCode": "", "hsn": "", "mfr": "", "lastRate": 0,
            "lastMrp": 0, "lastSeen": o.created_at, "bills": 0, "orders": 0, "sources": []})
        row["orders"] += 1
        if "order" not in row["sources"]:
            row["sources"].append("order")
    products = list(session.execute(select(ProductRow)).scalars())
    out = []
    for row in seen.values():
        out.append({**row, "draft": draft_from_name(row["name"]), "suggestions": similar_products(row["name"], products)})
    return sorted(out, key=lambda r: (-(r["bills"] + r["orders"]), r["name"].lower()))
