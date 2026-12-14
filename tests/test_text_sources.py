"""Physical lines of plain text survive normalization and section boundaries."""

import codecs
import hashlib
import json
from typing import Any
from uuid import UUID, uuid5

import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.blocks import Section
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import publish as publish_article
from tests.test_knowledge import drain, file, publish
from tests.test_word_sources import PATH, PROOF, document


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "utf-32"])
@pytest.mark.parametrize("eol", ["\r\n", "\n", "\r"])
def test_same_location_across_line_endings(encoding: str, eol: str) -> None:
    raw = document("txt").decode().replace("\n", eol).encode(encoding)
    chunks = ingestion.extract("txt", raw)
    assert len(chunks) == 12
    first = chunks[0]
    assert first.body == "Atlas Belgique" and isinstance(first.location, Section)
    assert (
        first.location.level == 1
        and first.location.lines
        and first.location.lines.end == 2
    )
    proof = chunks[5]
    assert proof.body == PROOF and proof.section == "Atlas France › Escalade"
    assert proof.model_dump()["location"] == {
        "kind": "section",
        "heading": 5,
        "path": PATH,
        "block": 6,
        "role": "paragraph",
        "lines": {"kind": "lines", "start": 11, "end": 11},
    }
    assert (
        chunks[-1].body == "PDK_3.4 – VDD_IO (3,3 V)."
        and chunks[-1].section == "Systèmes"
    )


def test_mixed_physical_lines_preserve_raw_unicode_and_skip_blank_rows() -> None:
    raw = "\r\nFirst\r\nSecond\rTroisième\n \nAtlas\r====\nLast.".encode()
    chunks = ingestion.extract("txt", raw)
    assert [c.body for c in chunks] == ["First\nSecond\nTroisième", "Atlas", "Last."]
    assert (
        chunks[0].fragment and chunks[0].fragment.text == "First\r\nSecond\rTroisième"
    )
    assert [
        (c.location.lines.start, c.location.lines.end)
        for c in chunks
        if isinstance(c.location, Section) and c.location.lines
    ] == [(2, 4), (6, 7), (8, 8)]


def test_plain_text_does_not_infer_markdown_or_process_instructions() -> None:
    raw = b"\n \t\n# not markdown\n**plain**\n\n  \n% include directive\n<script>literal</script>\n"
    chunks = ingestion.extract("txt", raw)
    assert [c.body for c in chunks] == [
        "# not markdown\n**plain**",
        "% include directive\n<script>literal</script>",
    ]
    assert all(c.section is None for c in chunks)
    assert chunks[1].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 7,
        "end": 8,
    }


@pytest.mark.parametrize(
    "raw",
    [
        b"\xff\x01",
        codecs.BOM_UTF16_LE + b"A",
        b"Title\x00\x02",
        b"\n \n",
        b"%PDF-1.7\nfake",
        b"%!PS-Adobe-3.0\nfake",
        b"Part\n\n" * 1201,
    ],
)
def test_bad_files(raw: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file|no_text|parser_limit"):
        ingestion.extract("txt", raw)


@pytest.fixture
def encoded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


@pytest.mark.usefixtures("encoded")
def test_unheaded_source_normalization_and_exact_long_citation(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    paragraph = (
        "🧭 Cafe\u0301, 15 minutes. " + ("Opération INC-0427.\r\n" * 64) + "Fin."
    )
    data = ("\r\n" + paragraph + "\r\n\r\n\r\nFollowing block.\r\n").encode()
    doc = publish(owner, org, "Atlas", data, "txt")
    drain()
    base = org + "/documents/" + doc
    blocks = owner.get(base + "/versions/1/blocks").raise_for_status().json()["items"]
    assert len(blocks) == 2
    first = blocks[0]
    assert first["kind"] == "paragraph" and first["text"] == paragraph
    assert first["location"]["lines"] == {"kind": "lines", "start": 2, "end": 66}
    assert set(first["transformations"]) == {"unicode_nfc", "line_endings"}
    assert len(first["parts"]) > 1
    proof = first["parts"][-1]
    path = org + "/citations/" + proof["id"] + "/section"
    response = owner.get(path).raise_for_status().json()
    assert (
        response["anchor"]["heading"] == 0
        and response["items"][1]["lines"]["start"] == 69
    )
    assert (
        response["items"][0]["text"][response["start"] : response["end"]]
        == proof["body"]
    )
    assert hashlib.sha256(proof["body"].encode()).hexdigest() == proof["sha256"]
    owner.delete(base).raise_for_status()
    assert owner.get(path).status_code == 404


@pytest.mark.usefixtures("encoded")
def test_moved_paragraph_keeps_previous_identity_but_never_its_citation(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = "Délai de 15 minutes."
    doc = publish(owner, org, "Atlas", raw.encode(), "txt")
    drain()
    versions = org + "/documents/" + doc + "/versions"

    def last(version: int) -> dict[str, Any]:
        page = owner.get(f"{versions}/{version}/blocks").raise_for_status().json()
        return dict(page["items"][-1])

    # The old TXT reader had no location for an untitled paragraph.
    identity = json.dumps(
        ["paragraph", "native", None, None, None, raw], ensure_ascii=False
    )
    signature = hashlib.sha256(identity.encode()).hexdigest()
    old = last(1)
    assert old["id"] == str(uuid5(UUID(doc), f"{signature}/1"))
    citation = org + "/citations/" + old["parts"][0]["id"] + "/section"
    assert owner.get(citation).is_success
    owner.post(
        versions, json=file(("Introduction\n\n" + raw).encode())
    ).raise_for_status()
    drain()
    moved = last(2)
    assert moved["id"] == old["id"] and moved["location"]["lines"]["start"] == 3
    assert owner.get(citation).status_code == 404
    owner.post(versions + "/1/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    restored = last(3)
    assert restored["id"] == old["id"] and restored["location"] == old["location"]
    assert owner.get(citation).status_code == 404
    active = org + "/citations/" + restored["parts"][0]["id"] + "/section"
    assert owner.get(active).raise_for_status().json()["anchor"]["lines"]["start"] == 1


@pytest.mark.usefixtures("encoded")
def test_plain_attachment_cannot_borrow_article_or_sibling_context(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    draft = start(owner, org, markdown="ARTICLE-SIDE")
    for revision, raw in enumerate(
        [document("txt"), document("txt").replace(b"15 minutes", b"SECRET 45 minutes")],
        1,
    ):
        slot = reserve(
            owner, draft, raw, "Reference" + str(revision) + ".txt", revision
        )
        owner.put(
            slot + f"/file?revision={revision + 1}", content=raw, headers=BINARY
        ).raise_for_status()
        drain()
    doc = publish_article(owner, draft, 3)
    drain()
    base = org + "/documents/" + doc
    items = owner.get(base + "/passages").raise_for_status().json()
    proof = next(i for i in items if i["body"] == PROOF)
    assert proof["origin"]["attachment"]["downloadable"] is False
    response = (
        owner.get(org + "/citations/" + proof["id"] + "/section")
        .raise_for_status()
        .json()
    )
    assert response["items"][1]["text"] == PROOF and len(response["items"]) == 6
    assert "SECRET" not in str(response) and "ARTICLE-SIDE" not in str(response)
