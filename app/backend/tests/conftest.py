from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rxpharma.api import build_container, create_app


@pytest.fixture(autouse=True)
def _private_folders(tmp_path, monkeypatch):
    """Scan crops and the server certificate go to this test's own folder, never
    into the backend directory."""
    monkeypatch.setenv("RXPHARMA_SCANS_DIR", str(tmp_path / "scans_in"))
    monkeypatch.setenv("RXPHARMA_MATS_DIR", str(tmp_path / "mats_in"))
    monkeypatch.setenv("RXPHARMA_RX_DIR", str(tmp_path / "prescriptions_in"))
    monkeypatch.setenv("RXPHARMA_TLS_DIR", str(tmp_path / "tls"))
    monkeypatch.setenv("RXPHARMA_MDNS", "0")
    # read in-process, so tests that stand in for the camera still apply; the reading
    # worker process has its own tests (test_reading_worker.py)
    monkeypatch.setenv("RXPHARMA_READER", "local")


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def container(db_url):
    return build_container(db_url)


@pytest.fixture
def client(db_url):
    return TestClient(create_app(db_url))


@pytest.fixture
def seeded(container):
    """Container with the M1 demo catalogue + saleable batches + a customer."""
    from rxpharma.contexts.inventory.seed import seed_demo

    seed_demo(container)
    return container
