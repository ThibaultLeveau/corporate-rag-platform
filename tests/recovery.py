"""Reopen the Atlas data left by Playwright across a two-volume recovery drill."""

import os
import sys
from typing import Literal

import httpx2

from service import schemas as s

SOURCE = b"Incident P1 P1 P1 P1 : 5 minutes"


def sign_in(client: httpx2.Client, account: str) -> str:
    credentials = {
        "email": f"{account}@fr-mobile.atlas.example.com",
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


def exercise(stage: Literal["prepare", "verify"]) -> None:
    base = os.environ["BASE_URL"]
    assert base == "http://127.0.0.1:18417"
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
        scope = {
            "team_id": str(network.id),
            "document_ids": [str(selected.id)],
            "question": "Quel est le délai P1 ?",
        }
        if stage == "prepare":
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

        chats = org + "/conversations"
        (summary,) = owner.get(chats).raise_for_status().json()
        thread = chats + "/" + summary["id"]
        transcript = s.Transcript.model_validate(
            owner.get(thread).raise_for_status().json()
        )
        (turn,) = transcript.turns
        assert transcript.document_ids == [selected.id]
        assert "5 minutes" in turn.answer and "[1]" in turn.answer
        (reference,) = turn.citations
        citation = f"{org}/citations/{reference}"
        passage = s.Passage.model_validate(
            owner.get(citation).raise_for_status().json()
        )
        assert passage.title == "SECRET_D" and passage.body == SOURCE.decode()
        document = f"{org}/documents/{passage.document_id}"
        file = f"{document}/versions/{passage.version}/file"
        assert owner.get(file).raise_for_status().content == SOURCE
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
    print(
        f"Recovery {stage}: history, citation, bytes, search and revocation verified."
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        exercise("prepare")
    elif sys.argv[1:] == ["verify"]:
        exercise("verify")
    else:
        raise SystemExit("Expected prepare or verify")
