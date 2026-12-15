"""Review a complete management selection without changing chat eligibility."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from service import embeddings
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_batch_requires_every_item_to_match_the_current_view(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    foreign, outside = organization(operator)
    reader = add(owner, org)
    root = create(owner, org, "branches", "Engineering")
    team = create(owner, org, "teams", "API", root)
    sibling = create(owner, org, "teams", "Network", root)
    assign(owner, org, owner, [team, sibling], role="owner")
    assign(owner, org, reader, [team])
    home = folder(reader, org, "Ops", team_id=team)
    child = folder(reader, org, "Calls", team_id=team, parent=home)
    first = publish(reader, org, "Roster", b"Roster", team_id=team, folder_id=home)
    second = publish(reader, org, "On call", b"Support", team_id=team, folder_id=child)
    third = publish(reader, org, "Other", b"Other", team_id=team, folder_id=child)
    common = publish(owner, org, "Shared", b"General")
    hidden = publish(owner, org, "Private", b"Private", team_id=sibling)
    cross = publish(foreign, outside, "Elsewhere", b"Elsewhere")
    path = org + "/documents"
    batch = [first, second]
    params: dict[str, str | list[str] | bool] = {
        "batch_ids": batch,
        "folder_id": home,
        "recursive": True,
    }
    # Contributors can manage pending documents. Chat selection continues to
    # require a published version, even when the actor can edit all items.
    pending = reader.get(path, params=params).raise_for_status().json()
    assert pending["total"] == 2 and {d["id"] for d in pending["items"]} == set(batch)
    assert reader.get(path, params={"document_ids": batch}).status_code == 404
    assert (
        reader.post(
            org + "/search", json={"question": "Support", "document_ids": batch}
        ).status_code
        == 404
    )
    drain()
    page = (
        reader.get(path, params={**params, "limit": 1, "offset": 1})
        .raise_for_status()
        .json()
    )
    assert page["total"] == 2 and len(page["items"]) == 1
    assert page["items"][0]["id"] in batch
    for extra in (
        {"folder_id": home},
        {"team_id": sibling},
        {"query": "Roster"},
        {"tag": "absent"},
        {"common_only": True},
        {"state": "failed"},
    ):
        assert reader.get(path, params={"batch_ids": batch, **extra}).status_code == 404
    for absent in (hidden, cross, str(uuid4())):
        denied = reader.get(path, params={"batch_ids": [first, absent], "limit": 1})
        assert denied.status_code == 404 and denied.json()["code"] == "not_found"
        assert not {"items", "total"}.intersection(denied.json())
        assert not any(
            word in denied.text
            for word in (first, absent, "Roster", "Private", "Elsewhere")
        )
    for bad in ([first, first], [""], ["wrong"], [str(uuid4()) for _ in range(51)]):
        assert reader.get(path, params={"batch_ids": bad}).status_code == 422
    assert (
        reader.get(
            path, params={"batch_ids": [third], "document_ids": batch}
        ).status_code
        == 422
    )
    assert (
        reader.get(
            org + "/library/facets", params={"facet": "tag", "batch_ids": batch}
        ).status_code
        == 422
    )
    assert (
        reader.post(
            org + "/search", json={"question": "Support", "batch_ids": batch}
        ).status_code
        == 422
    )
    visible = {"batch_ids": [common, second]}
    assert reader.get(path, params=visible).json()["total"] == 2
    assign(owner, org, reader, [])
    assert reader.get(path, params=visible).status_code == 404
    assert reader.get(path + "/" + second).status_code == 404
    assert reader.get(path, params={"batch_ids": [common]}).json()["total"] == 1


def test_archived_selection_requires_live_editor_and_forbids_active_files(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    editor = add(owner, org)
    assign(owner, org, editor, [], common=True)
    ids = [publish(owner, org, name, name.encode()) for name in ("One", "Two", "Three")]
    drain()
    docs = org + "/documents"
    query: dict[str, bool | list[str]] = {"batch_ids": [ids[0]], "archived": True}
    assert owner.put(
        org + "/library/archive", json={"document_ids": ids[:2], "archived": True}
    ).is_success
    assert editor.get(docs, params=query).raise_for_status().json()["total"] == 1
    assert editor.get(docs, params={"batch_ids": ids[:2]}).status_code == 404
    assert editor.get(docs, params={**query, "batch_ids": ids}).status_code == 404
    assert (
        editor.get(docs, params={"document_ids": ids[:2], "archived": True}).status_code
        == 422
    )
    assign(owner, org, editor, [])
    assert editor.get(docs, params=query).status_code == 404
