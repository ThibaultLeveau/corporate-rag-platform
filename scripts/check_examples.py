"""Run every documented curl request against a throwaway Compose project."""

import json
import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4


def exercise(folder: Path) -> None:
    assert os.environ["BASE_URL"] == "http://127.0.0.1:18417"
    entries = {
        op["id"]: op for op in json.loads(Path("web/src/reference.json").read_text())
    }
    ran = set()
    out = folder / "response"
    env = {
        "PATH": os.environ["PATH"],
        "BASE_URL": os.environ["BASE_URL"],
        "OUT": str(out),
        "JAR": str(folder / "cookies"),
        "EMAIL": "operator@example.com",
        "PASSWORD": os.environ["TEST_PASSWORD"],
        "OWNER_EMAIL": f"owner-{uuid4()}@example.com",
        "MEMBER_EMAIL": f"member-{uuid4()}@example.com",
    }

    def run(name: str, expected: int | None = None) -> Any:
        entry = entries[name]
        result = subprocess.run(
            [
                "bash",
                "-e",
                "-o",
                "pipefail",
                "-c",
                entry["curl"] + " -w '%{http_code}'",
            ],
            env=env,
            capture_output=True,
            check=False,
            timeout=25,
        )
        actual = int(result.stdout)
        assert actual == (expected or int(entry["status"])), (name, actual)
        response = json.loads(out.read_text())
        if name in {"login", "password", "accept"}:
            env["CSRF"] = response["csrf"]
        ran.add(name)
        return response

    run("health")
    run("login")
    run("session")
    run("organizations")
    env["ORG_ID"] = run("create_organization")["org_id"]
    env["TOKEN"] = run("renew_owner_invitation")["token"]
    run("logout")
    run("preview_invitation")
    env["PASSWORD"] = secrets.token_urlsafe(24)
    run("accept")
    run("choose")
    run("defaults")
    run("preference")
    run("access")
    env.update(KIND="branches", NAME="Engineering")
    first = run("create_node")["id"]
    env["NAME"] = "Platform"
    env["NODE_ID"] = run("create_node")["id"]
    env["PARENT_ID"] = first
    env["CONFIRMATION"] = run("preview_move")["confirmation"]
    run("update_node")
    run("delete_node")
    env.update(KIND="teams", NAME="API")
    env["TEAM_ID"] = run("create_node")["id"]
    run("invite")
    env["INVITATION_ID"] = run("read_directory")["invitations"][0]["id"]
    run("revoke")
    env["TOKEN"] = run("invite")["token"]
    owner_csrf = env["CSRF"]
    env["JAR"] = str(folder / "member")
    env["USER_ID"] = run("accept")["id"]
    run("generation_settings", 403)
    run("logout")
    env.update(
        JAR=str(folder / "cookies"),
        CSRF=owner_csrf,
        PROVIDER="Alpha",
        MODEL="alpha",
        DEMO_KEY="fictional-value",
    )
    run("update_member")
    assert not run("generation_settings")["configured"]
    assert run("configure")["configured"]
    env["DEMO_KEY"] = "second-fictional-value"
    run("configure")
    assert not run("remove_key")["configured"]
    # Exercise refusal without making an outbound request. Successful calls use MockTransport in pytest.
    assert run("discover_models", 422)["code"] == "key_required"
    assert run("test_connection", 422)["code"] == "key_required"
    env["NEXT_PASSWORD"] = secrets.token_urlsafe(24)
    run("password")
    run("logout")
    assert ran == entries.keys()
    print(f"Verified {len(ran)} documented curl commands.")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
