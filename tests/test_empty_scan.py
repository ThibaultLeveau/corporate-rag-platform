"""An empty extraction can enter a private comparison, never publication."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from service import embeddings, page_jobs
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_image_pages import strips
from tests.test_knowledge import assign, drain, file, publish
from tests.test_recognitions import key, result

REQUEST = {"revision": 1, "mode": "force", "language": "fr", "pages": [3]}


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def unread(
    operator: TestClient, *, blank: bool = False
) -> tuple[TestClient, TestClient, str, str]:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Support", create(owner, org, "branches", "Atlas")
    )
    assign(owner, org, author, [team])
    path = org + "/documents/" + publish(author, org, "P1", b"Archive", team_id=team)
    drain()
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    author.post(
        path + "/versions", json=file(strips(blank=blank), "tiff")
    ).raise_for_status()
    with patch.object(embeddings, "remote") as sent:
        drain()
        sent.assert_not_called()
    return owner, author, org, path + "/versions/2"


def test_recover_one_page_and_explicitly_approve_the_remaining_omission(
    operator: TestClient,
) -> None:
    owner, author, org, v = unread(operator)
    path = v.split("/versions")[0]
    start = v + "/recognitions"
    diag = v + "/diagnostic"
    assert owner.get(diag).status_code == 404
    assert author.get(diag).json()["recovery"] == {
        "revision": 1,
        "physical_pages": 3,
        "pages": [1, 3],
    }
    assert owner.post(start, json=REQUEST, headers=key()).status_code == 404
    assert (
        author.post(start, json={**REQUEST, "revision": 2}, headers=key()).status_code
        == 409
    )
    for changes in ({"mode": "disabled"}, {"pages": [2]}, {"pages": [1, 2]}):
        assert (
            author.post(start, json={**REQUEST, **changes}, headers=key()).status_code
            == 422
        )
    header = key()
    response = author.post(start, json=REQUEST, headers=header)
    assert response.status_code == 202
    location = response.headers["Location"]
    assert (
        author.post(start, json=REQUEST, headers=header).headers["Location"] == location
    )
    assert author.post(start, json=REQUEST, headers=key()).status_code == 409
    assert author.get(v + "/review").status_code == 404
    with (
        patch.object(embeddings, "remote") as sent,
        patch.object(
            page_jobs,
            "parse_image",
            return_value=result(3).model_copy(update={"total": 3}),
        ) as parse,
    ):
        drain()
        assert parse.call_count == 1
        comparison = author.get(location).raise_for_status().json()
        assert not comparison["before"] and comparison["after"][0]["body"] == "Trial 3"
        assert owner.get(location).status_code == 404
        assert (
            author.get(location + "/pages/3/original")
            .raise_for_status()
            .content.startswith(b"\x89PNG")
        )
        draft = author.get(v + "/review").json()
        assert draft["total"] == 0 and draft["items"] == []
        assert (
            author.post(
                v + "/review", json={"revision": draft["revision"], "action": "approve"}
            ).status_code
            == 409
        )
        author.put(
            location + "/decision",
            json={"revision": draft["revision"], "action": "apply"},
            headers=key(),
        ).raise_for_status()
        changed = author.get(v + "/review").json()
        assert changed["total"] == 1 and changed["excluded_pages"] == [1]
        assert not changed.get("recovery")
        assert author.get(path + "/passages").json()[0]["body"] == "Archive"
        approve = {"revision": changed["revision"], "action": "approve"}
        assert author.post(v + "/review", json=approve).status_code == 409
        author.post(
            v + "/review", json={**approve, "excluded_pages": [1]}
        ).raise_for_status()
        sent.assert_not_called()
    drain()
    passage = author.get(path + "/passages").json()[0]
    assert passage["body"] == "Trial 3" and passage["excluded_pages"] == [1]
    assert not owner.get(org + "/capture").json()["enabled"]


@pytest.mark.parametrize("expire", [False, True])
def test_unsuccessful_trial_is_never_approvable(
    operator: TestClient, expire: bool
) -> None:
    _, author, _, v = unread(operator)
    location = author.post(v + "/recognitions", json=REQUEST, headers=key()).headers[
        "Location"
    ]
    failed = result(3).model_copy(
        update={"total": 3, "status": "unreadable", "chunks": []}
    )
    with patch.object(page_jobs, "parse_image", return_value=failed):
        drain()
    rev = author.get(v + "/review").json()["revision"]
    assert (
        author.put(
            location + "/decision",
            json={"revision": rev, "action": "apply"},
            headers=key(),
        ).status_code
        == 422
    )
    if expire:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE ocr_runs SET expires_at=now() WHERE id=:id"),
                {"id": location.split("/")[-1]},
            )
    else:
        author.put(
            location + "/decision",
            json={"revision": rev, "action": "discard"},
            headers=key(),
        ).raise_for_status()
    page = author.get(v + "/review").json()
    assert not page["recognition_id"] and page["recovery"]["pages"] == [1, 3]
    assert author.post(
        v + "/review", json={"revision": page["revision"], "action": "approve"}
    ).json() == {"code": "no_text"}
    with engine.begin() as conn, pytest.raises(IntegrityError), conn.begin_nested():
        conn.execute(
            text(
                "UPDATE versions SET state='pending',reviewer=author WHERE document_id=:doc AND number=2"
            ),
            {"doc": v.split("/")[-3]},
        )
    retry = {**REQUEST, "revision": page["revision"]}
    assert (
        author.post(v + "/recognitions", json=retry, headers=key()).status_code == 202
    )
    assert author.delete(v.split("/versions")[0]).is_success
    drain()
    assert author.get(location).status_code == 404


@pytest.mark.parametrize("reason", ["blank", "incomplete", "security"])
def test_refuse_empty_or_unsafe_recovery(operator: TestClient, reason: str) -> None:
    _, author, _, v = unread(operator, blank=reason == "blank")
    with engine.begin() as conn:
        params = {"doc": v.split("/")[-3]}
        if reason == "incomplete":
            conn.execute(
                text(
                    "DELETE FROM extraction_pages WHERE document_id=:doc AND number=3"
                ),
                params,
            )
        elif reason == "security":
            conn.execute(
                text(
                    "UPDATE versions SET error='integrity_failed' WHERE document_id=:doc AND number=2"
                ),
                params,
            )
    assert not author.get(v + "/diagnostic").json().get("recovery")
    assert (
        author.post(v + "/recognitions", json=REQUEST, headers=key()).status_code == 409
    )


def test_revoke_while_reading_without_text(operator: TestClient) -> None:
    owner, author, org, v = unread(operator)
    location = author.post(v + "/recognitions", json=REQUEST, headers=key()).headers[
        "Location"
    ]
    assign(owner, org, author, [])
    with (
        patch.object(page_jobs, "parse_image") as parse,
        patch.object(embeddings, "remote") as send,
    ):
        drain()
        parse.assert_not_called()
        send.assert_not_called()
    for path in (
        location,
        v + "/diagnostic",
        v + "/review",
        location + "/pages/3/original",
    ):
        assert author.get(path).status_code == 404
