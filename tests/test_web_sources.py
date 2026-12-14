"""Visible static web blocks, EPUB spine order and scoped table references."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.blocks import Cell, Section
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, publish
from tests.test_word_sources import PATH, PROOF, document


@pytest.mark.parametrize("fmt", ["html", "htm", "xhtml", "epub"])
def test_visible_text_only_with_original_line_numbers(fmt: str) -> None:
    chunks = ingestion.extract(fmt, document(fmt))
    assert "MASKED" not in str(chunks) and "example.invalid" not in str(chunks)
    expected = 17
    assert len(chunks) == (2 * expected if fmt == "epub" else expected)
    last = chunks[-expected:]
    assert [c.body for c in last[:10]] == [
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
    assert [c.model_dump()["location"]["lines"]["start"] for c in last[:10]] == [
        6,
        7,
        8,
        9,
        10,
        11,
        13,
        15,
        17,
        19,
    ]
    anchor = last[5].location
    assert isinstance(anchor, Section) and anchor.heading == 5 and anchor.path == PATH
    assert all(
        c.model_dump()["location"].get("chapter") == (2 if fmt == "epub" else None)
        for c in last
    )
    assert last[-2].body == "Systèmes" and last[-3].body == "Annexe"
    assert last[-1].body == "PDK_3.4 – VDD_IO (3,3 V)."
    price = last[13].location
    assert (
        isinstance(price, Cell) and price.address == "B2" and price.value == "12 heures"
    )
    assert price.lines and price.lines.start == price.lines.end == 22
    assert (price.heading, price.label) == ("Retard", "Opale")


@pytest.mark.parametrize("fmt", ["htm", "xhtml"])
@pytest.mark.parametrize(
    "hidden",
    [
        '<p aria-hidden="TRUE">MASKED</p>',
        '<p style="opacity:0%">MASKED</p>',
        '<p style="font-size:0px">MASKED</p>',
        r'<p style="displ\61 y:n\6f ne!important">MASKED</p>',
        '<p style="color:transparent">MASKED</p>',
        '<p style="content-visibility:hidden">MASKED</p>',
        '<p style="visibility:collapse">MASKED</p>',
        "<details><summary>Annexe</summary>MASKED</details>",
        "<del>MASKED</del><template><p>MASKED</p></template>",
        '<script>MASKED</script><img src="https://example.invalid/MASKED"/>',
        "<form><p>MASKED</p></form><svg><text>MASKED</text></svg>",
        '<div hidden="hidden"><p>MASKED</p></div>',
    ],
)
def test_hidden_content(fmt: str, hidden: str) -> None:
    raw = f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{hidden}<p>Public</p></body></html>'
    chunks = ingestion.extract(fmt, raw.encode())
    assert chunks[-1].body == "Public" and "MASKED" not in str(chunks)


@pytest.mark.parametrize(
    "raw",
    [
        '<link rel="stylesheet" href="https://example.invalid/x"/><p>Hidden?</p>',
        '<style>@import "x.css"</style><p>Hidden?</p>',
        "<style>div:not(#first) { visibility:hidden }</style><div>A</div>",
        '<div style="opacity:var(--a)">A</div>',
        '<div style="clip-path:inset(100%)">A</div>',
        '<div style="transform:scale(0)">A</div>',
        '<table><tr><td colspan="2">A</td></tr></table>',
        "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table>",
        '<div style="display:none" style="color:red">A</div>',
        "<section>" * 80 + "A" + "</section>" * 80,
        "No tags",
    ],
)
def test_ambiguous_documents_fail(raw: str) -> None:
    with pytest.raises(Problem, match="invalid_file|parser_limit"):
        ingestion.extract("html", raw.encode())


def replace_part(name: str, before: str, after: str) -> bytes:
    target = BytesIO()
    with (
        ZipFile(BytesIO(document("epub"))) as original,
        ZipFile(target, "w") as archive,
    ):
        assert name in original.namelist()
        for info in original.infolist():
            content = original.read(info)
            if info.filename == name:
                assert before.encode() in content
                content = content.replace(before.encode(), after.encode(), 1)
            archive.writestr(info, content)
    return target.getvalue()


def test_tree_limit_counts_materialized_content_even_when_hidden() -> None:
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("html", b"<p hidden>" + b"X" * 1000001 + b"</p><p>Public</p>")
    chunks = ingestion.extract("html", b"<!--" + b"X" * 1100000 + b"--><p>Public</p>")
    assert [c.body for c in chunks] == ["Public"]


def test_book_resources_stay_in_the_manifest() -> None:
    for name, before, after in [
        ("Book/current.xhtml", "style.css", "https://example.invalid/blocked.css"),
        ("Book/current.xhtml", "style.css", "../../../outside.css"),
        ("Book/main.opf", "text/css", "application/octet-stream"),
        ("Book/main.opf", 'idref="previous"', 'idref="current"'),
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("epub", replace_part(name, before, after))


def test_same_address_in_two_chapters_never_shares_context(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", document("epub"), "epub")
    drain()
    base = org + "/documents/" + doc
    items = [
        p
        for offset in (0, 20)
        for p in owner.get(base + f"/passages?offset={offset}")
        .raise_for_status()
        .json()
    ]
    prices = [p for p in items if p["location"].get("address") == "B2"]
    assert len(prices) == 2
    for index, (price, delay) in enumerate(
        zip(prices, ["48 heures", "12 heures"], strict=True), 1
    ):
        path = org + "/citations/" + price["id"] + "/row"
        row = owner.get(path).raise_for_status().json()
        assert [x["cell"]["value"] for x in row["items"]] == ["Opale", delay]
        assert all(x["cell"]["chapter"] == index for x in row["items"])
    owner.delete(base).raise_for_status()
    assert owner.get(path).status_code == 404


@pytest.mark.parametrize(
    "snippet",
    [
        "<style>body .concealed {display: none}</style><p class=concealed>MASKED</p>",
        "<style>html p.SECRET {display: none}</style><p class=secret>MASKED</p>",
        "<style>#SECRET {opacity:0}</style><span id=secret>MASKED</span>",
        "<div popover>MASKED</div>",
        "<ruby><rp>MASKED</rp></ruby>",
        "<table><tr><th>Plan</th></tr><tr class=old><td>MASKED</td></tr></table><style>tbody .old{display:none}</style>",
    ],
)
def test_hidden_in_html_fragments_and_quirks_mode(snippet: str) -> None:
    chunks = ingestion.extract("html", (snippet + "<div>Public</div>").encode())
    assert chunks[-1].body == "Public" and "MASKED" not in str(chunks)


@pytest.mark.parametrize(
    "snippet",
    [
        "<style>p{position:absolute;left:-10000px}</style>",
        "<style>p{-webkit-transform:scale(0)}</style>",
        "<style>p{font-size:0.0001px}</style>",
        "<style>p{opacity:0.000001}</style>",
        "<style>p{line-height:0;overflow:hidden}</style>",
    ],
)
def test_concealed_by_uncertain_geometry(snippet: str) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("html", (snippet + "<p>MASKED</p>").encode())


def test_no_extra_source_lines_for_empty_markup() -> None:
    chunks = ingestion.extract(
        "html", b"<p>\n<span> </span>\n Visible\n <img src='x'>\n</p>"
    )
    assert len(chunks) == 1 and chunks[0].body == "Visible"
    assert chunks[0].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 3,
        "end": 3,
    }
