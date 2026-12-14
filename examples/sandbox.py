"""Private clients for the operator and three synthetic users. Never contact an external service."""

import json
import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Profile(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    id: UUID
    operator: bool
    selected: UUID | None
    csrf: str = Field(repr=False)


class Invitation(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    org_id: UUID
    token: str = Field(repr=False)


class Resource(BaseModel):
    id: UUID


class Answer(BaseModel):
    answer: str
    citations: list[UUID]
    abstained: bool


class Chat(Resource):
    turns: list[Answer]


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def expect(response: httpx2.Response, status: int = 200) -> httpx2.Response:
    if response.status_code != status:
        # Keep payloads, query strings, cookies and invitation details private.
        raise RuntimeError(
            f"Expected HTTP {status}, received HTTP {response.status_code}"
        )
    return response


def read[T: BaseModel](
    model: type[T], response: httpx2.Response, status: int = 200
) -> T:
    try:
        return model.model_validate_json(expect(response, status).content, strict=True)
    except ValidationError:
        raise RuntimeError(f"Unexpected {model.__name__} response") from None


def authenticate(client: httpx2.Client, credentials: dict[str, str]) -> Profile:
    route = "invitations/accept" if "token" in credentials else "session"
    account = read(Profile, client.post(route, json=credentials))
    client.headers["X-CSRF-Token"] = account.csrf
    return account


@contextmanager
def session(url: str) -> Iterator[httpx2.Client]:
    with httpx2.Client(
        base_url=url, timeout=12, follow_redirects=False, trust_env=False
    ) as client:
        try:
            yield client
        finally:
            if "X-CSRF-Token" in client.headers:
                expect(client.delete("session"))


@dataclass(frozen=True)
class Workspace:
    org: str
    team: UUID
    owner: httpx2.Client
    author: httpx2.Client
    reader: httpx2.Client
    credentials: dict[str, str] = field(repr=False)


@contextmanager
def workspace() -> Iterator[Workspace]:
    base = os.environ["BASE_URL"]
    if (
        not __debug__
        or base
        not in (
            "http://127.0.0.1:18417",
            "http://127.0.0.1:18521",
            "http://127.0.0.1:18523",
        )
        or os.environ["EMAIL"] != "operator@example.com"
    ):
        raise SystemExit(
            "Use the disposable local stack, the example operator and enabled assertions"
        )
    url = base + "/api/v1/"
    with (
        session(url) as operator,
        session(url) as owner,
        session(url) as author,
        session(url) as reader,
    ):
        # Require the local checkout's exact contract before supplying credentials.
        spec = Path(__file__).resolve().parents[1] / "openapi.json"
        if expect(operator.get("openapi.json")).json() != json.loads(spec.read_bytes()):
            raise RuntimeError("The live contract differs from openapi.json")
        assert authenticate(
            operator, {"email": os.environ["EMAIL"], "password": os.environ["PASSWORD"]}
        ).operator
        link = read(
            Invitation,
            operator.post(
                "organizations",
                json={"name": "Atlas", "email": f"owner-{uuid4()}@example.com"},
            ),
            201,
        )
        password = secrets.token_urlsafe(24)
        profile = authenticate(
            owner, {"name": "Camille", "password": password, "token": link.token}
        )
        assert profile.selected == link.org_id and not profile.operator
        org = f"organizations/{link.org_id}"
        branch = read(
            Resource,
            owner.post(
                org + "/structure/branches",
                json={"name": "Engineering", "parent_id": None},
            ),
            201,
        )
        team = read(
            Resource,
            owner.post(
                org + "/structure/teams",
                json={"name": "API", "parent_id": str(branch.id)},
            ),
            201,
        ).id
        credentials = {}
        for client, name in ((author, "Ari"), (reader, "Lou")):
            email = f"member-{uuid4()}@example.com"
            invitation = read(
                Invitation,
                owner.post(
                    org + "/invitations", json={"role": "member", "email": email}
                ),
                201,
            )
            assert invitation.org_id == link.org_id
            secret = secrets.token_urlsafe(24)
            member = authenticate(
                client, {"name": name, "password": secret, "token": invitation.token}
            )
            assert member.selected == link.org_id and not member.operator
            if client is author:
                credentials = {"email": email, "password": secret}
                expect(
                    owner.put(
                        f"{org}/members/{member.id}",
                        json={
                            "active": True,
                            "role": "member",
                            "teams": [str(team)],
                            "grants": {"teams": [str(team)]},
                        },
                    )
                )
        expect(
            owner.put(
                org + "/generation",
                json={"provider": "Alpha", "model": "alpha", "key": "fictional-value"},
            )
        )
        expect(reader.get(org + "/access"))
        expect(author.get(org + "/generation"), 403)
        yield Workspace(org, team, owner, author, reader, credentials)
