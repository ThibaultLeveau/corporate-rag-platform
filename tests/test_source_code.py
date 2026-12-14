"""Static source excerpts must stay inside the declaration that contains the proof."""

from pathlib import Path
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

PROOF = "France · Support P1 sous 15 minutes. INC-0427"
POSITIONS = {
    "py": [6, 7],
    "js": [6, 8],
    "ts": [6, 8],
    "tsx": [6, 8],
    "jsx": [6, 8],
    "sql": [4, 4],
    "java": [7, 9],
    "sh": [6, 8],
    "css": [6, 8],
    "go": [8, 10],
    "rs": [6, 8],
    "c": [6, 8],
    "cpp": [6, 8],
    "h": [6, 8],
    "cs": [7, 9],
    "php": [8, 10],
    "rb": [6, 8],
}


@pytest.mark.parametrize("fmt", POSITIONS)
def test_declaration_name_lines_and_comments(fmt: str) -> None:
    chunks = parse(fmt, document(fmt))
    assert "MASKED" not in str(chunks) and "999 minutes" not in str(chunks)
    assert any("https://example.invalid/#etat" in c.body for c in chunks)
    hit = [c for c in chunks if PROOF in c.body]
    assert len(hit) == 1 and "45 minutes" not in hit[0].body
    loc = hit[0].model_dump()["location"]
    assert loc["role"] == "code" and loc["program"] == fmt
    assert loc["path"] == [
        ".support_france::after" if fmt == "css" else "support_france"
    ]
    assert [loc["lines"]["start"], loc["lines"]["end"]] == POSITIONS[fmt]
    first, last = POSITIONS[fmt]
    assert hit[0].body.strip().rstrip(";") == "\n".join(
        document(fmt).decode().splitlines()[first - 1 : last]
    ).strip().rstrip(";")


@pytest.mark.parametrize("fmt", POSITIONS)
def test_source_rejects_mislabeled_binary(fmt: str) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse(fmt, b"%PDF-1.6\n%%EOF")


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        ("py", b"def broken(\n"),
        ("js", b"function () {"),
        ("ts", b"export const x: = ;"),
        ("php", b"<html>not code</html>"),
        ("c", b"int main( {"),
        ("css", b".a{content:"),
        ("sql", b"select from ("),
        ("java", rb"class A { \u002f\u002f blurred }"),
    ],
)
def test_source_refuses_uncertain_declarations(fmt: str, source: bytes) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse(fmt, source)


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        ("py", b'value = "#literal" # MASKED\n'),
        ("js", b'const value = "/*literal*/"; /* MASKED\n MASKED */\n'),
        ("go", b'package x\nvar text = "\\n//literal" // MASKED\n'),
        ("sql", b"SELECT '--literal' /* MASKED */;"),
        ("css", b'.x { content: "/*literal*/"; /* MASKED */ }'),
        ("sh", b"echo '#literal' # MASKED\n"),
        ("rb", b"text = '#literal' # MASKED\n"),
    ],
)
def test_strings_are_not_comments(fmt: str, source: bytes) -> None:
    chunks = parse(fmt, source)
    assert "MASKED" not in str(chunks) and any("literal" in c.body for c in chunks)


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        (
            "py",
            b"before = 1\r\n# MASKED\r\ndef test():\r\n    # MASKED\r\n    return 'literal'\r\n",
        ),
        ("js", b"#!/usr/bin/MASKED\nexport const run = () => 'literal';"),
        (
            "rs",
            b'/// MASKED\nfn example(){ /* MASKED /* MASKED */ */ let val = "literal"; }',
        ),
        ("rb", b"puts 'literal'\n__END__\nMASKED\n"),
        ("css", b".name/* MASKED */::after{content: 'literal'}"),
        ("sql", b"/* MASKED */ SELECT 'literal' AS value;"),
    ],
)
def test_comments_hidden_inside_and_outside_functions(fmt: str, source: bytes) -> None:
    chunks = parse(fmt, source)
    assert "MASKED" not in str(chunks) and any("literal" in c.body for c in chunks)


@pytest.mark.parametrize(
    ("fmt", "source", "error"),
    [
        ("py", b"# comment\n", "no_text"),
        ("py", b"(" * 150 + b"0" + b")" * 150, "parser_limit"),
        ("py", b"x=1\n" * 18000, "parser_limit"),
        ("py", b"pass\n" + b"\n" * 50000, "parser_limit"),
        ("py", b"pass\n" + b" " * 320001, "parser_limit"),
        ("py", b"def f(): pass\n" * 1201, "parser_limit"),
        ("py", 'print("\u202e")'.encode(), "invalid_file"),
        ("c", b"#define OLD 1 // MASKED\n", "invalid_file"),
        ("c", b"/\\\n/ MASKED\n", "invalid_file"),
        ("php", b"<?php echo 2; ?>MASKED", "invalid_file"),
    ],
)
def test_resources_and_ambiguous_syntax(fmt: str, source: bytes, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        parse(fmt, source)


def test_static_only(tmp_path: Path) -> None:
    target = tmp_path / "must-not-exist"
    source = f"from pathlib import Path\nPath({str(target)!r}).touch()\n"
    assert "touch" in parse("py", source.encode())[0].body
    assert not target.exists()


def test_long_decorated_definition_keeps_one_line_range() -> None:
    source = "@checked\r\ndef first():\r\n    # old\r\n" + "    value = 'café'\r\n" * 78
    parts = parse("py", (source + "def second(): return 'other'\r\n").encode())
    assert len(parts) > 3
    for part in parts[:-1]:
        assert part.section == "first" and "other" not in part.body
        assert part.model_dump()["location"]["lines"] == {
            "kind": "lines",
            "start": 1,
            "end": 81,
        }
    assert parts[-1].section == "second"


@pytest.mark.parametrize("fmt", POSITIONS)
@pytest.mark.parametrize("question", [FR, EN])
def test_source_declaration(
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
                if PROOF in p.body
                and "INC-0472" not in p.body
                and "MASKED" not in p.body
            ]
            print("Source block", fmt, question, hybrid, positions[:1])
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
    assert loc["program"] == fmt
    assert [loc["lines"]["start"], loc["lines"]["end"]] == POSITIONS[fmt]
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [row["text"] for row in context["items"]] == [first.body]
    assert "SYS-0442" not in str(context) and "INC-0472" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )
