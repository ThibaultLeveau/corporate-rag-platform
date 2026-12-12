"""An explicit document scope may narrow an audience, never widen it."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from service import embeddings, generation, ingestion
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_select_before_ranking_and_generation(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    # Each competitor is more attractive to both ranking arms than the target.
    # More than each arm's LIMIT ensures filtering the final results would fail.
    distractors = "\n".join(
        f"# Other {n}\nP1 P1 P1 P1 P1 : 99 minutes. OTHER" for n in range(40)
    )
    competitor = publish(
        owner, org, "Competing publication", distractors.encode(), "md"
    )
    chosen = publish(owner, org, "Selected", b"P1 escalade : 15 minutes.")
    extra = publish(owner, org, "Agreement", b"Contrat fournisseur")
    drain()
    initial = owner.post(org + "/search", json={"question": "P1"})
    assert initial.is_success
    general = initial.json()
    assert len(general) == 8 and {item["document_id"] for item in general} == {
        competitor
    }
    query = {"question": "P1", "document_ids": [chosen, extra]}
    restricted = owner.post(org + "/search", json=query)
    assert restricted.is_success
    hits = restricted.json()
    assert [item["document_id"] for item in hits] == [chosen]
    recall = [
        float(any(item["document_id"] == chosen for item in ranking[:5]))
        for ranking in (general, hits)
    ]
    print("Selected-source Recall@5 unfiltered / filtered", *recall)
    assert recall == [0.0, 1.0]
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = owner.post(org + "/answers", json=query)
        assert response.is_success
        answer = response.json()
        prompt = json.loads(sent.call_args.args[-1])
        assert prompt["passages"] == [
            {"source": 1, "text": "P1 escalade : 15 minutes."}
        ]
        assert "15 minutes" in answer["turns"][0]["answer"]
        assert "OTHER" not in response.text
    conversation = org + "/conversations/" + answer["id"]
    assert owner.get(conversation).json()["document_ids"] == sorted([chosen, extra])
    assert owner.get(org + "/conversations").json()[0]["document_ids"] == sorted(
        [chosen, extra]
    )
    follow = {"conversation_id": answer["id"], "question": QUESTION}
    with (
        patch.object(embeddings, "encode") as embedded,
        patch.object(generation, "complete") as sent,
    ):
        for changed in [
            {},
            {"document_ids": [chosen]},
            {"document_ids": [chosen, extra, competitor]},
        ]:
            assert (
                owner.post(org + "/answers", json={**follow, **changed}).status_code
                == 404
            )
        embedded.assert_not_called()
        sent.assert_not_called()
    same = owner.post(
        org + "/answers", json={**follow, "document_ids": [extra, chosen]}
    )
    assert len(same.json()["turns"]) == 2
    # Even an unranked, uncited part of the selection cannot disappear silently.
    assert owner.delete(org + "/documents/" + extra).is_success
    assert owner.get(conversation).status_code == 404
    assert not owner.get(org + "/conversations").json()
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM conversations WHERE id=:id"), {"id": answer["id"]}
        )
    assert ingestion.purge()


def test_selection_rejects_mixed_scopes_before_inference(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, foreign_org = organization(operator, "Orion")
    configured(owner, org, "fixture")
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    sibling = create(owner, org, "teams", "Network", root)
    lea = add(owner, org)
    assign(owner, org, lea, [api])
    assign(owner, org, owner, [sibling], role="owner")
    allowed = publish(lea, org, "Allowed", b"P1 : 15 minutes.", team_id=api)
    hidden = publish(owner, org, "Hidden", b"P1 : 99 minutes.", team_id=sibling)
    common = publish(owner, org, "Common", b"P1 : 42 minutes.")
    foreign = publish(other, foreign_org, "Foreign", b"P1 : 92 minutes.")
    failed = publish(lea, org, "Failed", b"    ", team_id=api)
    drain()
    pending = publish(lea, org, "Pending", b"P1 : 20 minutes.", team_id=api)
    with (
        patch.object(embeddings, "encode") as embedded,
        patch.object(generation, "complete") as sent,
    ):
        for ids, status in [
            ([], 422),
            ([allowed, allowed], 422),
            ([str(uuid4()) for _ in range(51)], 422),
            *[
                ([allowed, d], 404)
                for d in (str(uuid4()), hidden, common, foreign, failed, pending)
            ],
        ]:
            for endpoint in ["/search", "/answers"]:
                result = lea.post(
                    org + endpoint,
                    json={"question": QUESTION, "team_id": api, "document_ids": ids},
                )
                assert result.status_code == status
                if status == 404:
                    assert result.json() == {"code": "not_found"}
            listing = (
                lea.get(
                    org + "/documents", params={"team_id": api, "document_ids": ids}
                )
                if ids
                else None
            )
            if listing is not None:
                assert listing.status_code == status
        embedded.assert_not_called()
        sent.assert_not_called()
    query = {"branch_id": root, "document_ids": [allowed], "question": QUESTION}
    assert lea.post(org + "/search", json=query).json()[0]["document_id"] == allowed
    published = lea.get(
        org + "/documents", params={"branch_id": root, "published_only": True}
    ).json()
    assert published["total"] == 1 and published["items"][0]["id"] == allowed
    assert lea.post(
        org + "/documents/" + allowed + "/versions", json=file(b"   ")
    ).is_success
    drain()
    # A failed replacement leaves its previous publication selectable.
    selected = lea.get(
        org + "/documents", params={"branch_id": root, "document_ids": [allowed]}
    ).json()
    assert selected["total"] == 1 and selected["items"][0]["published"] == 1
    assert lea.post(org + "/search", json=query).json()[0]["version"] == 1


def test_selection_revocation_and_abstention(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    lea = add(owner, org)
    team = create(
        owner, org, "teams", "Network", create(owner, org, "branches", "Engineering")
    )
    assign(owner, org, lea, [team])
    first = publish(owner, org, "Common", b"P1 : 15 minutes.")
    second = publish(lea, org, "Private", b"Contrat fournisseur", team_id=team)
    drain()
    query = {"document_ids": [first, second], "question": "Qui est sur Mars ?"}
    abstention = lea.post(org + "/answers", json=query).json()
    assert abstention["turns"][0]["abstained"]
    assert len(lea.get(org + "/conversations").json()) == 1

    def revoke(*args: object) -> str:
        assign(owner, org, lea, [])
        return '{"claims":[{"text":"15 minutes","source":1,"quote":"15 minutes"}]}'

    with patch.object(generation, "complete", revoke):
        denied = lea.post(org + "/answers", json={**query, "question": QUESTION})
        assert denied.status_code == 404
        assert "15 minutes" not in denied.text
    assert lea.get(org + "/conversations").json() == []
    assert lea.get(org + "/conversations/" + abstention["id"]).status_code == 404
    with patch.object(embeddings, "encode") as embedded:
        assert lea.post(org + "/answers", json=query).status_code == 404
        embedded.assert_not_called()
    assert lea.get(org + "/documents/" + first).is_success


def test_selection_links_and_filtered_pagination(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator, "Outside")
    configured(owner, org, "fixture")
    ids = [publish(owner, org, title, b"P1 : 15 minutes.") for title in ("Red", "Blue")]
    publish(owner, org, "Excluded", b"P1 : 99 minutes.")
    foreign = publish(other, outside, "Foreign", b"P1 : 99 minutes.")
    drain()
    options: dict[str, list[str] | int] = {"document_ids": ids, "limit": 1}
    found = set()
    for offset in range(2):
        page = owner.get(
            org + "/documents", params={**options, "offset": offset}
        ).json()
        assert page["total"] == 2
        (row,) = page["items"]
        found.add(row["id"])
    assert found == set(ids)
    assert (
        owner.get(org + "/documents", params={**options, "title": "Red"}).json()[
            "total"
        ]
        == 1
    )
    result = owner.post(
        org + "/answers", json={"document_ids": ids, "question": QUESTION}
    )
    assert result.is_success
    chat_id = result.json()["id"]
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO conversation_documents(org_id,conversation_id,document_id)
                             SELECT org_id,id,:doc FROM conversations WHERE id=:chat"""),
            {"chat": chat_id, "doc": foreign},
        )
    # Simulate incomplete restoration in the disposable database. Losing one
    # selection link must never turn this chat into a wider scope.
    with engine.begin() as conn:
        conn.execute(
            text("""DELETE FROM conversation_documents
                    WHERE conversation_id=:chat AND document_id=:doc"""),
            {"chat": chat_id, "doc": ids[0]},
        )
    assert owner.get(org + "/conversations/" + chat_id).status_code == 404
    assert not owner.get(org + "/conversations").json()
    assert (
        owner.post(
            org + "/answers",
            json={
                "question": QUESTION,
                "conversation_id": chat_id,
                "document_ids": [ids[1]],
            },
        ).status_code
        == 404
    )
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM conversations WHERE id=:chat"), {"chat": chat_id}
        )
    last = owner.post(
        org + "/answers",
        json={"document_ids": [ids[0]], "question": "Qui est sur Mars ?"},
    )
    assert last.is_success and last.json()["turns"][0]["abstained"]
    assert owner.delete(org + "/documents/" + ids[0]).is_success
    assert owner.get(org + "/conversations/" + last.json()["id"]).status_code == 404
    assert ingestion.purge()
