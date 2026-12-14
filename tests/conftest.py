import os

import pytest
from fastapi.testclient import TestClient

from service.bootstrap import bootstrap
from tests.test_access import email, signed


@pytest.fixture
def fixture_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    # Exact byte budgets and zero vector overlap are properties of the
    # deterministic encoder. Keep these controls even in a MiniLM run.
    monkeypatch.setenv("EMBEDDING_MODEL", "fixture")


@pytest.fixture(scope="session")
def operator() -> TestClient:
    assert (
        os.environ["DB_PORT"] in ("55483", "55484")
        and os.environ["DB_HOST"] == "127.0.0.1"
    )
    password = os.environ["TEST_PASSWORD"]
    bootstrap("operator@example.com", "Operator", password)
    with pytest.raises(SystemExit):
        bootstrap(email(), "Second", password)
    return signed("/session", email="operator@example.com", password=password)
