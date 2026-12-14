"""An isolated short code needs an exact source even with close embeddings."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, evidence, generation, identity, probes, retrieval
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, publish
from tests.test_tag_search import tag


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@pytest.mark.parametrize(
    ("code", "question"), [("P1", "p1 ?"), ("P10", "P10"), ("AB2", "ab2!")]
)
def test_isolated_code_corpus(operator: TestClient, code: str, question: str) -> None:
    owner, org = organization(operator)
    parent = folder(owner, org, "Support")
    child = folder(owner, org, "Help desk", parent)
    docs = [
        publish(owner, org, "Guide", f"{code}: 15 minutes.".encode(), folder_id=child),
        publish(
            owner, org, f"Guide {code}", b"Response time: 20 minutes.", folder_id=child
        ),
        publish(
            owner,
            org,
            "Chapter",
            f"# {code}\n\nEscalade : 25 minutes.".encode(),
            "md",
            folder_id=child,
        ),
    ]
    many = "\n".join(
        f"# Neighbor {n}\n{code}0 X{code} {code}-old REF_{code} {code}.5 A/{code} : 90 minutes."
        for n in range(40)
    )
    neighbor = publish(owner, org, "Other", many.encode(), "md", folder_id=parent)
    outside = publish(owner, org, "Elsewhere", (f"{code} " * 30).encode())
    drain()
    found = []
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        for hybrid in (False, True):
            results = []
            for recursive in (False, True):
                query = Search(
                    question=question,
                    folder_id=UUID(parent),
                    include_subfolders=recursive,
                )
                results.append(
                    [
                        str(h.document_id)
                        for h in retrieval.search(db, rights, query, hybrid=hybrid)
                    ]
                )
            empty, hits = results
            recall = len(set(docs) & set(hits[:5])) / len(docs)
            print(
                "Short code", code, hybrid, "Recall@5", recall, "false hits", len(empty)
            )
            assert outside not in empty + hits
            found.append((recall, len(empty), hits.count(neighbor)))
    assert found == [(1.0, 0, 0)] * 2


def test_discovery_tag_alone_cannot_answer_or_leak_other_audiences(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Specialists", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team])
    protected = publish(author, org, "Hidden", b"P1 P1 P1 : 60 minutes.", team_id=team)
    other, another = organization(operator)
    foreign = publish(other, another, "Foreign", b"P1 P1 P1 : 120 minutes.")
    doc = publish(owner, org, "Telephone", b"Priority directory: 75 minutes.")
    near = publish(owner, org, "Incident", b"Urgent P10: 99 minutes.")
    drain()
    tag(owner, org, [doc], "P1")
    query = {"question": "P1"}
    results = owner.post(org + "/search", json=query).raise_for_status().json()
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        answer = owner.post(org + "/answers", json=query).raise_for_status().json()
        sent.assert_not_called()
        assert answer["turns"][0]["abstained"]
    assert [r["document_id"] for r in results] == [doc]
    for denied in [protected, foreign]:
        assert (
            owner.post(
                org + "/search", json={**query, "document_ids": [denied]}
            ).status_code
            == 404
        )
    assert (
        owner.post(org + "/search", json={**query, "document_ids": [near]}).json() == []
    )


def test_title_only_code_is_rechecked_before_returning_and_replaying_check(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    doc = publish(owner, org, "Assistance P1", b"Priority: 15 minutes.")
    drain()
    query = {"question": "p1?"}
    url = org + "/documents/" + doc
    passage = owner.get(url + "/passages").raise_for_status().json()[0]["id"]
    checks = org + "/search-checks"
    owner.post(checks, json={**query, "passage_id": passage}).raise_for_status()
    assert probes.process()
    assert owner.get(checks).json()["items"][0]["rank"] == 1

    def rename(*_: object) -> str:
        owner.put(url, json={"title": "Support"}).raise_for_status()
        return '{"claims":[{"source":1,"text":"15 minutes","quote":"15 minutes"}]}'

    with patch.object(generation, "complete", side_effect=rename) as change:
        result = owner.post(org + "/answers", json=query)
        assert probes.process()
        change.assert_called_once()
        assert result.status_code == 404
        assert json.loads(change.call_args.args[-1])["reference_matches"] == [["p1"]]
    assert owner.get(checks).json()["items"][0]["state"] == "miss"
    assert owner.get(org + "/conversations").json() == []


@pytest.mark.parametrize(
    "question",
    (
        "1",
        "24h",
        "2026Q1",
        "REF-4210",
        "Q1.5",
        "Ê2",
        "P1?",
        "a12",
        "P1 or P2",
        "Urgent",
    ),
)
def test_code_boundaries(question: str) -> None:
    assert bool(retrieval.short_code(question)) == (question in {"P1?", "a12"})


def test_confirmed_code_does_not_authorize_an_unrelated_value() -> None:
    body = "P1: 15 minutes.\n\nStandard: 30 minutes."
    for amount, valid in [("15 minutes", True), ("30 minutes", False)]:
        assert (
            evidence.supported(amount, amount, body, question="P1?", references=("p1",))
            is valid
        )


@pytest.mark.usefixtures("fixture_encoder")
def test_full_questions_and_synonyms_still_use_vectors(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Guide", b"Urgent : 15 minutes.")
    drain()
    for question in (
        "priority",
        "Incident P1",
        "Quel délai pour P1 ?",
        "P1 response time",
    ):
        hits = (
            owner.post(org + "/search", json={"question": question})
            .raise_for_status()
            .json()
        )
        assert [p["document_id"] for p in hits] == [doc]
