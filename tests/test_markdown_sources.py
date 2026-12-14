"""Visible Markdown is a static source. Destinations and metadata stay private."""

import pytest

from service import ingestion
from service.blocks import Cell, Section
from service.errors import Problem
from tests.test_word_sources import PATH, PROOF, document


def test_markdown_is_not_the_original_or_an_article() -> None:
    raw = document("md")
    chunks = ingestion.extract("md", raw)
    assert "MASKED" not in str(chunks) and "example.invalid" not in str(chunks)
    assert len(chunks) == 16
    assert [c.body for c in chunks[:10]] == [
        "Atlas Belgique",
        "Escalade",
        "Support P1 sous 45 minutes.",
        "Atlas France",
        "Escalade",
        PROOF,
        "Référence INC-0427",
        "Contacter la permanence.",
        "Archiver le dossier.",
        "Conservation 90 jours",
    ]
    assert all(c.article_index is None for c in chunks)
    assert [c.model_dump()["location"]["role"] for c in chunks[5:12]] == [
        "paragraph",
        "paragraph",
        "list",
        "list",
        "quote",
        "heading",
        "code",
    ]
    assert chunks[5].model_dump()["location"]["path"] == PATH
    for i, limits in enumerate(
        [(11, 11), (13, 13), (15, 15), (17, 17), (19, 19), (21, 22), (24, 26)], 5
    ):
        loc = chunks[i].location
        assert isinstance(loc, Section) and loc.lines
        assert (loc.lines.start, loc.lines.end) == limits
    assert chunks[11].body == "PDK_3.4 – VDD_IO (3,3 V)."
    price = chunks[-1]
    cell = price.location
    assert (
        isinstance(cell, Cell)
        and cell.lines
        and cell.lines.start == cell.lines.end == 30
    )
    assert (cell.table, cell.address, cell.heading, cell.label, cell.value) == (
        "1",
        "B2",
        "Retard",
        "Opale",
        "12 heures",
    )
    assert price.section == "Systèmes"


def test_plain_heading_lead_and_list_depth() -> None:
    raw = b"# Same\nP1\n# Same\nP1\n\n- One\n  - Two\n\nMore."
    chunks = ingestion.extract("md", raw)
    assert [c.body for c in chunks] == [
        "# Same\nP1",
        "# Same\nP1",
        "One",
        "Two",
        "More.",
    ]
    assert [c.model_dump()["location"]["heading"] for c in chunks] == [1, 2, 2, 2, 2]
    assert [c.model_dump()["location"]["level"] for c in chunks[2:4]] == [1, 2]
    assert all(c.section == "Same" for c in chunks)


@pytest.mark.parametrize("eol", ["\r\n", "\r", "\n"])
def test_inline_escapes_do_not_reintroduce_hidden_markdown(eol: str) -> None:
    raw = eol.join(
        [
            "+++",
            "secret = 'MASKED'",
            "+++",
            "",
            "# Atlas",
            "",
            "[**Public**][id] <!-- MASKED --> ~~MASKED~~\\",
            "suite \u00a0&amp; `SIN-97`",
            "",
            "[id]: https://example.invalid/MASKED 'MASKED'",
            "",
            "~~~html",
            "<script>literal()</script>",
            "~~~",
        ]
    ).encode("utf-16")
    chunks = ingestion.extract("md", raw)
    assert "MASKED" not in str(chunks)
    assert " ".join(chunks[1].body.split()) == "Public suite & SIN-97"
    assert chunks[2].body == "<script>literal()</script>"
    assert chunks[1].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 7,
        "end": 8,
    }


@pytest.mark.parametrize(
    "raw",
    [
        b"---\nprivate: value\n# Title",
        b"<!-- unclosed\n\nPublic",
        b"<script>secret()</script>",
        b"A<span hidden>Private</span>B",
        b"![logo](file:///private.png)",
        b"[Instructions](javascript:run())",
        b"Signed [reference](data:text/html;base64,QQ==)",
        b"Title\n\n```sh\ncommand",
        b"| Item | Qty |\n|---|---|\n| X | 12 | dropped |",
        b"\x00\x02",
        b"# A\n" * 1201,
        b"> " * 22 + b"hidden",
        b"x" * 320001,
    ],
)
def test_bad_files(raw: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file|parser_limit"):
        ingestion.extract("md", raw)


def test_empty_images_or_metadata_do_not_become_proof() -> None:
    for source in [
        b"![alt](https://example.invalid/a.png)",
        b"<!-- comment -->",
        b"---\nkey: value\n---\n",
    ]:
        with pytest.raises(Problem, match="no_text"):
            ingestion.extract("md", source)
