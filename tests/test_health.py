from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from service.main import app


def test_database_ready() -> None:
    result = TestClient(app).get("/api/v1/health")
    assert result.status_code == 200
    assert result.json() == {"status": "ok"}


def test_incident_is_redacted() -> None:
    with patch(
        "sqlalchemy.orm.Session.scalar", side_effect=SQLAlchemyError("internal detail")
    ):
        result = TestClient(app).get("/api/v1/health")
    assert result.status_code == 503
    assert result.json() == {"status": "unavailable"}


def test_manual_offline() -> None:
    client = TestClient(app)
    assert client.get("/docs/technique").status_code == 404
    assert "/docs/technique" not in client.get("/api/v1/openapi.json").text
