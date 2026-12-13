"""Run with fictitious accounts on an isolated local instance. No external calls."""

import base64
import hashlib
import os
import secrets
import time
from uuid import uuid4

import httpx2


def main() -> None:
    base = os.environ["BASE_URL"] + "/api/v1"
    if base not in ("http://127.0.0.1:18417/api/v1", "http://127.0.0.1:18521/api/v1"):
        raise SystemExit("Use an isolated loopback instance")
    password = secrets.token_urlsafe(24)
    with (
        httpx2.Client(base_url=base, timeout=10, trust_env=False) as operator,
        httpx2.Client(base_url=base, timeout=10, trust_env=False) as owner,
        httpx2.Client(base_url=base, timeout=10, trust_env=False) as member,
    ):
        auth = (
            operator.post(
                "session",
                json={"email": os.environ["EMAIL"], "password": os.environ["PASSWORD"]},
            )
            .raise_for_status()
            .json()
        )
        operator.headers["X-CSRF-Token"] = auth["csrf"]
        link = (
            operator.post(
                "organizations",
                json={"name": "Atlas", "email": f"owner-{uuid4()}@example.com"},
            )
            .raise_for_status()
            .json()
        )
        account = (
            owner.post(
                "invitations/accept",
                json={"name": "Ari", "token": link["token"], "password": password},
            )
            .raise_for_status()
            .json()
        )
        owner.headers["X-CSRF-Token"] = account["csrf"]
        org = "organizations/" + link["org_id"]
        branch = (
            owner.post(
                org + "/structure/branches",
                json={"name": "Engineering", "parent_id": None},
            )
            .raise_for_status()
            .json()
        )
        team = (
            owner.post(
                org + "/structure/teams",
                json={"name": "API", "parent_id": branch["id"]},
            )
            .raise_for_status()
            .json()
        )
        invitation = (
            owner.post(
                org + "/invitations",
                json={"role": "member", "email": f"member-{uuid4()}@example.com"},
            )
            .raise_for_status()
            .json()
        )
        user = (
            member.post(
                "invitations/accept",
                json={
                    "token": invitation["token"],
                    "name": "Léa",
                    "password": password,
                },
            )
            .raise_for_status()
            .json()
        )
        owner.put(
            org + "/members/" + user["id"],
            json={
                "active": True,
                "role": "member",
                "teams": [team["id"]],
                "grants": {"teams": [team["id"]]},
            },
        ).raise_for_status()
        assert member.get(org + "/access").raise_for_status().json()["teams"] == [team]
        assert member.get(org + "/generation").status_code == 403
        assert operator.get(org + "/directory").status_code == 404
        owner.put(
            org + "/generation",
            json={"provider": "Alpha", "model": "alpha", "key": "fictional-value"},
        ).raise_for_status()
        member.headers["X-CSRF-Token"] = user["csrf"]
        folder = (
            member.post(
                org + "/folders", json={"name": "Support", "team_id": team["id"]}
            )
            .raise_for_status()
            .json()
        )
        original = b"Service,Response time\nIncident P1,15 minutes"
        document = (
            member.post(
                org + "/documents",
                json={
                    "title": "Incident P1 · REF-4260",
                    "folder_id": folder["id"],
                    "team_id": team["id"],
                    "format": "csv",
                    "content": base64.b64encode(original).decode(),
                    "sha256": hashlib.sha256(original).hexdigest(),
                },
            )
            .raise_for_status()
            .json()
        )
        path = org + "/documents/" + document["id"]

        def wait_until_ready(expected: int) -> None:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                status = member.get(path).raise_for_status().json()
                if status["published"] == expected:
                    return
                if status["latest"]["state"] == "failed":
                    raise RuntimeError("Indexing failed")
                time.sleep(0.5)
            raise TimeoutError("Indexing deadline exceeded")

        wait_until_ready(1)
        member.put(
            org + "/library/tags",
            json={"document_ids": [document["id"]], "add": ["support"]},
        ).raise_for_status()
        query = {
            "folder_id": folder["id"],
            "include_subfolders": True,
            "question": "What is the response time for a P1 incident REF-4260?",
            "team_id": team["id"],
            "document_ids": [document["id"]],
        }
        assert owner.post(org + "/search", json=query).status_code == 404
        chat = member.post(org + "/answers", json=query).raise_for_status().json()
        assert chat["document_ids"] == query["document_ids"]
        answer = chat["turns"][0]
        assert "15 minutes" in answer["answer"]
        citation = org + "/citations/" + answer["citations"][0]
        source = member.get(citation).raise_for_status().json()
        assert "15 minutes" in source["body"]
        assert "REF-4260" in source["title"] and "REF-4260" not in source["body"]
        missing = (
            member.post(
                org + "/answers", json={**query, "question": "P1 delay for REF-42600?"}
            )
            .raise_for_status()
            .json()["turns"][0]
        )
        assert missing["abstained"] and not missing["citations"]
        checks = org + "/search-checks"
        witness = {**query, "passage_id": source["id"]}
        assert owner.post(checks, json=witness).status_code == 404
        key = member.post(checks, json=witness).raise_for_status().json()["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            page = (
                member.get(checks, params={"document_id": document["id"]})
                .raise_for_status()
                .json()
            )
            check = next(c for c in page["items"] if c["id"] == key)
            if check["state"] not in ("pending", "running"):
                assert check["state"] == "hit" and check["rank"] in range(1, 6)
                break
            time.sleep(0.5)
        else:
            raise TimeoutError("Retrieval check deadline exceeded")
        member.post(checks + "/" + key + "/runs").raise_for_status()
        member.delete(checks + "/" + key).raise_for_status()

        assert (
            source["location"]["address"] == "B2"
            and source["location"]["value"] == "15 minutes"
        )
        file = path + "/versions/" + str(source["version"]) + "/file?original=true"
        assert member.get(file).raise_for_status().content == original
        assert owner.get(file).status_code == owner.get(citation).status_code == 404
        versions = path + "/versions"
        replacement = b"Service,Response time\nIncident P1,25 minutes"
        member.post(
            versions,
            json={
                "format": "csv",
                "content": base64.b64encode(replacement).decode(),
                "sha256": hashlib.sha256(replacement).hexdigest(),
            },
        ).raise_for_status()
        wait_until_ready(2)
        comparison = versions + "/1/compare?against=2"
        assert owner.get(comparison).status_code == 404
        assert member.get(comparison).raise_for_status().json()["changed"] == 1
        member.post(
            versions + "/1/restore", json={"expected_latest": 2}
        ).raise_for_status()
        wait_until_ready(3)
        assert (
            member.get(versions + "/3/file?original=true").raise_for_status().content
            == original
        )
        assert member.get(citation).status_code == 404
        move = {
            "source": {"document_ids": [document["id"]]},
            "destination": {"folder_id": None, "team_id": team["id"]},
        }
        preview = (
            member.post(org + "/library/moves/preview", json=move)
            .raise_for_status()
            .json()
        )
        assert preview["gained"] == preview["lost"] == 0
        member.post(
            org + "/library/moves",
            json={**move, "confirmation": preview["confirmation"]},
        ).raise_for_status()
        assert member.post(org + "/search", json=query).status_code == 404
        for archived in (True, False):
            member.put(
                org + "/library/archive",
                json={"document_ids": [document["id"]], "archived": archived},
            ).raise_for_status()
            assert member.get(path).status_code == (404 if archived else 200)
        policy = owner.get(org + "/capture").raise_for_status().json()
        owner.put(
            org + "/capture", json={**policy, "validation": "scans"}
        ).raise_for_status()
        assert member.put(org + "/capture", json=policy).status_code == 403
        from io import BytesIO

        from PIL import Image, ImageDraw, ImageFont

        bitmap = Image.new("L", (1400, 320), "white")
        draw = ImageDraw.Draw(bitmap)
        font = ImageFont.load_default(size=55)
        draw.text((35, 40), "Intervention Atlas", font=font, fill=0)
        draw.text((35, 140), "Incident P1 : 15 minutes", font=font, fill=0)
        buffer = BytesIO()
        bitmap.save(buffer, format="PNG")
        image = buffer.getvalue()
        member.post(
            versions,
            json={
                "format": "png",
                "content": base64.b64encode(image).decode(),
                "sha256": hashlib.sha256(image).hexdigest(),
            },
        ).raise_for_status()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            latest = member.get(path).raise_for_status().json()
            assert latest["published"] == 3
            if latest["latest"].get("details", latest["latest"])["state"] == "review":
                break
            if latest["latest"]["state"] == "failed":
                raise RuntimeError("OCR failed")
            time.sleep(0.5)
        else:
            raise TimeoutError("Review deadline exceeded")
        review = versions + "/4/review"
        checked = member.get(review).raise_for_status().json()
        assert checked["total"] == 2 and owner.get(review).status_code == 404
        region = versions + "/4/regions/2"
        assert member.get(region).raise_for_status().content.startswith(b"\x89PNG")
        assert owner.get(region).status_code == 404
        before = checked["items"][1]["chunk"]["body"]
        assert "15 minutes" in before
        # The isolated demonstration standardizes punctuation on the scan.
        revised_text = "Incident P1 : 15 minutes."
        member.post(
            review,
            json={
                "action": "correct",
                "position": 2,
                "body": revised_text,
                "reason": "wording",
                "revision": checked["revision"],
            },
        ).raise_for_status()
        revised = member.get(review).raise_for_status().json()
        assert revised["items"][1]["chunk"]["location"]["corrected"]
        corrections = versions + "/4/corrections?position=2"
        edit = member.get(corrections).raise_for_status().json()["items"][0]
        assert edit["before"] == before and edit["after"] == revised_text
        assert edit["reason"] == "wording" and edit["revision"] == revised["revision"]
        assert owner.get(corrections).status_code == 404
        member.post(
            review, json={"action": "approve", "revision": revised["revision"]}
        ).raise_for_status()
        wait_until_ready(4)
        assert (
            member.get(region).raise_for_status().headers["content-type"] == "image/png"
        )
        # Reconnect to a resumable import using the same request ID and hash.
        batches = org + "/imports"
        raw = b"Atlas extension 150"
        plan = {
            "team_id": team["id"],
            "request_id": str(uuid4()),
            "files": [
                {
                    "path": "Support/Oncall.txt",
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "size": len(raw),
                }
            ],
        }
        assert owner.post(batches, json=plan).status_code == 404
        batch_id = member.post(batches, json=plan).raise_for_status().json()["id"]
        batch = batches + "/" + batch_id
        assert owner.get(batch).status_code == 404
        assert (
            member.post(batches, json=plan).raise_for_status().json()["id"] == batch_id
        )
        for item in member.get(batch).raise_for_status().json()["items"]:
            if item["state"] == "waiting" and not item["collision"]:
                result = (
                    member.put(
                        batch + "/items/" + str(item["position"]),
                        json={"content": base64.b64encode(raw).decode()},
                    )
                    .raise_for_status()
                    .json()
                )
                assert result["document_id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            progress = member.get(batch).raise_for_status().json()
            if progress["ready"] == progress["total"]:
                break
            assert not progress["failed"]
            time.sleep(0.25)
        else:
            raise TimeoutError("Import deadline exceeded")
        member.delete(batch).raise_for_status()
        assert member.get(
            org + "/documents/" + progress["items"][0]["document_id"]
        ).is_success
        drafts = org + "/article-drafts"
        draft = (
            member.post(drafts, json={"team_id": team["id"], "title": "Support"})
            .raise_for_status()
            .json()
        )
        working = drafts + "/" + draft["id"]
        assert owner.get(working).status_code == 404
        digest = (
            member.post(
                working + "/images",
                json={
                    "format": "png",
                    "content": base64.b64encode(image).decode(),
                    "sha256": hashlib.sha256(image).hexdigest(),
                },
            )
            .raise_for_status()
            .json()["sha256"]
        )
        body = f"# Support\n\nIncident P1. 15 minutes.\n\n![Atlas](media/{digest})"
        saved = (
            member.put(
                working,
                json={
                    "revision": draft["revision"],
                    "title": "Support",
                    "markdown": body,
                },
            )
            .raise_for_status()
            .json()
        )
        submitted = (
            member.post(working + "/publish", json={"revision": saved["revision"]})
            .raise_for_status()
            .json()
        )
        article = org + "/documents/" + submitted["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            state = member.get(article).raise_for_status().json()
            if state["published"] == 1:
                break
            assert state["latest"]["state"] in ("pending", "indexing")
            time.sleep(0.25)
        else:
            raise TimeoutError("Article deadline exceeded")
        source = article + "/versions/1/article"
        assert member.get(source).raise_for_status().json()["markdown"] == body
        picture = source + "/images/" + digest
        assert (
            hashlib.sha256(member.get(picture).raise_for_status().content).hexdigest()
            == digest
        )
        assert owner.get(picture).status_code == 404
        diagnostic = article + "/versions/1/diagnostic"
        measures = member.get(diagnostic).raise_for_status().json()
        assert (
            measures["phase"] == "publication"
            and measures["window_count"] >= measures["quality"]["passages"]
        )
        assert owner.get(diagnostic).status_code == 404
        tracked = (
            member.get(org + "/ingestion", params={"view": "ready", "title": "Support"})
            .raise_for_status()
            .json()
        )
        assert submitted["id"] in [item["document_id"] for item in tracked["items"]]
        policy = article + "/maintenance"
        assert owner.get(policy).status_code == 404
        candidates = member.get(policy + "/contributors").raise_for_status().json()
        assert user["id"] in [p["id"] for p in candidates["items"]]
        plan = {
            "steward_id": user["id"],
            "review_at": "2098-01-01T10:00:00Z",
            "expires_at": "2099-01-01T10:00:00Z",
        }
        revision = member.get(policy).raise_for_status().json()["revision"]
        member.put(policy, json={**plan, "revision": revision}).raise_for_status()
        queue = (
            member.get(org + "/maintenance", params={"view": "mine"})
            .raise_for_status()
            .json()
        )
        (assigned,) = queue["items"]
        assert assigned["id"] == submitted["id"]
        decision = {
            "revision": assigned["revision"],
            "expected_version": assigned["published"],
            "review_at": None,
        }
        checked = (
            member.post(policy + "/confirm", json=decision).raise_for_status().json()
        )
        assert member.post(policy + "/confirm", json=decision).status_code == 409
        expired = (
            member.post(policy + "/expire", json={"revision": checked["revision"]})
            .raise_for_status()
            .json()
        )
        assert expired["expired"] and member.get(picture).status_code == 404
        member.put(
            policy, json={**plan, "revision": expired["revision"], "renew": True}
        ).raise_for_status()
        assert member.get(picture).is_success
        for client in (member, owner, operator):
            client.delete("session").raise_for_status()
        print("Team, answer, citation, comparison, restoration and denials verified.")


if __name__ == "__main__":
    main()
