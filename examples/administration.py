"""Run with fictitious accounts on an isolated local instance. No external calls."""

import os
import secrets
from uuid import uuid4

import httpx2


def main() -> None:
    base = os.environ["BASE_URL"] + "/api/v1"
    if not base.startswith("http://127.0.0.1:"):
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
                "grants": {},
            },
        ).raise_for_status()
        assert member.get(org + "/access").raise_for_status().json()["teams"] == [team]
        assert member.get(org + "/generation").status_code == 403
        assert operator.get(org + "/directory").status_code == 404
        print("Team membership and denials verified.")


if __name__ == "__main__":
    main()
