"""Dev CLI — seed a fresh app database with realistic synthetic records across
every implemented workflow, so all screens are useful during live corrections.

Run against an empty app DB (from app/backend):
    .venv\\Scripts\\python.exe -m rxpharma.tools.seed_cli

Honours RXPHARMA_DB (the desktop shell points it at app/backend/rxpharma.db).
"""
from __future__ import annotations

from ..api import build_container
from ..contexts.inventory.seed import seed_demo
from .sample_data import seed_workflow_samples


def main() -> None:
    container = build_container()
    seed_demo(container, with_udhar=True)
    counts = seed_workflow_samples(container)
    summary = ", ".join(f"{name}={count}" for name, count in counts.items())
    print(f"seeded complete live-demo dataset: {summary}")


if __name__ == "__main__":
    main()
