"""Exercise query planning on the same authorized PostgreSQL selection."""

import json
import os
import time
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, retrieval
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import organization
from tests.test_bilingual_cells import table
from tests.test_folders import folder
from tests.test_knowledge import drain, publish
from tests.test_providers import INDEX
from tests.test_reference_search import timing
from tests.test_tag_search import tag
from tests.test_word_sources import document


@pytest.mark.parametrize("dedicated", [False, True])
def test_selection_and_profile_share_one_snapshot(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, dedicated: bool
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    if dedicated:
        owner.put(
            org + "/providers/embedding", json={"provider": "OpenAI", "key": "fixture"}
        ).raise_for_status()
        owner.put(org + "/embeddings", json=INDEX).raise_for_status()
    doc = publish(owner, org, "Handbook", b"Incident P1 : 15 minutes.")
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        calls = 0

        def count(*args: object) -> None:
            nonlocal calls
            calls += 1

        event.listen(db.connection(), "before_cursor_execute", count)
        hits = retrieval.search(db, rights, Search(question="P1"), hybrid=False)
        assert [str(hit.document_id) for hit in hits] == [doc]
        # One snapshot of the configuration and visible profiles, one ranking.
        assert calls == 2


def test_ranking_workload(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    root = folder(owner, org, "Operations")
    source = "\n\n".join(
        f"# Procedure {n}\n\nEscalation step {n}, verify contacts and record the time."
        for n in range(120)
    )
    manual = publish(owner, org, "Internal", source.encode(), "md", folder_id=root)
    prices = publish(
        owner, org, "Services", table("Delay", "15 minutes"), "csv", folder_id=root
    )
    guide = publish(owner, org, "Atlas", document("md"), "md", folder_id=root)
    publish(owner, org, "Outside", document("md"), "md")
    drain()
    tag(owner, org, [guide], "urgent")
    requests = (
        "urgent",
        "contacts",
        "Incident P1",
        "Quel délai pour un incident P1 ?",
        "P1",
        "Support France",
        "INC-0427",
        "PDK_3.4",
        "VDD_IO",
        "de la",
    )
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        total = db.scalar(
            text(
                """SELECT count(*) FROM documents d JOIN passages p ON
            (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)
            WHERE d.folder_id=:folder AND d.org_id=:org"""
            ),
            {"folder": root, "org": rights.org},
        )
        assert total == 120 + 126 + 16
        for hybrid in (False, True):
            samples = []
            initial: list[list[UUID]] = []
            rounds = 6 if os.getenv("MEASURE_REFERENCE") == "1" else 2
            for turn in range(rounds):
                for i, question in enumerate(requests):
                    query = Search(question=question, folder_id=UUID(root))
                    start = time.perf_counter()
                    hits = retrieval.search(db, rights, query, hybrid=hybrid)
                    elapsed = 1000 * (time.perf_counter() - start)
                    assert {str(p.document_id) for p in hits} <= {manual, prices, guide}
                    if question == "urgent":
                        assert guide in {str(p.document_id) for p in hits[:5]}
                    if question == "Support France":
                        assert "Support P1 sous 15 minutes." in {
                            p.body for p in hits[:5]
                        }
                    if question == "Quel délai pour un incident P1 ?":
                        assert (
                            str(hits[0].document_id) == prices
                            and "15 minutes" in hits[0].body
                        )
                    if question in ("INC-0427", "PDK_3.4", "VDD_IO"):
                        assert (
                            str(hits[0].document_id) == guide
                            and question in hits[0].body
                        )
                    ids = [p.id for p in hits]
                    if turn:
                        samples.append(elapsed)
                        assert ids == initial[i]
                    else:
                        initial.append(ids)
                        # No ranking change, including ties on repeated terms.
                        with patch.object(
                            retrieval, "needs_structure", return_value=True
                        ):
                            full = retrieval.search(db, rights, query, hybrid=hybrid)
                        assert hits == full
            print(json.dumps({"hybrid": hybrid, "passages": total, **timing(samples)}))


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("P1", False),
        ("What is P1?", False),
        ("de la", False),
        ("identifier", False),
        ("INC-0427", True),
        ("délai", True),
        ("VDD_IO", True),
        ("P1 delay", True),
    ],
)
def test_simple_plan_has_one_lexeme_at_most(question: str, expected: bool) -> None:
    assert (
        retrieval.needs_structure(retrieval.query_terms(question)["terms"]) is expected
    )


@pytest.mark.parametrize(
    ("question", "parts"),
    [
        (
            "Quel est le délai de réponse critique et quand faut-il prévenir le responsable ?",
            2,
        ),
        (
            "What is the response time for urgent tickets and when must the supervisor be notified?",
            2,
        ),
        (
            "Quand termine le dernier car de nuit et, dans ce cas, combien de temps reste-t-il pour le retour ?",
            2,
        ),
        (
            "Quand commence la permanence à Rennes et à partir de quel moment faut-il appeler le responsable ?",
            2,
        ),
        ("Compare les équipes du nord et du sud.", 1),
        ("When and where?", 1),
    ],
)
def test_independent_queries(question: str, parts: int) -> None:
    assert len(retrieval.probes(question)) == parts


def test_separate_requests_keep_selected_documents_and_reference_gate(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_knowledge import configured

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    selected = publish(
        owner, org, "Support", b"Ticket INC-4242: response in 15 minutes."
    )
    policy = publish(owner, org, "Escalation", b"Escalation goes to the supervisor.")
    publish(owner, org, "Hidden", b"Escalation INC-8888: hidden text.")
    drain()
    question = "What is the response time on INC-4242 and who receives the escalation notification?"
    scope = {"question": question, "document_ids": [selected, policy]}
    assert len(retrieval.probes(question)) == 2
    hits = owner.post(org + "/search", json=scope).raise_for_status().json()
    assert {x["document_id"] for x in hits} == {selected, policy}
    with patch.object(generation, "complete", return_value='{"claims":[]}') as sent:
        response = owner.post(org + "/answers", json=scope).raise_for_status().json()
        assert response["turns"][0]["abstained"]
        prompt = json.loads(sent.call_args.args[-1])
        assert len(prompt["passages"]) == 2 and "hidden" not in str(prompt)
        sent.reset_mock()
        missing = scope | {"question": question.replace("4242", "8888")}
        assert owner.post(org + "/answers", json=missing).json()["turns"][0][
            "abstained"
        ]
        sent.assert_not_called()


def test_implicit_constraints_remain_part_of_the_request() -> None:
    q = "La tournée de livraison du secteur côtier dessert les commerces le samedi. Peut-on promettre une arrivée avant la fermeture du quai de réception ?"
    assert retrieval.probes(q) == [q]
    parts = retrieval.context_probes(q)
    assert len(parts) == 2 and " ".join(parts) == q
    assert "tournée" in parts[0] and "fermeture" in parts[1]
    assert not retrieval.context_probes("How long is the drive?")


def test_short_but_distinct_constraints_are_also_searched() -> None:
    for q in (
        "Après la tournée de Nantes, pourra-t-on encore livrer le matériel en respectant les horaires de réception du dépôt régional ?",
        "Can the driver finish the entire delivery route in the suburbs and reach the depot in time before the night shift?",
    ):
        parts = retrieval.context_probes(q)
        assert len(parts) == 2 and " ".join(parts) == q
    assert not retrieval.context_probes(
        "Le centre de distribution de la côte accueille normalement les transporteurs à la fin de la tournée matinale, et alors ?"
    )


def test_implicit_decision_uses_each_required_reference_and_keeps_scope(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_knowledge import configured

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    first = publish(owner, org, "INC-4252", b"Outbound travel takes 37 minutes.")
    second = publish(owner, org, "POL-4154", b"Access closes at noon.")
    publish(owner, org, "POL-8888", b"Access closes at midnight.")
    drain()
    question = (
        "En tenant compte du temps de trajet indiqué pour INC-4252, "
        "peut-on encore arriver à temps avant la fermeture prévue par POL-4154 ?"
    )
    scope = {"question": question, "document_ids": [first, second]}
    with (
        patch.object(embeddings, "encode", wraps=embeddings.encode) as encode,
        patch.object(
            generation, "complete", return_value='{"answer":"","sources":[]}'
        ) as sent,
    ):
        response = owner.post(org + "/answers", json=scope).raise_for_status().json()
        assert response["turns"][0]["abstained"]
        assert sum(len(call.args[3]) for call in encode.call_args_list) == 3
        prompt = json.loads(sent.call_args.args[-1])
        assert len(prompt["passages"]) == 2 and "midnight" not in str(prompt)
        sent.reset_mock()
        denied = scope | {"question": question.replace("4154", "8888")}
        assert owner.post(org + "/answers", json=denied).json()["turns"][0]["abstained"]
        sent.assert_not_called()
