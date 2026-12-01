"""Search query — `search.resolve` (U1): exact matches + the O-6 substitution
proposal (an out-of-stock brand proposes in-stock same molecule/strength/form
equivalents; proposal only, INV-17). No commands (Search owns no aggregate)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.m1 import BatchRef, MedView, ResolveResult, SubstituteProposal
from ...contracts.m2 import OriginView, ProvenanceBuyer, ProvenanceView
from .projectors import SrchBatch, SrchBatchBuyer, SrchMed


def _best_batch(session: Session, product_id: str) -> BatchRef | None:
    row = session.execute(
        select(SrchBatch)
        .where(SrchBatch.product_id == product_id, SrchBatch.saleable.is_(True), SrchBatch.qty > 0)
        .order_by(SrchBatch.exp)
    ).scalars().first()
    if row is None:
        return None
    return BatchRef(
        batchId=row.batch_id, productId=row.product_id, batchNo=row.batch_no,
        exp=row.exp, mrp=row.mrp, qty=row.qty, status="saleable", locationId=row.location_id,
    )


def _last_mrp(session: Session, product_id: str) -> int:
    row = session.execute(
        select(SrchBatch)
        .where(SrchBatch.product_id == product_id, SrchBatch.mrp > 0)
        .order_by(SrchBatch.invoice_date.desc(), SrchBatch.exp.desc())
    ).scalars().first()
    return int(row.mrp) if row is not None else 0


def _med_view(session: Session, m: SrchMed) -> MedView:
    best = _best_batch(session, m.product_id)
    last_mrp = best.mrp if best is not None else _last_mrp(session, m.product_id)
    return MedView(
        productId=m.product_id, brand=m.brand, molecule=m.molecule, strength=m.strength,
        form=m.form, schedule=m.schedule, packSize=m.pack_size, inStock=best is not None,
        bestBatch=best, lastMrp=last_mrp,
    )


class ResolveQuery:
    name = "search.resolve"

    def read(self, params: dict, session: Session) -> dict:
        q = (params.get("q") or "").strip().lower()
        meds = list(session.execute(select(SrchMed)).scalars())
        exact_meds = [m for m in meds if q and (q in m.brand.lower() or q in m.molecule.lower())]
        exact = [_med_view(session, m) for m in exact_meds]

        substitute = None
        # A queried brand that is out of stock -> propose same molecule/strength/form
        # in-stock equivalents (O-6). Proposal only; Billing never auto-swaps.
        oos = [(m, v) for m, v in zip(exact_meds, exact) if q in m.brand.lower() and not v.inStock]
        if oos:
            target = oos[0][0]
            candidates: list[MedView] = []
            for m in meds:
                if m.product_id == target.product_id:
                    continue
                if (
                    m.molecule.lower() == target.molecule.lower()
                    and m.strength.lower() == target.strength.lower()
                    and m.form.lower() == target.form.lower()
                ):
                    mv = _med_view(session, m)
                    if mv.inStock:
                        candidates.append(mv)
            if candidates:
                substitute = SubstituteProposal(forBrand=target.brand, molecule=target.molecule, candidates=candidates)

        return ResolveResult(exact=exact, substitute=substitute).model_dump()


class ProvenanceQuery:
    """U2 provenance: pivot from a lot to origin invoice/distributor and buyers.
    Reads only Search's own index (Module 08 §10) — never a foreign table."""

    name = "search.provenance"

    def read(self, params: dict, session: Session) -> dict | None:
        batch_id = params.get("batch") or params.get("batchId")
        if not batch_id:
            return None
        b = session.get(SrchBatch, batch_id)
        if b is None:
            return None
        origin = None
        if b.source_invoice_id:
            origin = OriginView(
                invoiceId=b.source_invoice_id, distributor=b.distributor or "",
                invoiceNo=b.invoice_no or "", date=b.invoice_date or "",
            )
        buyers = [
            ProvenanceBuyer(saleId=r.sale_id, customerId=r.customer_id, qty=r.qty, hlc=r.hlc)
            for r in session.execute(
                select(SrchBatchBuyer).where(SrchBatchBuyer.batch_id == batch_id).order_by(SrchBatchBuyer.hlc)
            ).scalars()
        ]
        return ProvenanceView(
            batchId=b.batch_id, productId=b.product_id, batchNo=b.batch_no, exp=b.exp,
            origin=origin, buyers=buyers,
        ).model_dump()
