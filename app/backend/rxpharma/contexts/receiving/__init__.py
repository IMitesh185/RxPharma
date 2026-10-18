"""Receiving context (M2: goods-in — invoice import, verify, discrepancy,
credit-note, accept). Importing `projectors` registers the rcv_ tables."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers rcv_ tables)
from . import trials as trials  # noqa: F401  (registers the strip-reader trial table)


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
    from .projectors import AmendmentProjector, DiscrepancyProjector, InvoiceProjector, ReceiptProjector, ScanProjector
    from .scan_handlers import (
        ConfirmLineHandler,
        ConfirmScanHandler,
        DiscardScanHandler,
        FindElsewhereQuery,
        GetSummaryQuery,
        RecordScanHandler,
        SetCountHandler,
    )

    for h in (
        ImportInvoiceHandler(), OpenReceiptHandler(), BindLineHandler(), VerifyLineHandler(),
        RaiseDiscrepancyHandler(), ExpectCreditNoteHandler(), AcceptGoodsHandler(),
        RecordScanHandler(), ConfirmScanHandler(), DiscardScanHandler(), SetCountHandler(), ConfirmLineHandler(),
        VerifyAllAsBilledHandler(), AmendLineHandler(), DecideDiscrepancyHandler(), MarkAmendmentNoteHandler(),
    ):
        command_bus.register(h)
    for q in (
        GetInboundQuery(), GetOpenReceiptsQuery(), GetReceiptQuery(),
        GetDiscrepanciesQuery(), GetInvoiceQuery(), GetInvoicesByDistributorQuery(),
        GetSupplyByProductQuery(), GetSuppliersForProductQuery(), FindElsewhereQuery(), GetSummaryQuery(),
        GetAmendmentsQuery(),
    ):
        query_bus.register(q)
    for p in (InvoiceProjector(), ReceiptProjector(), DiscrepancyProjector(), ScanProjector(), AmendmentProjector()):
        projections.register(p)
