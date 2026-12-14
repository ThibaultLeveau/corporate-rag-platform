"""A DITA declaration cannot authorize a fetch or put draft text into a publication."""

from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, retrieval
from service.db import engine
from service.extract import parse
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.publications import DITA
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish
from tests.test_word_sources import EN, FR, document

PROOF = "France · Support P1 sous 15 minutes."
TARGET = {
    "dita": ["topic[1]", "body[1]", "section[2]", "p[1]"],
    "ditamap": ["map[1]", "topichead[2]", "topicref[1]"],
}
LINE = {"dita": 14, "ditamap": 11}


@pytest.mark.parametrize("fmt", TARGET)
def test_scoped_navigation_titles_and_steps(fmt: str) -> None:
    for source in (document(fmt), document(fmt).replace(b"\n", b"\r\n")):
        values = parse(fmt, source)
        assert [x.body for x in values[:7]] == [
            "Atlas",
            "Belgique",
            "Belgique · Support P1 sous 45 minutes.",
            "INC-0472",
            "France",
            PROOF,
            "INC-0427",
        ]
        assert "MASKED" not in str(values) and "999 minutes" not in str(values)
        assert "example.invalid" not in str(values) and "support.dita" not in str(
            values
        )
        loc = values[5].model_dump()["location"]
        assert loc["element"] == TARGET[fmt] and loc["lines"] == {
            "kind": "lines",
            "start": LINE[fmt],
            "end": LINE[fmt],
        }
        assert loc["path"] == ["Atlas", "France"] and loc["heading"] == 5
        assert loc["dita"] == (
            {"topic": "support", "id": "fr", "map": False}
            if fmt == "dita"
            else {"id": "fr", "map": True}
        )
        if fmt == "ditamap":
            assert values[6].model_dump()["location"]["lines"]["start"] == 13
            assert values[-1].model_dump()["location"]["path"] == ["Atlas"]
        assert values[-1].body == "SYS-0442"


def test_steps_and_code_preserve_local_context() -> None:
    parts = parse("dita", DITA)
    assert [c.body for c in parts] == [
        "Atlas",
        "Call Support.",
        "Incident P1 : 15 minutes.",
        "Log the result.",
        "if valid:\n    record()",
    ]
    assert [c.model_dump()["location"]["dita"].get("step") for c in parts] == [
        None,
        1,
        1,
        2,
        2,
    ]
    assert parts[-1].model_dump()["location"]["role"] == "code"
    assert parts[-1].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 6,
        "end": 7,
    }


@pytest.mark.parametrize(
    "bad",
    [
        b"<draft-comment>MASKED</draft-comment>",
        b'<cleanup class="- topic/required-cleanup ">MASKED</cleanup>',
        b"<data>MASKED</data>",
        b"<unknown>MASKED</unknown>",
        b'<resource processing-role="resource-only"><p>MASKED</p></resource>',
        b'<secret class="- topic/draft-comment ">MASKED</secret>',
        b'<p conref="other.dita#topic/source">MASKED</p>',
        b'<p toc="no" hidden="true">MASKED</p>',
        b'<object data="other.dita">MASKED</object>',
        b"<indexterm>MASKED</indexterm>",
    ],
)
def test_drop_unverifiable_topic_text(bad: bytes) -> None:
    body = (
        b'<topic id="a"><title>Atlas</title><body>' + bad + b"<p>End</p></body></topic>"
    )
    values = parse("dita", body)
    assert [v.body for v in values] == ["Atlas", "End"]
    assert "MASKED" not in str(values)


def test_xref_is_a_label_and_never_a_destination() -> None:
    data = b'<topic id="a"><title>Atlas</title><body><p>Call <xref href="https://example.invalid/MASKED">help</xref>.</p></body></topic>'
    assert [p.body for p in parse("dita", data)] == ["Atlas", "Call help."]


def test_nested_topics_reset_local_headings_and_reuse_local_ids() -> None:
    data = b'<dita><topic id="one"><title>Alpha</title><body><p id="a">One</p></body></topic><topic id="two"><title>Beta</title><body><p id="a">Two</p></body></topic></dita>'
    a, b, c, d = parse("dita", data)
    assert a.section == b.section == "Alpha"
    assert c.section == d.section == "Beta"
    assert d.model_dump()["location"]["dita"] == {
        "topic": "two",
        "id": "a",
        "map": False,
    }


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        ("dita", b'<topic id="bad id"><title>Atlas</title></topic>'),
        (
            "dita",
            b'<topic id="a"><title>Atlas</title><body><p id="x">One</p><p id="x">Two</p></body></topic>',
        ),
        (
            "dita",
            b'<dita><topic id="x"><title>One</title></topic><topic id="x"><title>Two</title></topic></dita>',
        ),
        ("dita", b'<topic id="x"><title>One</title><?work unsafe?></topic>'),
        ("dita", b'<topic><title>Atlas</title><topicref navtitle="unsafe"/></topic>'),
        (
            "ditamap",
            b'<map><topicref id="x" navtitle="A"/><topicref id="x" navtitle="B"/></map>',
        ),
        (
            "ditamap",
            b'<map><topicref navtitle="Atlas"/><topic id="x"><title>Other</title></topic></map>',
        ),
        ("ditamap", b'<map><topicref navtitle="&#x202e;unsafe"/></map>'),
    ],
)
def test_reject_ambiguous_or_active_dita(fmt: str, source: bytes) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse(fmt, source)


@pytest.mark.parametrize("question", [FR, EN])
@pytest.mark.parametrize("fmt", ["dita", "ditamap"])
def test_dita_retrieval(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str, fmt: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "prices")
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Atlas", branch)
    other = create(owner, org, "teams", "Other", branch)
    assign(owner, org, author, [team, other])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France P1 support",
        b"Support P1 France 400 minutes",
        team_id=other,
    )
    doc = publish(author, org, "Atlas", document(fmt), fmt, team_id=team)
    drain()
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        ranks = []
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(str(p.document_id) == doc for p in hits)
            positions = [
                i
                for i, p in enumerate(hits[:5], 1)
                if p.body == PROOF
                and "INC-0472" not in p.body
                and "MASKED" not in p.body
            ]
            print("DITA element", fmt, question, hybrid, positions[:1])
            ranks.append(positions)
        assert ranks == [[1], [1]]
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    sent = str(outbound.call_args.args[-1])
    assert "MASKED" not in sent and "400 minutes" not in sent
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    loc = data["location"]
    assert loc["element"] == TARGET[fmt] and loc["path"] == ["Atlas", "France"]
    assert TARGET[fmt][-1] in sent and "support.dita" not in sent
    assert [loc["lines"]["start"], loc["lines"]["end"]] == [LINE[fmt]] * 2
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [row["text"] for row in context["items"]] == (
        ["France"] if fmt == "dita" else []
    ) + [first.body, "INC-0427"]
    assert context["items"][-2]["element"] == TARGET[fmt]
    assert "SYS-0442" not in str(context) and "INC-0472" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )
