"""Billing & Dispense context (M1)."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers bil_* tables)
from . import handlers as handlers  # noqa: F401
from . import documents as documents


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .handlers import (
        AddLineHandler,
        AddLinesHandler,
        ConfirmSubstituteHandler,
        CounselHandler,
        GetActiveQuery,
        GetCountersQuery,
        GetParkedQuery,
        GetSaleQuery,
        RemoveLineHandler,
        ParkHandler,
        ProposeSubstituteHandler,
        RelabelHandler,
        ResumeHandler,
        SelectBatchHandler,
        SetAdjustmentHandler,
        SetBillDiscountHandler,
        SetLineDiscountHandler,
        SetLineQuantityHandler,
        SetRoundOffHandler,
        SettleHandler,
        StartSaleHandler,
        VoidHandler,
    )
    from .projectors import SaleLineProjector, SaleProjector

    for handler in (
        StartSaleHandler(), AddLineHandler(), AddLinesHandler(), SetLineQuantityHandler(), RemoveLineHandler(),
        SetLineDiscountHandler(), SetBillDiscountHandler(), SetRoundOffHandler(), SetAdjustmentHandler(),
        ProposeSubstituteHandler(), ConfirmSubstituteHandler(),
        SelectBatchHandler(), CounselHandler(), ParkHandler(), RelabelHandler(), ResumeHandler(), VoidHandler(), SettleHandler(),
    ):
        command_bus.register(handler)

    for q in (GetActiveQuery(), GetParkedQuery(), GetSaleQuery(), GetCountersQuery()):
        query_bus.register(q)

    projections.register(SaleProjector())
    projections.register(SaleLineProjector())
    projections.register(documents.SavedBillProjector())
    query_bus.register(documents.GetSavedBillQuery())
    query_bus.register(documents.ListSavedBillsQuery())
