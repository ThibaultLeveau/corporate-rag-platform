"""An accepted job has a private, version-stable resource for polling."""

import pytest
from fastapi.testclient import TestClient

from service import embeddings, probes
from service.main import app
from tests import fixtures
from tests.corpus import pdf
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_all_accepted_responses_advertise_tracking() -> None:
    tracked = set()
    for path, methods in app.openapi()["paths"].items():
        for verb, operation in methods.items():
            accepted = operation["responses"].get("202")
            if accepted:
                tracked.add((verb, path))
                headers = accepted["headers"]
                assert headers["Location"]["schema"] == {
                    "type": "string",
                    "format": "uri-reference",
                }
                assert headers["Retry-After"]["schema"]["type"] == "integer"
    assert len(tracked) >= 11


def test_diagnostics_follow_the_accepted_version(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, outside = organization(operator)
    reader = add(owner, org)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    created = author.post(
        org + "/documents", json={"title": "Support", **file(b"Version one.")}
    )
    assert created.status_code == 202
    path = org + "/documents/" + created.json()["id"]
    first = path + "/versions/1/diagnostic"
    assert (
        created.headers["Location"] == first and created.headers["Retry-After"] == "2"
    )
    assert author.get(first).json()["state"] == "pending"
    drain()
    assert author.get(first).json()["state"] == "ready"
    updated = author.post(path + "/versions", json=file(b"Version two."))
    assert updated.status_code == 202 and updated.headers["Retry-After"] == "2"
    second = updated.headers["Location"]
    assert second == path + "/versions/2/diagnostic"
    drain()
    restored = author.post(path + "/versions/1/restore", json={"expected_latest": 2})
    assert restored.status_code == 202 and restored.headers["Retry-After"] == "2"
    third = restored.headers["Location"]
    assert third == path + "/versions/3/diagnostic"
    drain()
    for number, url in enumerate([first, second, third], 1):
        info = author.get(url).raise_for_status()
        assert info.json()["number"] == number and info.json()["state"] == "ready"
        assert info.headers["Cache-Control"] == "private, no-store"
        assert reader.get(url).status_code == 404
        assert foreign.get(url.replace(org, outside)).status_code == 404
    assign(owner, org, author, [])
    assert author.get(third).status_code == 404
    assert owner.get(third).json()["state"] == "ready"
    owner.delete(path).raise_for_status()
    assert owner.get(first).status_code == 404


def test_retry_points_to_its_next_attempt(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Empty", pdf(None), "pdf")
    drain()
    path = org + "/documents/" + doc
    denied = owner.post(path + "/retry?expected_latest=2")
    assert denied.status_code == 409 and "Location" not in denied.headers
    accepted = owner.post(path + "/retry?expected_latest=1")
    assert accepted.status_code == 202 and accepted.headers["Retry-After"] == "2"
    url = accepted.headers["Location"]
    assert url == path + "/versions/1/diagnostic"
    drain()
    info = owner.get(url).raise_for_status().json()
    assert info["state"] == "failed" and info["runs"] == 2


def test_check_tracking_is_author_only_and_scope_bound(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    peer = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    for actor in (author, peer):
        assign(owner, org, actor, [team], common=True)
    doc = publish(author, org, "Handbook", b"P1: 15 minutes.", team_id=team)
    drain()
    passage = (
        author.get(org + "/documents/" + doc + "/passages")
        .raise_for_status()
        .json()[0]["id"]
    )
    checks = org + "/search-checks"
    payload = {"question": "P1", "passage_id": passage, "team_id": team}
    created = author.post(checks, json=payload)
    assert created.status_code == 202 and created.headers["Retry-After"] == "2"
    url = created.headers["Location"]
    assert url == checks + "/" + created.json()["id"]
    assert author.get(url).raise_for_status().json() == created.json()
    assert probes.process()
    hit = author.get(url).raise_for_status()
    assert hit.json()["state"] == "hit" and hit.json()["rank"] == 1
    assert hit.headers["Cache-Control"] == "private, no-store"
    for client in (owner, peer, operator):
        reply = client.get(url)
        assert reply.status_code == 404 and reply.json() == {"code": "not_found"}
    again = author.post(url + "/runs")
    assert again.status_code == 202 and again.headers["Location"] == url
    assert again.headers["Retry-After"] == "2"
    assign(owner, org, author, [], common=True)
    assert author.get(url).status_code == 404
    assert probes.process()
    assign(owner, org, author, [team], common=True)
    author.delete(url).raise_for_status()
    assert author.get(url).status_code == 404
