"""Customer context (M1: settle target; M7: full Udhar — charges, FIFO ageing,
repayment, forgiveness, and private/opt-in reminders)."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers cust_udhar)
from . import udhar as udhar  # noqa: F401


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .projectors import CustomerGetQuery, CustomerListQuery, CustomerProjector
    from .udhar import (
        CustomerUpsertHandler,
        GetReceivablesQuery,
        UdharBadDebtHandler,
        UdharExtendHandler,
        UdharRecordHandler,
        UdharRemindHandler,
        UdharSettleHandler,
    )

    for h in (
        CustomerUpsertHandler(), UdharExtendHandler(), UdharRecordHandler(),
        UdharSettleHandler(), UdharBadDebtHandler(), UdharRemindHandler(),
    ):
        command_bus.register(h)
    query_bus.register(CustomerGetQuery())
    query_bus.register(CustomerListQuery(query_bus))
    query_bus.register(GetReceivablesQuery())
    projections.register(CustomerProjector())
