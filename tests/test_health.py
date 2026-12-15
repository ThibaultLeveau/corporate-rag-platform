import re
from pathlib import Path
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


def test_manual_private() -> None:
    client = TestClient(app)
    for path in [
        "/docs/technique",
        "/manual/fr.md",
        "/manual/en.md",
        "/docs/technique/fr.md",
    ]:
        assert client.get(path).status_code == 404
    assert "/docs/technique" not in client.get("/api/v1/openapi.json").text


def test_manual_sections(operator: TestClient) -> None:
    expected = re.findall(r"<!-- ([a-z-]+) -->", Path("manual/fr.md").read_text())
    assert "backup" in expected
    for lang in ("fr", "en"):
        page = operator.get("/docs/technique?lang=" + lang)
        assert page.status_code == 200 and "no-store" in page.headers["cache-control"]
        assert '<nav id="contents"' in page.text
        assert "&lt;!--" not in page.text
        assert re.findall(r'href="#([a-z-]+)"', page.text) == ["contents", *expected]
        assert re.findall(r'<h2 id="([a-z-]+)"', page.text) == expected
        assert page.text.count("<h2") == len(expected)
