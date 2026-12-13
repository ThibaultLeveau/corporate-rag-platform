"""Exercise roots in the same authorization pipeline as real folders."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation
from tests import fixtures
from tests.corpus import pdf
from tests.test_access import add, create, organization, profile
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_root_selection_and_ancestry(operator: TestClient) -> None:
    owner, org = organization(operator)
    outside, other = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Ingénierie")
    platform = create(owner, org, "branches", "Plateforme", branch)
    api = create(owner, org, "teams", "API", platform)
    hidden = create(owner, org, "teams", "API", branch)
    assign(owner, org, author, [api], [branch])
    assert owner.put(
        org + "/members/" + profile(reader)["id"],
        json={"role": "member", "active": True, "teams": [api], "grants": {}},
    ).is_success
    root_url = org + "/folders"
    listing = reader.get(root_url, params={"roots": True}).raise_for_status().json()
    assert listing["total"] == 4 and len(listing["items"]) == 4
    roots = listing["items"]
    assert all(f["root"] and not f["editable"] for f in roots)
    assert hidden not in str(roots)
    common = next(f["id"] for f in roots if not (f["team_id"] or f["branch_id"]))
    team = next(f["id"] for f in roots if f["team_id"] == api)
    engineering = next(f["id"] for f in roots if f["branch_id"] == branch)
    assert (
        reader.get(
            root_url, params={"branch_id": branch, "roots": True, "limit": 1}
        ).json()["total"]
        == 3
    )
    assert (
        reader.get(root_url, params={"team_id": api, "roots": True}).json()["total"]
        == 1
    )
    assert (
        reader.get(root_url, params={"parent_id": common, "team_id": api}).status_code
        == 404
    )
    assert (
        reader.get(root_url, params={"roots": True, "parent_id": team}).status_code
        == 422
    )
    assert reader.get(root_url + "/" + team).json()["audience_path"] == [
        "Atlas",
        "Ingénierie",
        "Plateforme",
        "API",
    ]
    assert outside.get(other + "/folders/" + team).status_code == 404
    for target in [
        str(uuid4()),
        outside.get(other + "/folders?roots=true").json()["items"][0]["id"],
    ]:
        assert reader.get(root_url + "/" + target).status_code == 404
        assert reader.get(root_url, params={"parent_id": target}).status_code == 404
    assert (
        owner.put(root_url + "/" + common, json={"name": "Renamed"}).status_code == 409
    )
    assert owner.delete(root_url + "/" + common).status_code == 409
    assert (
        owner.put(
            org + "/library/archive", json={"folder_id": common, "archived": True}
        ).status_code
        == 409
    )
    assert (
        author.post(
            org + "/library/moves/preview",
            json={
                "source": {"folder_id": team},
                "destination": {"team_id": api, "folder_id": None},
            },
        ).status_code
        == 409
    )
    assert (
        author.post(
            org + "/documents",
            json={
                "folder_id": engineering,
                "team_id": api,
                "title": "Outside",
                **file(b"Outside"),
            },
        ).status_code
        == 404
    )
    parent = folder(author, org, "Procédures", team_id=api)
    nested = folder(author, org, "Permanence", parent, team_id=api)
    sibling = folder(author, org, "Support", team, team_id=api)
    children = reader.get(root_url, params={"parent_id": team, "limit": 1}).json()
    assert children["total"] == 2
    assert children["items"][0]["id"] == parent and children["items"][0]["has_children"]
    assert (
        reader.get(
            root_url, params={"parent_id": team, "limit": 1, "offset": 1}
        ).json()["items"][0]["id"]
        == sibling
    )
    path = reader.get(root_url + "/" + nested).json()
    assert [f["id"] for f in path["trail"]] == [team, parent, nested]

    a = publish(owner, org, "A", b"Commun")
    b = publish(author, org, "B", b"Ingenierie", branch_id=branch)
    c = publish(author, org, "C", pdf(), "pdf", team_id=api, folder_id=nested)
    extra = publish(author, org, "Other", b"Incident P1 : 99 minutes.", team_id=api)
    drain()
    for target, recursive, expected in [
        (common, True, {a}),
        (engineering, True, {b}),
        (team, False, {extra}),
        (team, True, {c, extra}),
        (parent, True, {c}),
        (parent, False, set()),
    ]:
        page = reader.get(
            org + "/documents",
            params={"folder_id": target, "include_subfolders": recursive},
        ).json()
        assert {item["id"] for item in page["items"]} == expected and page[
            "total"
        ] == len(expected)
    assert (
        reader.get(org + "/documents", params={"common_only": True}).json()["total"]
        == 1
    )
    assert (
        reader.get(
            org + "/documents", params={"common_only": True, "branch_id": branch}
        ).status_code
        == 422
    )
    assert (
        reader.get(
            org + "/documents", params={"common_only": True, "folder_id": team}
        ).status_code
        == 404
    )
    query = {
        "folder_id": parent,
        "include_subfolders": True,
        "question": QUESTION,
        "team_id": api,
    }
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        answer = reader.post(org + "/answers", json=query).raise_for_status().json()
        assert (
            "99 minutes"
            not in json.loads(sent.call_args.args[-1])["passages"][0]["text"]
        )
        assert "99 minutes" not in sent.call_args.args[-1]
    turn = answer["turns"][0]
    assert "15 minutes" in turn["answer"]
    source = org + "/citations/" + turn["citations"][0]
    assert reader.get(source).json()["page"] == 2
    move = {
        "source": {"document_ids": [c]},
        "destination": {"folder_id": team, "team_id": api},
    }
    preview = (
        author.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    assert author.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert reader.get(source).json()["document_id"] == c
    assert reader.get(org + "/conversations/" + answer["id"]).status_code == 404
    with patch.object(generation, "complete") as refused:
        assert (
            reader.post(
                org + "/answers",
                json={
                    **query,
                    "conversation_id": answer["id"],
                    "question": "Répète le délai",
                },
            ).status_code
            == 404
        )
        refused.assert_not_called()
    assign(owner, org, reader, [])
    for target in (team, parent, nested, engineering):
        assert reader.get(root_url + "/" + target).status_code == 404
        assert (
            reader.post(
                org + "/search", json={"folder_id": target, "question": QUESTION}
            ).status_code
            == 404
        )
    assert reader.get(source).status_code == 404
    assert reader.get(root_url + "?roots=true").json()["total"] == 1


def test_common_transfer_rechecks_grant_and_preserves_every_source(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    api = create(owner, org, "teams", "API", create(owner, org, "branches", "Platform"))
    assign(owner, org, author, [api], common=True)
    root = next(
        n["id"]
        for n in author.get(org + "/folders?roots=true").json()["items"]
        if not n["team_id"] and not n["branch_id"]
    )
    parent = folder(author, org, "Procedures", team_id=api)
    child = folder(author, org, "Agents", parent, team_id=api)
    ids = [
        publish(author, org, "Guide", b"Team only", team_id=api, folder_id=node)
        for node in (parent, child)
    ]
    drain()
    move = {"source": {"folder_id": parent}, "destination": {"folder_id": root}}
    endpoint = org + "/library/moves"
    impact = author.post(endpoint + "/preview", json=move).raise_for_status().json()
    assert impact["documents"] == impact["folders"] == 2
    assert impact["changes_audience"] and impact["gained"] == 1
    assign(owner, org, author, [api])
    for _ in range(2):
        response = author.post(
            endpoint, json={**move, "confirmation": impact["confirmation"]}
        )
        assert response.status_code == 403
        assert owner.get(org + "/documents?common_only=true").json()["total"] == 0
        assert author.get(org + "/folders/" + child).json()["trail"][-2]["id"] == parent
        for ident, expected in zip(ids, (parent, child), strict=True):
            doc = org + "/documents/" + ident
            assert owner.get(doc).status_code == 404
            assert author.get(doc).json()["folder_id"] == expected
