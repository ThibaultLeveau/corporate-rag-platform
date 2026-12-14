"""Unverified Word extracts cannot survive in history, sealed articles or private previews."""

from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation
from service.db import engine
from service.formats import GRAMMARS
from tests import fixtures
from tests.office import word
from tests.test_access import organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import attach, publish
from tests.test_knowledge import configured, drain
from tests.test_knowledge import publish as upload
from tests.test_word_sources import FR, PROOF, changed, document


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def withdraw(fmt: str = "docx") -> None:
    module = {"rtf": "0057_visible_rtf", "md": "0064_visible_markdown"}.get(
        fmt, "0056_visible_sections"
    )
    if fmt in ("html", "htm", "xhtml", "epub"):
        module = "0065_web_chapters"
    if fmt in ("rst", "adoc"):
        module = "0066_handbooks"
    if fmt in ("json", "jsonl", "yaml", "yml", "toml", "ini"):
        module = "0067_data_paths"
    if fmt in GRAMMARS:
        module = "0068_source_code"
    if fmt == "xml":
        module = "0069_xml_elements"
    if fmt in ("dita", "ditamap"):
        module = "0070_dita_sections"
    if fmt == "eml":
        module = "0072_mail_parts"
    if fmt == "msg":
        module = "0073_outlook_parts"
    migration = import_module("migrations.versions." + module)
    with engine.begin() as conn:
        migration.recheck(conn)


@pytest.mark.parametrize(
    "fmt",
    [
        "odt",
        "docx",
        "rtf",
        "md",
        "html",
        "htm",
        "xhtml",
        "epub",
        "rst",
        "adoc",
        "yaml",
        "yml",
        "toml",
        "ini",
        "json",
        "jsonl",
        *GRAMMARS,
        "xml",
        "dita",
        "ditamap",
        "eml",
        "msg",
    ],
)
def test_restore_from_bytes_cannot_restore_old_evidence(
    operator: TestClient, fmt: str
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "prices")
    doc = upload(owner, org, "Rates", document(fmt), fmt)
    drain()
    base = org + "/documents/" + doc
    version = base + "/versions/1"
    answer = (
        owner.post(org + "/answers", json={"question": FR}).raise_for_status().json()
    )
    citation = org + "/citations/" + answer["turns"][0]["citations"][0]
    assert owner.get(citation + "/section").is_success
    assert owner.get(version + "/blocks").is_success
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE passages SET body='MASKED-OLD' WHERE document_id=:doc"),
            {"doc": doc},
        )
    withdraw(fmt)
    for path in [
        citation,
        citation + "/section",
        version + "/file?original=true",
        version + "/blocks",
        org + "/conversations/" + answer["id"],
    ]:
        assert owner.get(path).status_code == 404, path
    assert owner.get(base + "/passages").raise_for_status().json() == []
    assert owner.get(org + "/conversations").json() == []
    assert owner.post(org + "/search", json={"question": "MASKED-OLD"}).json() == []
    status = owner.get(base).json()
    assert not status["published"] and status["latest"]["error"] == "document_review"
    assert not status["latest"]["retryable"]
    owner.post(version + "/restore", json={"expected_latest": 1}).raise_for_status()
    drain()
    assert owner.get(base).json()["published"] == 2
    new = owner.get(base + "/passages").raise_for_status().json()
    if fmt == "epub":
        new += owner.get(base + "/passages?offset=20").raise_for_status().json()
        assert len(new) == 34
    assert "MASKED" not in str(new)
    if fmt in ("yaml", "yml", "ini", "toml", "json", "jsonl"):
        assert new[2]["location"]["data"]["pointer"] == "/Atlas France/Support P1"
        assert 'Support P1 = "15 minutes"' == new[2]["body"]
    else:
        assert PROOF in str(new)
    assert owner.get(citation).status_code == 404
    assert owner.get(org + "/conversations").json() == []


@pytest.mark.parametrize(
    "fmt",
    [
        "rtf",
        "odt",
        "md",
        "html",
        "epub",
        "rst",
        "adoc",
        "yaml",
        "json",
        "py",
        "ts",
        "xml",
        "dita",
        "ditamap",
        "eml",
        "msg",
    ],
)
@pytest.mark.parametrize("downloadable", [True, False])
def test_withdraw_sealed_and_unsealed_word_files(
    operator: TestClient, downloadable: bool, fmt: str
) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="Policy")
    data = document(fmt)
    attachment = attach(owner, path, data, "Atlas." + fmt.upper())
    doc = publish(owner, path)
    drain()
    base = org + "/documents/" + doc
    endpoint = (
        org
        + "/article-attachments/"
        + attachment
        + "?document_id="
        + doc
        + "&version=1"
    )
    assert owner.get(endpoint).is_success
    other = start(owner, org, markdown="Rates", title="Not published")
    draft = reserve(owner, other, data, "Atlas." + fmt, 1, downloadable)
    owner.put(
        draft + "/file?revision=2", content=data, headers=BINARY
    ).raise_for_status()
    drain()
    assert owner.get(draft).json()["state"] == "ready"
    withdraw(fmt)
    assert owner.get(endpoint).status_code == 404
    assert owner.get(base + "/passages").raise_for_status().json() == []
    assert (
        owner.post(
            base + "/versions/1/restore", json={"expected_latest": 1}
        ).status_code
        == 404
    )
    edit = (
        owner.post(base + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    assert "Policy" in edit["markdown"]
    assert edit["attachments"][0]["error"] == "document_review"
    assert owner.get(draft).json()["state"] == ("pending" if downloadable else "failed")
    assert owner.post(other + "/publish", json={"revision": 2}).status_code == 409
    if not downloadable:
        owner.put(
            draft + "/file?revision=2", content=data, headers=BINARY
        ).raise_for_status()
    drain()
    assert owner.get(draft).json()["state"] == "ready"


def test_simple_static_program_stays_available_after_migration(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    source = b'title = "Atlas"'
    kept = upload(owner, org, "Atlas", source, "py")
    drain()
    base = org + "/documents/" + kept
    before = owner.get(base + "/passages").raise_for_status().json()
    assert before
    withdraw("py")
    assert owner.get(base + "/passages").json() == before
    assert owner.get(base + "/versions/1/file?original=true").content == source


def test_simple_xml_stays_available_after_migration(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"<manual><title>Atlas</title><p>Support</p></manual>"
    kept = upload(owner, org, "Atlas", raw, "xml")
    drain()
    base = org + "/documents/" + kept
    before = owner.get(base + "/passages").raise_for_status().json()
    assert before
    withdraw("xml")
    assert owner.get(base + "/passages").json() == before
    assert owner.get(base + "/versions/1/file?original=true").content == raw


def test_simple_html_stays_available_after_migration(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"<!DOCTYPE html><h1>Atlas</h1><p>Support</p>"
    kept = upload(owner, org, "Atlas", raw, "htm")
    drain()
    base = org + "/documents/" + kept
    before = owner.get(base + "/passages").raise_for_status().json()
    assert before
    withdraw("htm")
    assert owner.get(base + "/passages").raise_for_status().json() == before
    assert owner.get(base + "/versions/1/file").content == b"Atlas\n\nSupport"
    assert owner.get(base + "/versions/1/file?original=true").content == raw


def test_plain_markdown_and_native_articles_keep_their_ids(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    kept = upload(owner, org, "Atlas", b"# Support\nPublic", "md")
    native = publish(
        owner,
        start(owner, org, markdown="[Link](https://example.invalid)", title="Native"),
        1,
    )
    drain()
    docs = [org + "/documents/" + doc + "/passages" for doc in (kept, native)]
    original = [owner.get(path).raise_for_status().json() for path in docs]
    assert all(original)
    withdraw("md")
    assert [owner.get(path).raise_for_status().json() for path in docs] == original


def test_verified_v1_passages_keep_ids_and_originals(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = word()
    doc = upload(owner, org, "Atlas", raw, "docx")
    drain()
    base = org + "/documents/" + doc
    # Match the pre-0028 shape. A second release had the hidden marker
    # included in a passage with no provenance data.
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE passages SET location=NULL,block_id=NULL,source_start=NULL,source_end=NULL
          WHERE document_id=:doc"""),
            {"doc": doc},
        )
        conn.execute(
            text("DELETE FROM source_blocks WHERE document_id=:doc"), {"doc": doc}
        )
    old = owner.get(base + "/passages").raise_for_status().json()
    assert old[0]["body"] == "Atlas"
    withdraw()
    assert owner.get(base + "/passages").json() == old
    assert owner.get(base + "/versions/1/file").content == raw
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE passages SET body='Atlas MASKED' WHERE document_id=:doc"),
            {"doc": doc},
        )
    withdraw()
    assert owner.get(base + "/passages").json() == []
    assert owner.get(base + "/versions/1/file").status_code == 404
    assert owner.get(org + "/citations/" + old[0]["id"]).status_code == 404


@pytest.mark.parametrize("fmt", ["docx", "doc", "pages"])
def test_identical_attachment_blocks_never_share_neighbors(
    operator: TestClient,
    fmt: str,
) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="Policy")
    first = attach(owner, path, document(fmt), "First." + fmt)
    second = attach(
        owner,
        path,
        changed("docx", "word/document.xml", PROOF, "Another region 43 minutes.")
        if fmt == "docx"
        else document("doc").replace(
            PROOF.encode("utf-16le"), PROOF.replace("15", "43").encode("utf-16le")
        ),
        "Next.docx" if fmt == "docx" else "Next.doc",
        2,
    )
    doc = publish(owner, path, revision=3)
    drain()
    base = org + "/documents/" + doc
    items = [
        p
        for offset in (0, 20)
        for p in owner.get(base + "/passages?offset=" + str(offset))
        .raise_for_status()
        .json()
    ]
    other = "Another region 43 minutes." if fmt == "docx" else PROOF.replace("15", "43")
    ids = {
        p["origin"]["attachment"]["id"]: p["id"]
        for p in items
        if p["body"] in (PROOF, other)
    }
    assert set(ids) == {first, second}
    for ref, expected in [(first, PROOF), (second, other)]:
        section = (
            owner.get(org + "/citations/" + ids[ref] + "/section")
            .raise_for_status()
            .json()
        )
        assert len(section["items"]) == 6 and section["items"][1]["text"] == expected
