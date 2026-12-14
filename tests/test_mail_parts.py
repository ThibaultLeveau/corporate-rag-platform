"""Message and attachment proof cannot be combined across MIME parts."""

from email.message import EmailMessage
from io import BytesIO
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval
from service.db import engine
from service.errors import Problem
from service.extract import parse
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures, outlook_files
from tests.test_access import add, create, organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import attach
from tests.test_attachment_citations import publish as publish_article
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_pdf_fields import SOURCE, TARGET
from tests.test_preview_only import no_file
from tests.test_word_sources import EN, FR, document

PROOF = "France · Support P1 sous 15 minutes."
FRANCE = {"number": 2, "name": "Délais.txt", "format": "txt"}


def test_named_parts_with_same_filename_do_not_share_context() -> None:
    raw = document("eml")
    items = parse("eml", raw)
    assert [x.body for x in items[1:]] == [
        "Consulter la fiche du pays concerné.",
        "Référence MAIL-782.",
        "Belgique · Support P1 sous 45 minutes.",
        "INC-0472",
        PROOF,
        "INC-0427",
    ]
    assert "MASKED" not in str(items) and "hidden@atlas" not in str(items)
    assert items[0].section == "Atlas · Permanence"
    assert "Léa Martin" in items[0].body and "17 Mar 2026" in items[0].body
    for i, chunk in enumerate(items):
        loc = chunk.model_dump()["location"]
        info = loc["mail"]
        assert info["message"] == 1 and info["subject"] == "Atlas · Permanence"
        assert info["author"] == "Léa Martin <lea@atlas.example.com>"
        assert info["sent"] == "2026-03-17T09:00:00+01:00"
        assert info["part"] == (
            "header" if i == 0 else "body" if i < 3 else "attachment"
        )
        if i >= 3:
            assert info["attachment"] == {**FRANCE, "number": 1 if i < 5 else 2}
            assert loc["lines"]["start"] == (1 if i % 2 else 3)
        else:
            assert "attachment" not in info
    assert ingestion.extract("eml", raw) == items
    assert parse("eml", raw.replace(b"\n", b"\r\n")) == items


def note() -> EmailMessage:
    mail = EmailMessage()
    mail["Subject"] = "Report"
    mail.set_content("Body report.")
    return mail


def test_related_html_prefers_root_and_excludes_decorations_and_private_text() -> None:
    raw = b"""Subject: Atlas
Content-Type: multipart/related; boundary=X; start="<body>"; type="text/html"

--X
Content-Type: text/plain
Content-ID: <image>
Content-Disposition: inline; filename=hidden.txt

MASKED
--X
Content-Type: text/html
Content-ID: <body>

<html><body><p>Delivery <b>Monday</b></p><script>MASKED</script><div hidden>MASKED</div><img src="https://invalid.example/path"><p>Second</p></body></html>
--X--
"""
    items = parse("eml", raw)
    assert [v.body for v in items[1:]] == ["Delivery Monday", "Second"]
    assert "MASKED" not in str(items) and "invalid.example" not in str(items)
    with pytest.raises(ValueError, match="invalid_file"):
        parse("eml", raw.replace(b'start="<body>"', b'start="<unknown>"'))


@pytest.mark.parametrize(
    "extra,reason",
    [
        (b"Subject: Duplicate\n", "invalid_file"),
        (b"Date: not a date\n", "invalid_file"),
        (b"From: a@example.com\nFrom: b@example.com\n", "invalid_file"),
        (b"Content-Transfer-Encoding: unsafe\n", "invalid_file"),
        (b"Content-Type: application/pkcs7-mime\n", "encrypted"),
        (b"Content-Type: multipart/encrypted; boundary=Z\n", "encrypted"),
        (b"Content-Type: multipart/mixed; boundary=missing\n", "invalid_file"),
        (b"Content-Type: text/plain; charset=not-real\n", "invalid_file"),
        (b"Content-Transfer-Encoding: base64\n", "invalid_file"),
    ],
)
def test_bad_message_headers(extra: bytes, reason: str) -> None:
    with pytest.raises(Problem, match=reason):
        ingestion.extract("eml", b"Subject: Test\n" + extra + b"\n!?")


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("../name.txt", b"MASKED", "invalid_file"),
        (r"C:\Windows\name.txt", b"MASKED", "invalid_file"),
        ("name.txt", b"%PDF-MASKED", "invalid_file"),
        ("name.pdf", b"MASKED", "invalid_file"),
        ("name.zip", b"MASKED", "unsupported_format"),
        ("hidden.eml", b"From: test@example.com\n\nMASKED", "unsupported_format"),
        ("name.exe", b"MASKED", "unsupported_format"),
        ("name.docm", b"MASKED", "macros_refused"),
    ],
)
def test_attachment_skipped_with_reason(name: str, data: bytes, code: str) -> None:
    mail = note()
    mail.add_attachment(
        data, maintype="application", subtype="octet-stream", filename=name
    )
    mail.add_attachment(b"OK", maintype="text", subtype="plain", filename="visible.txt")
    pieces = ingestion.extract("eml", mail.as_bytes())
    assert len(pieces) == 3 and pieces[-1].body == "OK"
    assert "MASKED" not in str(pieces) and name not in str(pieces)
    assert pieces[0].model_dump()["location"]["mail"]["skipped"] == [
        {"number": 1, "reason": code}
    ]
    assert pieces[-1].model_dump()["location"]["mail"]["attachment"]["number"] == 2


def test_too_many_mime_parts_fail_closed() -> None:
    msg = note()
    for i in range(25):
        msg.add_attachment(
            b"Atlas", maintype="text", subtype="plain", filename=f"{i}.txt"
        )
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("eml", msg.as_bytes())


@pytest.mark.parametrize("question", [FR, EN])
@pytest.mark.parametrize("fmt", ["eml", "msg", "mbox"])
def test_mail_retrieval(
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
                if p.body == PROOF
                and "INC-0472" not in p.body
                and "MASKED" not in p.body
            ]
            print("Mail attachment", fmt, question, hybrid, positions[:1])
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
    assert loc["mail"]["attachment"] == FRANCE and loc["mail"]["message"] == (
        2 if fmt == "mbox" else 1
    )
    assert "Délais.txt" in sent and "hidden@atlas" not in sent
    assert [loc["lines"]["start"], loc["lines"]["end"]] == [1, 1]
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [row["text"] for row in context["items"]] == [first.body, "INC-0427"]
    assert "MAIL-782" not in str(context) and "INC-0472" not in str(context)
    assert "INC-0008" not in str(context) and "30 minutes" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )


def test_attachment_context_stays_inside_the_same_file_after_replacement(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    outside, second = organization(operator, "Orion")
    mail = note()
    for country, minutes in [("Belgium", 45), ("France", 15)]:
        raw = f"Country,Minutes\n{country},{minutes}".encode()
        mail.add_attachment(raw, maintype="text", subtype="csv", filename="Atlas.csv")
    doc = publish(owner, org, "Atlas", mail.as_bytes(), "eml")
    drain()
    base = org + "/documents/" + doc
    passages = owner.get(base + "/passages").raise_for_status().json()
    assert len(passages) == 10
    key = next(
        p["id"]
        for p in passages
        if p["location"].get("address") == "B2"
        and p["location"]["mail"]["attachment"]["number"] == 2
    )
    row = org + "/citations/" + key + "/row"
    proof = owner.get(row).raise_for_status().json()
    assert [i["cell"]["value"] for i in proof["items"]] == ["France", "15"]
    assert proof["total"] == 2 and "Belgium" not in str(proof)
    assert outside.get(row.replace(org, second)).status_code == 404
    owner.post(base + "/versions", json=file(document("eml"), "eml")).raise_for_status()
    drain()
    assert (
        owner.get(base).json()["published"] == 2 and owner.get(row).status_code == 404
    )


@pytest.mark.parametrize(
    "kind", ["document", "restricted", "article", "article_preview"]
)
@pytest.mark.parametrize("fmt", ["eml", "msg", "mbox"])
def test_pdf_attached_to_mail_has_its_own_original_and_page(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str, fmt: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    mail = note()
    mail.add_attachment(
        b"First", maintype="text", subtype="plain", filename="Intro.txt"
    )
    mail.add_attachment(
        SOURCE.read_bytes(), maintype="application", subtype="pdf", filename="Rates.pdf"
    )
    raw = (
        mail.as_bytes()
        if fmt != "msg"
        else outlook_files.message(
            [("Intro.txt", b"First"), ("Rates.pdf", SOURCE.read_bytes())]
        )
    )
    if fmt == "mbox":
        separator = b"From transport@example.com Tue Mar 17 08:00:00 2026\n"
        raw = separator + document("eml") + b"\n" + separator + mail.as_bytes() + b"\n"
    if kind.startswith("article"):
        draft = start(owner, org, markdown="Policy")
        if kind == "article_preview":
            slot = attach(owner, draft, raw, "Support." + fmt)
        else:
            link = reserve(owner, draft, raw, "Support." + fmt, 1, True)
            owner.put(
                link + "/file?revision=2", content=raw, headers=BINARY
            ).raise_for_status()
            drain()
            slot = link.rsplit("/", 1)[1]
        doc = publish_article(owner, draft)
    else:
        doc = (
            owner.post(
                org + "/documents",
                json={
                    "title": "PDF",
                    "preview_only": kind == "restricted",
                    **file(raw, fmt),
                },
            )
            .raise_for_status()
            .json()["id"]
        )
    drain()
    base = org + "/documents/" + doc
    passages = owner.get(base + "/passages").raise_for_status().json()
    if fmt == "mbox":
        assert len(passages) == 20 and all(p["body"] != TARGET for p in passages)
        passages = owner.get(base + "/passages?offset=20").raise_for_status().json()
    proof = next(p for p in passages if p["body"] == TARGET)
    assert proof["location"]["mail"]["message"] == (2 if fmt == "mbox" else 1)
    if kind.startswith("article"):
        assert proof["origin"]["attachment"]["id"] == slot
    assert proof["page"] == 2 and proof["location"]["mail"]["attachment"] == {
        "number": 2,
        "name": "Rates.pdf",
        "format": "pdf",
    }
    version = base + "/versions/1"
    path = version + "/regions/" + str(proof["position"])
    if kind in {"restricted", "article_preview"}:
        if kind == "restricted":
            no_file(owner, version)
        assert owner.get(path).status_code == 404
    else:
        response = owner.get(path).raise_for_status()
        assert response.headers["content-type"] == "image/png"
        with Image.open(BytesIO(response.content)) as loaded:
            assert loaded.width > 800 and loaded.height < 210
            assert min(loaded.convert("L").crop((800, 45, 1140, 130)).tobytes()) < 65
