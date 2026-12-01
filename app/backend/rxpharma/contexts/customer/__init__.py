"""Customer context (M1: settle target; M7: full Udhar — charges, FIFO ageing,
repayment, forgiveness, and private/opt-in reminders)."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers cust_udhar)
from . import udhar as udhar  # noqa: F401


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .projectors import (
        CreditReviewProjector,
        CustomerGetQuery,
        CustomerListQuery,
        CustomerProjector,
        CustomerPurchaseRecallQuery,
        CustomerRepeatPreviewsQuery,
        CustomerSearchHouseholdQuery,
        HouseholdProjector,
    )
    from .udhar import (
        CustomerUpsertHandler,
        DecideCreditApprovalHandler,
        GetCreditReviewQueueQuery,
        GetFamilyDetailsQuery,
        GetHouseholdQuery,
        GetReceivablesQuery,
        MarkCreditReviewedHandler,
        RemoveHouseholdMemberHandler,
        RequestCreditApprovalHandler,
        UdharBadDebtHandler,
        UdharExtendHandler,
        UdharRecordHandler,
        UdharRemindHandler,
        UdharSettleHandler,
        UpsertHouseholdMemberHandler,
    )

    for h in (
        CustomerUpsertHandler(), UpsertHouseholdMemberHandler(), RemoveHouseholdMemberHandler(),
        UdharExtendHandler(), UdharRecordHandler(), UdharSettleHandler(), UdharBadDebtHandler(),
        UdharRemindHandler(), RequestCreditApprovalHandler(), DecideCreditApprovalHandler(),
        MarkCreditReviewedHandler(),
    ):
        command_bus.register(h)
    query_bus.register(CustomerGetQuery())
    query_bus.register(CustomerListQuery(query_bus))
    query_bus.register(CustomerRepeatPreviewsQuery(query_bus))
    query_bus.register(CustomerSearchHouseholdQuery(query_bus))
    query_bus.register(CustomerPurchaseRecallQuery(query_bus))
    query_bus.register(GetReceivablesQuery())
    query_bus.register(GetHouseholdQuery())
    query_bus.register(GetFamilyDetailsQuery(query_bus))
    query_bus.register(GetCreditReviewQueueQuery())
    projections.register(CustomerProjector())
    projections.register(HouseholdProjector())
    projections.register(CreditReviewProjector())
