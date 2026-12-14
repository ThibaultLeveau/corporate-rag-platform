"""Visible AsciiDoc and reStructuredText blocks have physical source lines."""

import pytest

from service import ingestion
from service.blocks import Cell, Section
from service.errors import Problem
from tests.test_word_sources import PATH, PROOF, document


@pytest.mark.parametrize("fmt", ["adoc", "asciidoc", "rst"])
def test_handbook(fmt: str) -> None:
    chunks = ingestion.extract(fmt, document(fmt))
    assert len(chunks) == 16
    assert "MASKED" not in str(chunks) and "example.invalid" not in str(chunks)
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
    rst = fmt == "rst"
    positions = (
        [1, 4, 7, 9, 12, 15, 17, 19, 21, 25]
        if rst
        else [1, 4, 7, 9, 12, 14, 16, 18, 20, 24]
    )
    for index, (c, line) in enumerate(zip(chunks[:10], positions, strict=True), 1):
        loc = c.location
        assert isinstance(loc, Section) and loc.lines and loc.lines.start == line
        assert loc.block == index and loc.lines.end == line + int(
            rst and loc.role == "heading"
        )
        if index >= 5:
            assert loc.path == PATH and loc.heading == 5
    assert [c.model_dump()["location"]["role"] for c in chunks[7:10]] == [
        "list",
        "list",
        "quote",
    ]
    value = chunks[13].location
    assert (
        isinstance(value, Cell)
        and value.lines
        and value.lines.start == value.lines.end == 30
    )
    assert (value.address, value.heading, value.label, value.value) == (
        "B2",
        "Retard",
        "Opale",
        "12 heures",
    )
    assert (
        chunks[-2].body == "Systèmes" and chunks[-1].body == "PDK_3.4 – VDD_IO (3,3 V)."
    )
    code = chunks[-1].location
    assert isinstance(code, Section) and code.lines and code.role == "code"
    assert code.lines.start == code.lines.end == (41 if rst else 40)


@pytest.mark.parametrize(
    ("fmt", "raw"),
    [
        ("rst", ".. include:: example.rst"),
        ("rst", ".. raw:: html\n\n   <div>VOID</div>"),
        ("rst", ".. csv-table:: Prices\n   :file: rates.csv"),
        ("rst", ".. |rate| replace:: 45 minutes\n\n|rate|"),
        ("rst", ".. unknown:: MASKED"),
        ("rst", ".. code:: text\n   :file: rates.csv"),
        ("rst", ".. _target: https://example.invalid\n\n.. include:: blocked"),
        ("rst", "==  ===\nABC DEF\n==  ===\nAB  DEF\n==  ==="),
        ("rst", "======\nTitle\n-----"),
        ("rst", "Title\n=="),
        ("rst", ".. |logo| image:: file:///tmp/x"),
        ("adoc", "include::other.adoc[]"),
        ("adoc", "----\ninclude::other.adoc[]\n----"),
        ("adoc", "ifdef::internal[]\nMASKED\nendif::[]"),
        ("adoc", "ifeval::[1 == 1]\nMASKED\nendif::[]"),
        ("adoc", ":delay: 15 minutes\n\n{delay}"),
        ("adoc", "[pass]\n++++\nMASKED\n++++"),
        ("adoc", "++++\n<script>MASKED</script>\n++++"),
        ("adoc", "// MASKED\n////\nPrivate"),
        ("adoc", "----\nmissing closer"),
        ("adoc", "|===\n|a |b\n|missing\n|==="),
        ("adoc", "|===\n|a |b\n2+|span\n|==="),
        ("asciidoc", "[source,python,subs=attributes]\n----\n{delay}\n----"),
        ("asciidoc", "====== Heading\n\ntext"),
        ("asciidoc", "link:https://example.invalid/broken[Label"),
    ],
)
def test_unresolved_instructions_or_structure(fmt: str, raw: str) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract(fmt, ("Intro\n\n" + raw).encode())


@pytest.mark.parametrize(
    ("fmt", "raw"),
    [
        (
            "adoc",
            "= Guide\nMASKED Author\nv1.0, 2025-01-08\n:private: MASKED\n\n== Support\n\n*P1*\n\nimage::MASKED.jpg[]",
        ),
        ("adoc", "= Guide\n\n// MASKED\n== Support\n\n/////\nMASKED\n/////\n\nP1"),
        (
            "rst",
            "=====\nGuide\n=====\n\n.. MASKED\n\n    MASKED\n\nSupport\n-------\n\nP1\n\n.. image:: MASKED.jpg\n   :alt: MASKED",
        ),
        (
            "rst",
            "Guide\n=====\n\n.. _MASKED: http://example.invalid/MASKED\n\nSupport\n-------\n\nP1\n\n.. MASKED\n   MASKED",
        ),
    ],
)
def test_ignore_comments_and_non_public_metadata(fmt: str, raw: str) -> None:
    chunks = ingestion.extract(fmt, raw.replace("\n", "\r\n").encode())
    assert [c.body for c in chunks] == ["Guide", "Support", "P1"]
    assert "MASKED" not in str(chunks)
    assert chunks[-1].section == "Guide › Support"


@pytest.mark.parametrize(
    ("fmt", "raw"),
    [
        ("adoc", "== Guide\n\n----\n  a=1\n  b=2\n----"),
        ("rst", "Guide\n=====\n\n::\n\n    a=1\n    b=2"),
    ],
)
def test_literal_code_remains_data(fmt: str, raw: str) -> None:
    last = ingestion.extract(fmt, raw.encode())[-1]
    assert last.body.splitlines()[-1].strip() == "b=2"
    assert isinstance(last.location, Section) and last.location.role == "code"
    assert (
        last.location.lines and last.location.lines.end - last.location.lines.start == 1
    )


@pytest.mark.parametrize("fmt", ["rst", "adoc"])
def test_limits(fmt: str) -> None:
    for payload in [b"\n" * 50002 + b"Visible", b"x" * 330000]:
        with pytest.raises(Problem, match="parser_limit"):
            ingestion.extract(fmt, payload)
    for payload in [b"%PDF-1.6", b"{\\rtf1 x}", b"x\0y"]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract(fmt, payload)


@pytest.mark.parametrize(
    ("fmt", "raw"),
    [
        ("rst", "..\n    MASKED\n\n    MASKED\n\nPublic"),
        ("rst", ".. MASKED\n   MASKED\n\nPublic"),
        ("adoc", "//////\n== MASKED\n\n////\nMASKED\n//////\n\nPublic"),
    ],
)
def test_multiline_comments_only_end_at_their_actual_boundary(
    fmt: str, raw: str
) -> None:
    chunks = ingestion.extract(fmt, raw.encode())
    assert [c.body for c in chunks] == ["Public"]


@pytest.mark.parametrize(
    ("fmt", "raw"),
    [
        ("adoc", "Title\n=====\nAuthor MASKED\n\nPublic"),
        ("adoc", "====\ninclude::secret[]\n===="),
        ("adoc", "Public\n++++\n<small>MASKED</small>\n++++"),
        ("adoc", "== Title\n\nSupport\nifeval::[1 == 1]\nMASKED"),
        ("rst", ".. include::\n    /not-readable"),
        ("rst", "paragraph\n\n.. raw:: html\n\n    content"),
    ],
)
def test_nested_markup_cannot_become_a_paragraph(fmt: str, raw: str) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract(fmt, raw.encode())
