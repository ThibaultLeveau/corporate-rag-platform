"""Reopen the Atlas data left by Playwright across a two-volume recovery drill."""

import base64
import hashlib
import os
import sys
import time
from typing import Literal
from uuid import uuid4

import httpx2

from service import schemas as s

SOURCE = b"Incident P1 P1 P1 P1 : 5 minutes"
PART_SIZE = 1024**2
TRANSFER = (b"A" * PART_SIZE) + SOURCE


def sign_in(
    client: httpx2.Client, account: str, *, group: str = "", project: str | None = None
) -> str:
    project = project or os.environ.get("RECOVERY_PROJECT", "fr-mobile")
    assert project in ("fr-mobile", "fr-desktop", "en-mobile", "en-desktop")
    credentials = {
        "email": f"{account}@{project}.{group}atlas.example.com",
        "password": os.environ["TEST_PASSWORD"],
    }
    profile = s.Profile.model_validate(
        client.post("session", json=credentials).raise_for_status().json()
    )
    client.headers["X-CSRF-Token"] = profile.csrf
    org = next(o for o in profile.organizations if o.name == "Atlas")
    path = f"organizations/{org.id}"
    client.post(path + "/select").raise_for_status()
    return path


def wait_for_publication(client: httpx2.Client, document: str, expected: int) -> None:
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        row = s.Document.model_validate(client.get(document).raise_for_status().json())
        if row.published == expected:
            return
        assert row.latest.state != "failed"
        time.sleep(0.25)
    raise TimeoutError("publication")


def verify_article(
    stage: Literal["prepare", "verify"], author: httpx2.Client, outsider: httpx2.Client
) -> None:
    org = sign_in(author, "lea", group="articles.")
    assert sign_in(outsider, "camille", group="articles.") == org
    (document,) = s.Library.model_validate(
        author.get(org + "/documents").raise_for_status().json()
    ).items
    assert document.article and document.published == 2
    path = f"{org}/documents/{document.id}"
    check = path + "/versions/2/diagnostic"
    diagnostics = author.get(check).raise_for_status().json()
    assert diagnostics["quality"]["passages"] == document.latest.passage_count
    assert diagnostics["activation"]["publisher"] == "Léa Bernard"
    assert diagnostics["activation"]["at"]
    assert (
        diagnostics["phase"] == "publication"
        and diagnostics["timings_ms"]["embedding"] is not None
    )
    assert outsider.get(check).status_code == 404
    article = path + "/versions/2/article"
    edition = author.get(article).raise_for_status().json()
    markdown = edition["markdown"]
    assert (
        edition["structure"]["schema_version"] == 1 and edition["structure"]["blocks"]
    )
    assert "20 minutes" in markdown
    ids = {b["id"] for b in edition["structure"]["blocks"]}
    passages = author.get(path + "/passages").raise_for_status().json()
    assert passages and all(p["origin"]["article_block_id"] in ids for p in passages)
    digest = markdown.split("](media/")[1].split(")")[0]
    if stage == "prepare":
        author.post(path + "/draft", json={"expected_latest": 2}).raise_for_status()
    drafts = org + "/article-drafts"
    entries = author.get(drafts).raise_for_status().json()["items"]
    (entry,) = [item for item in entries if item["document_id"] == str(document.id)]
    independent = [item for item in entries if item["document_id"] is None]
    assert len(entries) == 3 and len(independent) == 2
    assert (
        independent[0]["folder_id"]
        and independent[0]["folder_id"] == independent[1]["folder_id"]
    )
    copy_title = (
        "Atlas incident"
        if os.environ.get("RECOVERY_PROJECT", "").startswith("en-")
        else "Incident Atlas"
    )
    for item in independent:
        private = drafts + "/" + item["id"]
        expected = "15 minutes" if item["title"] == copy_title else "30 minutes"
        assert expected in author.get(private).raise_for_status().json()["markdown"]
        assert outsider.get(private).status_code == 404
    assert sum(item["title"] == copy_title for item in independent) == 1
    draft = drafts + "/" + entry["id"]
    resumed = author.get(draft).raise_for_status().json()
    assert (
        resumed["markdown"] == markdown and resumed["structure"] == edition["structure"]
    )
    for target in [draft, article]:
        image = target + "/images/" + digest
        assert (
            hashlib.sha256(author.get(image).raise_for_status().content).hexdigest()
            == digest
        )
        assert (
            outsider.get(target).status_code == outsider.get(image).status_code == 404
        )
    assert outsider.get(drafts).raise_for_status().json()["total"] == 0
    for client in (author, outsider):
        client.delete("session").raise_for_status()


def verify_attachment(
    stage: Literal["prepare", "verify"], author: httpx2.Client, outsider: httpx2.Client
) -> None:
    org = sign_in(author, "lea", group="attachments.")
    assert sign_in(outsider, "camille", group="attachments.") == org
    if stage == "prepare":
        assert author.get(org + "/documents").raise_for_status().json()["total"] == 0
        user = author.get("session").raise_for_status().json()["id"]
        team = next(
            item["id"]
            for item in outsider.get(org + "/directory")
            .raise_for_status()
            .json()["teams"]
            if item["name"] == "API"
        )
        outsider.put(
            org + "/members/" + user,
            json={"role": "member", "active": True, "teams": [team], "grants": {}},
        ).raise_for_status()
    (document,) = s.Library.model_validate(
        author.get(org + "/documents").raise_for_status().json()
    ).items
    assert document.article and document.published == 1
    url = f"{org}/documents/{document.id}/versions/1/article"
    (file,) = author.get(url).raise_for_status().json()["attachments"]
    assert file["state"] == "ready" and file["downloadable"]
    proof = (
        author.get(f"{org}/documents/{document.id}/passages")
        .raise_for_status()
        .json()[-1]
    )
    assert proof["origin"]["attachment"] == {
        "id": file["id"],
        "position": 1,
        "filename": file["filename"],
        "downloadable": True,
    }
    citation = org + "/citations/" + proof["id"]
    assert (
        author.get(citation).raise_for_status().json() == proof
        and "12 minutes" in proof["body"]
    )
    assert outsider.get(citation).status_code == 404
    target = org + "/article-attachments/" + file["id"]
    for path in (target, target + "/file"):
        q = f"?document_id={document.id}&version=1"
        assert outsider.get(path + q).status_code == 404
        result = author.get(path + q).raise_for_status()
        value = (
            result.text if path.endswith("/file") else result.json()["items"][0]["body"]
        )
        expected = (
            "API channel. Notify the lead after 12 minutes."
            if os.environ.get("RECOVERY_PROJECT", "").startswith("en-")
            else "Canal API. Prévenir le responsable après 12 minutes."
        )
        assert value == expected
    for client in (author, outsider):
        client.delete("session").raise_for_status()


def verify_review(
    stage: Literal["prepare", "verify"], author: httpx2.Client, peer: httpx2.Client
) -> None:
    org = sign_in(author, "lea", group="reviews.")
    assert sign_in(peer, "camille", group="reviews.") == org
    inbox = org + "/article-reviews"
    if stage == "prepare":
        # Playwright revoked the author's grant during the first discussion.
        assert peer.get(inbox).raise_for_status().json()["total"] == 0
        user = author.get("session").raise_for_status().json()["id"]
        team = next(
            item["id"]
            for item in peer.get(org + "/directory").raise_for_status().json()["teams"]
            if item["name"] == "API"
        )
        peer.put(
            org + "/members/" + user,
            json={
                "role": "member",
                "active": True,
                "teams": [team],
                "grants": {"teams": [team]},
            },
        ).raise_for_status()
        assert peer.get(inbox).raise_for_status().json()["total"] == 0
        (draft,) = (
            author.get(org + "/article-drafts").raise_for_status().json()["items"]
        )
        request = (
            author.post(
                org + "/article-drafts/" + draft["id"] + "/reviews",
                json={
                    "revision": draft["revision"],
                    "reviewer_id": peer.get("session").raise_for_status().json()["id"],
                },
                headers={"Idempotency-Key": str(uuid4())},
            )
            .raise_for_status()
            .json()
        )
        peer.post(
            inbox + "/" + request["id"] + "/comments",
            json={"revision": request["revision"], "text": "Atlas P1 OK"},
            headers={"Idempotency-Key": str(uuid4())},
        ).raise_for_status()
    (review,) = peer.get(inbox).raise_for_status().json()["items"]
    assert peer.get(org + "/article-drafts/" + review["draft_id"]).status_code == 404
    for client in (author, peer):
        data = client.get(inbox + "/" + review["id"]).raise_for_status().json()
        assert data["total"] == 1 and data["comments"][0]["text"] == "Atlas P1 OK"
        assert "15 minutes" in data["markdown"]
        assert client.get(org + "/documents").raise_for_status().json()["total"] == 0
        client.delete("session").raise_for_status()


def verify_deadlines(
    stage: Literal["prepare", "verify"], owner: httpx2.Client, reader: httpx2.Client
) -> None:
    org = sign_in(owner, "camille", group="maintenance.")
    assert sign_in(reader, "lea", group="maintenance.") == org
    queue = org + "/maintenance"
    (entry,) = (
        owner.get(queue, params={"view": "mine"}).raise_for_status().json()["items"]
    )
    assert entry["steward"]["name"] == "Camille Durand"
    assert entry["reviewed_at"] == "2026-03-17T09:45:00Z"
    assert entry["reviewed_version"] == 1 and entry["reviewed_by"] == entry["steward"]
    path = org + "/documents/" + entry["id"]
    if stage == "prepare":
        assert entry["review_at"] == "2033-01-01T10:00:00Z"
        owner.post(
            path + "/maintenance/expire", json={"revision": entry["revision"]}
        ).raise_for_status()
    (expired,) = (
        owner.get(queue, params={"view": "expired"}).raise_for_status().json()["items"]
    )
    assert expired["id"] == entry["id"] and expired["expired"]
    assert expired["expires_at"] == "2026-03-17T10:00:00Z"
    # Immediate expiry cancels a future review. Restoration must not reinstate it.
    assert expired["review_at"] is None
    assert reader.get(queue).raise_for_status().json()["total"] == 0
    for client in (owner, reader):
        assert (
            client.get(path).status_code
            == client.get(path + "/versions/1/file").status_code
            == 404
        )
        client.delete("session").raise_for_status()


def resume_transfer(
    stage: Literal["prepare", "verify"],
    owner: httpx2.Client,
    outsider: httpx2.Client,
    org: str,
    batch: str,
) -> None:
    def send(url: str, part: int, data: bytes) -> None:
        owner.put(
            f"{url}/parts/{part}",
            content=data,
            headers={
                "Content-Type": "application/octet-stream",
                "X-Part-SHA256": hashlib.sha256(data).hexdigest(),
            },
        ).raise_for_status()

    if stage == "prepare":
        slot = owner.put(batch + "/items/1/upload").raise_for_status().json()
        # A hole before the last part exercises sparse file recovery.
        send(org + "/uploads/" + slot["id"], 2, TRANSFER[PART_SIZE:])
    item = owner.get(batch).raise_for_status().json()["items"][0]
    assert item["sha256"] == hashlib.sha256(TRANSFER).hexdigest()
    assert item["received_bytes"] == len(SOURCE)
    url = org + "/uploads/" + item["upload_id"]
    assert owner.get(url).raise_for_status().json()["missing"] == [1]
    assert outsider.get(url).status_code == 404
    if stage == "verify":
        send(url, 1, TRANSFER[:PART_SIZE])
        assert owner.put(url + "/complete").raise_for_status().json()["verified"]
        assert owner.post(batch + "/cancel").raise_for_status().json()["skipped"] == 1
        assert owner.get(url).status_code == 404
        owner.delete(batch).raise_for_status()


def exercise(stage: Literal["prepare", "verify"]) -> None:
    base = os.environ["BASE_URL"]
    port = 18521 if os.environ.get("RECOVERY_PROJECT") == "fr-desktop" else 18417
    assert base == f"http://127.0.0.1:{port}"
    with (
        httpx2.Client(base_url=base + "/api/v1", timeout=10, trust_env=False) as owner,
        httpx2.Client(base_url=base + "/api/v1", timeout=10, trust_env=False) as lea,
    ):
        org = sign_in(owner, "camille")
        assert sign_in(lea, "lea") == org
        directory = s.Directory.model_validate(
            owner.get(org + "/directory").raise_for_status().json()
        )
        network = next(t for t in directory.teams if t.name == "Réseau")
        (selected,) = s.Library.model_validate(
            owner.get(
                org + "/documents",
                params={"team_id": str(network.id), "published_only": True},
            )
            .raise_for_status()
            .json()
        ).items
        if stage == "prepare":
            folder_id = (
                owner.post(
                    org + "/folders",
                    json={"team_id": str(network.id), "name": "Network"},
                )
                .raise_for_status()
                .json()["id"]
            )
            move = {
                "source": {"document_ids": [str(selected.id)]},
                "destination": {"team_id": str(network.id), "folder_id": folder_id},
            }
            preview = (
                owner.post(org + "/library/moves/preview", json=move)
                .raise_for_status()
                .json()
            )
            owner.post(
                org + "/library/moves",
                json={**move, "confirmation": preview["confirmation"]},
            ).raise_for_status()
            owner.put(
                org + "/library/tags",
                json={"document_ids": [str(selected.id)], "add": ["network"]},
            ).raise_for_status()
        (folder,) = owner.get(org + "/folders").raise_for_status().json()["items"]
        assert folder["name"] == "Network"
        assert (
            owner.get(
                org + "/documents", params={"tag": "network", "folder_id": folder["id"]}
            )
            .raise_for_status()
            .json()["total"]
            == 1
        )
        assert (
            lea.get(org + "/documents", params={"folder_id": folder["id"]}).status_code
            == 404
        )
        batches = org + "/imports"
        if stage == "prepare":
            owner.post(
                batches,
                json={
                    "request_id": str(uuid4()),
                    "preview_only": True,
                    "team_id": str(network.id),
                    "folder_id": folder["id"],
                    "files": [
                        {
                            "path": "Import/Note.txt",
                            "size": len(TRANSFER),
                            "sha256": hashlib.sha256(TRANSFER).hexdigest(),
                        }
                    ],
                },
            ).raise_for_status()
        pending = (
            owner.get(batches, params={"status": "receiving"}).raise_for_status().json()
        )
        (plan,) = pending["items"]
        batch = batches + "/" + plan["id"]
        assert plan["preview_only"] and owner.get(batch).json()["preview_only"]
        assert lea.get(batch).status_code == 404
        resume_transfer(stage, owner, lea, org, batch)
        scope = {
            "folder_id": folder["id"],
            "include_subfolders": True,
            "team_id": str(network.id),
            "document_ids": [str(selected.id)],
            "question": "Quel est le délai P1 ?",
        }
        selected_document = f"{org}/documents/{selected.id}"
        versions = selected_document + "/versions"
        if stage == "prepare":
            updated = b"Incident P1 : 35 minutes"
            owner.post(
                versions,
                json={
                    "format": "txt",
                    "content": base64.b64encode(updated).decode(),
                    "sha256": hashlib.sha256(updated).hexdigest(),
                },
            ).raise_for_status()
            wait_for_publication(owner, selected_document, 2)
            owner.post(
                versions + "/1/restore", json={"expected_latest": 2}
            ).raise_for_status()
            wait_for_publication(owner, selected_document, 3)
            for purpose in ("generation", "embedding"):
                owner.put(
                    org + "/providers/" + purpose,
                    json={"provider": "Mistral", "key": "fixture-" + purpose},
                ).raise_for_status()
            owner.post(
                org + "/invitations",
                json={"email": "recovery@example.com", "role": "member"},
            ).raise_for_status()
            owner.post(org + "/answers", json=scope).raise_for_status()
        else:
            assert not directory.invitations
            # This also exercises the original application encryption key.
            owner.post(org + "/generation/test").raise_for_status()
            for purpose, model in [
                ("generation", "mistral-small-latest"),
                ("embedding", "mistral-embed"),
            ]:
                owner.post(
                    org + "/providers/" + purpose + "/test",
                    json={"provider": "Mistral", "model": model},
                ).raise_for_status()

        latest = s.Document.model_validate(
            owner.get(selected_document).raise_for_status().json()
        ).latest
        assert (
            latest.number == 3
            and latest.restored_from == 1
            and latest.reused_count == 1
        )
        comparison = versions + "/1/compare?against=3"
        assert owner.get(comparison).raise_for_status().json()["total"] == 0
        assert owner.get(versions + "/1/file").status_code == 404
        assert lea.get(comparison).status_code == 404
        chats = org + "/conversations"
        (summary,) = owner.get(chats).raise_for_status().json()
        thread = chats + "/" + summary["id"]
        transcript = s.Transcript.model_validate(
            owner.get(thread).raise_for_status().json()
        )
        (turn,) = transcript.turns
        assert transcript.document_ids == [selected.id]
        assert (
            str(transcript.folder_id) == folder["id"] and transcript.include_subfolders
        )
        assert "5 minutes" in turn.answer and "[1]" in turn.answer
        (reference,) = turn.citations
        checks = org + "/search-checks"
        if stage == "prepare":
            owner.post(
                checks, json={**scope, "passage_id": str(reference)}
            ).raise_for_status()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            (check,) = s.CheckPage.model_validate(
                owner.get(checks).raise_for_status().json()
            ).items
            if check.state not in ("pending", "running"):
                assert (
                    check.rank == 1
                    and check.passage_id == reference
                    and check.document_ids == [selected.id]
                )
                break
            time.sleep(0.25)
        else:
            raise TimeoutError("restored search check")
        assert lea.get(checks).raise_for_status().json()["total"] == 0
        assert lea.delete(f"{checks}/{check.id}").status_code == 404
        citation = f"{org}/citations/{reference}"
        passage = s.Passage.model_validate(
            owner.get(citation).raise_for_status().json()
        )
        assert passage.title == "SECRET_D" and passage.body == SOURCE.decode()
        document = f"{org}/documents/{passage.document_id}"
        file = f"{document}/versions/{passage.version}/file"
        assert owner.get(file).raise_for_status().content == SOURCE
        note = f"{document}/versions/{passage.version}/note"
        if stage == "prepare":
            owner.put(
                note, json={"revision": None, "text": "Deadline approved"}
            ).raise_for_status()
        assert owner.get(note).raise_for_status().json()["text"] == "Deadline approved"
        assert lea.get(note).status_code == 404
        (result,) = owner.post(org + "/search", json=scope).raise_for_status().json()
        assert result["id"] == str(reference)
        for url in (thread, citation, document, file, document + "/passages"):
            denied = lea.get(url)
            assert denied.status_code == 404 and denied.json() == {"code": "not_found"}
        assert lea.post(org + "/search", json=scope).status_code == 404
        assert not lea.get(chats).raise_for_status().json()
        library = s.Library.model_validate(
            lea.get(org + "/documents").raise_for_status().json()
        )
        assert sorted(item.title for item in library.items) == [
            "Annuaire commun",
            "Grille commerciale",
        ]
        for client in (owner, lea):
            client.delete("session").raise_for_status()
        verify_article(stage, lea, owner)
        verify_attachment(stage, lea, owner)
        verify_review(stage, lea, owner)
        verify_deadlines(stage, owner, lea)
    print(
        f"Recovery {stage}: history, citation, bytes, upload resumption, articles, drafts, attachments, reviews, expiry, search and revocation verified."
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        exercise("prepare")
    elif sys.argv[1:] == ["verify"]:
        exercise("verify")
    else:
        raise SystemExit("Expected prepare or verify")
