"""Report reference occurrences without following or authorizing their targets."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, originals, parsers
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import start, submit
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_preview_only_counts_outgoing_occurrences_on_the_current_edition(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Library", branch)
    peer = create(owner, org, "teams", "Customer service", branch)
    assign(owner, org, author, [team, peer], common=True)
    root = folder(author, org, "Field support", team_id=team)
    child = folder(author, org, "Escalation", root, team_id=team)
    target = publish(author, org, "Confidential", b"Restricted details", team_id=peer)
    drain()
    ref = (
        author.get(org + "/documents/" + target + "/article-link")
        .raise_for_status()
        .json()
    )
    token = ref["reference"]
    link = ref["markdown"]
    unknown = str(uuid4())
    ghost = f"[↗](internal/{unknown})"
    source = f"## On-call {link}\n\nSee {link} or {ghost}. [Help](https://example.org)\n\n`{link}`\n\n```md\n{link}\n```\n\n| Id | Link |\n|---|---|\n| 2 | Ref {link} |"
    doc = submit(author, start(author, org, folder_id=child, team_id=team), source)
    drain()
    path = org + "/documents/" + doc
    incoming = author.get(path + "/article-link").raise_for_status().json()["reference"]
    route = org + "/library/moves"
    move = {
        "intent": "transfer",
        "source": {"folder_id": root},
        "destination": {"folder_id": None},
    }

    def count(expected: int) -> str:
        with (
            patch.object(parsers, "run") as parse,
            patch.object(originals, "read") as read,
        ):
            preview = author.post(route + "/preview", json=move).raise_for_status()
            parse.assert_not_called()
            read.assert_not_called()
        for word in (
            target,
            token,
            unknown,
            "Confidential",
            "Restricted details",
            incoming,
        ):
            assert word not in preview.text
        assert preview.json()["outgoing_links"] == expected
        return str(preview.json()["confirmation"])

    first = count(4)
    assert reader.post(route + "/preview", json=move).status_code == 404
    assert author.get(org + "/article-links/" + token).is_success
    assign(owner, org, author, [team], common=True)
    assert author.get(org + "/article-links/" + token).status_code == 404
    count(4)
    edit = (
        author.post(path + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    url = org + "/article-drafts/" + edit["id"]
    author.put(
        url, json={"title": "Support", "markdown": "Only " + link, "revision": 1}
    ).raise_for_status()
    count(4)
    author.post(url + "/publish", json={"revision": 2}).raise_for_status()
    assert author.post(route, json={**move, "confirmation": first}).status_code == 409
    drain()
    count(1)
    author.post(
        path + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    proof = count(4)
    request = {**move, "confirmation": proof}
    headers = {"Idempotency-Key": str(uuid4())}
    result = author.post(route, json=request, headers=headers).raise_for_status().json()
    assert result["outgoing_links"] == 4 and result["folders"] == 2
    assert author.post(route, json=request, headers=headers).json() == result
    assert reader.get(path + "/versions/1/article").status_code == 404
    assert (
        reader.get(path + "/versions/3/article").raise_for_status().json()["markdown"]
        == source
    )
    assert reader.get(org + "/article-links/" + incoming).is_success
    for private in [token, unknown]:
        assert reader.get(org + "/article-links/" + private).status_code == 404
    assign(owner, org, reader, [peer])
    assert reader.get(org + "/article-links/" + token).is_success
    assert reader.get(org + "/article-links/" + unknown).status_code == 404


def test_relocation_signature_binds_the_reference_summary(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = submit(owner, start(owner, org), f"Audit [↗](internal/{uuid4()})")
    drain()
    folder_id = folder(owner, org, "Desk")
    move = {
        "intent": "relocate",
        "source": {"document_ids": [doc]},
        "destination": {"folder_id": folder_id},
    }
    route = org + "/library/moves"
    preview = owner.post(route + "/preview", json=move).raise_for_status().json()
    assert preview["outgoing_links"] == 1 and not preview["changes_audience"]
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE versions SET outgoing_links=2 WHERE document_id=:doc"),
            {"doc": doc},
        )
    response = owner.post(route, json={**move, "confirmation": preview["confirmation"]})
    assert response.status_code == 409 and response.json() == {
        "code": "preview_required"
    }
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE versions SET outgoing_links=1 WHERE document_id=:doc"),
            {"doc": doc},
        )
    proof = owner.post(route + "/preview", json=move).raise_for_status().json()
    assert (
        owner.post(route, json={**move, "confirmation": proof["confirmation"]}).json()
        == proof
    )
