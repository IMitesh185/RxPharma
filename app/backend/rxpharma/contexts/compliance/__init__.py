"""Compliance context (M1: scheduled register; M3: day + cash + readiness;
M4: licence + inspection produce)."""
from __future__ import annotations

from . import day as day  # noqa: F401  (registers cmp_cash_reconciliations / cmp_readiness_receipts)
from . import inspect as inspect  # noqa: F401  (registers cmp_licences / cmp_inspections)
from . import projectors as projectors  # noqa: F401  (registers cmp_scheduled_register)


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .day import (
        CashCountHandler,
        CashProjector,
        CashReconcileHandler,
        CashSetFloatHandler,
        GetDayActionSummaryQuery,
        GetReconciliationQuery,
        ReadinessProjector,
        ReadinessStatusQuery,
        ShopCloseHandler,
        ShopOpenHandler,
    )
    from .inspect import (
        GetInspectionsQuery,
        GetLicenceQuery,
        InspectionProjector,
        LicenceCheckHandler,
        LicenceProjector,
        ProduceHandler,
    )
    from .projectors import GetRegisterQuery, RegisterProjector

    for h in (
        ShopOpenHandler(), ShopCloseHandler(), CashSetFloatHandler(),
        CashCountHandler(), CashReconcileHandler(),
        LicenceCheckHandler(), ProduceHandler(),
    ):
        command_bus.register(h)
    for q in (GetRegisterQuery(), GetReconciliationQuery(), ReadinessStatusQuery(query_bus),
              GetDayActionSummaryQuery(query_bus), GetLicenceQuery(), GetInspectionsQuery()):
        query_bus.register(q)
    for p in (RegisterProjector(), CashProjector(), ReadinessProjector(),
              LicenceProjector(), InspectionProjector()):
        projections.register(p)
