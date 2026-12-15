"""The editor posts original bytes while old JSON callers remain compatible."""

import base64
import hashlib
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, library
from service.db import engine
from tests.test_access import add, organization
from tests.test_article_markdown import sample, upload
from tests.test_article_templates import key
from tests.test_articles import illustration, start
from tests.test_knowledge import assign


def picture() -> tuple[dict[str, str], bytes]:
    fields = illustration()
    raw = base64.b64decode(fields.pop("content"))
    return {**fields, "revision": "1", "alternative": "Équipe · Relève"}, raw


def test_private_binary_illustration(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    draft = start(author, org)
    path = draft + "/images"
    fields, raw = picture()
    files = {"content": ("blob", raw)}
    header = key()
    with patch.object(library, "decode", side_effect=AssertionError):
        response = author.post(path, headers=header, data=fields, files=files)
        assert response.status_code == 201
        ref = response.json()
        assert ref["markdown"] == "![Équipe · Relève](media/" + ref["sha256"] + ")"
        assert author.post(path, headers=header, data=fields, files=files).json() == ref
    # A client can switch encodings without paying for another normalization.
    legacy = {**fields, "revision": 1, "content": base64.b64encode(raw).decode()}
    with patch.object(articles, "normalized", side_effect=AssertionError):
        assert author.post(path, headers=header, json=legacy).json() == ref
    url = path + "/" + ref["sha256"]
    assert owner.get(url).status_code == 404
    assert b"PRIVATE_AUTHOR" not in author.get(url).raise_for_status().content
    assert owner.post(path, headers=header, data=fields, files=files).status_code == 404
    for changes in ({"alternative": "Other"}, {"revision": "2"}):
        assert (
            author.post(
                path, headers=header, data={**fields, **changes}, files=files
            ).status_code
            == 409
        )
    assert (
        author.post(
            path, headers=header, data=fields, files={"content": ("blob", raw + b"X")}
        ).status_code
        == 409
    )
    assign(owner, org, author, [])
    assert (
        author.post(path, headers=header, data=fields, files=files).status_code == 404
    )
    assign(owner, org, author, [], common=True)
    author.delete(draft + "?revision=1").raise_for_status()
    assert (
        author.post(path, headers=header, data=fields, files=files).status_code == 404
    )
    assert (
        "PRIVATE_AUTHOR" not in caplog.text and fields["alternative"] not in caplog.text
    )


def test_existing_json_image_receipt_remains_replayable(operator: TestClient) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    path = draft + "/images"
    header = key()
    body = {**illustration(), "revision": 1, "alternative": "Plan"}
    saved = owner.post(path, json=body, headers=header).raise_for_status().json()
    fingerprint = hashlib.sha256(
        UUID(draft.split("/")[-1]).bytes
        + articles.ArticleImage.model_validate(body).model_dump_json().encode()
    ).digest()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE draft_actions SET fingerprint=:old WHERE request_id=:key"),
            {"key": header["Idempotency-Key"], "old": fingerprint},
        )
    with patch.object(articles, "normalized", side_effect=AssertionError):
        assert owner.post(path, json=body, headers=header).json() == saved
        assert (
            owner.post(
                path, json={**body, "alternative": "Other"}, headers=header
            ).status_code
            == 409
        )


def test_binary_markdown_uses_the_same_destination_and_receipt(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    other, _ = organization(operator)
    body = sample()
    data = upload(body)
    fields = {k: v for k, v in data.items() if k != "content"}
    files = {"content": ("blob", body)}
    path = org + "/article-drafts/markdown"
    header = key()
    with patch.object(library, "decode", side_effect=AssertionError):
        first = owner.post(path, headers=header, data=fields, files=files)
        assert first.status_code == 201
        draft = first.json()
        assert (
            draft["title"] == fields["title"]
            and "![Plan Atlas](media/" in draft["markdown"]
        )
        assert (
            owner.post(path, headers=header, data=fields, files=files).json() == draft
        )
    assert owner.post(path, headers=header, json=data).json() == draft
    assert (
        owner.post(
            path, headers=header, data={**fields, "title": "Other"}, files=files
        ).status_code
        == 409
    )
    assert other.post(path, headers=header, data=fields, files=files).status_code == 404
    assert owner.post(
        path, headers=key(), data=fields, files={"content": ("blob", body + b"!")}
    ).json() == {"code": "checksum_mismatch"}
    assert owner.get(org + "/article-drafts").json()["total"] == 1
    assert owner.get(org + "/documents").json()["total"] == 0


def test_binary_rechecks_authorization_after_parsing(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    draft = start(author, org)
    path = draft + "/images"
    fields, raw = picture()
    files = {"content": ("blob", raw)}
    with patch.object(articles, "normalized", return_value=raw) as normalize:

        def revoke(_: object) -> bytes:
            assign(owner, org, author, [])
            return raw

        normalize.side_effect = revoke
        response = author.post(path, headers=key(), data=fields, files=files)
        assert response.status_code == 404
        normalize.assert_called_once()
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM draft_images WHERE draft_id=:id"),
            {"id": draft.split("/")[-1]},
        )


def test_original_image_limit_before_and_after_normalization(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = start(owner, org) + "/images"
    fields, raw = picture()
    large = raw + b" " * (1024**2)
    fields["sha256"] = hashlib.sha256(large).hexdigest()
    files = {"content": ("blob", large)}
    limits = org + "/import-limits"
    owner.put(limits, json={"file_mib": 1}).raise_for_status()
    with patch.object(articles, "normalized", return_value=raw) as normalize:
        response = owner.post(path, headers=key(), data=fields, files=files)
        assert response.status_code == 413 and response.json() == {"code": "file_limit"}
        normalize.assert_not_called()
        owner.put(limits, json={"file_mib": 2}).raise_for_status()

        def restrict(_: object) -> bytes:
            owner.put(limits, json={"file_mib": 1}).raise_for_status()
            return raw

        normalize.side_effect = restrict
        assert (
            owner.post(path, headers=key(), data=fields, files=files).status_code == 413
        )
        normalize.assert_called_once()
    assert owner.get(limits).json()["used_bytes"] == 0


def test_refuse_ambiguous_binary_uploads(operator: TestClient) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    path = draft + "/images"
    fields, raw = picture()
    files = {"content": ("blob", raw)}
    for change in (
        {"alternative": ["One", "Two"]},
        {"revision": "01"},
        {"revision": "1.0"},
        {"other": "x"},
        {"format": "md"},
        {"alternative": " "},
        {"alternative": "a" * 4097},
    ):
        assert (
            owner.post(
                path, headers=key(), data={**fields, **change}, files=files
            ).status_code
            == 422
        )
    for extra in ({"file": ("blob", raw)}, {"sha256": ("name", b"123")}):
        assert (
            owner.post(
                path, headers=key(), data=fields, files={**files, **extra}
            ).status_code
            == 422
        )
    assert (
        owner.post(
            path, headers=key(), data=fields, files={"content": ("blob", b"")}
        ).status_code
        == 422
    )
    assert owner.post(
        path, headers=key(), data=fields, files={"content": ("blob", raw + b"x")}
    ).json() == {"code": "checksum_mismatch"}
    bad = b"not an image"
    assert owner.post(
        path,
        headers=key(),
        data={**fields, "sha256": hashlib.sha256(bad).hexdigest()},
        files={"content": ("blob", bad)},
    ).json() == {"code": "invalid_file"}
    assert (
        owner.post(
            path,
            headers=key(),
            data=fields,
            files={"content": ("blob", b"x" * 2097153)},
        ).status_code
        == 413
    )
    assert (
        owner.post(
            path,
            headers={**key(), "Content-Encoding": "gzip"},
            data=fields,
            files=files,
        ).status_code
        == 422
    )
    assert (
        owner.post(
            path, headers={**key(), "Content-Type": "multipart/form-data"}, content=b"x"
        ).status_code
        == 422
    )
    # A complete set of parts without a closing delimiter is not an upload.
    form = owner.build_request("POST", path, data=fields, files=files)
    prefix = form.read().rsplit(b"--", 2)[0]
    assert (
        owner.post(
            path,
            content=prefix,
            headers={**key(), "Content-Type": form.headers["Content-Type"]},
        ).status_code
        == 422
    )
    assert owner.post(path, json="raw").status_code == 422
    assert owner.post(path, headers=key(), data=fields, files=files).status_code == 201
