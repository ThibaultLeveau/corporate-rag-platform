"""Round-trip only the selected, authorized draft and its embedded assets."""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import DEFAULT, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings, generation, ingestion, parsers
from service.db import engine
from service.errors import Problem
from tests.test_access import add, create, organization
from tests.test_article_templates import key
from tests.test_articles import illustration
from tests.test_folders import folder
from tests.test_knowledge import assign, file


def upload(raw: bytes) -> dict[str, str]:
    return {
        **file(raw, "md"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "title": "Procédure Atlas",
    }


def sample() -> bytes:
    return (
        "## Relève ⌛\r\n\r\nP1 · 15 minutes.\r\n\r\n![Plan Atlas](data:image/png;base64,"
        + illustration()["content"]
        + ")\r\n"
    ).encode()


def test_markdown_round_trip(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    author, reader = add(owner, org), add(owner, org)
    assign(owner, org, author, [], common=True)
    root = folder(author, org, "Atlas")
    path = org + "/article-drafts"
    receive = path + "/markdown"
    header = key()
    data = {**upload(b"\xef\xbb\xbf" + sample()), "folder_id": root}
    assert reader.post(receive, headers=header, json=data).status_code == 403
    with (
        patch.object(embeddings, "embed") as sent,
        patch.object(generation, "complete") as chat,
    ):
        with ThreadPoolExecutor(2) as pool:
            a, b = list(
                pool.map(
                    lambda _: author.post(receive, json=data, headers=header), range(2)
                )
            )
        assert a.status_code == b.status_code == 201
        draft = a.json()
        assert (
            draft == b.json() and draft["folder_id"] == root and draft["revision"] == 1
        )
        assert draft["structure"]["blocks"][-1]["kind"] == "image"
        assert (
            draft["markdown"].startswith("## Relève ⌛\r\n")
            and "data:" not in draft["markdown"]
        )
        assert "![Plan Atlas](media/" in draft["markdown"]
        url = path + "/" + draft["id"]
        export = url + "/markdown?revision=1"
        for other in (reader, owner, operator):
            assert other.get(export).status_code == 404
        assert author.get(path).json()["total"] == 1
        assert not author.get(org + "/documents").json()["items"]
        assert not ingestion.process()
        output = author.get(export).raise_for_status()
        assert output.headers["content-type"].startswith("text/markdown")
        assert "attachment" in output.headers["content-disposition"]
        assert "no-store" in output.headers["cache-control"]
        raw = output.content
        assert raw.startswith("## Relève ⌛\r\n".encode()) and raw.endswith(b")\r\n")
        assert b"media/" not in raw and b"![Plan Atlas](data:image/png;base64," in raw
        picture = base64.b64decode(
            raw.split(b"base64,")[1].split(b")")[0], validate=True
        )
        assert b"PRIVATE_AUTHOR" not in picture
        assert hashlib.sha256(picture).hexdigest() in draft["markdown"]
        sent.assert_not_called()
        chat.assert_not_called()
    copied = (
        author.post(receive, json=upload(raw), headers=key()).raise_for_status().json()
    )
    assert copied["markdown"] == draft["markdown"] and copied["id"] != draft["id"]
    assert (
        author.post(
            receive, json={**data, "title": "Other"}, headers=header
        ).status_code
        == 409
    )
    assert (
        author.post(
            receive, json={**upload(sample()), "folder_id": root}, headers=header
        ).status_code
        == 409
    )
    assert author.post(path, json={"title": "Other"}, headers=header).status_code == 201
    assert owner.post(receive, json=data, headers=header).json()["id"] != draft["id"]
    updated = (
        author.put(
            url, json={"title": "New", "markdown": "Private second text", "revision": 1}
        )
        .raise_for_status()
        .json()
    )
    assert author.get(export).status_code == 409
    assert author.get(url + "/markdown?revision=2").content == b"Private second text"
    assert author.post(receive, headers=header, json=data).json() == updated
    author.delete(url + "?revision=2").raise_for_status()
    assert author.post(receive, json=data, headers=header).status_code == 404
    assert author.get(export).status_code == 404
    assert "PRIVATE_AUTHOR" not in caplog.text and "Plan Atlas" not in caplog.text


def test_rejected_imports_leave_no_text_images_or_receipts(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = org + "/article-drafts/markdown"
    header = key()
    assert owner.post(path, json=upload(sample())).status_code == 422
    wrong = {**upload(sample()), "sha256": "0" * 64}
    mismatch = owner.post(path, json=wrong, headers=header)
    assert (
        mismatch.status_code == 422 and mismatch.json()["code"] == "checksum_mismatch"
    )
    for raw in (
        b" \n",
        b"%PDF-1.6",
        b"\xff",
        b"Atlas\x00",
        b"a" * 120001,
        b"<iframe src='https://invalid.example'></iframe>",
        b"[Atlas](javascript:void)",
        b"![Atlas](https://invalid.example/p.png)",
        b"![Atlas](media/" + b"a" * 64 + b")",
        b"![Atlas](data:image/png;base64,iVBORw0KGgo=)",
        sample().replace(b"Plan Atlas", b""),
        b"![x](file:///private)",
        sample() * 13,
    ):
        rejected = owner.post(path, headers=header, json=upload(raw))
        assert rejected.status_code == 422, rejected.status_code
    with patch.object(articles, "store", side_effect=Problem("storage_limit", 409)):
        assert (
            owner.post(path, headers=header, json=upload(sample())).status_code == 409
        )
    with engine.begin() as conn:
        for table in ("draft_creations", "draft_images", "article_drafts"):
            assert not conn.scalar(
                text(f"SELECT count(*) FROM {table} WHERE org_id=:org"),
                {"org": org.split("/")[-1]},
            )
    assert owner.post(path, headers=header, json=upload(sample())).status_code == 201


def test_access_lost_while_processing(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team])
    path = org + "/article-drafts"
    incoming = path + "/markdown"
    header = key()
    data = {**upload(sample()), "team_id": team}
    original = parsers.run

    def revoked(*args: object) -> object:
        assign(owner, org, author, [])
        return DEFAULT

    with patch.object(parsers, "run", wraps=original, side_effect=revoked):
        assert author.post(incoming, headers=header, json=data).status_code in {
            403,
            404,
        }
    assign(owner, org, author, [team])
    assert author.get(path).json()["total"] == 0
    draft = author.post(incoming, headers=header, json=data).raise_for_status().json()
    export = path + "/" + draft["id"] + "/markdown?revision=1"
    with patch.object(parsers, "run", wraps=original, side_effect=revoked):
        denied = author.get(export)
        assert denied.status_code == 404 and b"Plan Atlas" not in denied.content
    assert author.post(incoming, headers=header, json=data).status_code in {403, 404}
    assert author.get(export).status_code == 404
