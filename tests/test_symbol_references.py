"""An underscore reference is distinct from two adjacent words or a longer symbol."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, evidence, generation, identity, retrieval
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_symbol_ranks(operator: TestClient) -> None:
    owner, org = organization(operator)
    distractors = "\n".join(
        f"# Guide {i}\n"
        + "VDD IO VDD_IO_AUX VDD_IO-ALT LEGACY/VDD_IO VDD_IO.5 " * 3
        + "INC-0427-BIS PDK_3.4.1 delay délai 99 minutes."
        for i in range(40)
    )
    publish(owner, org, "Other procedures", distractors.encode(), "md")
    targets = {
        ref: publish(owner, org, f"Rule {i}", f"{ref} : 15 minutes.".encode())
        for i, ref in enumerate(["INC-0427", "PDK_3.4", "VDD_IO"])
    }
    drain()
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        measured = []
        for hybrid in (False, True):
            ranks = []
            for ref, doc in targets.items():
                for question in (
                    ref,
                    f"Quel délai pour {ref} ?",
                    f"What delay for {ref.lower()}?",
                ):
                    hits = retrieval.search(
                        db, rights, Search(question=question), hybrid=hybrid
                    )
                    ranks.append(
                        next(
                            (
                                i
                                for i, p in enumerate(hits, 1)
                                if str(p.document_id) == doc
                            ),
                            None,
                        )
                    )
            print(
                "Exact symbols",
                hybrid,
                ranks,
                "Recall@5",
                sum(i is not None and i <= 5 for i in ranks) / len(ranks),
            )
            measured.append(ranks)
        assert measured == [[1] * 9, [1] * 9]


def test_only_readable_matching_symbols_reach_generation(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator, "Orion")
    configured(owner, org, "fixture")
    author = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Support", root)
    sibling = create(owner, org, "teams", "Finance", root)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [sibling], role="owner")
    doc = publish(author, org, "Support", b"VDD_IO P1 : 15 minutes.", team_id=team)
    publish(author, org, "Adjacent", b"VDD IO : 35 minutes.", team_id=team)
    publish(author, org, "Suffix", b"VDD_IO_AUX : 45 minutes.", team_id=team)
    publish(owner, org, "VDD_IO", b"VDD_IO : 55 minutes.", team_id=sibling)
    publish(other, outside, "VDD_IO", b"VDD_IO : 65 minutes.")
    drain()
    query = {"question": "Quel délai pour vdd_io ?", "team_id": team}
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = author.post(org + "/answers", json=query).raise_for_status().json()
        payload = json.loads(sent.call_args.args[-1])
        assert payload["passages"] == [{"source": 1, "text": "VDD_IO P1 : 15 minutes."}]
        assert payload["reference_matches"] == [["vdd_io"]]
        turn = response["turns"][0]
        assert "15 minutes" in turn["answer"] and len(turn["citations"]) == 1
        url = org + "/citations/" + turn["citations"][0]
        assert author.get(url).json()["document_id"] == doc
        assert owner.get(url).status_code == 404
        for question in ("What delay for VDD_EXT ?", "VDD_IO et VDD_EXT ?"):
            result = (
                author.post(org + "/answers", json={**query, "question": question})
                .raise_for_status()
                .json()
            )
            assert result["turns"][0]["abstained"]
        sent.assert_called_once()
    assign(owner, org, author, [])
    assert author.get(url).status_code == 404
    assert author.post(org + "/search", json=query).status_code == 404


@pytest.mark.parametrize("heading", [True, False], ids=["section", "title"])
def test_only_current_metadata_can_support_the_symbol(
    operator: TestClient, heading: bool
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    doc = publish(
        owner,
        org,
        "Index" if heading else "VDD_IO SECRET_TITLE",
        (b"# VDD_IO\n\n" if heading else b"") + b"Support P1 : 25 minutes.",
        "md",
    )
    drain()
    url = org + "/documents/" + doc
    query = {"question": "What delay for VDD_IO?"}
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = owner.post(org + "/answers", json=query).raise_for_status().json()
        sent.assert_called_once()
        raw = sent.call_args.args[-1]
        assert "SECRET_TITLE" not in raw
        assert json.loads(raw)["reference_matches"] == [["vdd_io"]]
        turn = response["turns"][0]
        assert "25 minutes" in turn["answer"] and len(turn["citations"]) == 1
        citation = org + "/citations/" + turn["citations"][0]
        assert owner.get(citation).json()["document_id"] == doc

    def change(*_: object) -> str:
        if heading:
            owner.post(
                url + "/versions",
                json=file(b"# VDD_IO_AUX\n\nSupport P1 : 35 minutes.", "md"),
            ).raise_for_status()
            drain()
        else:
            owner.put(url, json={"title": "Support"}).raise_for_status()
        return '{"claims":[{"source":1,"text":"25 minutes","quote":"25 minutes"}]}'

    with patch.object(generation, "complete", side_effect=change) as changed:
        assert owner.post(org + "/answers", json=query).status_code == 404
        changed.assert_called_once()
    if heading:
        assert owner.get(citation).status_code == 404
    with patch.object(generation, "complete") as rejected:
        turn = (
            owner.post(org + "/answers", json=query)
            .raise_for_status()
            .json()["turns"][0]
        )
        assert turn["abstained"] and not turn["citations"]
        rejected.assert_not_called()


def test_only_the_immediate_symbol_heading_can_qualify_a_numbered_row() -> None:
    for body, expected in [
        ("# VDD_IO\nP1 : 15 minutes.", True),
        ("# VDD_IO\nVDD_CORE P1 : 15 minutes.", False),
        ("# VDD_IO\nLegacy\nP1 : 15 minutes.", False),
        ("# VDD_IO or VDD_CORE\nP1 : 15 minutes.", False),
        ("# VDD_IO: 30 minutes.\nP1 : 15 minutes.", False),
    ]:
        assert (
            evidence.supported(
                "P1: 15 minutes",
                "15 minutes",
                body,
                references=("vdd_io",),
                question="VDD_IO?",
            )
            is expected
        )


def test_indexed_symbol_boundaries() -> None:
    with Session(engine) as db:
        for value in ("VDD_IO", "vdd_io.", "(VdD_Io)", "VDD_IO?"):
            assert retrieval.requested_references(db, value) == ["vdd_io"]
        for value in (
            "VDD_IO_AUX",
            "VDD_IO.3",
            "VDD_IO-ALT",
            "REF/VDD_IO",
            "VDD IO",
            "VDD__IO",
            "X_Y",
        ):
            assert "vdd_io" not in retrieval.requested_references(db, value)
        assert retrieval.requested_references(
            db, "INC-0427, PDK_3.4, VDD_IO and vdd_io"
        ) == ["inc-0427", "pdk_3.4", "vdd_io"]


@pytest.mark.parametrize("separator", ["\n", " ", " and "])
def test_quantity_must_belong_to_the_requested_symbol(separator: str) -> None:
    values = f"VDD_IO : 15 minutes{separator}VDD_CORE : 35 minutes."
    question = "Quel délai pour VDD_IO ?"
    for claim in ("35 minutes", "VDD_IO : 35 minutes", "VDD_CORE : 35 minutes"):
        assert not evidence.supported(
            claim, "35 minutes", values, references=("vdd_io",), question=question
        )
    assert evidence.supported(
        "15 minutes", "15 minutes", values, references=("vdd_io",), question=question
    )
