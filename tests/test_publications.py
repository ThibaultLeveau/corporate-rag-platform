from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, ingestion
from service.errors import Problem
from service.extract import parse
from tests import fixtures
from tests.excel import binary
from tests.publications import DITA, MAP, RTF, XHTML, book, msg
from tests.test_access import add, create, organization
from tests.test_imports import archive, zipped
from tests.test_knowledge import assign, configured, drain, file, publish


def test_topics_in_reading_order() -> None:
    topic = ingestion.extract("dita", DITA)
    assert [c.section for c in topic] == ["Atlas"] * 5
    assert [line for c in topic for line in c.body.splitlines()] == [
        "Atlas",
        "Call Support.",
        "Incident P1 : 15 minutes.",
        "Log the result.",
        "if valid:",
        "    record()",
    ]
    assert [c.body for c in parse("ditamap", MAP)] == ["Atlas", "Support"]
    chapters = ingestion.extract("epub", book())
    assert [c.section for c in chapters] == ["Atlas", "Atlas", "Contacts", "Contacts"]
    assert [c.model_dump()["location"]["chapter"] for c in chapters] == [1, 1, 2, 2]
    assert "MASKED" not in str(chapters)
    assert [c.body for c in parse("xhtml", XHTML)] == [
        "Atlas",
        "Incident P1 : 15 minutes.",
    ]
    assert (
        "\n".join(chunk.body for chunk in parse("rtf", RTF))
        == "Atlas\nIncident P1 : 15 minutes.\nDélai — étape 1."
    )
    assert (
        parse("rtf", rb"{\rtf1 Transfert \u-10179?\u-8576? {\pict\bin3 {}}\b0} ok}")[
            0
        ].body
        == "Transfert 🚀  ok"
    )
    for html in (True, False):
        message = ingestion.extract("msg", msg(markup=html))
        assert message[0].section == "Atlas · Équipe"
        assert [p.body for p in message] == [
            "Atlas · Équipe",
            "Incident P1 : 15 minutes.",
        ]
        assert (
            message[1].location
            and message[1].location.mail
            and message[1].location.mail.part == "body"
        )
        assert "MASKED" not in str(message)
    for encoding in ("utf-16", "utf-32", "utf-8-sig"):
        assert (
            parse("txt", "Procédure Atlas".encode(encoding))[0].body
            == "Procédure Atlas"
        )
        assert parse("dita", DITA.decode().encode(encoding)) == topic


@pytest.mark.parametrize(
    ("fmt", "payload", "code"),
    [
        ("dita", b'<!DOCTYPE task [<!ENTITY x "x">]><task>&x;</task>', "invalid_file"),
        ("dita", DITA.replace(b"DOCTYPE task", b"DOCTYPE topic"), "invalid_file"),
        (
            "ditamap",
            MAP.replace(
                b'map.dtd">', b'map.dtd" [<!ENTITY ext SYSTEM "file:///untrusted">]>'
            ),
            "invalid_file",
        ),
        (
            "dita",
            b"<topic>" + b"<p>" * 64 + b"X" + b"</p>" * 64 + b"</topic>",
            "parser_limit",
        ),
        ("epub", book(href="../Start.xhtml"), "invalid_file"),
        ("epub", book(href="%2e%2e/Start.xhtml"), "invalid_file"),
        ("epub", book(href="https://example.invalid/a.xhtml"), "invalid_file"),
        ("epub", book(encrypted=True), "encrypted"),
        ("xhtml", b"<html><body>Wrong</body></html>", "invalid_file"),
        (
            "xhtml",
            XHTML.replace(b"<!DOCTYPE html>", b'<!DOCTYPE html [<!ENTITY x "bad">]>'),
            "invalid_file",
        ),
        ("rtf", RTF[:-1], "invalid_file"),
        ("rtf", RTF + b"extra", "invalid_file"),
        ("rtf", rb"{\rtf1\bin100 X}", "invalid_file"),
        ("rtf", rb"{\rtf1" + b"{" * 128 + b"}" * 129, "parser_limit"),
        ("msg", binary(), "invalid_file"),
        ("msg", msg(kind="IPM.Note.SMIME"), "encrypted"),
        ("msg", msg(kind="IPM.Notebook"), "invalid_file"),
        ("msg", msg()[:512], "invalid_file"),
        ("txt", b"\xff\xfe1", "invalid_file"),
    ],
    ids=lambda value: value if isinstance(value, str) else "input",
)
def test_publication_refusals(fmt: str, payload: bytes, code: str) -> None:
    with pytest.raises(Problem) as failure:
        ingestion.extract(fmt, payload)
    assert failure.value.code == code


def test_sources_in_scope(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    lea = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, lea, [team])
    configured(owner, org, "fixture")
    for raw, kind in [(msg(), "rtf"), (RTF, "log"), (book(), "xhtml")]:
        assert (
            lea.post(
                org + "/documents",
                json={"team_id": team, "title": "Wrong", **file(raw, kind)},
            ).status_code
            == 422
        )
    docs = {
        fmt: publish(lea, org, "Atlas " + fmt, data, fmt, team_id=team)
        for fmt, data in (
            ("msg", msg()),
            ("epub", book()),
            ("rtf", RTF),
            ("dita", DITA),
            ("xhtml", XHTML),
            ("txt", "Incident P1 : 15 minutes.".encode("utf-16")),
        )
    }
    drain()
    question = {"question": "Quel délai pour un incident P1 ?", "team_id": team}
    refs = []
    for doc in docs.values():
        query = {**question, "document_ids": [doc]}
        best = lea.post(org + "/search", json=query).raise_for_status().json()[:5]
        assert any(p["document_id"] == doc and "15 minutes" in p["body"] for p in best)
        with patch.object(generation, "complete", wraps=generation.complete) as sent:
            response = lea.post(org + "/answers", json=query).raise_for_status().json()
            context = sent.call_args.args[-1]
            assert (
                "15 minutes" in context
                and "MASKED" not in context
                and "example.invalid" not in context
            )
        turn = response["turns"][0]
        assert "15 minutes" in turn["answer"] and len(turn["citations"]) == 1
        ref = org + "/citations/" + turn["citations"][0]
        assert (
            lea.get(ref).json()["document_id"] == doc
            and owner.get(ref).status_code == 404
        )
        refs.append(ref)
    print("Selected publications Recall@5", len(refs) / len(docs))
    versions = org + "/documents/" + docs["epub"] + "/versions"
    assert (
        lea.post(versions, json=file(book(encrypted=True), "epub")).status_code == 202
    )
    drain()
    assert lea.get(refs[1]).is_success
    assert lea.post(versions, json=file(book(), "epub")).status_code == 202
    drain()
    assert lea.get(refs[1]).status_code == 404
    assign(owner, org, lea, [])
    for ref in refs:
        assert lea.get(ref).status_code == 404
    assert not lea.get(org + "/conversations").json()
    batch = (
        owner.post(
            org + "/imports/zip",
            json=zipped(archive({"Notes/Support.msg": msg(markup=True)})),
        )
        .raise_for_status()
        .json()
    )
    receipt = (
        owner.put(org + "/imports/" + batch["id"] + "/items/1", json={})
        .raise_for_status()
        .json()
    )
    drain()
    url = org + "/documents/" + receipt["document_id"]
    assert owner.get(url).json()["published"] == 1
    assert owner.get(url + "/versions/1/file?original=true").content == msg(markup=True)
