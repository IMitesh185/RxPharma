"""Receiving context (M2: goods-in — invoice import, verify, discrepancy,
credit-note, accept). Importing `projectors` registers the rcv_ tables."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers rcv_ tables)


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .billcheck import (
        AmendLineHandler,
        DecideDiscrepancyHandler,
        GetAmendmentsQuery,
        MarkAmendmentNoteHandler,
        VerifyAllAsBilledHandler,
    )
    from .handlers import (
        AcceptGoodsHandler,
        BindLineHandler,
        ExpectCreditNoteHandler,
        GetDiscrepanciesQuery,
        GetFloatingMrpsQuery,
        GetInboundQuery,
        GetInvoiceQuery,
        GetInvoicesByDistributorQuery,
        GetOpenReceiptsQuery,
        GetReceiptQuery,
        GetSupplyByProductQuery,
        GetSuppliersForProductQuery,
        ImportInvoiceHandler,
        OpenReceiptHandler,
        RaiseDiscrepancyHandler,
        VerifyLineHandler,
    )
    from .projectors import AmendmentProjector, DiscrepancyProjector, InvoiceProjector, ReceiptProjector

    for h in (
        ImportInvoiceHandler(), OpenReceiptHandler(), BindLineHandler(), VerifyLineHandler(),
        RaiseDiscrepancyHandler(), ExpectCreditNoteHandler(), AcceptGoodsHandler(),
        VerifyAllAsBilledHandler(), AmendLineHandler(), DecideDiscrepancyHandler(), MarkAmendmentNoteHandler(),
    ):
        command_bus.register(h)
    for q in (
        GetInboundQuery(), GetOpenReceiptsQuery(), GetReceiptQuery(),
        GetDiscrepanciesQuery(), GetInvoiceQuery(), GetInvoicesByDistributorQuery(),
        GetSupplyByProductQuery(), GetFloatingMrpsQuery(), GetSuppliersForProductQuery(), GetAmendmentsQuery(),
    ):
        query_bus.register(q)
    for p in (InvoiceProjector(), ReceiptProjector(), DiscrepancyProjector(), AmendmentProjector()):
        projections.register(p)
