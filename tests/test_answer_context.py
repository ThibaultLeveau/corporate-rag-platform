"""Regression cases for evidence that spans more than one passage."""

import json
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    assistant,
    embeddings,
    identity,
    library,
    retrieval,
    selection,
    synthesis,
)
from service.db import engine
from service.schemas import Passage, Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, publish


@pytest.mark.parametrize(
    "reply",
    [
        "Le dossier ne désigne aucun interlocuteur.",
        "Les extraits ne précisent pas cette adresse.",
        "The record does not name a technician.",
        "The supplied documents do not specify a time.",
    ],
)
def test_a_contextual_citation_does_not_establish_a_missing_detail(reply: str) -> None:
    assert synthesis.UNKNOWN.search(reply)


@pytest.mark.parametrize(
    "reply",
    ["The guard does not issue passes.", "Le directeur ne désigne aucun remplaçant."],
)
def test_explicit_policy_is_not_an_abstention(reply: str) -> None:
    assert not synthesis.UNKNOWN.search(reply)


@pytest.mark.parametrize("select_both", [True, False])
def test_same_paragraph_conclusion_reaches_the_selector(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, select_both: bool
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    lead = "The experimental coating was measured on the exterior surface. "
    result = "The resulting annual saving is approximately 730 kWh."
    manual = (
        "# Insulation\n\nUse the entire building as the reference.\n\n"
        + lead * 8
        + result
    )
    doc = publish(owner, org, "Measurements", manual.encode(), "md")
    publish(owner, org, "Outside", manual.replace("730", "900").encode(), "md")
    competitors = [
        publish(owner, org, f"Room {i}", f"Heating test in room {i}.".encode())
        for i in range(8)
    ]
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        query = Search(
            question=(
                "Given the experimental coating applied on the exterior surface, "
                "how much energy does the building save over the year?"
            ),
            document_ids=[UUID(d) for d in [doc, *competitors]],
        )
        rows = db.execute(
            text("SELECT " + library.PASSAGE + library.ACTIVE + " ORDER BY p.position"),
            rights.filter(db, query),
        ).mappings()
        passages = [Passage.model_validate(row) for row in rows]
        seed = next(p for p in passages if p.body.startswith(lead))
        final = next(p for p in passages if result in p.body)
        assert seed.id != final.id and seed.origin and final.origin
        assert seed.origin.block_id == final.origin.block_id
        hits = [seed, *(p for p in passages if str(p.document_id) in competitors)]
        assert retrieval.neighbors(db, rights, query, hits, 1) == [*hits, final]
        pool, _, matches = retrieval.answer_sources(db, rights, query, hits)
        assert pool[:5] == hits[:5]
        assert final in pool[:8]
        assert len({p.id for p in pool}) == len(pool)
        assert all("900" not in p.body for p in pool)

    def complete(instruction: str, prompt: str) -> str:
        data = json.loads(prompt)
        if instruction == selection.CHOOSE:
            assert len(data["passages"]) <= 8
            return json.dumps(
                {"sources": [1, pool.index(final) + 1] if select_both else [1]}
            )
        if instruction == synthesis.VERIFY:
            assert data["evidence"] == [seed.body, final.body]
            return '{"valid":true}'
        assert [p["source"] for p in data["passages"]] == [1, 2]
        return json.dumps({"answer": result, "sources": [1, 2]})

    assert assistant.compose(query.question, "en", pool, matches, [], complete) == (
        result + " [1] [2]",
        [seed.id, final.id],
    )


def test_single_selected_source_does_not_reintroduce_the_entire_tail() -> None:
    paragraphs = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Private",
            page=None,
            section=None,
            body=f"Other room {i}.",
        )
        for i in range(24)
    ]
    paragraphs[3].body = "Bookings for the south auditorium cost 18 euros."
    paragraphs[8].document_id = paragraphs[3].document_id
    question = (
        "For our next seminar in the south auditorium, "
        "what is the cost of the booking before including any extra equipment?"
    )

    def complete(instruction: str, prompt: str) -> str:
        data = json.loads(prompt)
        if instruction == selection.CHOOSE:
            return '{"sources":[4]}'
        if instruction == synthesis.VERIFY:
            assert data["evidence"] == [paragraphs[3].body]
            return '{"valid":true}'
        assert len(data["passages"]) == 1
        assert data["passages"][0]["text"] == paragraphs[3].body
        assert data["passages"][0]["source"] == 1
        return '{"answer":"18 euros.","sources":[1]}'

    assert assistant.compose(question, "en", paragraphs, {}, [], complete) == (
        "18 euros. [1]",
        [paragraphs[3].id],
    )


def test_literal_comparison_retains_its_two_values_and_original_typography() -> None:
    passage = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Survey",
        page=None,
        section=None,
        body="L’équipe K7 a économisé 25\u202f% en mars, contre 12 % en moyenne nationale.",
    )
    question = "Quelle est la baisse pour K7 par rapport à la moyenne ?"
    copied = passage.body.replace("’", "'").replace("\u202f", " ")

    def answer(value: str, quote: str = copied) -> tuple[str, list[UUID]]:
        response = assistant.Response(
            claims=[assistant.Claim(text=value, source=1, quote=quote)]
        )
        return assistant.resolve(response, [passage], "fr", question=question)

    assert answer(copied) == (passage.body + " [1]", [passage.id])
    denied: tuple[str, list[UUID]] = (assistant.ABSTAIN["fr"], [])
    assert answer("K7 a économisé 12 %.") == denied
    assert answer(copied.replace("25", "26")) == denied
    assert answer(copied.replace("K7", "K8")) == denied
    assert answer(copied.replace("25", "26"), copied.replace("25", "26")) == denied
    passage.body = "Sauf incident, " + passage.body
    assert answer(copied) == denied


def test_a_dominated_clause_match_does_not_override_a_single_selection() -> None:
    from service import comparison

    def passage(text: str) -> Passage:
        return Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Private",
            page=None,
            section=None,
            body=text,
        )

    parts = [
        "Partnership evening reception",
        "Winter ceremony courtyard garden heating",
    ]
    first = passage(
        "Partnership evening reception includes garden heating in the courtyard."
    )
    second = passage("Winter ceremony flower arrangements.")
    assert not comparison.complementary(parts, first, second)
    assert not comparison.complementary(parts, second, first)
    assert comparison.complementary(
        parts, first, passage("Winter ceremony courtyard garden heating.")
    )


def test_second_clause_can_recover_a_stronger_record_in_the_tail() -> None:
    def source(body: str) -> Passage:
        return Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Records",
            body=body,
            page=None,
            section=None,
        )

    request = "Compare the municipal theatre rental with the seasonal garden budget."
    leaders = [source("Municipal theatre rental"), source("Seasonal garden opening")]
    tail = [source(f"Garden equipment {i}.") for i in range(10)]
    target = source("The garden budget for seasonal planting is available in March.")
    hits = [*leaders, *tail, target]
    pool = retrieval.balanced_context(request, hits)
    assert pool[:5] == hits[:5] and target in pool[:8]
    assert len({p.id for p in pool}) == len(hits)
    assert retrieval.balanced_context(request, pool) == pool
    assert retrieval.balanced_context("Annual report", hits) == hits
    # Recovering the second clause must not evict the other clause's
    # strongest result from the selector's last available position.
    late = [*tail[:7], leaders[0], *tail[7:], target]
    both = retrieval.balanced_context(request, late)
    assert both[:5] == late[:5] and leaders[0] in both[:8] and target in both[:8]
    assert retrieval.balanced_context(request, [*leaders, *tail]) == [*leaders, *tail]
