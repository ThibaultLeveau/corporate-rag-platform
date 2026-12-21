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

from service import embeddings, generation, identity, retrieval, windows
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


@pytest.mark.parametrize(
    ("scenario", "constraint"),
    [
        (
            "Si le chantier du pont reporte la livraison des pompes de secours,",
            "faut-il aussi prévenir le gardien dès que le bassin atteint sa limite ?",
        ),
        (
            "If the work on the bridge delays the delivery of the spare pumps,",
            "should we raise the alarm at more than 300 litres in the lower basin?",
        ),
        (
            "Le centre a suspendu les inscriptions entre 10 h 30 et 14 h 15.",
            "Faut-il réimprimer les badges déjà distribués ?",
        ),
        (
            "The main office stopped taking bookings between 10:30 and 14:15.",
            "Should all visitors request replacement passes?",
        ),
    ],
)
def test_context_keeps_conditions_and_intervals_intact(
    scenario: str, constraint: str
) -> None:
    question = f"{scenario} {constraint}"
    assert retrieval.context_probes(question) == [scenario, constraint]
    assert retrieval.mission_probe(question, constraint) == constraint
    assert retrieval.mission_probe(question, scenario) == scenario


@pytest.mark.parametrize(
    ("question", "constraint"),
    [
        (
            (
                "Avec une navette de nuit au terminal maritime de Lorient pour la "
                "rotation hivernale, peut-on respecter la fermeture du guichet ?"
            ),
            "La fermeture du guichet intervient à midi.",
        ),
        (
            (
                "Given the winter rotation of the night shuttle at the Lorient "
                "maritime terminal, can we meet the counter closing time?"
            ),
            "The counter closing time is noon.",
        ),
    ],
)
def test_implicit_constraint_survives_repeated_subject_in_top_five(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    constraint: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    topic, condition = question.split(", ")
    repeated = "\n\n".join(f"## {i}\n\n{topic}." for i in range(12))
    first = publish(owner, org, "Schedule", repeated.encode(), "md")
    second = publish(owner, org, "Hours", constraint.encode())
    publish(owner, org, "Unselected", (topic + " " + condition).encode())
    drain()
    scope = {"question": question, "document_ids": [first, second]}
    hits = owner.post(org + "/search", json=scope).raise_for_status().json()
    assert {p["document_id"] for p in hits[:5]} == {first, second}
    assert len(hits) == len({p["id"] for p in hits}) == 8
    assert all(p["document_id"] in (first, second) for p in hits)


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


@pytest.mark.parametrize(
    ("question", "answer", "theme"),
    [
        (
            "Pendant les vacances quel atelier regroupe les retours du secteur violet ?",
            "Le petit atelier regroupe les retours du secteur violet.",
            "Holiday",
        ),
        (
            "During the holiday which workshop collects returns from the violet district?",
            "The riverside workshop collects returns from the violet district.",
            "Vacances",
        ),
    ],
)
def test_distinct_matching_words_survive_a_crowd_of_vector_neighbors(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    answer: str,
    theme: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    target = publish(owner, org, "Schedule", answer.encode())
    # The fixture maps these translations to the query vector. None of the
    # resulting close neighbors supplies the requested assignment.
    repeated = "\n\n".join(f"## {theme} {i}" for i in range(35))
    nearby = publish(owner, org, "Calendar", repeated.encode(), "md")
    publish(owner, org, "Hidden", (question + " " + answer).encode())
    drain()
    scope = {"question": question, "document_ids": [nearby, target]}
    hits = owner.post(org + "/search", json=scope).raise_for_status().json()
    assert {hit["document_id"] for hit in hits[:5]} == {target, nearby}
    assert {hit["document_id"] for hit in hits} <= {target, nearby}


def test_original_terms_follow_the_subject_instead_of_mission_order() -> None:
    request = (
        "Pour la prochaine saison, est-ce que le coût du chauffage de la serre de Lyon "
        "est plus élevé que le budget de l'atelier de Strasbourg pour cet hiver ?"
    )
    second = retrieval.mission_probe(request, "Budget de Strasbourg")
    first = retrieval.mission_probe(request, "Combien coûte le chauffage à Lyon ?")
    assert second and "atelier" in second and "Lyon" not in second
    assert first and "serre" in first and "Strasbourg" not in first
    assert retrieval.mission_probe(request, "Coût du budget") is None
    request = (
        "How long is the warranty on the new forklift "
        "and what is the return window for the spare battery?"
    )
    assert (
        retrieval.mission_probe(request, "return window")
        == retrieval.probes(request)[1]
    )
    assert retrieval.mission_probe(request, "forklift") == retrieval.probes(request)[0]
    assert retrieval.mission_probe("Compare P1 and P2", "P2") is None


@pytest.mark.parametrize(
    ("left", "right", "common", "first", "second"),
    [
        (
            "Pour la saison prochaine, le loyer de la serre de Lyon est-il plus élevé",
            "que le budget mensuel du dépôt de Nantes pour le projet Rivage ?",
            "budget mensuel projet Rivage",
            "serre Lyon",
            "dépôt Nantes",
        ),
        (
            "Is the rent for the greenhouse in Lyon next season higher",
            "than the monthly budget of the Nantes warehouse on project Riverside?",
            "monthly budget project Riverside",
            "greenhouse Lyon",
            "warehouse Nantes",
        ),
    ],
)
def test_shared_planning_error_does_not_assign_both_lookups_to_one_side(
    left: str, right: str, common: str, first: str, second: str
) -> None:
    request = f"{left} {right}"
    a, b = f"{common} {first}", f"{common} {second}"
    assert retrieval.mission_probe(request, a, peers=[b]) == left
    assert retrieval.mission_probe(request, b, peers=[a]) == right
    assert retrieval.mission_probe(request, common, peers=[common]) is None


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


def test_nearby_sections_supply_qualifying_headings_with_their_own_citations(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    body = b"# North quay\n\n## Delivery appointments\n\n## Exception on national holidays\n\n## Emergency procedure\n\n## Archiving\n\n## Other records"
    doc = publish(owner, org, "Bookings", body, "md")
    publish(
        owner, org, "Not selected", body.replace(b"North quay", b"Hidden quay"), "md"
    )
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        query = Search(
            question="How do we arrange delivery appointments at the North quay on national holidays?",
            document_ids=[UUID(doc)],
        )
        hits = retrieval.search(db, rights, query, hybrid=False)
        seed = next(p for p in hits if "North quay" in p.body)
        found = retrieval.neighbors(db, rights, query, [seed], 3)
        assert len(found) == 4 and len({p.id for p in found}) == 4
        assert found[0] == seed
        assert {p.document_id for p in found} == {UUID(doc)}
        assert any("Exception on national holidays" in p.body for p in found[1:])
        assert all("Other records" not in p.body for p in found)
        assert retrieval.neighbors(db, rights, query, [], 3) == []


def test_long_context_favors_the_main_subjects_and_keeps_distinct_sources() -> None:
    from uuid import uuid4

    from service.schemas import Passage

    docs = [uuid4() for _ in range(10)]
    ranks = [*range(9), *range(9), 0, 1, 2, 8, 3, 9]
    hits = [
        Passage(
            id=uuid4(),
            document_id=docs[i],
            title="Policy",
            version=1,
            page=None,
            section=None,
            body="Verified.",
            position=pos,
        )
        for pos, i in enumerate(ranks, 1)
    ]
    selected = retrieval.focus(hits)
    assert selected[:20] == hits[:20]
    assert {p.document_id for p in selected} == set(docs)
    assert selected[20:] == [hits[20], hits[22], hits[23]]
    assert retrieval.focus(hits[:8]) == hits[:8]


def test_secondary_clause_keeps_a_second_hit_after_a_repeated_heading(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    topic = "Every afternoon the science museum presents workshops about minerals and marine fossils"
    other = "can visiting classes still use the west entrance after lunch?"
    question = f"{topic}, {other}"
    repeated = "\n\n".join(f"## {i}\n\n{topic}." for i in range(12))
    first = publish(owner, org, "Activities", repeated.encode(), "md")
    second = publish(
        owner,
        org,
        "Access",
        b"Visiting classes can use the west entrance after lunch.\n\nThe west entrance closes early on Fridays.",
    )
    drain()
    hits = (
        owner.post(
            org + "/search",
            json={"question": question, "document_ids": [first, second]},
        )
        .raise_for_status()
        .json()
    )
    assert len(hits) == 8
    assert any("Fridays" in hit["body"] for hit in hits)


@pytest.mark.parametrize(
    ("question", "estimate", "allocation"),
    [
        (
            "Le devis de rénovation énergétique du centre nautique est-il plus élevé que le budget municipal ?",
            "Le budget de rénovation énergétique du centre nautique est estimé par devis à 920 euros.",
            "Le budget municipal est de 870 euros.",
        ),
        (
            "Is the solar heating estimate for the indoor pool higher than the council budget?",
            "The budget estimate for solar heating of the indoor pool is 920 euros.",
            "The council budget is 870 euros.",
        ),
    ],
)
def test_short_comparison_preserves_both_subjects_in_a_single_batch(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    estimate: str,
    allocation: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    repeated = "\n\n".join(f"## {i}\n\n{estimate}" for i in range(10))
    project = publish(owner, org, "Project", repeated.encode(), "md")
    limit = publish(owner, org, "Finance", allocation.encode())
    publish(owner, org, "Excluded", (question + " " + allocation).encode())
    drain()
    selected = [UUID(project), UUID(limit)]
    scope = Search(question=question, document_ids=selected)
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        ranks = []
        with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
            for hybrid in (False, True):
                hits = retrieval.search(db, rights, scope, hybrid=hybrid)
                assert {p.document_id for p in hits} <= set(selected)
                ranks.append(
                    next(
                        (i for i, p in enumerate(hits, 1) if p.body == allocation), None
                    )
                )
                assert any(estimate in p.body for p in hits[:5])
            assert ranks == [2, 2]
            encode.assert_called_once()
            assert encode.call_args.args[3] == [
                question,
                *retrieval.search_parts(question),
            ]
            # Optional hints must not consume a second embedding call or
            # compete for the last available slot with each other.
            with patch.object(windows, "BATCH_SIZE", 2):
                encode.reset_mock()
                retrieval.search(db, rights, scope)
                encode.assert_called_once()
                assert encode.call_args.args[3] == [question]


@pytest.mark.parametrize(
    "question",
    [
        "Compare les coûts du chauffage et le budget du lycée.",
        "Compare winter heating costs with the council budget.",
        "Budget annuel du lycée vs. dépenses de chauffage",
        "Compare les tarifs annuels et les tarifs mensuels.",
        "Compare the blue bus with the red bus.",
    ],
)
def test_comparison_commands_keep_original_wording(question: str) -> None:
    parts = retrieval.context_probes(question)
    assert len(parts) == 2 and " ".join(parts) == question
    assert retrieval.mission_probe(question, parts[1]) == parts[1]


@pytest.mark.parametrize(
    ("left", "right", "a", "b"),
    [
        ("Le vol nord est-il plus rapide", "que le vol sud ?", "vol nord", "vol sud"),
        ("Is the red bus faster", "than the tan bus?", "red bus", "tan bus"),
    ],
)
def test_shared_label_missions_keep_even_short_qualifiers(
    left: str, right: str, a: str, b: str
) -> None:
    request = f"{left} {right}"
    assert retrieval.mission_probe(request, a, peers=[b], decision=True) == left
    assert retrieval.mission_probe(request, b, peers=[a], decision=True) == right
    assert retrieval.mission_probe(request, a, peers=[a], decision=True) is None


@pytest.mark.parametrize(
    ("template", "first", "second", "repeated", "target", "noise"),
    [
        (
            "Le {} est-il plus rapide que le {} ?",
            "vol nord",
            "vol sud",
            "Le vol nord dure 15 minutes.",
            "Le vol sud dure 25 minutes.",
            "Sud",
        ),
        (
            "Is the {} faster than the {}?",
            "summer ferry",
            "winter ferry",
            "The summer ferry takes 35 minutes.",
            "The winter ferry takes 45 minutes.",
            "Winter",
        ),
    ],
)
def test_shared_noun_comparison_recovers_both_qualifiers(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    first: str,
    second: str,
    repeated: str,
    target: str,
    noise: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    # One subject can fill both top-30 lists. The other qualifier is
    # frequent elsewhere, but only one passage joins it to the shared noun.
    schedule = "\n\n".join([repeated] * 35)
    labels = "\n\n".join(f"{noise} {i}." for i in range(45))
    selected = [
        UUID(publish(owner, org, "Schedule", schedule.encode())),
        UUID(publish(owner, org, "Update", target.encode())),
        UUID(publish(owner, org, "Index", labels.encode())),
    ]
    publish(owner, org, "Outside", (repeated + " " + target).encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        expected = {repeated, target}
        for a, b in ((first, second), (second, first)):
            query = Search(question=template.format(a, b), document_ids=selected)
            with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
                for hybrid in (False, True):
                    hits = retrieval.search(db, rights, query, hybrid=hybrid)
                    assert {p.document_id for p in hits} <= set(selected)
                    assert len({p.id for p in hits}) == len(hits) == 8
                    assert expected <= {p.body for p in hits[:5]}
                encode.assert_called_once()
            hits = retrieval.search(db, rights, query, for_answer=True)
            context, _, _ = retrieval.answer_sources(db, rights, query, hits)
            assert {p.document_id for p in context} <= set(selected)
            assert expected <= {p.body for p in context[:8]}


@pytest.mark.parametrize(
    "question",
    [
        "Compare P1 and P2",
        "Compare les délais entre 12 h 30 et 14 h 30.",
        "Compare our offers with other offers.",
        "Compare this offer with that offer.",
        "Comparer nos offres avec les autres offres.",
        "Compare the first plan with the first plan.",
        "Does the east gate need more than two vehicles in January?",
        "Is the parking limit higher than 3 hours on weekends?",
        "Faut-il prévoir plus de renforts dès que la sortie ferme ?",
    ],
)
def test_compact_lookups_keep_ranges_and_shared_subjects(question: str) -> None:
    assert retrieval.context_probes(question) == []


@pytest.mark.parametrize(
    ("question", "word", "answer"),
    [
        (
            "Annuaire maritime",
            "Annuaire",
            "Annuaire maritime : contactez l’assureur pour le contrat.",
        ),
        (
            "Maritime directory",
            "Directory",
            "Maritime directory: contact the insurer about a contract.",
        ),
    ],
)
def test_compact_match_survives_repetitions_and_semantic_neighbors(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    word: str,
    answer: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    # Each heading has a perfect vector match with the fixture encoder.
    # Only the paragraph addresses both parts of the lookup.
    repeated = "\n\n".join(f"## {word} {word} {word} {i}" for i in range(35))
    # Even a title containing the full phrase cannot complete a partial body.
    publish(owner, org, question, repeated.encode(), "md")
    source = publish(owner, org, "Insurance", answer.encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        ranks = []
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            ranks.append(
                next(
                    (i for i, p in enumerate(hits, 1) if str(p.document_id) == source),
                    None,
                )
            )
        assert ranks == [1, 1]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "En quoi le tarif du stationnement résidentiel diffère-t-il du forfait de livraison professionnelle ?",
            "diffère-t-il du",
        ),
        (
            "La règle de maintenance diffère-t-elle de la garantie standard ?",
            "diffère-t-elle de",
        ),
        ("How does the office rental differ from the workshop deposit?", "differ from"),
        (
            "The annual storage rate differs from the seasonal transport fee.",
            "differs from",
        ),
    ],
)
def test_difference_keeps_two_independent_subjects(
    question: str, expected: str
) -> None:
    first, second = retrieval.context_probes(question)
    assert second.startswith(expected)
    assert question == first + " " + second


@pytest.mark.parametrize("release", ["16.8", "17.3.2"])
def test_dotted_quantities_and_versions_match_the_search_dictionary(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, release: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    selected = publish(
        owner, org, "Forecast", f"Station orange {release} accepted.".encode()
    )
    partial = publish(owner, org, "Others", b"16 8 17 3 2 16 8 17 3 2.")
    publish(owner, org, "Excluded", f"{release} {release} {release}".encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        query = Search(
            question=release + " ?", document_ids=[UUID(selected), UUID(partial)]
        )
        for hybrid in (False, True):
            hits = retrieval.search(db, rights, query, hybrid=hybrid)
            assert hits and str(hits[0].document_id) == selected
            assert {p.document_id for p in hits} <= set(query.document_ids or [])
    assert retrieval.query_terms(release + ".")["terms"] == release


def test_repeated_heading_templates_leave_room_for_other_evidence(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    headings = "\n\n".join(f"## Vacances vacances REF-{n}" for n in range(310, 326))
    manual = publish(owner, org, "Calendrier", headings.encode(), "md")
    rule = publish(owner, org, "Policy", b"All holiday requests require approval.")
    publish(owner, org, "Excluded", b"Vacances vacances vacances REF-319")
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        scope = [UUID(manual), UUID(rule)]
        query = Search(question="Vacances", document_ids=scope)
        hits = retrieval.search(db, rights, query)
        # Keep a heading in front, then allow an English synonym through
        # even when every numbered heading also matches the literal term.
        assert hits[0].document_id == UUID(manual)
        assert UUID(rule) in {p.document_id for p in hits[:5]}
        assert {p.document_id for p in hits} <= set(scope)
        assert len({p.id for p in hits}) == 8
        for hybrid in (False, True):
            literal = Search(question="REF-319", document_ids=scope)
            match = retrieval.search(db, rights, literal, hybrid=hybrid)
            assert match[0].document_id == UUID(manual)
            assert "REF-319" in match[0].body


@pytest.mark.parametrize(
    ("question", "schedule", "hours", "words", "same_document"),
    [
        (
            "Le train touristique matinal de la ligne des cascades arrive-t-il avant la fermeture du jardin ?",
            "Le train touristique matinal de la ligne des cascades arrive à 16 h 30.",
            "La fermeture du jardin est fixée à 16 h.",
            ("fermeture", "jardin"),
            False,
        ),
        (
            "Will the scenic morning train on the waterfall route arrive before the garden closes?",
            "The scenic morning train on the waterfall route will arrive at 16:30.",
            "The garden closes at 16:00.",
            ("garden", "closes"),
            True,
        ),
    ],
)
def test_unsegmented_constraint_survives_crowded_rankings(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    schedule: str,
    hours: str,
    words: tuple[str, str],
    same_document: bool,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    assert retrieval.search_parts(question) == []
    owner, org = organization(operator)
    # More than 30 entries match the first subject. Each word of the
    # constraint is frequent, but only one passage establishes both.
    entries = [f"## Transport\n\n{schedule}"] * 35
    entries.extend(f"## {i}\n\n{word} {i}." for i in range(20) for word in words)
    selected = []
    if same_document:
        entries.append(f"## Access\n\n{hours}")
    else:
        selected.append(UUID(publish(owner, org, "Access", hours.encode())))
    manual = publish(owner, org, "Routes RTE-567", "\n\n".join(entries).encode(), "md")
    selected.append(UUID(manual))
    publish(owner, org, "Outside", (question + " " + hours).encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        query = Search(question=question, document_ids=selected)
        ranks = []
        for hybrid in (False, True):
            hits = retrieval.search(db, rights, query, hybrid=hybrid)
            assert {p.document_id for p in hits} <= set(selected)
            assert len({p.id for p in hits}) == len(hits) == 8
            assert schedule in hits[0].body
            ranks.append(
                next((i for i, p in enumerate(hits, 1) if hours in p.body), None)
            )
        assert ranks == [5, 5]
        hits = retrieval.search(db, rights, query, for_answer=True)
        pool, _, _ = retrieval.answer_sources(db, rights, query, hits)
        assert any(hours in p.body for p in pool[:8])
        assert {p.document_id for p in pool} <= set(selected)
        if not same_document:
            for restricted in (
                Search(question=question, document_ids=[UUID(manual)]),
                Search(question="RTE-567 " + question, document_ids=selected),
            ):
                hits = retrieval.search(db, rights, restricted)
                assert {p.document_id for p in hits} == {UUID(manual)}
                assert all(schedule in p.body for p in hits[:5])


@pytest.mark.usefixtures("fixture_encoder")
@pytest.mark.parametrize("fmt", ["md", "csv"])
def test_distinct_fifth_fact_survives_another_uncovered_constraint(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    root = folder(owner, org, "Travel")
    question = "Will the city museum morning shuttle reach the winter exhibition before the gallery closes?"
    # All five leading passages match the same query words. The fifth
    # adds a qualification, or comes from a distinct cell on another day.
    schedule = (
        "The city museum morning shuttle will reach the winter exhibition at 16:00."
    )
    exception = schedule + " During strikes it runs one hour later."
    closing = "The gallery closes at 16:45."
    distractors = [f"{word} {i}." for i in range(10) for word in ("gallery", "closes")]
    if fmt == "md":
        rows = [
            f"## {day}\n\n{schedule} Shuttle stop {i}."
            for i, day in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday"))
        ]
        rows.append(f"## Service changes\n\n{exception}")
        rows.extend(f"## {i}\n\n{row}" for i, row in enumerate(distractors))
        rows.append(f"## Access\n\n{closing}")
        content = "\n\n".join(rows)
    else:
        rows = [schedule] * 5 + distractors + [closing]
        content = "Trip,Notice,Day\n" + "\n".join(
            f"River,{row},{i}" for i, row in enumerate(rows)
        )
    publish(owner, org, "Routes", content.encode(), fmt, folder_id=root)
    publish(owner, org, "Outside", (question + " " + closing).encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        query = Search(question=question, folder_id=UUID(root))
        for hybrid in (False, True):
            hits = retrieval.search(db, rights, query, hybrid=hybrid)
            assert all(schedule in p.body for p in hits[:4])
            assert (exception if fmt == "md" else schedule) in hits[4].body
            assert closing in hits[5].body
            assert {p.title for p in hits} == {"Routes"}


@pytest.mark.parametrize(
    ("question", "first", "second", "observation"),
    [
        (
            "Le devis de rénovation énergétique du musée municipal DEV-731 respecte-t-il le plafond BUD-522 ?",
            "DEV-731",
            "BUD-522",
            "Le devis de rénovation énergétique du musée municipal DEV-731 est de 920 euros.",
        ),
        (
            "Is the winter greenhouse heating load ZONE_LOAD within MAX_POWER?",
            "ZONE_LOAD",
            "MAX_POWER",
            "The winter greenhouse heating load ZONE_LOAD is 920 W.",
        ),
    ],
)
def test_repeated_exact_reference_cannot_displace_the_other_one(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    first: str,
    second: str,
    observation: str,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    repeated = "\n\n".join(f"## {i}\n\n{observation}" for i in range(35))
    project = publish(owner, org, "Measurements", repeated.encode(), "md")
    limit = publish(owner, org, second, b"Maximum: 950.")
    publish(owner, org, "ALT-999", observation.encode())
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        allowed = [UUID(project), UUID(limit)]
        query = Search(question=question, document_ids=allowed)
        for hybrid in (False, True):
            hits = retrieval.search(db, rights, query, hybrid=hybrid)
            assert {p.document_id for p in hits[:2]} == set(allowed)
            assert len({p.id for p in hits}) == len(hits) == 8
        hits = retrieval.search(db, rights, query, for_answer=True)
        pool, references, matches = retrieval.answer_sources(db, rights, query, hits)
        assert set(references) == {first.lower(), second.lower()}
        assert {p.document_id for p in pool[:2]} == set(allowed)
        assert all(matches[p.id] for p in pool)
        denied = Search(
            question=question.replace(second, "ALT-999"), document_ids=allowed
        )
        hits = retrieval.search(db, rights, denied, for_answer=True)
        assert not retrieval.answer_sources(db, rights, denied, hits)[0]


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("Factures clients", "Une facture client exige un justificatif."),
        ("Permis saisonnier", "Les permis saisonniers expirent en octobre."),
        ("Shipping labels", "Print the shipping label at reception."),
        ("Rental contract", "Rental contracts are valid for one month."),
    ],
)
def test_short_plural_lookup_can_recover_the_whole_phrase(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str, answer: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    # The complete title cannot supply the term missing from a paragraph.
    lead = question.split()[0]
    repeated = "\n\n".join(f"## {lead} {lead} {i}" for i in range(35))
    manual = UUID(publish(owner, org, question, repeated.encode(), "md"))
    target = UUID(publish(owner, org, "Form", answer.encode()))
    literal = UUID(publish(owner, org, "Notice", (question + ".").encode()))
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        for hybrid in (False, True):
            for scope, expected in (
                ([manual, target], target),
                ([manual, target, literal], literal),
            ):
                hits = retrieval.search(
                    db,
                    rights,
                    Search(question=question, document_ids=scope),
                    hybrid=hybrid,
                )
                assert {p.document_id for p in hits} <= set(scope)
                assert hits[0].document_id == expected


@pytest.mark.parametrize(
    "question",
    [
        "personnel",
        "Réservations ABC-656",
        "STAT client_code",
        "title 12.3.8",
        "Rooms room",
        "table aux 12 h",
        "short query containing many separate keywords",
    ],
)
def test_plural_expansion_requires_a_short_word_phrase(question: str) -> None:
    assert not retrieval.query_terms(question)["plurals"]
