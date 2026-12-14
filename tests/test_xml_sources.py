"""Visible XML values keep their structural address, headings and physical lines."""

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
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish
from tests.test_word_sources import EN, FR, document

PROOF = "France · Support P1 sous 15 minutes."
TARGET = ["support[1]", "zone[3]", "Q{urn:atlas:delai}delai[1]"]


def test_repeated_element_address_and_heading_scope() -> None:
    for source in (document("xml"), document("xml").replace(b"\n", b"\r\n")):
        chunks = parse("xml", source)
        assert [x.body for x in chunks] == [
            "Atlas",
            "Belgique",
            "Belgique · Support P1 sous 45 minutes.",
            "INC-0472",
            "France",
            PROOF,
            "INC-0427",
            "SYS-0442",
        ]
        assert "MASKED" not in str(chunks)
        loc = chunks[5].model_dump()["location"]
        assert loc["element"] == TARGET and loc["role"] == "paragraph"
        assert loc["path"] == ["Atlas", "France"] and loc["heading"] == 5
        assert loc["lines"] == {"kind": "lines", "start": 12, "end": 13}
        assert chunks[7].model_dump()["location"]["path"] == ["Atlas"]


def test_namespaces_and_rebound_prefixes() -> None:
    raw = b'<items xmlns:a="urn:a" xmlns:b="urn:a"><a:id>41</a:id><id>42</id><b:id>43</b:id><b:id xmlns:b="urn:b">44</b:id></items>'
    chunks = parse("xml", raw)
    assert [c.body for c in chunks] == ["41", "42", "43", "44"]
    assert [c.model_dump()["location"]["element"][-1] for c in chunks] == [
        "Q{urn:a}id[1]",
        "id[1]",
        "Q{urn:a}id[2]",
        "Q{urn:b}id[1]",
    ]


@pytest.mark.parametrize(
    "element",
    [
        "<draft-comment>MASKED</draft-comment>",
        "<metadata>MASKED</metadata>",
        "<script>MASKED</script>",
        "<style>MASKED</style>",
        "<del>MASKED</del>",
        "<required-cleanup>MASKED</required-cleanup>",
        '<span processing-role="resource-only">MASKED</span>',
        '<span aria-hidden="true">MASKED</span>',
        '<span style="display: none">MASKED</span>',
        '<span visibility="hidden">MASKED</span>',
        '<span opacity="0">MASKED</span>',
        '<span xmlns:a="urn:atlas" a:hidden="true">MASKED</span>',
        '<span xmlns:a="urn:atlas" a:display="none">MASKED</span>',
        "<deleted>MASKED</deleted>",
        "<!--MASKED-->",
        "<note hidden='true'><title>MASKED</title></note>",
    ],
)
def test_hidden_title_children_never_reach_the_path(element: str) -> None:
    chunks = parse(
        "xml", f"<guide><title>Atlas{element}</title><p>Visible</p></guide>".encode()
    )
    assert "MASKED" not in str(chunks)
    assert [x.body for x in chunks] == ["Atlas", "Visible"]
    assert chunks[1].model_dump()["location"]["path"] == ["Atlas"]


@pytest.mark.parametrize(
    "raw",
    [
        b'<!DOCTYPE test SYSTEM "https://example.invalid/style"><test>unsafe</test>',
        b'<!DOCTYPE a [<!ENTITY x "s">]><a>&x;</a>',
        b'<?xml-stylesheet type="text/xsl" href="external.xsl"?><doc>unsafe</doc>',
        b'<a xmlns:xi="http://www.w3.org/2001/XInclude"><xi:include href="target.xml">unsafe</xi:include></a>',
        b"<html><body>unsafe</body></html>",
        b'<doc><p style="color:transparent">unsafe</p></doc>',
        b"<a><b>unclosed</a>",
        b'<a onload="unsafe">visible</a>',
        b'<a xmlns="http://www.w3.org/2000/svg">unsafe</a>',
        b"<a>test&#x202e;</a>",
    ],
)
def test_forbid_ambiguous_or_active_sources(raw: bytes) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse("xml", raw)


@pytest.mark.parametrize(
    "raw",
    [
        b"<tag>" * 65 + b"X" + b"</tag>" * 65,
        b"<a>" + b"<empty/>" * 20001 + b"</a>",
        b"<a>" + b"<x>Visible</x>" * 1201 + b"</a>",
        b"<a>" + b"\n" * 50000 + b"X</a>",
    ],
)
def test_reject_excess_work(raw: bytes) -> None:
    with pytest.raises(ValueError, match="parser_limit"):
        parse("xml", raw)


def test_separate_character_references_from_physical_lines() -> None:
    raw = b"<guide>\n<x>v&#10;w</x>\n<code xml:space='preserve'>line one\n  indented</code>\n</guide>"
    blocks = parse("xml", raw)
    assert [b.body for b in blocks] == ["v w", "line one\n  indented"]
    assert [b.model_dump()["location"]["lines"]["end"] for b in blocks] == [2, 4]


@pytest.mark.parametrize("question", [FR, EN])
def test_xml_retrieval(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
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
    doc = publish(author, org, "Atlas", document("xml"), "xml", team_id=team)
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
            print("XML element", question, hybrid, positions[:1])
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
    assert loc["element"] == TARGET and loc["path"] == ["Atlas", "France"]
    assert "Q{urn:atlas:delai}delai[1]" in sent
    assert [loc["lines"]["start"], loc["lines"]["end"]] == [12, 13]
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [row["text"] for row in context["items"]] == [
        "France",
        first.body,
        "INC-0427",
    ]
    assert context["items"][1]["element"] == TARGET
    assert "SYS-0442" not in str(context) and "INC-0472" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )
