"""Facet values and totals are projections of the same visible publication set."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, file, publish
from tests.test_maintenance import PLAN, elapse


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_facets_and_exact_audiences(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, other = organization(operator)
    author = add(owner, org)
    reader = add(owner, org)
    author_id = profile(author)["id"]
    root = create(owner, org, "branches", "Ingénierie")
    team = create(owner, org, "teams", "API", root)
    sibling = create(owner, org, "teams", "Réseau", root)
    assign(owner, org, author, [team], [root])
    assign(owner, org, owner, [sibling], role="owner")
    member = org + "/members/" + profile(reader)["id"]
    assert owner.put(
        member, json={"role": "member", "active": True, "teams": [team], "grants": {}}
    ).is_success
    folder_id = folder(author, org, "Permanence", team_id=team)
    title = "Procédure P1"
    body = "Rétablissement sous quinze minutes.".encode()
    common = publish(owner, org, "Commun", body)
    branch_doc = publish(author, org, title, body, branch_id=root)
    ident = publish(author, org, title, body, folder_id=folder_id, team_id=team)
    hidden = publish(owner, org, title, body, team_id=sibling)
    cross = publish(foreign, other, title, body)
    drain()
    docs = org + "/documents"
    path = docs + "/" + ident
    facets = org + "/library/facets"
    for client, doc, label in [(author, ident, "Support"), (owner, hidden, "Secret")]:
        assert client.put(
            org + "/library/tags", json={"document_ids": [doc], "add": [label]}
        ).is_success
    meta = author.get(path + "/access").raise_for_status().json()
    assert meta["audience_path"] == ["Atlas", "Ingénierie", "API"]
    assert meta["folder_path"] == ["Permanence"]
    assert meta["read_via"] == [team] and meta["write_via"] == "grant"
    assert meta["language"] is None
    language = {"revision": meta["revision"], "language": "fr"}
    assert reader.put(path + "/language", json=language).status_code == 403
    assert (
        author.put(
            path + "/language", json={**language, "language": "français"}
        ).status_code
        == 422
    )
    changed = author.put(path + "/language", json=language).raise_for_status().json()
    assert changed["revision"] > meta["revision"] and changed["language"] == "fr"
    assert author.put(path + "/language", json=language).status_code == 409
    assert author.put(
        path + "/maintenance",
        json={**PLAN, "revision": changed["revision"], "steward_id": author_id},
    ).is_success
    assert owner.get(docs + "/" + common + "/access").json()["write_via"] == "role"
    assert reader.get(docs + "/" + common + "/access").json()["read_via"] == []
    assert reader.get(docs + "/" + branch_doc + "/access").json()["read_via"] == [team]
    detail = reader.get(path + "/access").json()
    assert detail["write_via"] is None and detail["revision"] is None
    assert detail["author"]["id"] == detail["steward"]["id"] == author_id
    assert "email" not in str(detail)
    assert reader.get(path).json()["latest"]["passage_count"] is None
    assert reader.get(path + "/versions").json()[0]["reused_count"] is None
    assert author.get(path).json()["latest"]["passage_count"] == 1
    assert reader.get(docs + "/" + hidden + "/access").status_code == 404
    assert reader.get(docs + "/" + cross + "/access").status_code == 404
    assert foreign.get(path + "/access").status_code == 404
    roots = reader.get(org + "/folders?roots=true").json()["items"]
    branch_root = next(f["id"] for f in roots if f["branch_id"] == root)
    team_root = next(f["id"] for f in roots if f["team_id"] == team)
    for endpoint, extra in [(docs, {}), (facets, {"facet": "tag"})]:
        params = {"team_id": team, "audience_root_id": branch_root, **extra}
        assert reader.get(endpoint, params=params).status_code == 404
    for target in [
        str(uuid4()),
        folder_id,
        foreign.get(other + "/folders?roots=true").json()["items"][0]["id"],
    ]:
        assert reader.get(docs, params={"audience_root_id": target}).status_code == 404

    def matches(**params: str | int) -> set[str]:
        data = reader.get(docs, params=params).raise_for_status().json()
        assert len(data["items"]) == data["total"]
        return {row["id"] for row in data["items"]}

    assert matches(branch_id=root) == {branch_doc, ident}
    assert matches(branch_id=root, audience_root_id=branch_root) == {branch_doc}
    assert matches(query="procedure") == {branch_doc, ident}
    assert matches(query="retablissement minutes") == {common, branch_doc, ident}
    assert matches(title="retablissement") == set()
    assert matches(author_id=profile(owner)["id"]) == {common}
    assert matches(author_id=profile(foreign)["id"]) == set()
    assert matches(query="minutes", file_type="pdf") == set()
    today = author.get(path).json()["latest"]["created"][:10]
    filters = {
        "query": "quinze",
        "branch_id": root,
        "audience_root_id": team_root,
        "folder_id": folder_id,
        "tag": "support",
        "file_type": "txt",
        "author_id": author_id,
        "steward_id": author_id,
        "language": "fr",
        "date_from": today,
        "date_to": today,
        "state": "ready",
    }
    assert matches(**filters) == {ident}
    assert not matches(**(filters | {"language": "en"}))
    assert not matches(date_to="2000-12-01")
    assert (
        reader.get(
            docs, params={"date_from": "2026-03-01", "date_to": "2026-01-01"}
        ).status_code
        == 422
    )
    assert reader.get(docs, params={"file_type": "exe"}).status_code == 422
    assert author.get(docs, params={"due": True}).json()["total"] == 1
    assert reader.get(docs, params={"due": True}).json()["total"] == 0
    assert reader.get(docs, params={"limit": 1}).json()["total"] == 3
    for facet, expected in [
        ("tag", "support"),
        ("language", "fr"),
        ("author", author_id),
        ("steward", author_id),
    ]:
        choices = (
            reader.get(facets, params={**filters, "facet": facet})
            .raise_for_status()
            .json()
        )
        assert choices["total"] == 1
        assert (
            choices["items"][0]["value"] == expected
            and choices["items"][0]["count"] == 1
        )
        assert "email" not in str(choices)
    choices = reader.get(facets, params={"facet": "author", "limit": 1}).json()
    assert len(choices["items"]) == 1 and choices["total"] == 2
    assert reader.get(facets, params={"facet": "author", "offset": 2}).json() == {
        "items": [],
        "total": 2,
    }
    assert (
        reader.get(facets, params={"facet": "tag", "match": "Secret"}).json()["total"]
        == 0
    )
    assign(owner, org, author, [])
    assert reader.get(path + "/access").json()["author"] is None
    assert not matches(author_id=author_id) and not matches(steward_id=author_id)
    for facet in ("author", "steward"):
        assert not reader.get(
            facets, params={"facet": facet, "branch_id": root}
        ).json()["items"]
    assign(owner, org, reader, [])
    assert reader.get(path + "/access").status_code == 404
    assert (
        reader.get(
            facets, params={"facet": "language", "folder_id": folder_id}
        ).status_code
        == 404
    )
    assert not reader.get(facets, params={"facet": "tag"}).json()["items"]
    assert matches(query="retablissement") == {common}


def test_published_text_and_review_filters(operator: TestClient) -> None:
    owner, org = organization(operator)
    docs = org + "/documents"
    ident = publish(owner, org, "Guide", b"First edition")
    drain()
    path = docs + "/" + ident
    assert owner.post(path + "/versions", json=file(b"Private revision")).is_success

    def total(**criteria: str | bool) -> int:
        return int(owner.get(docs, params=criteria).raise_for_status().json()["total"])

    assert total(query="first") == 1 and total(query="private") == 0
    drain()
    assert total(query="first") == 0 and total(query="private") == 1
    assert owner.post(path + "/versions", json=file(b"%PDF-Invalid", "pdf")).is_success
    drain()
    assert total(query="private", attention=True) == 1
    assert total(query="private", file_type="txt") == 1
    listing = owner.get(docs, params={"file_type": "txt"}).raise_for_status().json()
    assert listing["items"][0]["latest"]["format"] == "pdf"
    edition = listing["published_editions"][ident]
    assert edition["format"] == "txt" and edition["number"] == 2
    assert edition["created"] == owner.get(path + "/versions").json()[1]["created"]
    assert total(file_type="pdf") == 0
    assert total(recent=True) == 1
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET updated=:date WHERE id=:id"),
            {"date": datetime.now(UTC) - timedelta(days=31), "id": ident},
        )
    assert total(recent=True) == 0 and total() == 1
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET language='invalid' WHERE id=:id"), {"id": ident}
        )
    elapse(ident)
    assert total(query="private") == 0
    assert owner.get(path + "/access").status_code == 404
