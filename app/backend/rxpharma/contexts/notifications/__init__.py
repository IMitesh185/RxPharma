"""Notifications context (M1 scaffold: standing awareness composed from other
contexts via the query bus — never by reading their tables)."""
from __future__ import annotations


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    from .handlers import NotificationsQuery

    query_bus.register(NotificationsQuery(query_bus))
