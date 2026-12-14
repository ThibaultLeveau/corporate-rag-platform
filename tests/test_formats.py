"""Extraction, provenance and access after publication go through the real worker."""

from pathlib import Path
from typing import get_args
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, ingestion
from service.blocks import IMAGE_TYPES, Cell, FileType, Section, Slide
from service.errors import Problem
from service.extract import parse
from service.formats import ProgramType
from tests import fixtures, xlsb
from tests.corpus import pdf, scan
from tests.excel import binary
from tests.office import deck, odf, spreadsheet, word
from tests.publications import RTF, XHTML, book, msg
from tests.test_access import add, create, organization
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish
from tests.test_word_sources import document


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


SAMPLES = {
    "drawio": Path(__file__).with_name("data").joinpath("support.drawio").read_bytes(),
    "vsdx": Path(__file__).with_name("data").joinpath("support.vsdx").read_bytes(),
    "svg": Path(__file__).with_name("data").joinpath("support.svg").read_bytes(),
    "tex": document("tex"),
    "latex": document("latex"),
    "docx": word(),
    "doc": document("doc"),
    "pages": document("pages"),
    "epub": book(),
    "rtf": RTF,
    "msg": msg(),
    "mbox": document("mbox"),
    "xhtml": XHTML,
    "pptx": deck(),
    "key": Path(__file__).with_name("data").joinpath("atlas.key").read_bytes(),
    "ppt": Path(__file__).with_name("data").joinpath("atlas.ppt").read_bytes(),
    "xlsx": spreadsheet(),
    "xlsb": xlsb.workbook(),
    "numbers": Path(__file__).with_name("data").joinpath("atlas.numbers").read_bytes(),
    "xls": binary(),
    "odt": odf("odt"),
    "odp": odf("odp"),
    "ods": odf("ods"),
    "pdf": pdf(),
    "csv": b"Service;Time\nAtlas;24",
    "tsv": b"Service\tTime\nAtlas\t24",
    "html": b"<html><body><h2>Atlas</h2><p>Support</p><script>MASKED</script><div hidden>MASKED</div></body></html>",
    "htm": b'<p>Atlas<img src="https://example.invalid/ghost"></p><p style="display: none">MASKED</p>',
    "eml": b"Subject: Atlas\r\nBcc: MASKED <hidden@atlas.example.com>\r\nContent-Type: multipart/mixed; boundary=X\r\n\r\n--X\r\nContent-Type: text/html\r\n\r\n<p>Support</p>\r\n--X\r\nContent-Type: text/plain\r\nContent-Disposition: attachment; filename=x.txt\r\n\r\nVisible attachment\r\n--X--\r\n",
    "xml": document("xml"),
    "dita": b'<topic id="a"><title>Atlas</title><body><p>Support</p></body><draft-comment>MASKED</draft-comment></topic>',
    "ditamap": b'<map><topicref navtitle="Atlas" href="https://example.invalid/a.dita"/></map>',
    "json": b'{"team":"Atlas"}',
    "jsonl": b'{"id":1}\n{"team":"Atlas"}',
    "toml": b'[team]\nname="Atlas"',
    "ini": b"[team]\nname=Atlas",
    "md": b"# Atlas\nSupport",
    "yml": b"team: Atlas",
    "yaml": b"team: Atlas",
    "txt": b"Atlas",
    "log": b"INFO Atlas",
    "rst": b"Atlas\n=====",
    "adoc": b"= Atlas",
    "asciidoc": document("asciidoc"),
    **{ext: document(ext) for ext in get_args(ProgramType)},
}


@pytest.mark.parametrize("fmt", get_args(FileType))
def test_supported_format(fmt: str) -> None:
    if fmt in IMAGE_TYPES:
        # Run real OCR of every format in the worker image, also on CI.
        with pytest.raises(Problem, match="no_text"):
            ingestion.extract(fmt, scan(IMAGE_TYPES[fmt], blank=True))
        return
    chunks = ingestion.extract(fmt, SAMPLES[fmt])
    assert "Atlas" in str(chunks) and "MASKED" not in str(chunks)
    assert all(0 < len(c.body) <= 550 for c in chunks)


def test_source_boundaries() -> None:
    assert parse("xlsx", spreadsheet())[-1].location == Cell(
        sheet="Atlas",
        address="C7",
        heading="Délai",
        label="Incident P1",
        value="15 minutes",
    )
    assert parse("ods", odf("ods"))[0].location == Cell(
        sheet="Atlas", address="AA5", value="Atlas"
    )
    assert parse("pptx", deck())[-1].location == Slide(number=2)
    assert parse("odp", odf("odp"))[0].location == Slide(number=1)
    assert parse("html", SAMPLES["html"])[0].section == "Atlas"
    assert parse("dita", SAMPLES["dita"])[0].section == "Atlas"
    message = parse("eml", SAMPLES["eml"])
    assert message[0].section == "Atlas"
    assert message[-1].body == "Visible attachment"
    assert (
        message[-1].location
        and message[-1].location.mail
        and message[-1].location.mail.part == "attachment"
    )
    assert all("Visible attachment" not in p.body for p in message[:-1])
    lines = parse(
        "py", ('\r\ntitle = "# Cafe\u0301"\r\n' + "name = 1\r\n" * 80 + "last").encode()
    )
    assert lines[0].body.startswith('title = "# Café"\n') and lines[-1].body.endswith(
        "last"
    )
    a, b = lines[0].location, lines[-1].location
    assert (
        isinstance(a, Section)
        and isinstance(b, Section)
        and a.program == b.program == "py"
        and a.lines is not None
        and b.lines is not None
        and a.lines.start == 2
        and b.lines.end == 83
    )
    assert "MASKED" not in parse("html", SAMPLES["html"])[0].body
    assert "24" in parse("csv", SAMPLES["csv"])[-1].body


@pytest.mark.parametrize(
    ("fmt", "payload"),
    [
        ("tex", b"unstructured text"),
        ("latex", b"\\begin{document}Atlas"),
        ("docx", spreadsheet()),
        ("xlsx", deck()),
        ("ods", odf("odp")),
        ("eml", b"not an email"),
        ("mbox", SAMPLES["eml"]),
        ("eml", SAMPLES["mbox"]),
        ("xml", b'<!DOCTYPE x [<!ENTITY z SYSTEM "file:///untrusted">]><x>&z;</x>'),
        ("dita", b"<html/>"),
        ("ditamap", b"<task/>"),
        ("drawio", SAMPLES["svg"]),
        ("xml", SAMPLES["drawio"]),
        ("vsdx", SAMPLES["pptx"]),
        ("pptx", SAMPLES["vsdx"]),
        ("xml", SAMPLES["svg"]),
        ("svg", SAMPLES["xml"]),
        ("xml", b"<x>" * 70 + b"</x>" * 70),
        ("tsv", b"not a table"),
        ("csv", b"one,two\n3"),
        ("html", b"<script>hidden</script>"),
        ("json", b"not JSON"),
        ("ini", b"invalid"),
        ("toml", b"wrong"),
        ("sql", b"a\0b"),
        ("xlsx", spreadsheet("D3")),
        ("xlsx", spreadsheet(extra={"../outside": "x"})),
        ("xlsx", spreadsheet(extra={"XL/sharedstrings.xml": "x"})),
        ("xlsx", spreadsheet(extra={"xl/vbaProject.bin": "x"})),
        ("xlsx", spreadsheet(extra={f"f{i}": "x" for i in range(1500)})),
        ("csv", b"a,b\n" * 601),
    ],
    ids=lambda value: value if isinstance(value, str) else "input",
)
def test_reject_unsafe_or_mismatched(fmt: str, payload: bytes) -> None:
    with pytest.raises(Problem) as failure:
        ingestion.extract(fmt, payload)
    assert failure.value.code in {"invalid_file", "no_text", "parser_limit"}


def test_citation_permissions_and_origin(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, path = organization(operator)
    lea = add(owner, path)
    peer = add(owner, path)
    branch = create(owner, path, "branches", "Support")
    tech = create(owner, path, "teams", "Atlas", branch)
    other = create(owner, path, "teams", "Sales", branch)
    assign(owner, path, lea, [tech])
    assign(owner, path, peer, [other])
    configured(owner, path, "fixture")
    doc = publish(lea, path, "On call", spreadsheet(), "xlsx", team_id=tech)
    publish(peer, path, "PRIVATE", b"Incident P1 P1 P1 3 minutes", team_id=other)
    drain()
    query = {"team_id": tech, "question": QUESTION}
    results = lea.post(path + "/search", json=query).json()
    assert results and all(r["document_id"] == doc for r in results)
    recall = float(any(r["location"]["address"] == "C7" for r in results[:5]))
    print("Structured source Recall@5 (cell)", recall)
    assert recall == 1.0
    with patch.object(generation, "request_provider", wraps=fixtures.reply) as generate:
        response = lea.post(path + "/answers", json=query)
        assert response.is_success
        assert "MASKED" not in str(generate.call_args) and "3 minutes" not in str(
            generate.call_args
        )
    turn = response.json()["turns"][0]
    assert "15 minutes" in turn["answer"]
    url = path + "/citations/" + turn["citations"][0]
    source = lea.get(url).json()
    assert source["location"] == {
        "kind": "cell",
        "address": "C7",
        "sheet": "Atlas",
        "heading": "Délai",
        "label": "Incident P1",
        "value": "15 minutes",
    }
    assert peer.get(url).status_code == 404
    assert "15 minutes" not in caplog.text
    assign(owner, path, lea, [])
    assert lea.get(url).status_code == 404
    assert not lea.get(path + "/conversations").json()
    assign(owner, path, lea, [tech])
    versions = path + "/documents/" + doc + "/versions"
    assert lea.post(versions, json=file(deck(), "xlsx")).status_code == 202
    drain()
    assert lea.get(url).is_success
    assert lea.post(versions, json=file(spreadsheet("D7"), "xlsx")).status_code == 202
    drain()
    assert lea.get(url).status_code == 404
    report = lea.get(versions + "/1/compare?against=3&changes_only=true").json()
    assert report["changed"] == report["total"] == 1
    diff = report["items"][0]
    assert (
        diff["before"]["location"]["address"] == "C7"
        and diff["after"]["location"]["address"] == "D7"
    )
    assert lea.post(versions, json=file(deck(), "pptx")).status_code == 202
    drain()
    latest = lea.post(path + "/answers", json=query).json()["turns"][0]
    slide = lea.get(path + "/citations/" + latest["citations"][0]).json()
    assert slide["location"] == {"kind": "slide", "number": 2}
    assert "21 minutes" in slide["body"]
