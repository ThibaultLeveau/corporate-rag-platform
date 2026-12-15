"""Both subtree spellings enforce one complete selection before any ranking."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, probes
from tests import fixtures
from tests.test_access import organization
from tests.test_folders import folder
from tests.test_knowledge import configured, drain, publish
from tests.test_tag_search import tag


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@pytest.mark.parametrize(
    "endpoint",
    ["/documents", "/library/facets?facet=tag", "/library/tags", "/ingestion"],
)
def test_lists_and_totals_use_the_requested_subtree(
    operator: TestClient, endpoint: str
) -> None:
    owner, org = organization(operator)
    parent = folder(owner, org, "Atlas")
    child = folder(owner, org, "Child", parent)
    first = publish(owner, org, "First", b"15 minutes", folder_id=parent)
    second = publish(owner, org, "Second", b"25 minutes", folder_id=child)
    outside = publish(owner, org, "Out of tree", b"95 minutes")
    drain()
    for doc, term in ((first, "parent"), (second, "child"), (outside, "other")):
        tag(owner, org, [doc], term)
    params = {"folder_id": parent}
    url, _, query = (org + endpoint).partition("?")
    if query:
        params["facet"] = "tag"
    assert owner.get(url, params=params).raise_for_status().json()["total"] == 1
    current = (
        owner.get(url, params={**params, "include_subfolders": "true"})
        .raise_for_status()
        .json()
    )
    assert current["total"] == 2
    for extra in [{}, {"include_subfolders": "true"}]:
        actual = (
            owner.get(url, params={**params, "recursive": "true", **extra})
            .raise_for_status()
            .json()
        )
        assert (
            actual["total"] == 2
            and len(actual["items"]) == 2
            and outside not in str(actual)
        )
    result = (
        owner.get(url, params={**params, "document_ids": second, "recursive": "true"})
        .raise_for_status()
        .json()
    )
    assert result["total"] == 1 and first not in str(result)
    for wrong in [outside, str(uuid4())]:
        assert (
            owner.get(
                url,
                params={**params, "document_ids": [second, wrong], "recursive": "true"},
            ).status_code
            == 404
        )
    for values in (
        {"recursive": "true"},
        {**params, "recursive": "yes", "include_subfolders": "0"},
        {**params, "recursive": "false", "include_subfolders": "true"},
        {**params, "recursive": "invalid"},
        {**params, "document_ids": ""},
        {**params, "recursive": ["false", "true"]},
        {**params, "include_subfolders": ["false", "true"]},
    ):
        result = owner.get(url, params=values)
        assert result.status_code == 422 and result.json() == {"code": "invalid"}


def test_check_preview_cannot_widen_a_folder_or_document_selection(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    parent = folder(owner, org, "Atlas")
    child = folder(owner, org, "Child", parent)
    doc = publish(owner, org, "Notice", b"Incident P1 15 minutes", folder_id=child)
    sibling = publish(owner, org, "Other", b"25 minutes", folder_id=child)
    outside = publish(owner, org, "Outside", b"95 minutes")
    drain()
    path = org + "/documents/" + doc + "/passages"
    expected = owner.get(path).raise_for_status().json()
    assert len(expected) == 1
    selected = {"folder_id": parent, "recursive": "true", "document_ids": doc}
    assert owner.get(path, params=selected).raise_for_status().json() == expected
    assert owner.get(path, params={**selected, "offset": "20"}).json() == []
    for denied in (
        {"folder_id": parent},
        {**selected, "document_ids": sibling},
        {**selected, "document_ids": [doc, outside]},
        {**selected, "document_ids": [doc, str(uuid4())]},
        {"team_id": str(uuid4())},
    ):
        result = owner.get(path, params=denied)
        assert result.status_code == 404 and result.json() == {"code": "not_found"}
    for invalid in (
        {**selected, "recursive": ["false", "true"]},
        {**selected, "include_subfolders": "false"},
        {**selected, "document_ids": ""},
    ):
        assert owner.get(path, params=invalid).status_code == 422


def test_recursive_selection_survives_checks_answers_and_history(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    other, external = organization(operator)
    configured(owner, org, "fixture")
    parent = folder(owner, org, "Operations")
    child = folder(owner, org, "Child", parent)
    leaf = folder(owner, org, "Leaf", child)
    doc = publish(
        owner,
        org,
        "Procedure",
        b'<topic id="t"><title>Time</title><body><p>P1: 15 minutes.</p></body></topic>',
        "dita",
        folder_id=leaf,
    )
    unrelated = publish(owner, org, "External", b"P1 P1 P1: 95 minutes.")
    foreign = publish(other, external, "Foreign", b"P1 P1 P1: 85 minutes.")
    drain()
    selection = {"folder_id": parent, "recursive": True, "document_ids": [doc]}
    query = {**selection, "question": "P1"}
    found = owner.post(org + "/search", json=query).raise_for_status().json()
    assert [p["document_id"] for p in found] == [doc]
    passage = found[0]["id"]
    link = org + "/citations/" + passage + "/references"
    assert owner.post(link, json=selection).raise_for_status().json() == {
        "items": [],
        "total": 0,
    }
    assert owner.post(link, json={**selection, "recursive": False}).status_code == 404
    checks = org + "/search-checks"
    check = (
        owner.post(checks, json={**query, "passage_id": passage})
        .raise_for_status()
        .json()
    )
    assert check["include_subfolders"] and "recursive" not in check
    assert probes.process()
    assert owner.get(checks).json()["items"][0]["rank"] == 1
    answers = org + "/answers"
    saved = owner.post(answers, json=query).raise_for_status().json()
    assert saved["include_subfolders"] and "recursive" not in saved
    assert saved["turns"][0]["citations"] == [passage]
    canonical = {**query, "include_subfolders": True, "conversation_id": saved["id"]}
    del canonical["recursive"]
    again = owner.post(answers, json=canonical).raise_for_status().json()
    assert len(again["turns"]) == 2
    history = org + "/conversations/" + saved["id"]
    assert owner.get(history).json()["document_ids"] == [doc]
    with (
        patch.object(embeddings, "encode") as embedded,
        patch.object(generation, "complete") as sent,
    ):
        for route in ["/search", "/answers", "/search-checks"]:
            extra = {"passage_id": passage} if route == "/search-checks" else {}
            blocked = {**query, **extra}
            invalid_cases: list[dict[str, object]] = [
                {"folder_id": None},
                {"document_ids": []},
                {"include_subfolders": False},
                {"recursive": None},
            ]
            for invalid in invalid_cases:
                response = owner.post(org + route, json={**blocked, **invalid})
                assert response.status_code == 422 and response.json() == {
                    "code": "invalid"
                }
            for inaccessible in [foreign, unrelated, str(uuid4())]:
                response = owner.post(
                    org + route, json={**blocked, "document_ids": [doc, inaccessible]}
                )
                assert response.status_code == 404 and response.json() == {
                    "code": "not_found"
                }
        assert (
            owner.post(
                answers,
                json={**query, "recursive": False, "conversation_id": saved["id"]},
            ).status_code
            == 404
        )
        embedded.assert_not_called()
        sent.assert_not_called()
    move = {"source": {"document_ids": [doc]}, "destination": {"folder_id": None}}
    proof = (
        owner.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    owner.post(
        org + "/library/moves", json={**move, "confirmation": proof["confirmation"]}
    ).raise_for_status()
    assert owner.post(org + "/search", json=query).status_code == 404
    preview = org + "/documents/" + doc + "/passages"
    assert owner.get(preview).is_success
    assert (
        owner.get(
            preview,
            params={"folder_id": parent, "document_ids": doc, "recursive": "true"},
        ).status_code
        == 404
    )
    assert owner.post(link, json=selection).status_code == 404
    assert owner.get(history).status_code == 404
    assert owner.get(checks).json()["total"] == 0
