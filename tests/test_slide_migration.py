"""Pre-fix ODP extracts cannot survive in history, sealed articles or private previews."""

from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation
from service.db import engine
from tests import fixtures
from tests.test_access import organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import attach, publish
from tests.test_knowledge import configured, drain
from tests.test_knowledge import publish as upload
from tests.test_presentations import FR, deck


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def withdraw() -> None:
    sql: object = import_module("migrations.versions.0052_visible_slides").WITHDRAW
    assert isinstance(sql, str)
    with engine.begin() as conn:
        conn.execute(text(sql))


@pytest.mark.parametrize("fmt", ["odp", "pptx"])
def test_restore_from_bytes_cannot_restore_old_evidence(
    operator: TestClient, fmt: str
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "prices")
    doc = upload(owner, org, "Rates", deck(fmt), fmt)
    drain()
    base = org + "/documents/" + doc
    version = base + "/versions/1"
    answer = (
        owner.post(org + "/answers", json={"question": FR}).raise_for_status().json()
    )
    citation = org + "/citations/" + answer["turns"][0]["citations"][0]
    assert owner.get(citation + "/row").is_success
    assert owner.get(version + "/blocks").is_success
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE passages SET body='MASKED-OLD' WHERE document_id=:doc"),
            {"doc": doc},
        )
    withdraw()
    for path in [
        citation,
        citation + "/row",
        version + "/file?original=true",
        version + "/blocks",
        org + "/conversations/" + answer["id"],
    ]:
        assert owner.get(path).status_code == 404, path
    assert owner.get(base + "/passages").raise_for_status().json() == []
    assert owner.get(org + "/conversations").json() == []
    assert owner.post(org + "/search", json={"question": "MASKED-OLD"}).json() == []
    status = owner.get(base).json()
    assert (
        not status["published"] and status["latest"]["error"] == "presentation_review"
    )
    assert not status["latest"]["retryable"]
    owner.post(version + "/restore", json={"expected_latest": 1}).raise_for_status()
    drain()
    assert owner.get(base).json()["published"] == 2
    new = owner.get(base + "/passages").raise_for_status().json()
    assert "MASKED" not in str(new) and "149 € HT" in str(new)
    assert owner.get(citation).status_code == 404
    assert owner.get(org + "/conversations").json() == []


@pytest.mark.parametrize("downloadable", [True, False])
def test_withdraw_sealed_and_unsealed_slides(
    operator: TestClient, downloadable: bool
) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="Policy")
    data = deck("odp")
    attachment = attach(owner, path, data, "Atlas.ODP")
    doc = publish(owner, path)
    drain()
    base = org + "/documents/" + doc
    endpoint = (
        org
        + "/article-attachments/"
        + attachment
        + "?document_id="
        + doc
        + "&version=1"
    )
    assert owner.get(endpoint).is_success
    other = start(owner, org, markdown="Rates", title="Not published")
    draft = reserve(owner, other, data, "Atlas.odp", 1, downloadable)
    owner.put(
        draft + "/file?revision=2", content=data, headers=BINARY
    ).raise_for_status()
    drain()
    assert owner.get(draft).json()["state"] == "ready"
    withdraw()
    assert owner.get(endpoint).status_code == 404
    assert owner.get(base + "/passages").raise_for_status().json() == []
    assert (
        owner.post(
            base + "/versions/1/restore", json={"expected_latest": 1}
        ).status_code
        == 404
    )
    edit = (
        owner.post(base + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    assert "Policy" in edit["markdown"]
    assert edit["attachments"][0]["error"] == "presentation_review"
    assert owner.get(draft).json()["state"] == ("pending" if downloadable else "failed")
    assert owner.post(other + "/publish", json={"revision": 2}).status_code == 409
    if not downloadable:
        owner.put(
            draft + "/file?revision=2", content=data, headers=BINARY
        ).raise_for_status()
    drain()
    assert owner.get(draft).json()["state"] == "ready"
