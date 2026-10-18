"""Printing context (M1: bill-print outbox + drain).

The projector + query register here; the concrete printer adapter and the drain
service are wired in the composition root (api), which also runs the background
sweep. Importing ``projectors`` registers the ``prn_print_jobs`` table.
"""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers prn_print_jobs)
from . import settings as settings
from . import requests as requests


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .handlers import GetPrintJobsQuery
    from .projectors import PrintOutboxProjector

    query_bus.register(GetPrintJobsQuery())
    projections.register(PrintOutboxProjector())
    query_bus.register(settings.GetSettingsQuery())
    command_bus.register(settings.SaveSettingsHandler())
    projections.register(settings.SettingsProjector())
    command_bus.register(requests.RequestPrintHandler())
    command_bus.register(requests.ReportPrintHandler())
    query_bus.register(requests.GetOutputQuery())
    query_bus.register(requests.ListOutputsQuery())
    projections.register(requests.OutputRequestProjector())
