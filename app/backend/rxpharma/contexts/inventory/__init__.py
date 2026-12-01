"""Inventory context (M2: batchlots + holdings, place/label/adjust, FEFO;
M3: cold-chain + expiry lifecycle; M4: batch-scoped recall; M6: returns + disposal)."""
from __future__ import annotations

from . import coldchain as coldchain  # noqa: F401  (registers inv_cold_* tables)
from . import recall as recall  # noqa: F401  (registers inv_recalls / inv_recall_exposure)
from . import returns as returns  # noqa: F401  (registers inv_returns)
from . import projectors as projectors  # noqa: F401  (registers inv_* tables)
from . import handlers as handlers  # noqa: F401
from . import heard_names as heard_names  # noqa: F401  (registers inv_heard_names; before the database is created)


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .coldchain import (
        ColdChainProjector,
        ConfirmIntactHandler,
        DispositionHandler,
        GetColdStateQuery,
        RecordReadingHandler,
    )
    from .handlers import (
        AdjustHandler,
        AllocateBatchQuery,
        CatalogueProductHandler,
        CheckAvailabilityQuery,
        FindSaleableBatchQuery,
        GetBatchQuery,
        GetCountFlagsQuery,
        GetExpiringQuery,
        GetProductBatchesQuery,
        GetProductQuery,
        GetRunningLowQuery,
        IdentifyFromTextQuery,
        LabelHandler,
        ListProductsQuery,
        MarkExpiredHandler,
        MarkShortDatedHandler,
        PlaceHandler,
        ResolveProductQuery,
    )
    from .heard_names import HeardNameProjector
    from .projectors import BatchLotProjector, CatalogueProjector, HoldingProjector
    from .spoken import InterpretSpokenQuery, MatchSpokenBatchQuery
    from .recall import (
        GetExposureQuery,
        GetRecallsQuery,
        GetSiblingLotsQuery,
        RecallComputeExposureHandler,
        RecallContactedHandler,
        RecallIssueHandler,
        RecallNotifyHandler,
        RecallProjector,
        RecallWithdrawHandler,
    )
    from .returns import (
        AcceptReturnHandler,
        DispatchReturnHandler,
        DisposeHandler,
        GetReturnsQuery,
        PrepareReturnHandler,
        ReturnProjector,
    )

    for h in (
        CatalogueProductHandler(), PlaceHandler(), LabelHandler(), AdjustHandler(),
        MarkShortDatedHandler(), MarkExpiredHandler(),
        RecordReadingHandler(), ConfirmIntactHandler(), DispositionHandler(),
        RecallIssueHandler(), RecallComputeExposureHandler(), RecallWithdrawHandler(),
        RecallNotifyHandler(), RecallContactedHandler(),
        PrepareReturnHandler(), DispatchReturnHandler(), AcceptReturnHandler(), DisposeHandler(),
    ):
        command_bus.register(h)
    for q in (FindSaleableBatchQuery(), GetBatchQuery(), GetProductQuery(), ResolveProductQuery(),
              CheckAvailabilityQuery(), GetExpiringQuery(), GetRunningLowQuery(), ListProductsQuery(), GetProductBatchesQuery(),
              IdentifyFromTextQuery(), GetCountFlagsQuery(), InterpretSpokenQuery(), MatchSpokenBatchQuery(),
              AllocateBatchQuery(), GetSiblingLotsQuery(),
              GetColdStateQuery(), GetRecallsQuery(), GetExposureQuery(),
              GetReturnsQuery()):
        query_bus.register(q)
    for p in (CatalogueProjector(), BatchLotProjector(), HoldingProjector(),
              ColdChainProjector(), RecallProjector(), ReturnProjector(), HeardNameProjector()):
        projections.register(p)
