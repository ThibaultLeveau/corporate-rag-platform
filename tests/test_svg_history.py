"""An old XML or DITA reader could mistake a hidden SVG label for content."""

from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from tests import fixtures
from tests.test_access import organization
from tests.test_drawio import COMPACT
from tests.test_knowledge import drain, publish
from tests.test_svg import SVG


@pytest.fixture(
    params=[("0060_svg", SVG), ("0061_drawio", COMPACT)], ids=["svg", "drawio"]
)
def sample(request: pytest.FixtureRequest) -> tuple[str, bytes]:
    name, source = request.param
    assert isinstance(name, str) and isinstance(source, bytes)
    return name, source


def check(name: str) -> None:
    with engine.begin() as conn:
        import_module("migrations.versions." + name).recheck(conn)


@pytest.mark.parametrize("fmt", ["xml", "dita", "ditamap"])
def test_embedded_drawing_never_contributes_to_markup_or_titles(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    fmt: str,
    sample: tuple[str, bytes],
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    root = "map" if fmt == "ditamap" else "topic"
    safe = f"<{root}><title>Atlas</title><p>Guide</p></{root}>".encode()
    name, drawing = sample
    target = safe.replace(b"</title>", drawing + b"</title>")
    chunks = ingestion.extract(fmt, target)
    assert "SECRET" not in str(chunks) and "minutes" not in str(chunks)
    owner, org = organization(operator)
    valid = org + "/documents/" + publish(owner, org, "Clean", safe, fmt)
    affected = org + "/documents/" + publish(owner, org, "Flow", target, fmt)
    drain()
    retained = owner.get(valid + "/passages").raise_for_status().json()
    past = owner.get(affected + "/passages").raise_for_status().json()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE passages SET body='SECRET 888' WHERE document_id=:doc"),
            {"doc": affected.rsplit("/", 1)[1]},
        )
    check(name)
    assert owner.get(valid + "/passages").json() == retained and retained
    assert owner.get(affected + "/passages").json() == []
    assert owner.get(org + "/citations/" + past[0]["id"]).status_code == 404
    assert owner.get(affected).json()["latest"]["error"] == "document_review"
    owner.post(
        affected + "/versions/1/restore", json={"expected_latest": 1}
    ).raise_for_status()
    drain()
    proof = owner.get(affected + "/passages").json()
    assert proof and "SECRET" not in str(proof) and proof[0]["version"] == 2


@pytest.mark.parametrize("with_original", [True, False])
def test_review_prior_draft_or_sealed_xml_attachment(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    with_original: bool,
    sample: tuple[str, bytes],
) -> None:
    from tests.test_article_attachments import BINARY, reserve
    from tests.test_articles import start
    from tests.test_attachment_citations import publish as seal

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    name, drawing = sample
    data = b"<manual><p>Guide</p>" + drawing + b"</manual>"
    drafts = []
    for title in ("Publish", "Draft"):
        draft = start(owner, org, markdown="Policy", title=title)
        slot = reserve(owner, draft, data, "Atlas.XML", 1, with_original)
        owner.put(
            slot + "/file?revision=2", content=data, headers=BINARY
        ).raise_for_status()
        drain()
        assert owner.get(slot).json()["state"] == "ready"
        drafts.append((draft, slot))
    doc = seal(owner, drafts[0][0])
    drain()
    base = org + "/documents/" + doc
    assert owner.get(base + "/passages").json()
    check(name)
    assert owner.get(base + "/passages").json() == []
    assert (
        owner.post(
            base + "/versions/1/restore", json={"expected_latest": 1}
        ).status_code
        == 404
    )
    target = (
        owner.post(base + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    assert target["markdown"] == "Policy"
    state = "pending" if with_original else "failed"
    assert target["attachments"][0]["state"] == state
    assert owner.get(drafts[1][1]).json()["state"] == state
    assert (
        owner.post(drafts[1][0] + "/publish", json={"revision": 2}).status_code == 409
    )
    drain()
    if with_original:
        assert owner.get(drafts[1][1]).json()["state"] == "ready"
