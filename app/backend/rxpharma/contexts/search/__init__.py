"""Search context (U1 resolve + U2 provenance)."""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers srch_* tables)
from . import handlers as handlers  # noqa: F401


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .handlers import ProvenanceQuery, ResolveQuery
    from .projectors import SearchProjector

    query_bus.register(ResolveQuery())
    query_bus.register(ProvenanceQuery())
    projections.register(SearchProjector())
