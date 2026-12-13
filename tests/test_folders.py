"""Private folders, move previews and archive isolation on PostgreSQL."""

import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from service import embeddings, generation, ingestion
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def folder(
    client: TestClient, org: str, name: str, parent: str | None = None, **scope: str
) -> str:
    result = client.post(
        org + "/folders", json={"name": name, "parent_id": parent, **scope}
    )
    assert result.status_code == 201, result.text
    return str(result.json()["id"])


def test_folder_retrieval_and_history(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Operations")
    child = folder(owner, org, "On-call", root)
    distractors = "\n".join(
        f"# Other {n}\nP1 P1 P1 P1 P1 : 99 minutes. OTHER" for n in range(40)
    )
    competitor = publish(owner, org, "Other", distractors.encode(), "md")
    chosen = publish(
        owner, org, "Handbook", b"P1 escalade : 15 minutes.", folder_id=child
    )
    extra = publish(owner, org, "Contacts", b"Annuaire", folder_id=root)
    drain()
    scope: dict[str, str | bool] = {"folder_id": root, "include_subfolders": True}
    query = {"question": "P1", **scope}
    initial = owner.post(org + "/search", json={"question": "P1"}).json()
    assert {p["document_id"] for p in initial} == {competitor}
    assert (
        owner.post(org + "/search", json={"question": "P1", "folder_id": root}).json()
        == []
    )
    response = owner.post(org + "/search", json=query)
    assert response.is_success
    assert [p["document_id"] for p in response.json()] == [chosen]
    recall = [
        float(any(p["document_id"] == chosen for p in hits[:5]))
        for hits in [initial, response.json()]
    ]
    print("Folder Recall@5 unfiltered / filtered", *recall)
    assert recall == [0.0, 1.0]
    assert (
        owner.get(org + "/documents", params={"folder_id": root}).json()["total"] == 1
    )
    assert (
        owner.get(org + "/documents", params={**scope, "limit": 1}).json()["total"] == 2
    )
    assert (
        owner.get(
            org + "/documents", params={**scope, "document_ids": [chosen, extra]}
        ).json()["total"]
        == 2
    )
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        result = owner.post(org + "/answers", json=query)
        assert result.is_success, result.text
        assert json.loads(sent.call_args.args[-1])["passages"] == [
            {"source": 1, "text": "P1 escalade : 15 minutes."}
        ]
    chat = result.json()
    assert chat["folder_id"] == root and chat["include_subfolders"]
    assert owner.get(org + "/conversations").json()[0]["folder_id"] == root
    with patch.object(embeddings, "encode") as embedded:
        invalid: list[dict[str, object]] = [
            {"include_subfolders": True},
            {**scope, "document_ids": [chosen, competitor]},
            {"folder_id": str(uuid4())},
        ]
        for bad in invalid:
            assert owner.post(
                org + "/answers", json={"question": "P1", **bad}
            ).status_code in (404, 422)
        for changed in [{}, {"folder_id": root}, {"folder_id": child}]:
            assert (
                owner.post(
                    org + "/answers",
                    json={"conversation_id": chat["id"], "question": "P1", **changed},
                ).status_code
                == 404
            )
        embedded.assert_not_called()
    move = {"source": {"document_ids": [chosen]}, "destination": {"folder_id": None}}
    preview = owner.post(org + "/library/moves/preview", json=move).json()
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert owner.get(org + "/conversations/" + chat["id"]).status_code == 404
    assert owner.get(org + "/conversations").json() == []
    assert owner.post(org + "/search", json=query).json() == []


def test_private_folders_and_tags(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator, "Outside")
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    peer = create(owner, org, "teams", "Network", root)
    lea = add(owner, org)
    assign(owner, org, lea, [api])
    assign(owner, org, owner, [peer], role="owner")
    hidden = folder(owner, org, "Hidden", team_id=peer)
    foreign = folder(other, outside, "Foreign")
    allowed = folder(lea, org, "Allowed", team_id=api)
    common = folder(owner, org, "Common")
    first = publish(lea, org, "Day", b"P1", team_id=api, folder_id=allowed)
    second = publish(lea, org, "Night", b"P1", team_id=api)
    hidden_doc = publish(
        owner, org, "Hidden", b"SECRET", team_id=peer, folder_id=hidden
    )
    drain()
    assert owner.put(
        org + "/library/tags", json={"document_ids": [hidden_doc], "add": ["Hidden"]}
    ).is_success
    assert lea.get(org + "/folders", params={"branch_id": root}).json()["total"] == 1
    assert lea.get(org + "/folders", params={"team_id": peer}).status_code == 404
    assert lea.get(org + "/folders", params={"limit": 1}).json()["total"] == 2
    for target in [hidden, foreign, common]:
        assert (
            lea.post(
                org + "/search",
                json={"question": QUESTION, "folder_id": target, "team_id": api},
            ).status_code
            == 404
        )
        assert (
            lea.get(
                org + "/documents", params={"team_id": api, "folder_id": target}
            ).status_code
            == 404
        )
        bad = {"team_id": api, "folder_id": target, "title": "Other", **file(b"Other")}
        assert lea.post(org + "/documents", json=bad).status_code == 404
        assert (
            lea.post(
                org + "/folders",
                json={"team_id": api, "parent_id": target, "name": "Other"},
            ).status_code
            == 404
        )
        assert (
            lea.post(
                org + "/library/moves/preview",
                json={
                    "source": {"document_ids": [first]},
                    "destination": {"team_id": api, "folder_id": target},
                },
            ).status_code
            == 404
        )
    for target in [hidden, foreign]:
        assert lea.delete(org + "/folders/" + target).status_code == 404
        assert (
            lea.put(org + "/folders/" + target, json={"name": "New"}).status_code == 404
        )
    assert lea.delete(org + "/folders/" + common).status_code == 403
    assert (
        lea.put(
            org + "/library/tags",
            json={"document_ids": [first, hidden_doc], "add": ["Bad"]},
        ).status_code
        == 404
    )
    assert lea.get(org + "/library/tags").json()["total"] == 0
    assert lea.put(
        org + "/library/tags",
        json={"document_ids": [first, second], "add": [" On-call ", "OPS", "ops"]},
    ).is_success
    assert lea.put(
        org + "/library/tags", json={"document_ids": [second], "remove": ["ops"]}
    ).is_success
    assert lea.get(org + "/library/tags").json() == {
        "items": ["on-call", "ops"],
        "total": 2,
    }
    assert lea.get(org + "/documents", params={"tag": "OPS"}).json()["total"] == 1
    assert lea.get(org + "/documents", params={"tag": "hidden"}).json()["total"] == 0
    for target in [common, hidden, foreign]:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("UPDATE documents SET folder_id=:folder WHERE id=:doc"),
                {"folder": target, "doc": first},
            )
    # Losing the team revokes access to its directory and all tag suggestions.
    assign(owner, org, lea, [])
    assert lea.get(org + "/folders").json()["total"] == 1
    assert lea.get(org + "/library/tags").json()["items"] == []
    assert lea.get(org + "/documents", params={"folder_id": allowed}).status_code == 404


def test_transfer_changes_readers_and_seals_prior_versions(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    network = create(owner, org, "teams", "Network", root)
    lea = add(owner, org)
    reader = add(owner, org)
    assign(owner, org, owner, [api, network], role="owner")
    assign(owner, org, lea, [api])
    assign(owner, org, reader, [network])
    old = folder(owner, org, "Escalation", team_id=api)
    child = folder(owner, org, "Contacts", old, team_id=api)
    new = folder(owner, org, "Runbooks", team_id=network)
    doc = publish(
        owner,
        org,
        "Support",
        b"OLD INTERNAL : P1 90 minutes.",
        team_id=api,
        folder_id=child,
    )
    url = org + "/documents/" + doc
    drain()
    assert owner.post(url + "/versions", json=file(b"P1 : 15 minutes.")).is_success
    drain()
    chat = lea.post(
        org + "/answers",
        json={"folder_id": old, "include_subfolders": True, "question": QUESTION},
    ).json()
    citation = org + "/citations/" + chat["turns"][0]["citations"][0]
    assert lea.get(citation).is_success
    move = {
        "source": {"folder_id": old},
        "destination": {"team_id": network, "folder_id": new},
    }
    route = org + "/library/moves"
    assert lea.post(route + "/preview", json=move).status_code == 404
    assert reader.post(route + "/preview", json=move).status_code == 404
    preview = owner.post(route + "/preview", json=move)
    assert preview.is_success, preview.text
    result = preview.json()
    assert result["documents"] == 1 and result["folders"] == 2
    assert result["gained"] == 1 and result["lost"] == 1 and result["changes_audience"]
    assert profile(lea)["email"] not in preview.text
    assert owner.post(route, json=move).status_code == 422
    confirmation = {**move, "confirmation": result["confirmation"]}
    # Identical reader counts, different people. No stale acceptance.
    assign(owner, org, lea, [network])
    assign(owner, org, reader, [api])
    assert owner.post(route, json=confirmation).status_code == 409
    assert reader.get(url).is_success
    assert lea.get(url).status_code == 404
    confirmation["confirmation"] = owner.post(route + "/preview", json=move).json()[
        "confirmation"
    ]

    def confirm() -> int:
        return owner.post(route, json=confirmation).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(
            f.result() for f in [pool.submit(confirm), pool.submit(confirm)]
        ) == [200, 409]
    assert reader.get(url).status_code == 404
    assert reader.get(url + "/versions/2/file").status_code == 404
    assert reader.get(citation).status_code == 404
    assert (
        reader.get(org + "/documents", params={"folder_id": child}).status_code == 404
    )
    assert lea.get(url).json()["team_id"] == network
    assert lea.get(url + "/versions/2/file").content == b"P1 : 15 minutes."
    assert [v["number"] for v in lea.get(url + "/versions").json()] == [2]
    assert lea.get(url + "/versions/1/compare?against=2").status_code == 404
    assert (
        lea.post(url + "/versions/1/restore", json={"expected_latest": 2}).status_code
        == 404
    )
    listing = lea.get(
        org + "/documents", params={"folder_id": new, "include_subfolders": True}
    )
    assert listing.json()["total"] == 1
    assign(owner, org, lea, [api])
    assert lea.get(org + "/conversations/" + chat["id"]).status_code == 404
    assert lea.get(citation).status_code == 404


def test_archive_rechecks_direct_access_context_and_model(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Engineering")
    child = folder(owner, org, "Support", root)
    doc = publish(owner, org, "Support", b"P1 : 15 minutes.", folder_id=child)
    reader = add(owner, org)
    url = org + "/documents/" + doc
    archive = org + "/library/archive"
    change = {"folder_id": root, "archived": True}
    restore = {**change, "archived": False}
    assert owner.put(archive, json=change).status_code == 409
    drain()
    chat = reader.post(org + "/answers", json={"question": QUESTION}).json()
    citation = org + "/citations/" + chat["turns"][0]["citations"][0]
    assert reader.put(archive, json=change).status_code == 403

    def suspend(*args: object) -> str:
        assert owner.put(archive, json=change).is_success
        return '{"claims":[{"text":"15 minutes","source":1,"quote":"15 minutes"}]}'

    with patch.object(generation, "complete", suspend):
        denied = reader.post(
            org + "/answers", json={"question": QUESTION, "conversation_id": chat["id"]}
        )
        assert denied.status_code == 404 and "15 minutes" not in denied.text
    assert reader.get(org + "/folders?archived=true").json()["total"] == 0
    assert owner.get(org + "/folders?archived=true").json()["total"] == 1
    assert owner.get(org + "/folders").json()["total"] == 0
    assert owner.get(org + "/documents?archived=true").json()["total"] == 0
    for target in [
        citation,
        url,
        url + "/passages",
        url + "/versions",
        url + "/versions/1/file",
    ]:
        assert owner.get(target).status_code == 404
    assert reader.get(org + "/conversations").json() == []
    assert reader.get(org + "/conversations/" + chat["id"]).status_code == 404
    assert (
        owner.put(archive, json={"document_ids": [doc], "archived": False}).status_code
        == 404
    )
    with patch.object(embeddings, "encode") as embedded:
        assert owner.post(org + "/search", json={"question": QUESTION}).json() == []
        assert (
            owner.post(
                org + "/search", json={"question": QUESTION, "folder_id": root}
            ).status_code
            == 404
        )
        assert (
            owner.post(
                org + "/search", json={"question": QUESTION, "document_ids": [doc]}
            ).status_code
            == 404
        )
        embedded.assert_not_called()
    assert owner.put(archive, json=restore).is_success
    assert reader.get(citation).is_success
    assert reader.get(url + "/versions/1/file").content == b"P1 : 15 minutes."
    assert owner.put(archive, json={"document_ids": [doc], "archived": True}).is_success
    archived = owner.get(org + "/documents?archived=true").json()
    assert archived["total"] == 1 and archived["items"][0]["archived"] is True
    assert reader.get(org + "/documents?archived=true").json()["total"] == 0
    assert owner.put(archive, json=change).json()["code"] == "nested_archive"
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE versions SET profile='retired' WHERE document_id=:doc"),
            {"doc": doc},
        )
    unarchive = {"document_ids": [doc], "archived": False}
    assert owner.put(archive, json=unarchive).json()["code"] == "archive_reindex"
    assert reader.get(url).status_code == 404
    assert owner.put(archive, json={**unarchive, "reindex": True}).is_success
    assert reader.get(url).json()["published"] is None
    drain()
    assert reader.get(url).json()["published"] == 2
    assert reader.get(url + "/versions/2/file").content == b"P1 : 15 minutes."
    assert reader.get(citation).status_code == 404
    assert owner.delete(url).is_success
    assert ingestion.purge()


def test_folder_conflicts_and_limits(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = folder(owner, org, "Engineering")
    target = org + "/folders/" + root
    assert owner.put(target, json={"name": "Support"}).is_success
    assert owner.post(org + "/folders", json={"name": "suPPort"}).status_code == 409
    for name in [".", "..", "a/b", "a\\b", "   "]:
        assert owner.put(target, json={"name": name}).status_code == 422
    chain = [root]
    for i in range(11):
        chain.append(folder(owner, org, str(i), chain[-1]))
    assert (
        owner.post(
            org + "/folders", json={"name": "Too deep", "parent_id": chain[-1]}
        ).status_code
        == 409
    )
    assert owner.delete(target).status_code == 409
    move = {"source": {"folder_id": root}, "destination": {"folder_id": chain[-1]}}
    assert (
        owner.post(org + "/library/moves/preview", json=move).json()["code"] == "cycle"
    )
    for ident in reversed(chain):
        assert owner.delete(org + "/folders/" + ident).is_success
    assert owner.get(org + "/folders").json()["total"] == 0
