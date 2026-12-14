"""Hidden stories, untrusted fields and notes cannot become evidence."""

import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, publish
from tests.test_word_sources import PROOF, changed


def test_fields_revisions_and_visible_sibling_runs() -> None:
    raw = changed(
        "docx",
        "word/document.xml",
        "<w:body>",
        """<w:body>
        <w:del><w:p><w:r><w:t>MASKED deletion</w:t></w:r></w:p></w:del>
        <w:p><w:moveFrom><w:r><w:t>MASKED old</w:t></w:r></w:moveFrom>
        <w:fldSimple w:instr="refresh"><w:r><w:t>MASKED result</w:t></w:r></w:fldSimple>
        <w:r><w:fldChar w:fldCharType="begin"/><w:instrText>URL</w:instrText>
        <w:fldChar w:fldCharType="separate"/><w:t>MASKED field</w:t></w:r></w:p>
        <w:p><w:r><w:t>MASKED field</w:t><w:fldChar w:fldCharType="end"/></w:r>
        <w:ins><w:r><w:rPr><w:vanish w:val="false"/></w:rPr><w:t>Result</w:t></w:r></w:ins>
        <w:r><w:rPr><w:webHidden/></w:rPr><w:t>MASKED hidden</w:t></w:r></w:p>""",
    )
    chunks = ingestion.extract("docx", raw)
    assert chunks[0].body == "Result" and "MASKED" not in str(chunks)


@pytest.mark.parametrize(
    "fmt,name,old,new",
    [
        (
            "docx",
            "word/styles.xml",
            "<w:rPr><w:vanish/></w:rPr></w:style>",
            '<w:basedOn w:val="Private"/></w:style><w:style w:type="character" w:styleId="Private"><w:rPr><w:vanish/></w:rPr></w:style>',
        ),
        (
            "odt",
            "styles.xml",
            'style:name="Masked" style:family="text">',
            'style:name="Masked" style:family="text" style:parent-style-name="Private"/><style:style style:name="Private" style:family="text">',
        ),
        (
            "docx",
            "word/footnotes.xml",
            "</w:footnotes>",
            '<w:footnote w:id="44"><w:p><w:r><w:t>MASKED extra</w:t></w:r></w:p></w:footnote></w:footnotes>',
        ),
        (
            "docx",
            "word/document.xml",
            "<w:tr>",
            "<w:tr><w:trPr><w:hidden/></w:trPr><w:tc><w:p><w:r><w:t>MASKED row</w:t></w:r></w:p></w:tc></w:tr><w:tr>",
        ),
        (
            "odt",
            "content.xml",
            "<office:text>",
            '<office:text><text:section text:display="none"><text:p>MASKED hidden</text:p></text:section><text:p>MASKED<text:hidden-paragraph text:is-hidden="true"/></text:p>',
        ),
        (
            "odt",
            "content.xml",
            PROOF,
            "Support <office:annotation><text:p>MASKED annotation</text:p></office:annotation>P1 sous 15 minutes.",
        ),
        (
            "odt",
            "content.xml",
            "<table:table-row>",
            "<office:annotation><table:table-row><table:table-cell><text:p>MASKED row</text:p></table:table-cell></table:table-row></office:annotation><table:table-row>",
        ),
    ],
)
def test_hidden_branches(fmt: str, name: str, old: str, new: str) -> None:
    chunks = ingestion.extract(fmt, changed(fmt, name, old, new))
    assert "MASKED" not in str(chunks) and chunks[5].body == PROOF


@pytest.mark.parametrize(
    "fmt,name,old,new",
    [
        (
            "docx",
            "word/_rels/document.xml.rels",
            'Target="footnotes.xml"',
            'TargetMode="External" Target="https://example.invalid/note.xml"',
        ),
        (
            "docx",
            "word/_rels/document.xml.rels",
            'Target="styles.xml"',
            'Target="../styles.xml"',
        ),
        (
            "docx",
            "word/styles.xml",
            '<w:name w:val="Masked"/>',
            '<w:basedOn w:val="Masked"/>',
        ),
        (
            "docx",
            "word/document.xml",
            "<w:body>",
            '<w:body><w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r></w:p>',
        ),
        (
            "docx",
            "word/document.xml",
            'w:footnoteReference w:id="2"',
            'w:footnoteReference w:id="0"',
        ),
        (
            "odt",
            "content.xml",
            "<table:table-row>",
            '<table:table-row table:number-rows-repeated="2000000">',
        ),
        ("odt", "content.xml", 'text:outline-level="1"', 'text:outline-level="11"'),
    ],
)
def test_malformed_story_is_rejected(fmt: str, name: str, old: str, new: str) -> None:
    with pytest.raises(Problem, match="invalid_file|parser_limit"):
        ingestion.extract(fmt, changed(fmt, name, old, new))


@pytest.mark.parametrize("fmt", ["docx", "odt"])
def test_split_paragraph_retains_its_target(
    operator: TestClient, fmt: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    label = "🧭 Opérations e\u0301quipe · "
    raw = changed(
        fmt,
        "word/document.xml" if fmt == "docx" else "content.xml",
        PROOF,
        label * 70 + PROOF,
    )
    doc = publish(owner, org, "Atlas", raw, fmt)
    drain()
    base = org + "/documents/" + doc
    passages = owner.get(base + "/passages").raise_for_status().json()
    parts = [p for p in passages if p["location"].get("block") == 6]
    assert len(parts) >= 3 and len({p["origin"]["block_id"] for p in parts}) == 1
    url = org + "/citations/" + parts[-1]["id"] + "/section"
    response = owner.get(url).raise_for_status().json()
    full = response["items"][1]["text"]
    assert full.endswith(PROOF)
    assert full[response["start"] : response["end"]] == parts[-1]["body"]
    owner.delete(base).raise_for_status()
    assert owner.get(url).status_code == 404
