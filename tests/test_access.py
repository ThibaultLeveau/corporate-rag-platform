import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from service.db import engine
from service.generation import Destination
from service.main import app

base = "/api/v1"
orgs = base + "/organizations"
pwd = secrets.token_urlsafe(24)


def email() -> str:
    return f"{uuid4()}@example.com"


def client() -> TestClient:
    # Independent browsers should not share Starlette's single "testclient"
    # source bucket across unrelated organizations and test cases.
    return TestClient(app, client=(f"{uuid4().hex}.example.com", 50000))


def test_source_limit_is_shared_across_authentication_routes() -> None:
    browser = client()
    url = base + "/invitations/preview"
    payload = {"token": secrets.token_urlsafe(32)}
    for _ in range(60):
        assert browser.post(url, json=payload).status_code == 400
    result = browser.post(base + "/session", json={"email": email(), "password": pwd})
    assert result.status_code == 429 and result.json() == {"code": "rate_limit"}
    assert client().post(url, json=payload).status_code == 400


def signed(path: str, **data: object) -> TestClient:
    c = client()
    result = c.post(base + path, json=data)
    assert result.status_code == 200, result.text
    assert (
        "HttpOnly" in result.headers["set-cookie"]
        and "samesite=strict" in result.headers["set-cookie"].lower()
    )
    c.headers["X-CSRF-Token"] = result.json()["csrf"]
    return c


def organization(operator: TestClient, name: str = "Atlas") -> tuple[TestClient, str]:
    result = operator.post(orgs, json={"email": email(), "name": name})
    assert result.status_code == 201, result.text
    link = result.json()
    owner = signed(
        "/invitations/accept", name="Owner", token=link["token"], password=pwd
    )
    return owner, orgs + "/" + link["org_id"]


def add(
    owner: TestClient, path: str, role: str = "member", address: str | None = None
) -> TestClient:
    inv = owner.post(
        path + "/invitations", json={"email": address or email(), "role": role}
    )
    assert inv.status_code == 201, inv.text
    return signed(
        "/invitations/accept", name="Léa", password=pwd, token=inv.json()["token"]
    )


def create(
    c: TestClient, path: str, kind: str, name: str, parent: str | None = None
) -> str:
    r = c.post(path + "/structure/" + kind, json={"name": name, "parent_id": parent})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def profile(c: TestClient) -> dict[str, Any]:
    return dict(c.get(base + "/session").json())


def test_authentication(operator: TestClient) -> None:
    owner, path = organization(operator)
    user = profile(owner)
    duplicate = signed("/session", email=user["email"], password=pwd)
    assert (
        owner.put(
            path + "/defaults",
            headers={"X-CSRF-Token": "wrong"},
            json={"name": "Test", "language": "en"},
        ).status_code
        == 403
    )
    assert (
        owner.delete(
            base + "/session", headers={"Origin": "https://other.example.com"}
        ).status_code
        == 403
    )
    assert owner.post(base + "/session", json={"data": "z" * 33000}).status_code == 413
    change = owner.put(
        base + "/password", json={"current": pwd, "password": secrets.token_urlsafe(16)}
    )
    assert change.status_code == 200
    assert duplicate.get(base + "/session").status_code == 401
    owner.headers["X-CSRF-Token"] = change.json()["csrf"]
    assert owner.delete(base + "/session").is_success
    assert owner.get(base + "/session").status_code == 401
    for _ in range(9):
        result = client().post(
            base + "/session", json={"email": user["email"], "password": pwd}
        )
    assert result.status_code == 429
    assert pwd not in result.text
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT password_hash FROM users WHERE id=:id"), {"id": user["id"]}
        ).startswith("$argon2id$")


def test_invitations(operator: TestClient) -> None:
    org = operator.post(orgs, json={"name": "Lab", "email": email()}).json()
    new = operator.post(orgs + "/" + org["org_id"] + "/owner-invitation").json()
    assert (
        client()
        .post(base + "/invitations/preview", json={"token": org["token"]})
        .status_code
        == 400
    )
    owner = signed(
        "/invitations/accept", name="Owner", token=new["token"], password=pwd
    )
    path = orgs + "/" + org["org_id"]
    assert operator.post(path + "/owner-invitation").status_code == 404
    assert (
        owner.post(
            path + "/invitations", json={"email": email(), "role": "owner"}
        ).status_code
        == 422
    )
    invite = path + "/invitations"
    link = owner.post(invite, json={"email": email(), "role": "member"}).json()
    payload = {"name": "Guest", "token": link["token"], "password": pwd}
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: (
                    client()
                    .post(base + "/invitations/accept", json=payload)
                    .status_code
                ),
                range(2),
            )
        )
    assert sorted(results) == [200, 400]
    link = owner.post(invite, json={"email": email(), "role": "admin"}).json()
    pending = owner.get(path + "/directory").json()["invitations"][0]
    assert owner.delete(invite + "/" + pending["id"]).is_success
    assert (
        client()
        .post(base + "/invitations/preview", json={"token": link["token"]})
        .status_code
        == 400
    )
    link = owner.post(invite, json={"email": email(), "role": "member"}).json()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE invitations SET expires=now() WHERE org_id=:id"),
            {"id": org["org_id"]},
        )
    assert (
        client()
        .post(base + "/invitations/accept", json={**payload, "token": link["token"]})
        .status_code
        == 400
    )


def test_structure(operator: TestClient) -> None:
    owner, path = organization(operator)
    other, second = organization(operator, "Orion")
    admin = add(owner, path, "admin")
    member = add(admin, path)
    uid = profile(member)["id"]
    root = create(admin, path, "branches", "Ingénierie")
    branch = create(admin, path, "branches", "Plateforme", root)
    commerce = create(admin, path, "branches", "Commerce")
    api = create(admin, path, "teams", "API", branch)
    network = create(admin, path, "teams", "Réseau", root)
    sales = create(admin, path, "teams", "Ventes", commerce)
    foreign = create(other, second, "branches", "Ingénierie")
    other_team = create(other, second, "teams", "API", foreign)
    assert (
        owner.post(
            path + "/structure/teams", json={"name": "Test", "parent_id": foreign}
        ).status_code
        == 404
    )
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO assignments(org_id,user_id,team_id) VALUES (:org,:user,:team)"
            ),
            {"org": path.split("/")[-1], "user": uid, "team": other_team},
        )
    url = path + "/members/" + uid
    state = {
        "role": "member",
        "teams": [api, sales],
        "grants": {"common": True, "branches": [root], "teams": [network, api]},
        "active": True,
    }
    assert admin.put(url, json={**state, "teams": [other_team]}).status_code == 404
    assert admin.put(url, json=state).is_success
    assert (
        admin.put(path + "/members/" + profile(owner)["id"], json=state).status_code
        == 403
    )
    assert (
        admin.put(
            path + "/members/" + profile(admin)["id"], json={**state, "role": "owner"}
        ).status_code
        == 403
    )
    assert member.get(path + "/directory").status_code == 403
    rights = member.get(path + "/access").json()
    assert {t["id"] for t in rights["teams"]} == {api, sales}
    assert {b["id"] for b in rights["branches"]} == {root, branch, commerce}
    assert rights["grants"] == {"common": True, "branches": [root], "teams": [api]}
    assert "Réseau" not in str(rights)
    structure = path + "/structure/branches/"
    assert (
        owner.post(
            structure + root + "/preview", json={"name": "Loop", "parent_id": branch}
        ).status_code
        == 409
    )
    assert admin.delete(structure + root).status_code == 409
    move = {"name": "Plateforme", "parent_id": commerce}
    assert admin.put(structure + branch, json=move).status_code == 409
    preview = admin.post(structure + branch + "/preview", json=move).json()
    assert preview["changes"] == [
        {"email": profile(member)["email"], "lost": ["Ingénierie"], "gained": []}
    ]
    assert admin.put(url, json={**state, "teams": [api]}).is_success
    assert (
        admin.put(
            structure + branch, json={**move, "confirmation": preview["confirmation"]}
        ).status_code
        == 409
    )
    updated = admin.post(structure + branch + "/preview", json=move).json()
    assert updated["changes"][0]["gained"] == ["Commerce"]
    assert admin.put(
        structure + branch, json={**move, "confirmation": updated["confirmation"]}
    ).is_success
    assert "Ingénierie" not in member.get(path + "/access").text
    assert admin.put(url, json={**state, "role": "admin"}).is_success
    assert member.get(path + "/directory").is_success
    assert owner.put(url, json={**state, "active": False}).is_success
    assert member.get(path + "/access").status_code == 404
    assert member.get(path + "/directory").status_code == 404


def test_selection_and_preferences(operator: TestClient) -> None:
    atlas, path = organization(operator)
    orion, second = organization(operator, "Orion")
    assert orion.put(
        second + "/defaults", json={"name": "Orion", "language": "en"}
    ).is_success
    user = add(atlas, path)
    info = profile(user)
    assert info["organizations"][0]["language"] == "fr"
    link = orion.post(
        second + "/invitations", json={"email": info["email"], "role": "member"}
    ).json()
    payload = {
        "token": link["token"],
        "name": "X",
        "password": secrets.token_urlsafe(18),
    }
    assert client().post(base + "/invitations/accept", json=payload).status_code == 401
    add_account = signed("/invitations/accept", **{**payload, "password": pwd})
    assert profile(add_account)["id"] == info["id"]
    assert user.get(second + "/access").status_code == 404
    assert user.put(path + "/preference", json={"language": "en"}).is_success
    switched = user.post(second + "/select").json()
    assert [g["preference"] for g in switched["organizations"]] == ["en", None]
    assert switched["organizations"][1]["language"] == "en"
    assert user.post(path + "/select").is_success
    assert atlas.put(
        path + "/members/" + info["id"],
        json={"role": "member", "teams": [], "grants": {}, "active": False},
    ).is_success
    assert user.get(path + "/access").status_code == 404
    assert profile(user)["selected"] == second.split("/")[-1]
    assert user.get(second + "/access").is_success


def test_configuration(operator: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    atlas, a = organization(operator)
    orion, b = organization(operator, "Orion")
    admin = add(atlas, a, "admin")
    employee = add(atlas, a)
    key1, key2, key3 = [secrets.token_urlsafe(32) for _ in range(3)]
    payload = {"provider": "Alpha", "model": "alpha", "key": key1}
    url = a + "/generation"
    for actor, code in [(operator, 404), (admin, 403), (employee, 403), (orion, 404)]:
        assert actor.get(url).status_code == code
        assert actor.put(url, json=payload).status_code == code
        assert actor.delete(url + "/key").status_code == code
        assert actor.post(url + "/test").status_code == code
        assert actor.post(url + "/models").status_code == code
        assert (
            actor.put(
                a + "/defaults", json={"language": "en", "name": "Edited"}
            ).status_code
            == code
        )
    for actor in [atlas, employee, admin, operator]:
        for lang in ["fr", "en"]:
            manual = actor.get("/docs/technique?lang=" + lang)
            assert manual.status_code == (200 if actor is operator else 404)
            assert "no-store" in manual.headers["cache-control"]
    assert atlas.post(orgs, json={"name": "Trap", "email": email()}).status_code == 404
    assert (
        atlas.put(url, json={**payload, "endpoint": "https://example.com"}).status_code
        == 422
    )
    assert atlas.put(url, json={**payload, "model": "unlisted"}).status_code == 422
    bad = atlas.put(url, json={**payload, "key": key1 + " " * 1100})
    assert bad.status_code == 422 and key1 not in bad.text
    result = atlas.put(url, json=payload)
    assert result.json()["configured"] and key1 not in result.text + atlas.get(url).text
    assert orion.put(b + "/generation", json={**payload, "key": key2}).is_success
    assert atlas.put(url, json={"provider": "Beta", "model": "beta"}).status_code == 422
    with engine.connect() as conn:
        sealed = conn.scalar(
            text("SELECT sealed_key FROM organizations WHERE id=:org"),
            {"org": a.split("/")[-1]},
        )
        assert key1.encode() not in bytes(sealed)
    calls: list[tuple[str, str, str]] = []

    listings: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            assert str(request.url) == "https://alpha.example.com/v1/models"
            assert not request.content
            listings.append(request.headers["authorization"])
            return httpx2.Response(
                200,
                json={
                    "data": [
                        {"id": key1},
                        {"id": "unapproved"},
                        {"id": "alpha-mini"},
                        {"id": "alpha-mini"},
                        {"id": "alpha", "capabilities": {"completion_chat": False}},
                    ]
                },
            )
        body = json.loads(request.content)
        assert body["messages"] == [{"role": "user", "content": "Reply with OK."}]
        calls.append(
            (request.url.host, body["model"], request.headers["authorization"])
        )
        return httpx2.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    original = httpx2.AsyncClient

    def transport(**kwargs: Any) -> httpx2.AsyncClient:
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        return original(**kwargs, transport=httpx2.MockTransport(handler))

    with patch("service.generation.httpx2.AsyncClient", transport):
        discovered = atlas.post(url + "/models")
        assert discovered.json() == {"provider": "Alpha", "models": ["alpha-mini"]}
        assert "no-store" in discovered.headers["cache-control"]
        assert atlas.get(url).json()["model"] == "alpha"
        assert orion.post(b + "/generation/models").is_success
        assert atlas.post(url + "/test").is_success
        assert orion.post(b + "/generation/test").is_success
        assert atlas.put(url, json={**payload, "key": key3}).is_success
        assert atlas.put(
            url, json={"provider": "Alpha", "model": "alpha-mini"}
        ).is_success
        assert atlas.post(url + "/test").is_success
        assert atlas.post(url + "/models").is_success
        assert listings == ["Bearer " + key for key in [key1, key2, key3]]
        assert calls == [
            ("alpha.example.com", "alpha", "Bearer " + key1),
            ("alpha.example.com", "alpha", "Bearer " + key2),
            ("alpha.example.com", "alpha-mini", "Bearer " + key3),
        ]
        assert atlas.put(
            url, json={"provider": "Beta", "model": "beta", "key": key1}
        ).is_success
        assert atlas.post(url + "/test").is_success
        assert calls[-1] == ("beta.example.com", "beta", "Bearer " + key1)
        assert not atlas.delete(url + "/key").json()["configured"]
        assert atlas.post(url + "/models").status_code == 422
        assert atlas.post(url + "/test").status_code == 422
        assert orion.post(b + "/generation/test").is_success
        assert calls[-1][2] == "Bearer " + key2
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE organizations SET sealed_key=:sealed WHERE id=:id"),
                {"sealed": sealed, "id": b.split("/")[-1]},
            )
        assert orion.post(b + "/generation/test").status_code == 503
        assert orion.post(b + "/generation/models").status_code == 503
        assert len(listings) == 3
        assert len(calls) == 5
    assert all(value not in caplog.text for value in [key1, key2, key3, pwd])
    with pytest.raises(ValidationError):
        Destination.model_validate(
            {"endpoint": "http://example.com", "models": ["test"]}
        )


def test_redirect(operator: TestClient) -> None:
    owner, path = organization(operator)
    key = secrets.token_urlsafe(24)
    assert owner.put(
        path + "/generation", json={"provider": "Alpha", "model": "alpha", "key": key}
    ).is_success
    calls: list[str] = []

    def redirect(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.host)
        return httpx2.Response(
            307, headers={"Location": "https://other.example.com"}, text=key
        )

    original = httpx2.AsyncClient
    with patch(
        "service.generation.httpx2.AsyncClient",
        lambda **kw: original(transport=httpx2.MockTransport(redirect), **kw),
    ):
        result = owner.post(path + "/generation/test")
        listing = owner.post(path + "/generation/models")
    assert (
        result.status_code == listing.status_code == 502
        and key not in result.text + listing.text
    )
    assert calls == ["alpha.example.com"] * 2
