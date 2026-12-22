"""Run every documented curl request against a throwaway Compose project."""

import base64
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import time
from collections import Counter, deque
from http.client import parse_headers
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4


def request(command: str, values: dict[str, str], expected: int) -> None:
    dump = (
        ' -D "$OUT.headers"'
        if expected >= 400 and ' -D "$OUT.headers"' not in command
        else ""
    )
    result = subprocess.run(
        [
            "bash",
            "-e",
            "-o",
            "pipefail",
            "-c",
            command + dump + ' -w "%{http_code}"',
        ],
        env=values,
        capture_output=True,
        check=False,
        timeout=40,
    )
    assert result.stdout == str(expected).encode(), (expected, result.stdout)
    assert result.returncode == (22 if expected >= 400 else 0)


def refusal_sessions(
    entries: dict[str, dict[str, Any]], env: dict[str, str], folder: Path
) -> tuple[dict[str, str], dict[str, str]]:
    """Create and verify independent sessions on the disposable instance."""
    out = Path(env["OUT"])
    setup = {**env, "JAR": str(folder / "setup")}
    request(entries["login"]["curl"], setup, 200)
    setup["CSRF"] = json.loads(out.read_bytes())["csrf"]
    setup["OWNER_EMAIL"] = f"outsider-{uuid4()}@example.com"
    request(entries["create_organization"]["curl"], setup, 201)
    invite = json.loads(out.read_bytes())
    # Retain an exact copy of the cookie that logout invalidates server-side.
    revoked = {"JAR": str(folder / "revoked"), "CSRF": setup["CSRF"]}
    shutil.copyfile(setup["JAR"], revoked["JAR"])
    request(entries["session"]["curl"], env | revoked, 200)
    request(entries["logout"]["curl"], setup, 200)

    other = {"JAR": str(folder / "outsider")}
    accept = {
        **env,
        **other,
        "TOKEN": invite["token"],
        "PASSWORD": secrets.token_urlsafe(24),
    }
    request(entries["accept"]["curl"], accept, 200)
    profile = json.loads(out.read_bytes())
    assert profile["selected"] == invite["org_id"]
    other["CSRF"] = profile["csrf"]
    return revoked, other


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

    revoked, other = refusal_sessions(entries, env, folder)
    requests: set[UUID] = set()
    denials: Counter[str] = Counter()

    def denied(
        name: str, case: str, auth: dict[str, str], status: int, code: str
    ) -> None:
        request(entries[name]["curl"], env | auth, status)
        assert json.loads(out.read_bytes()) == {"code": code}, (name, case)
        with (folder / "response.headers").open("rb") as stream:
            stream.readline()  # HTTP status line
            headers = parse_headers(stream)
        assert headers["Cache-Control"] == "private, no-store", (name, case)
        correlation = UUID(headers["X-Request-ID"])
        assert correlation not in requests, (name, case)
        requests.add(correlation)
        denials[case] += 1

    # Keep the examples within the contributor's real limit of 30 upload
    # attempts per minute. Include failed publications and idempotent replays.
    uploads: deque[float] = deque(maxlen=30)

    def run(name: str, expected: int | None = None, *, replay: bool = False) -> Any:
        entry = entries[name]
        if not replay and name in {
            "ask",
            "update_archive",
            "purge_archive",
            "edit_article",
            "upload_illustration",
            "upload_attachment",
            "start_upload",
            "complete_upload",
            "expand_archive",
            "submit_item",
            "cancel_import",
            "submit_review",
            "confirm_review",
            "schedule_maintenance",
            "expire_document",
            "create_folder",
            "create_search_check",
            "run_search_check",
            "upload_document",
            "replace_document",
            "retry_index",
            "restore_version",
        }:
            env["IDEMPOTENCY_KEY"] = str(uuid4())
        # Check before mutation, while the original identifiers and payload
        # are still valid. Replays change only the cookie and CSRF header.
        try:
            if name not in ran and entry["role"] != "public":
                denied(
                    name,
                    "anonymous",
                    {"JAR": str(folder / "anonymous"), "CSRF": ""},
                    401,
                    "unauthorized",
                )
                denied(name, "revoked", revoked, 401, "unauthorized")
                if not entry["route"].startswith("GET "):
                    denied(name, "missing_csrf", {"CSRF": ""}, 403, "csrf")
                if "{org_id}" in entry["route"]:
                    denied(name, "other_organization", other, 404, "not_found")
            upload = name in {
                "upload_document",
                "replace_document",
                "retry_index",
                "restore_version",
                "open_review_copy",
                "publish_article",
                "submit_item",
                "schedule_maintenance",
            }
            if upload and len(uploads) == uploads.maxlen:
                time.sleep(max(0.0, uploads[0] + 60.1 - time.monotonic()))
            request(entry["curl"], env, expected or int(entry["status"]))
            if upload:
                uploads.append(time.monotonic())
            if expected is None and entry["status"] == "202":
                with (folder / "response.headers").open("rb") as stream:
                    stream.readline()
                    headers = parse_headers(stream)
                assert headers["Location"].startswith(
                    "/api/v1/organizations/" + env["ORG_ID"] + "/"
                )
                assert headers["Retry-After"] == "2"
        except AssertionError as error:
            raise AssertionError(name) from error
        if (
            name
            in {
                "correction_region",
                "recognition_original",
                "show_region",
                "draft_illustration",
                "review_illustration",
                "article_illustration",
            }
            and not expected
        ):
            assert out.read_bytes().startswith(b"\x89PNG")
            ran.add(name)
            return None
        if name == "export_markdown" and not expected:
            assert (
                b"![Atlas](data:image/png;base64," in out.read_bytes()
                and b"media/" not in out.read_bytes()
            )
            ran.add(name)
            return out.read_bytes()
        if name == "download_attachment" and not expected:
            ran.add(name)
            return out.read_bytes()
        if name == "download" and not expected:
            assert "15 minutes" in out.read_text()
            ran.add(name)
            return None
        if name == "import_report_csv" and not expected:
            assert '"./Equipe/Guide.txt"' in out.read_text(encoding="utf-8-sig")
            ran.add(name)
            return None
        response = json.loads(out.read_text())
        if name in {"login", "password", "accept"}:
            env["CSRF"] = response["csrf"]
        ran.add(name)
        return response

    run("health")
    run("login")
    run("session")
    run("organizations")
    env["EMBEDDING_MODEL"] = "fixture"
    assert run("embedding_options")["model"] == "fixture"
    run("choose_embedding")
    env["ORG_ID"] = run("create_organization")["org_id"]
    env["TOKEN"] = run("renew_owner_invitation")["token"]
    run("logout")
    run("preview_invitation")
    env["PASSWORD"] = secrets.token_urlsafe(24)
    run("accept")
    run("choose")
    run("defaults")
    assert run("integrations")["connections"] == []
    draft = run("install_servicenow")
    env.update(CONNECTION_ID=draft["id"], SN_REVISION=str(draft["revision"]))
    env["SN_REVISION"] = str(run("update_servicenow")["revision"])
    assert run("manage_servicenow")["estimate"] == 0
    assert run("servicenow_accounts")["items"] == []
    assert not run("link_servicenow")["linked"]
    # This operation deliberately rejects browser sessions, even the owner.
    netrc = folder / "synthetic.netrc"
    netrc.write_text("default login synthetic password synthetic\n")
    netrc.chmod(0o600)
    env.update(SN_NETRC=str(netrc), SN_REQUEST=uuid4().hex)
    denied("dispatch_servicenow", "wrong_service_profile", {}, 401, "unauthorized")
    ran.add("dispatch_servicenow")
    env["SN_ACTION"] = "purge"
    assert run("manage_servicenow")["connection"] is None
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
    owner_id = run("session")["id"]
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
    assert run("get_import_limits")["used_bytes"] == 0
    assert run("set_import_limits")["limits"]["batch_files"] == 250
    assert run("get_capture")["enabled"]
    env["OCR_AUTO"] = "1"
    assert run("set_capture")["validation"] == "scans"
    assert run("get_capture")["automatic_language"]
    del env["OCR_AUTO"]
    assert not run("generation_settings")["configured"]
    assert run("configure")["configured"]
    env["DEMO_KEY"] = "second-fictional-value"
    run("configure")
    env.update(
        PROVIDER="OpenAI",
        PURPOSE="embedding",
        MODEL="text-embedding-3-small",
        DEMO_KEY="fictional-embedding",
    )
    run("connect_provider")
    assert env["MODEL"] in run("provider_models")["models"]
    assert run("test_provider")["ok"]
    assert run("organization_index")["connected"] == ["OpenAI"]
    assert run("change_index")["provider"] == "OpenAI"
    run("cancel_index")
    # The delegated contributor has access to this team. The owner does not.
    env.update(JAR=str(folder / "member"), EMAIL=env["MEMBER_EMAIL"])
    run("login")

    def ready(target: str = "ready") -> None:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            latest = run("get_document")["latest"]
            state = latest.get("details", latest)["state"]
            if state == target:
                return
            assert state != "failed"
            time.sleep(0.25)
        raise TimeoutError("indexing")

    env["DOCUMENT_ID"] = run("upload_document")["id"]
    ready()
    assert run("upload_document", replay=True)["id"] == env["DOCUMENT_ID"]
    env["FOLDER_ID"] = run("create_folder")["id"]
    assert run("rename_folder")["name"] == "Operations"
    assert run("create_folder", replay=True)["id"] == env["FOLDER_ID"]
    assert run("list_folders")["total"] == 1
    assert run("folder_path")["trail"][-1]["id"] == env["FOLDER_ID"]
    assert run("update_tags")["ok"]
    assert run("list_tags")["items"] == ["support"]
    move = run("preview_transfer")
    assert move["expires"] and not move["changes_audience"] and move["documents"] == 1
    assert "outgoing_links" not in move
    env.update(MOVE_CONFIRMATION=move["confirmation"], IDEMPOTENCY_KEY=str(uuid4()))
    assert run("move_resources") == move
    assert run("move_resources") == move
    env["MOVE_CONFIRMATION"] = "0" * 64
    assert run("move_resources", 409)["code"] == "conflict"
    env["ARCHIVED"] = "true"
    assert run("update_archive")["ok"]
    assert run("update_archive", replay=True)["ok"]
    run("get_document", 404)
    env["ARCHIVED"] = "false"
    assert run("update_archive", 409, replay=True)["code"] == "conflict"
    assert run("update_archive")["ok"]
    assert run("update_archive", replay=True)["ok"]
    listing = run("list_documents")
    assert listing["total"] == 1 and listing["items"][0]["id"] == env["DOCUMENT_ID"]
    with patch.dict(env, {"DOCUMENT_ID": str(uuid4())}):
        assert run("list_documents", 404)["code"] == "not_found"
    access = run("document_access")
    assert access["write_via"] == "grant" and access["folder_path"] == ["Operations"]
    env.update(POLICY_REVISION=str(access["revision"]), DOCUMENT_LANGUAGE="fr")
    assert run("set_document_language")["language"] == "fr"
    run("set_document_language", 409)
    assert run("list_facets")["items"][0]["value"] == access["author"]["id"]
    run("rename_document")
    run("replace_document")
    ready()
    assert run("replace_document", replay=True)["published"] == 2
    assert len(run("list_versions")) == 2
    env["VERSION"] = "2"
    assert run("read_version_note") == {"revision": None, "text": None}
    env.update(NOTE_REVISION="null", VERSION_NOTE="Updated escalation policy")
    saved_note = run("update_version_note")
    assert run("read_version_note") == saved_note
    assert run("list_versions")[0]["has_note"]
    assert run("update_version_note", 409)["code"] == "note_conflict"
    env["NOTE_REVISION"] = saved_note["revision"]
    del env["VERSION_NOTE"]
    assert run("update_version_note")["text"] is None
    assert "has_note" not in run("list_versions")[0]
    run("retry_index", 409)
    queue = run("ingestion_queue")
    assert [item["document_id"] for item in queue["items"]] == [env["DOCUMENT_ID"]]
    (metrics,) = queue["by_format"]
    assert metrics["versions"] == metrics["measured_waits"] == 1
    assert metrics["failed"] == 0 and metrics["peak_rss_bytes"] > 0
    report = run("version_diagnostic")
    assert report["state"] == "ready" and report["quality"]["passages"] > 0
    assert report["processing_id"] and "lease" not in report
    assert report["activation"]["at"] and report["activation"]["publisher"]
    assert set(report["activation"]) == {"at", "publisher"}
    assert report["wait_ms"] == metrics["wait_ms"]
    assert report["peak_rss_bytes"] == metrics["peak_rss_bytes"]
    assert report["quality"]["passages"] == metrics["passages"]
    assert report["retryable"] is False
    assert report["extraction_saved"] is False
    assert report["extraction_reused"] is False
    assert report["has_blocks"]
    blocks = run("version_blocks")
    assert blocks["total"] > 0 and not blocks["legacy"]
    assert blocks["items"][0]["parts"][0]["windows"] >= 1
    progress = report["embedding"]
    assert progress["planned"] == progress["completed"] + progress["resumed"]
    assert progress["saved"] == 0 and progress["tokens"] is None
    assert run("preview_document")[0]["version"] == 2
    run("download")
    assert run("search")[0]["version"] == 2
    env["SEARCH_TERM"] = "support"
    tagged = run("search")[0]
    assert tagged["document_id"] == env["DOCUMENT_ID"]
    assert "support" not in tagged["body"].lower()
    del env["SEARCH_TERM"]
    result = run("ask")
    assert run("ask", replay=True) == result
    assert result["include_subfolders"] is True and "recursive" not in result
    assert result["document_ids"] == [env["DOCUMENT_ID"]]
    env["CONVERSATION_ID"] = result["id"]
    run("ask", 409, replay=True)
    env["PASSAGE_ID"] = result["turns"][0]["citations"][0]
    env["ANSWER_MODE"] = "deep_think"
    env["RUN_ID"] = run("ask", 202)["journal"]["id"]
    assert run("get_research")["mode"] == "deep_think"
    assert run("cancel_research")["journal"]["phase"] in (
        "cancelled",
        "completed",
        "partial",
    )
    del env["ANSWER_MODE"]
    citation = run("get_citation")
    assert "15 minutes" in citation["body"]
    assert "REF-4260" in citation["title"] and "REF-4260" not in citation["body"]
    assert (
        citation["location"]["address"] == "B2"
        and citation["location"]["label"] == "Incident P1"
    )
    cell_row = run("cited_row")
    assert cell_row["row"] == 2 and cell_row["range"] == "A2:B2"
    assert cell_row["items"][cell_row["target"]]["passage_id"] == env["PASSAGE_ID"]
    env.update(PASSAGE_FOLDER_ID=env["FOLDER_ID"], PASSAGE_SELECTION=env["DOCUMENT_ID"])
    assert citation in run("preview_document")
    del env["PASSAGE_FOLDER_ID"], env["PASSAGE_SELECTION"]
    env["CHECK_ID"] = run("create_search_check")["id"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        check = run("get_search_check")
        if check["state"] not in ("pending", "running"):
            assert run("list_search_checks")["items"][0] == check
            assert run("create_search_check", replay=True) == check
            assert check["state"] == "hit" and 1 <= check["rank"] <= 5
            assert check["version"] == citation["version"]
            assert check["passage_id"] == env["PASSAGE_ID"]
            assert check["reference"] == {
                key: citation[key] for key in ("page", "section", "location", "origin")
            }
            assert "body" not in check
            assert run("get_citation") == citation
            break
        time.sleep(0.25)
    else:
        raise TimeoutError("retrieval check")
    assert run("run_search_check")["id"] == env["CHECK_ID"]
    assert run("run_search_check", replay=True)["id"] == env["CHECK_ID"]
    assert run("delete_search_check")["ok"]
    run("get_search_check", 404)
    run("run_search_check", 404)
    assert run("list_conversations")[0]["id"] == result["id"]
    assert run("get_conversation")["turns"] == result["turns"]
    run("delete_conversation")
    env.update(VERSION="1", AGAINST="2", LATEST_VERSION="2")
    assert run("compare_versions")["changed"] == 1
    assert run("restore_version")["latest"]["restored_from"] == 1
    ready()
    assert run("restore_version", replay=True)["published"] == 3
    assert run("get_document")["published"] == 3
    assert run("list_versions")[0]["reused_count"] == 1
    assert run("restore_version", 409)["code"] == "version_conflict"
    run("delete_document")
    run("delete_folder")
    env["FOLDER_ID"] = run("create_folder")["id"]
    env["PARENT_FOLDER_ID"] = env["FOLDER_ID"]
    created = run("create_folder")
    assert created["parent_id"] == env["FOLDER_ID"]
    del env["PARENT_FOLDER_ID"]
    env["ARCHIVED"] = "true"
    assert run("update_archive")["ok"]
    removal = run("preview_purge")
    assert removal["folders"] == 2 and removal["documents"] == 0 and removal["expires"]
    env["PURGE_CONFIRMATION"] = removal["confirmation"]
    assert run("purge_archive")["ok"]
    assert run("purge_archive", replay=True)["ok"]
    run("preview_purge", 404)
    env["ARCHIVED"] = "false"
    del env["PURGE_CONFIRMATION"]
    for source in ("notice.msg", "guide.epub", "steps.dita"):
        env["SOURCE_FORMAT"] = source.rsplit(".", 1)[-1]
        env["SOURCE_BASE64"] = base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / source).read_bytes()
        ).decode()
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        ready()
        passages = run("preview_document")
        if source == "guide.epub":
            assert [p["body"] for p in passages] == [
                "Atlas",
                "Incident P1 : 15 minutes.",
                "Contacts",
                "On call",
            ]
            assert [p["location"]["chapter"] for p in passages] == [1, 1, 2, 2]
            assert passages[1]["location"]["block"] == 2
        elif source == "steps.dita":
            assert (
                "15 minutes" in passages[2]["body"]
                and passages[2]["location"]["dita"]["step"] == 1
            )
        else:
            assert "15 minutes" in passages[1]["body"]
            assert passages[1]["location"]["mail"]["part"] == "body"
        assert "MASKED" not in str(passages)
        run("delete_document")
    for fmt in ("xlsx", "xlsb", "numbers"):
        env["SOURCE_FORMAT"] = fmt
        env["SOURCE_BASE64"] = base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / ("prices." + fmt)).read_bytes()
        ).decode()
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        ready()
        if fmt != "numbers":
            issues = run("version_diagnostic")["quality"]["cell_issues"]
            assert (issues["missing"], issues["errors"]) == (
                (2, 0) if fmt == "xlsx" else (0, 2)
            )
            assert issues["samples"][1] == {
                "sheet": "Tarifs 2026",
                "address": "F12",
                "reason": "missing" if fmt == "xlsx" else "error",
            }
        env["PASSAGE_OFFSET"] = "20"
        quoted = next(
            p
            for p in run("preview_document")
            if p["location"]["sheet"] == "Tarifs 2026"
            and p["location"]["address"] == "D12"
        )
        del env["PASSAGE_OFFSET"]
        env["PASSAGE_ID"] = quoted["id"]
        row = run("cited_row")
        cell = row["items"][row["target"]]["cell"]
        if fmt == "numbers":
            assert row["table"] == cell["table"] == "France"
            assert row["range"] == "A12:F12" and cell["value"] == "149 €"
            assert "179 €" not in str(row) and "Belgique" not in str(row)
        else:
            assert row["range"] == "A12:E12" and cell["value"] == "149 € HT"
        run("delete_document")
    for fmt in ("pptx", "odp", "ppt", "key"):
        restricted = fmt in {"ppt", "key"}
        number = 2 if fmt == "key" else 3
        env["SOURCE_FORMAT"] = fmt
        env["SOURCE_BASE64"] = base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / ("rates." + fmt)).read_bytes()
        ).decode()
        env["PREVIEW_ONLY"] = "true" if restricted else "false"
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["PREVIEW_ONLY"]
        ready()
        if restricted:
            assert run("get_document")["published_preview_only"]
            assert run("download", 404)["code"] == "not_found"
        shown = run("preview_document")
        assert "MASKED" not in str(shown) and len(shown) == (10 if fmt == "key" else 15)
        env["PASSAGE_ID"] = next(
            p["id"]
            for p in shown
            if p["location"].get("address") == "B2"
            and p["location"].get("block") == number
        )
        row = run("cited_row")
        assert (
            row["slide"] == row["block"] == number
            and row["range"] == "A2:C2"
            and "179 €" not in str(row)
        )
        assert [x["cell"]["value"] for x in row["items"]] == [
            "Pro France",
            "149 € HT",
            "12 mois",
        ]
        run("delete_document")
    del env["SOURCE_BASE64"]
    for fmt in ("txt", "md", "html", "htm", "xhtml", "epub", "rst", "adoc", "asciidoc"):
        handbook = fmt in ("rst", "adoc", "asciidoc")
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / ("support." + fmt)),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        env["PASSAGE_OFFSET"] = "17" if fmt == "epub" else "0"
        shown = run("preview_document")
        del env["PASSAGE_OFFSET"]
        assert len(shown) == {"txt": 12, "md": 16}.get(
            fmt, 16 if handbook else 17
        ) and "MASKED" not in str(shown)
        env["PASSAGE_ID"] = shown[5]["id"]
        proof = run("get_citation")
        assert proof["body"] == "Support P1 sous 15 minutes."
        result = run("cited_section")
        assert result["anchor"] == proof["location"]
        positions = [9, 11, 13, 15, 17, 19]
        if fmt in ("html", "htm", "xhtml", "epub"):
            positions[0] = 10
        elif fmt == "rst":
            positions = [12, 15, 17, 19, 21, 25]
        elif handbook:
            positions = [12, 14, 16, 18, 20, 24]
        assert result["anchor"]["lines"] == {
            "kind": "lines",
            "start": positions[1],
            "end": positions[1],
        }
        assert [row["lines"]["start"] for row in result["items"]] == positions
        assert "Belgique" not in str(result) and "VDD_IO" not in str(result)
        if fmt == "epub":
            assert result["anchor"]["chapter"] == 2 and "OPS-001" not in str(result)
        if fmt != "txt":
            assert result["items"][-1]["role"] == "quote"
            original = env["PASSAGE_ID"]
            env["PASSAGE_ID"] = shown[15 if fmt == "md" else 13]["id"]
            row = run("cited_row")
            target = row["items"][row["target"]]["cell"]
            assert row["range"] == "A2:B2" and target["value"] == "12 heures"
            line = 30 if fmt == "md" or handbook else 22
            assert target["lines"] == {"kind": "lines", "start": line, "end": line}
            if fmt == "epub":
                assert target["chapter"] == 2 and "48 heures" not in str(row)
            env["PASSAGE_ID"] = original
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    env.update(
        SOURCE_FORMAT="log",
        VERSION="1",
        PREVIEW_ONLY="true",
        SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / "support.log"),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
    ready()
    shown = run("preview_document")
    assert len(shown) == 3
    env["PASSAGE_ID"] = shown[1]["id"]
    proof = run("get_citation")
    context = run("cited_section")
    assert proof["location"] == context["anchor"]
    assert context["anchor"]["role"] == "event" and context["anchor"]["block"] == 2
    assert context["anchor"]["lines"] == {"kind": "lines", "start": 5, "end": 7}
    assert [item["text"] for item in context["items"]] == [proof["body"]]
    assert "15 minutes" in proof["body"] and "INC-0427" in proof["body"]
    assert "45 minutes" not in str(context) and "SYS-0442" not in str(context)
    run("download", 404)
    run("delete_document")
    run("cited_section", 404)
    for fmt in (
        "py",
        "js",
        "ts",
        "tsx",
        "jsx",
        "sql",
        "java",
        "sh",
        "css",
        "go",
        "rs",
        "c",
        "cpp",
        "h",
        "cs",
        "php",
        "rb",
    ):
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / ("support." + fmt)),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        shown = run("preview_document")
        assert "MASKED" not in str(shown) and "999 minutes" not in str(shown)
        (target,) = (row for row in shown if "INC-0427" in row["body"])
        env["PASSAGE_ID"] = target["id"]
        proof = run("get_citation")
        context = run("cited_section")
        loc = context["anchor"]
        assert loc == proof["location"] and loc["program"] == fmt
        assert loc["path"] == [
            ".support_france::after" if fmt == "css" else "support_france"
        ]
        assert loc["lines"]["start"] == {
            "sql": 4,
            "java": 7,
            "cs": 7,
            "go": 8,
            "php": 8,
        }.get(fmt, 6)
        assert [x["text"] for x in context["items"]] == [proof["body"]]
        assert "15 minutes" in str(context) and "45 minutes" not in str(context)
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    for fmt in ("eml", "msg", "mbox"):
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / ("support." + fmt)),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        shown = run("preview_document")
        assert (
            len(shown) == (14 if fmt == "mbox" else 7)
            and "MASKED" not in str(shown)
            and "hidden@atlas" not in str(shown)
        )
        env["PASSAGE_ID"] = shown[12 if fmt == "mbox" else 5]["id"]
        proof = run("get_citation")
        context = run("cited_section")
        loc = context["anchor"]
        assert loc == proof["location"] and loc["lines"] == {
            "kind": "lines",
            "start": 1,
            "end": 1,
        }
        origin = loc["mail"]
        assert origin["message"] == (2 if fmt == "mbox" else 1) and origin["sent"] == (
            "2026-03-17T09:00:00+01:00" if fmt != "msg" else "2026-03-17T08:00:00+00:00"
        )
        assert origin["attachment"] == {
            "number": 2,
            "name": "Délais.txt",
            "format": "txt",
        }
        assert [row["text"] for row in context["items"]] == [
            "France · Support P1 sous 15 minutes.",
            "INC-0427",
        ]
        assert "45 minutes" not in str(context)
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    env.update(
        SOURCE_FORMAT="xml",
        VERSION="1",
        PREVIEW_ONLY="true",
        SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / "support.xml"),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
    ready()
    shown = run("preview_document")
    assert len(shown) == 8 and "MASKED" not in str(shown)
    env["PASSAGE_ID"] = shown[5]["id"]
    proof = run("get_citation")
    context = run("cited_section")
    loc = context["anchor"]
    assert loc == proof["location"] and loc["path"] == ["Atlas", "France"]
    assert loc["element"] == ["support[1]", "zone[3]", "Q{urn:atlas:delai}delai[1]"]
    assert loc["lines"] == {"kind": "lines", "start": 12, "end": 13}
    assert [row["text"] for row in context["items"]] == [
        "France",
        "France · Support P1 sous 15 minutes.",
        "INC-0427",
    ]
    assert "45 minutes" not in str(context)
    run("download", 404)
    run("delete_document")
    run("cited_section", 404)
    for fmt in ("dita", "ditamap"):
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / ("support." + fmt)),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        shown = run("preview_document")
        assert "MASKED" not in str(shown) and "support.dita" not in str(shown)
        env["PASSAGE_ID"] = shown[5]["id"]
        proof = run("get_citation")
        context = run("cited_section")
        loc = context["anchor"]
        assert loc == proof["location"] and loc["path"] == ["Atlas", "France"]
        assert loc["dita"]["id"] == "fr" and loc["dita"]["map"] == (fmt == "ditamap")
        line = 14 if fmt == "dita" else 11
        assert loc["lines"] == {"kind": "lines", "start": line, "end": line}
        assert proof["body"] == "France · Support P1 sous 15 minutes."
        assert "INC-0427" in str(context) and "45 minutes" not in str(context)
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    for fmt in ("json", "jsonl", "yaml", "yml", "toml", "ini"):
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / ("support." + fmt)),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        shown = run("preview_document")
        assert len(shown) == 5 and "MASKED" not in str(shown)
        env["PASSAGE_ID"] = shown[2]["id"]
        proof = run("get_citation")
        assert proof["body"] == 'Support P1 = "15 minutes"'
        context = run("cited_section")
        loc = context["anchor"]
        assert (
            loc == proof["location"]
            and loc["data"]["pointer"] == "/Atlas France/Support P1"
        )
        assert loc["data"].get("record") == (2 if fmt == "jsonl" else None)
        line = {"json": 7, "jsonl": 2}.get(fmt, 6)
        assert loc["lines"] == {"kind": "lines", "start": line, "end": line}
        assert [x["block"] for x in context["items"]] == [3, 4]
        assert context["items"][1]["data"]["pointer"] == "/Atlas France/Ticket"
        assert "INC-0427" in str(context) and "45 minutes" not in str(context)
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    for fmt in ("tex", "latex"):
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            PREVIEW_ONLY="true",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / "support.tex"),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"], env["PREVIEW_ONLY"]
        ready()
        shown = run("preview_document")
        assert "MASKED" not in str(shown) and len(shown) == 13
        env["PASSAGE_ID"] = shown[5]["id"]
        source = run("get_citation")
        assert source["body"] == "Support P1 sous 15 minutes."
        found = run("cited_section")
        assert found["anchor"] == source["location"]
        assert found["anchor"]["lines"] == {"kind": "lines", "start": 13, "end": 14}
        assert found["items"][2]["text"] == "Référence INC-0427"
        assert "Belgique" not in str(found)
        run("download", 404)
        run("delete_document")
        run("cited_section", 404)
    for fmt, page, position, shape in [
        ("svg", 1, 5, "fr-escalation"),
        ("drawio", 2, 8, "response"),
        ("vsdx", 2, 6, "5"),
    ]:
        env.update(
            SOURCE_FORMAT=fmt,
            VERSION="1",
            SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / f"support.{fmt}"),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FILE"], env["SOURCE_FORMAT"]
        ready()
        shown = run("preview_document")
        proof = shown[position - 1]
        assert "SECRET" not in str(shown)
        assert proof["body"] == "France · Support P1 sous 15 minutes."
        assert proof["page"] == page and proof["position"] == position
        assert proof["location"]["diagram"] and proof["location"]["shape"] == shape
        env.update(PASSAGE_ID=proof["id"], POSITION=str(proof["position"]))
        assert run("get_citation") == proof
        run("show_region")
        run("delete_document")
        run("show_region", 404)
        run("get_citation", 404)
    env.update(
        SOURCE_FORMAT="pdf",
        VERSION="1",
        SOURCE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "columns.pdf").read_bytes()
        ).decode(),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    ready()
    proof = next(p for p in run("preview_document") if "INC-0427" in p["body"])
    assert "45 minutes" not in proof["body"] and "15 minutes" in proof["body"]
    assert proof["page"] == 2 and proof["location"]["page_label"] == "A-12"
    assert proof["location"]["column"] == 2 and proof["location"]["left"] > 0.5
    env.update(PASSAGE_ID=proof["id"], POSITION=str(proof["position"]))
    assert run("get_citation") == proof
    run("show_region")
    run("delete_document")
    run("show_region", 404)
    run("get_citation", 404)
    env["SOURCE_BASE64"] = base64.b64encode(
        (Path(os.environ["FILES_DIR"]) / "tables.pdf").read_bytes()
    ).decode()
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    ready()
    env["PASSAGE_OFFSET"] = "40"
    proof = next(p for p in run("preview_document") if p["body"].endswith("149 € HT"))
    del env["PASSAGE_OFFSET"]
    cell = proof["location"]
    assert cell["region"]["page_label"] == "T-04" and cell["table"] == "2"
    assert proof["page"] == 2 and cell["address"] == "B2"
    env.update(PASSAGE_ID=proof["id"], POSITION=str(proof["position"]))
    assert run("get_citation") == proof
    row = run("cited_row")
    assert row["page"] == 2 and row["range"] == "A2:C2" and row["total"] == 3
    assert row["items"][1]["cell"] == cell
    run("show_region")
    run("delete_document")
    for action in ("show_region", "get_citation", "cited_row"):
        run(action, 404)
    env["SOURCE_BASE64"] = base64.b64encode(
        (Path(os.environ["FILES_DIR"]) / "fields.pdf").read_bytes()
    ).decode()
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    ready()
    shown = run("preview_document")
    assert (
        len(shown) == 16
        and "EXCLUDED" not in str(shown)
        and "internal_" not in str(shown)
    )
    proof = next(p for p in shown if p["body"].endswith("15 minutes"))
    control = proof["location"]["field"]
    assert proof["page"] == 2 and proof["location"]["page_label"] == "S-02"
    assert control == {
        "type": "text",
        "label": "Délai P1 France / P1 delay",
        "value": "15 minutes",
    }
    assert shown[12]["location"]["field"]["value"] == "Pro"
    assert shown[13]["location"]["field"]["checked"] is True
    env.update(PASSAGE_ID=proof["id"], POSITION=str(proof["position"]))
    assert run("get_citation") == proof
    run("show_region")
    run("delete_document")
    run("get_citation", 404)
    run("show_region", 404)
    for fmt in ("docx", "odt", "rtf", "doc", "pages"):
        env["SOURCE_FORMAT"] = fmt
        env["SOURCE_BASE64"] = base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / ("support." + fmt)).read_bytes()
        ).decode()
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        ready()
        shown = run("preview_document")
        assert "MASKED" not in str(shown) and len(shown) == 14
        env["PASSAGE_ID"] = shown[5]["id"]
        section = run("cited_section")
        assert section["anchor"]["path"] == ["Atlas France", "Escalade"]
        assert section["items"][1]["text"] == "Support P1 sous 15 minutes."
        assert "Belgique" not in str(section)
        env["PASSAGE_ID"] = shown[-1]["id"]
        assert run("cited_row")["items"][1]["cell"]["value"] == "12 heures"
        run("cited_section", 404)
        run("delete_document")
    del env["SOURCE_BASE64"], env["SOURCE_FORMAT"]
    env["XLS_BASE64"] = base64.b64encode(
        (Path(os.environ["FILES_DIR"]) / "rates.xls").read_bytes()
    ).decode()
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["XLS_BASE64"]
    ready()
    values = {
        p["location"]["address"]: p["location"]["value"]
        for p in run("preview_document")
    }
    assert values["B2"] == "15 %" and values["C2"] == "2028-02-29"
    run("delete_document")
    env.update(
        IMAGE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "notice.png").read_bytes()
        ).decode(),
        VERSION="1",
    )
    # Stream binary input through jq. An encoded scan can exceed the
    # per-variable limit of the operating system long before the API limit.
    env.update(
        SOURCE_FORMAT="pdf",
        SOURCE_FILE=str(Path(os.environ["FILES_DIR"]) / "scan-tables.pdf"),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FORMAT"], env["SOURCE_FILE"]
    ready("review")
    env["PASSAGE_OFFSET"] = "40"
    ready_scan = run("read_review")
    target = next(
        item for item in ready_scan["items"] if item["chunk"]["body"] == "149 € HT"
    )
    zone = target["chunk"]["location"]
    assert zone["grid"] == {"table": 2, "row": 2, "column": 2, "address": "B2"}
    assert target["chunk"]["page"] == 2 and zone["confidence"] is not None
    env.update(
        POSITION=str(target["position"]),
        REVIEW_REVISION=str(ready_scan["revision"]),
        REVIEW_ACTION="approve",
    )
    run("show_region")
    run("submit_review")
    ready()
    result = next(
        item
        for item in run("preview_document")
        if item["position"] == target["position"]
    )
    del env["PASSAGE_OFFSET"]
    assert result["origin"]["method"] == "ocr" and result["location"]["region"] == zone
    env["PASSAGE_ID"] = result["id"]
    assert run("get_citation") == result
    row = run("cited_row")
    assert [c["cell"]["value"] for c in row["items"]] == [
        "Pro France",
        "149 € HT",
        "12 mois",
    ]
    run("delete_document")
    run("cited_row", 404)
    for fmt in ("pptx", "odp", "ppt", "key", "docx", "odt", "rtf", "doc", "pages"):
        word = fmt in ("docx", "odt", "rtf", "doc", "pages")
        index = 2 if word else 1
        env.update(
            SOURCE_FORMAT=fmt,
            PREVIEW_ONLY="true",
            SOURCE_BASE64=base64.b64encode(
                (Path(os.environ["FILES_DIR"]) / f"capture.{fmt}").read_bytes()
            ).decode(),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FORMAT"], env["SOURCE_BASE64"], env["PREVIEW_ONLY"]
        ready("review")
        report = run("version_pages")
        assert report["processed"] == report["total"] == 3
        expected = (
            {1: "native", 2: "ocr", 3: "native"}
            if word
            else {
                1: "mixed",
                2: "blank",
                3: "native",
            }
        )
        assert {v["number"]: v["status"] for v in report["items"]} == expected
        pending = run("read_review")
        assert "SECRET" not in str(pending) and pending["image_pages"] == [index]
        evidence = pending["items"][index]["chunk"]
        region = evidence["location"]
        assert evidence["body"] == "P1 sous 15 minutes"
        if word:
            assert region["illustration"] == 1 and evidence["page"] == 2
            assert evidence["section"] == "Support Atlas"
        else:
            assert region["slide"] == evidence["page"] == 1 and region["block"] == 2
        env.update(
            REVIEW_ACTION="approve",
            REVIEW_REVISION=str(pending["revision"]),
            POSITION=str(index + 1),
        )
        run("show_region")
        run("submit_review")
        ready()
        proof = run("preview_document")[index]
        assert proof.get("logical_parts", False) == word
        assert proof["origin"]["method"] == "ocr" and proof["location"] == region
        env["PASSAGE_ID"] = proof["id"]
        assert run("get_citation") == proof
        run("download", 404)
        run("show_region", 404)
        run("delete_document")
        run("get_citation", 404)
    for fmt in ("gif", "heic", "heif"):
        frame = 3 if fmt == "gif" else 1
        path = "shift.gif" if fmt == "gif" else "notice." + fmt
        env.update(
            SOURCE_FORMAT=fmt,
            PREVIEW_ONLY="true" if fmt == "heif" else "false",
            SOURCE_BASE64=base64.b64encode(
                (Path(os.environ["FILES_DIR"]) / path).read_bytes()
            ).decode(),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        del env["SOURCE_FORMAT"], env["SOURCE_BASE64"], env["PREVIEW_ONLY"]
        ready("review")
        report = run("version_pages")
        assert report["processed"] == report["total"] == frame
        if fmt == "gif":
            assert {v["number"]: v["status"] for v in report["items"]} == {
                1: "ocr",
                2: "blank",
                3: "ocr",
            }
        pending = run("read_review")
        piece = pending["items"][-1]
        assert "MASKED" not in str(pending)
        assert (
            piece["chunk"]["page"] == frame
            and piece["chunk"]["body"] == "P1 sous 15 minutes"
        )
        env.update(
            REVIEW_ACTION="approve",
            REVIEW_REVISION=str(pending["revision"]),
            POSITION=str(piece["position"]),
        )
        run("show_region")
        run("submit_review")
        ready()
        if fmt == "heif":
            assert run("download", 404)["code"] == "not_found"
            assert run("show_region", 404)["code"] == "not_found"
        else:
            run("show_region")
        assert run("preview_document")[-1]["body"] == "P1 sous 15 minutes"
        run("delete_document")
        run("show_region", 404)
    for source in ("png", "pdf"):
        if source == "pdf":
            env.update(
                SOURCE_FORMAT=source,
                SOURCE_BASE64=base64.b64encode(
                    (Path(os.environ["FILES_DIR"]) / "tiles.pdf").read_bytes()
                ).decode(),
            )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        if source == "pdf":
            del env["SOURCE_FORMAT"], env["SOURCE_BASE64"]
        ready("review")
        pending = run("read_review")
        assert pending["total"] == 2
        header, line = pending["items"]
        coverage = run("version_pages")
        assert coverage["total"] == coverage["processed"] == 1
        assert coverage["items"][0]["automatic_language"]
        assert coverage["items"][0]["recognized_languages"] == ["fr+en"]
        if source == "png":
            assert coverage["items"][0]["status"] == "ocr"
            assert abs(coverage["items"][0]["reading_rotation"]) <= 1
        if source == "pdf":
            assert coverage["items"][0]["status"] == "mixed"
            assert coverage["items"][0]["confidence_min"] > 0
            assert coverage["items"][0]["layer_warning"] is None
            assert pending["priorities"] == []
            assert header["chunk"]["body"] == "Atlas"
            assert header["chunk"]["location"]["confidence"] is None
        assert line["chunk"]["location"]["confidence"] > 0
        assert line["chunk"]["page"] == 1 and "15 minutes" in line["chunk"]["body"]
        env["REVIEW_REVISION"] = str(pending["revision"])
        env["POSITION"] = str(line["position"])
        run("show_region")
        expected = line["chunk"]["body"]
        if source == "png":
            expected = expected.replace("15 minutes", "15 min")
            env.update(
                REVIEW_ACTION="correct",
                CORRECTION_TEXT=expected,
                CORRECTION_REASON="wording",
            )
            assert run("submit_review")["latest"]["details"]["state"] == "review"
            assert (
                run("submit_review", replay=True)["latest"]["details"]["state"]
                == "review"
            )
            assert run("submit_review", 409)["code"] == "review_conflict"
            del env["CORRECTION_TEXT"], env["CORRECTION_REASON"]
            entry = run("list_corrections")["items"][0]
            assert (
                entry["before"] == line["chunk"]["body"] and entry["after"] == expected
            )
            env.update(
                CORRECTION_REVISION=str(entry["revision"]),
                REVIEW_REVISION=str(run("read_review")["revision"]),
            )
            run("correction_region")
        env["REVIEW_ACTION"] = "approve"
        assert run("submit_review")["latest"]["state"] == "pending"
        ready()
        run("show_region")
        assert run("preview_document")[1]["body"] == expected
        if source == "png":
            assert run("list_corrections")["items"][0] == entry
            run("correction_region")
        run("delete_document")
        run("show_region", 404)
    env.update(
        OCR_DISABLED="1",
        SOURCE_FORMAT="pdf",
        SOURCE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "partial.pdf").read_bytes()
        ).decode(),
    )
    # Keep the owner and contributor sessions separate throughout the reading.
    member_csrf = env["CSRF"]
    assert run("set_capture", 403)["code"] == "forbidden"
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf)
    assert not run("set_capture")["enabled"]
    env.update(JAR=str(folder / "member"), CSRF=member_csrf)
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FORMAT"], env["SOURCE_BASE64"], env["OCR_DISABLED"]
    ready("review")
    pending = run("read_review")
    assert pending["excluded_pages"] == [3] and pending["total"] == 1
    env["REVIEW_REVISION"] = str(pending["revision"])
    assert run("submit_review", 409)["code"] == "review_conflict"
    env.update(PAGE="3", IDEMPOTENCY_KEY=str(uuid4()))
    env["RUN_ID"] = run("start_recognition")["id"]
    with (folder / "response.headers").open("rb") as headers_file:
        headers_file.readline()
        assert parse_headers(headers_file)["Location"].endswith(
            "/recognitions/" + env["RUN_ID"]
        )
    assert run("start_recognition")["id"] == env["RUN_ID"]
    ready("review")
    comparison = run("compare_recognition")
    assert comparison["before"] == [] and "Annexe" in comparison["after"][0]["body"]
    run("recognition_original")
    env.update(
        REVIEW_REVISION=str(comparison["revision"]),
        OCR_DECISION="discard",
        IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert run("decide_recognition")["state"] == "discarded"
    assert run("decide_recognition")["state"] == "discarded"
    run("recognition_original", 404)
    env["REVIEW_REVISION"] = str(run("read_review")["revision"])
    env["EXCLUDED_PAGES"] = "[3]"
    assert run("submit_review")["latest"]["state"] == "pending"
    del env["EXCLUDED_PAGES"]
    ready()
    assert run("preview_document")[0]["excluded_pages"] == [3]
    env.update(LATEST_VERSION="1", IDEMPOTENCY_KEY=str(uuid4()))
    copy = run("open_review_copy")
    with (folder / "response.headers").open("rb") as headers_file:
        headers_file.readline()
        assert parse_headers(headers_file)["Location"].endswith(
            "/versions/2/diagnostic"
        )
    assert run("open_review_copy")["id"] == copy["id"]
    ready("review")
    env["VERSION"] = "2"
    assert run("read_review")["excluded_pages"] == [3]
    env["VERSION"] = "1"
    assert run("preview_document")[0]["excluded_pages"] == [3]
    run("delete_document")
    env.update(
        SOURCE_FORMAT="png",
        SOURCE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "notice.png").read_bytes()
        ).decode(),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FORMAT"], env["SOURCE_BASE64"]
    ready("failed")
    recovery = run("version_diagnostic")["recovery"]
    assert recovery["pages"] == [1]
    env.update(
        REVIEW_REVISION=str(recovery["revision"]),
        PAGE="1",
        IDEMPOTENCY_KEY=str(uuid4()),
    )
    env["RUN_ID"] = run("start_recognition")["id"]
    ready("review")
    comparison = run("compare_recognition")
    assert not comparison["before"] and "15 minutes" in comparison["after"][1]["body"]
    run("recognition_original")
    env.update(
        REVIEW_REVISION=str(comparison["revision"]),
        OCR_DECISION="apply",
        IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert run("decide_recognition")["state"] == "applied"
    env["REVIEW_REVISION"] = str(run("read_review")["revision"])
    assert run("submit_review")["latest"]["state"] == "pending"
    ready()
    assert "15 minutes" in run("preview_document")[1]["body"]
    run("delete_document")
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf)
    env.update(OCR_THRESHOLD="93", OCR_REVIEW="uncertain")
    assert run("set_capture")["threshold"] == 93
    del env["OCR_THRESHOLD"], env["OCR_REVIEW"]
    env.update(
        JAR=str(folder / "member"),
        CSRF=member_csrf,
        SOURCE_FORMAT="png",
        SOURCE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "invoice.png").read_bytes()
        ).decode(),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FORMAT"], env["SOURCE_BASE64"]
    ready("review")
    pending = run("read_review")
    assert pending["value_alerts"][0]["position"] == 1
    chunk = pending["items"][0]["chunk"]
    value = chunk["uncertain_values"][0]
    assert (
        value["kind"] == "date"
        and chunk["body"][value["start"] : value["end"]] == "14/02/2026"
    )
    assert value["confidence"] < 93 <= chunk["location"]["confidence"]
    env.update(POSITION="1", ENHANCED="true")
    run("show_region", 404)
    run("delete_document")
    env.update(
        SOURCE_FORMAT="png",
        SOURCE_BASE64=base64.b64encode(
            (Path(os.environ["FILES_DIR"]) / "pale.png").read_bytes()
        ).decode(),
    )
    env["DOCUMENT_ID"] = run("upload_document")["id"]
    del env["SOURCE_FORMAT"], env["SOURCE_BASE64"]
    ready("review")
    pending = run("read_review")
    assert pending["items"][0]["chunk"]["location"]["adjustment"]["denoise"]
    run("show_region")
    adjusted = out.read_bytes()
    del env["ENHANCED"]
    run("show_region")
    assert adjusted != out.read_bytes()
    run("delete_document")
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf)
    assert run("set_capture")["enabled"]
    env.update(JAR=str(folder / "member"), CSRF=member_csrf)
    env.update(REQUEST_ID=str(uuid4()), POSITION="1")
    env["BATCH_ID"] = run("create_import")["id"]
    assert run("create_import")["id"] == env["BATCH_ID"]
    assert run("get_import")["remaining"] == 1
    batches = run("list_imports")
    assert batches["total"] >= 1
    catalogue = run("ingestion_capabilities")
    assert (
        sorted(ext for row in catalogue["formats"] for ext in row["rule"]["extensions"])
        == batches["formats"]
    )
    assert catalogue["limits"] == batches["limits"] and set(
        catalogue["ocr_languages"]
    ) == {"fr", "en"}
    assert all(row["available"] for row in catalogue["formats"])
    env.update(IDEMPOTENCY_KEY=str(uuid4()), POSITION="2")
    assert run("add_import_items")["remaining"] == 2
    assert run("add_import_items")["remaining"] == 2
    assert run("remove_import_item")["total"] == 1
    assert run("add_import_items")["remaining"] == 1
    env["POSITION"] = "1"
    env["UPLOAD_ID"] = run("start_upload")["id"]
    assert run("start_upload", replay=True)["id"] == env["UPLOAD_ID"]
    assert run("read_upload")["missing"] == [1]
    run("abandon_upload")
    run("start_upload", 404, replay=True)
    env["UPLOAD_ID"] = run("start_upload")["id"]
    source_path = folder / "part"
    source_path.write_bytes(b"Atlas")

    env.update(
        PART="1",
        PART_FILE=str(source_path),
        PART_SHA256=hashlib.sha256(b"Atlas").hexdigest(),
    )
    assert run("upload_part")["received_bytes"] == 5
    assert run("upload_part")["received"] == [1]
    assert run("complete_upload")["verified"]
    assert run("complete_upload", replay=True)["verified"]
    assert run("get_import")["items"][0]["state"] == "staged"
    plan = run("preview_import")
    assert plan["created"] == 1 and plan["size"] == 5
    env.update(IMPORT_CONFIRMATION=plan["confirmation"], IDEMPOTENCY_KEY=str(uuid4()))
    accepted = run("commit_import")
    assert accepted["id"] == env["BATCH_ID"] and accepted["processing"] == 1
    env["DOCUMENT_ID"] = accepted["items"][0]["document_id"]
    assert run("commit_import")["items"][0]["document_id"] == env["DOCUMENT_ID"]
    assert run("submit_item")["document_id"] == env["DOCUMENT_ID"]
    assert run("submit_item", replay=True)["document_id"] == env["DOCUMENT_ID"]
    ready()
    assert run("get_import")["ready"] == 1
    report = run("list_import_items")
    assert report["total"] == 1 and report["items"][0]["path"] == "Equipe/Guide.txt"
    record = report["items"][0]
    assert (
        record["admission"]
        == record["submission"]
        == {**plan["limits"], "reader_mib": 8}
    )
    assert run("import_report_json") == report
    run("import_report_csv")
    run("forget_import")
    run("delete_document")
    env.pop("UPLOAD_ID")
    import io
    import zipfile

    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("Dossier/Guide.txt", b"Example")
    env.update(
        REQUEST_ID=str(uuid4()),
        ZIP_BASE64=base64.b64encode(stream.getvalue()).decode(),
        ZIP_SHA256=hashlib.sha256(stream.getvalue()).hexdigest(),
    )
    assert (
        catalogue["archives"] == batches["archives"]
        and catalogue["archive_mib"] == batches["archive_mib"]
    )
    source_path.write_bytes(stream.getvalue())
    env.update(
        ARCHIVE_NAME="Support.zip",
        ARCHIVE_BYTES=str(source_path.stat().st_size),
        ARCHIVE_SHA256=env["ZIP_SHA256"],
        PART="1",
        PART_FILE=str(source_path),
        PART_SHA256=env["ZIP_SHA256"],
        POSITION="1",
    )
    container = run("create_archive_import")
    env["BATCH_ID"] = container["id"]
    assert run("create_archive_import") == container and not container["expanded"]
    env["UPLOAD_ID"] = run("start_upload")["id"]
    assert run("upload_part")["received_bytes"] == len(stream.getvalue())
    assert run("complete_upload")["verified"]
    expanded = run("expand_archive")
    assert (
        expanded == run("expand_archive", replay=True)
        and expanded["expanded"]
        and expanded["preview_only"]
    )
    assert (
        expanded["items"][0]["path"] == "Dossier/Guide.txt"
        and expanded["items"][0]["state"] == "staged"
    )
    assert run("cancel_import")["skipped"] == 1
    assert run("cancel_import", replay=True)["skipped"] == 1
    assert run("expand_archive", replay=True)["skipped"] == 1
    run("forget_import")
    run("expand_archive", 404, replay=True)
    env.pop("UPLOAD_ID")
    reserved = run("import_zip")
    env["BATCH_ID"] = reserved["id"]
    batch = run("get_import")
    assert reserved["preview_only"] and batch["preview_only"]
    assert batch["items"][0]["state"] == "staged"
    assert run("cancel_import")["skipped"] == 1
    run("forget_import")
    assert [
        ext for rule in catalogue["archive_rules"] for ext in rule["extensions"]
    ] == catalogue["archives"]
    for name, kind in [
        ("Atlas.tar", "tar"),
        ("Atlas.tar.gz", "tar.gz"),
        ("Atlas.tgz", "tgz"),
        ("Notice.txt.gz", "gz"),
        ("support.7z", "7z"),
    ]:
        package = (Path(os.environ["FILES_DIR"]) / name).read_bytes()
        source_path.write_bytes(package)
        checksum = hashlib.sha256(package).hexdigest()
        env.update(
            REQUEST_ID=str(uuid4()),
            ARCHIVE_NAME=name,
            ARCHIVE_BYTES=str(len(package)),
            ARCHIVE_SHA256=checksum,
            PART_SHA256=checksum,
        )
        env["BATCH_ID"] = run("create_archive_import")["id"]
        env["UPLOAD_ID"] = run("start_upload")["id"]
        assert run("upload_part")["received_bytes"] == len(package)
        assert run("complete_upload")["verified"]
        result = run("expand_archive")
        assert result["archive_format"] == kind and result["expanded"]
        paths = {i["path"]: i["state"] for i in result["items"]}
        assert (
            paths["Notice.txt" if kind == "gz" else "Équipe/Échéances.txt"] == "staged"
        )
        if kind == "7z":
            assert (
                paths["Copies/Échéances.txt"] == "staged"
                and paths["Équipe/Note.pdf"] == "rejected"
            )
        assert result["failed"] == (0 if kind == "gz" else 1)
        run("cancel_import")
        run("forget_import")
        env.pop("UPLOAD_ID")
    # Synthetic map and topic in the same manifest, kept outside public files.
    package = (Path(os.environ["FILES_DIR"]) / "dita.zip").read_bytes()
    env.update(
        REQUEST_ID=str(uuid4()),
        ZIP_BASE64=base64.b64encode(package).decode(),
        ZIP_SHA256=hashlib.sha256(package).hexdigest(),
    )
    env["BATCH_ID"] = run("import_zip")["id"]
    members = []
    env["ZIP_STAGED"] = "true"
    for dita_position in ("1", "2"):
        env["POSITION"] = dita_position
        env["DOCUMENT_ID"] = run("submit_item")["document_id"]
        members.append(env["DOCUMENT_ID"])
        ready()
    run("forget_import")
    env["DOCUMENT_ID"] = members[0]
    env["PASSAGE_ID"] = run("preview_document")[5]["id"]
    assert run("get_citation")["location"]["dita"]["map"]
    env["FOLDER_ID"] = run("create_folder")["id"]
    impact = run("preview_transfer")
    assert impact["outgoing_links"] == 4 and "support.dita" not in str(impact)
    env.update(MOVE_CONFIRMATION=impact["confirmation"], IDEMPOTENCY_KEY=str(uuid4()))
    assert run("move_resources") == impact
    links = run("cited_references")
    assert links["total"] == 1 and links["items"][0]["document_id"] == members[1]
    assert links["items"][0]["location"]["lines"]["start"] == 14
    assert links["items"][0]["preview_only"] and "support.dita" not in str(links)
    env["DOCUMENT_ID"] = members[1]
    run("delete_document")
    assert run("cited_references") == {"total": 0, "items": []}
    env["DOCUMENT_ID"] = members[0]
    run("delete_document")
    run("cited_references", 404)
    run("delete_folder")
    env.pop("ZIP_STAGED")
    env.update(LANGUAGE="fr", IDEMPOTENCY_KEY=str(uuid4()))
    pasted = run("parse_article_paste")
    assert (
        pasted["filtered"] and pasted["markdown"] == "## Support\n\n**P1** · 15 minutes"
    )
    templates = run("list_article_templates")
    assert templates[1]["id"] == "procedure" and templates[1]["title"] == "Procédure"
    env.update(ARTICLE_TEXT=templates[1]["markdown"])
    env.update(
        DRAFT_ID=run("create_draft")["id"],
        IMAGE_FILE=str(Path(os.environ["FILES_DIR"]) / "notice.png"),
        IMAGE_SHA256=hashlib.sha256(base64.b64decode(env["IMAGE_BASE64"])).hexdigest(),
    )
    assert run("create_draft")["id"] == env["DRAFT_ID"]
    private = run("read_draft")
    assert private["markdown"] == env["ARTICLE_TEXT"]
    assert private["structure"]["blocks"][0]["kind"] == "heading"
    del env["ARTICLE_TEXT"]
    run("create_draft", 409)
    assert run("list_drafts")["total"] == 1
    env["REVISION"] = str(run("read_draft")["revision"])
    image = run("upload_illustration")
    env["DIGEST"] = image["sha256"]
    assert image["markdown"] == "![Atlas](media/" + env["DIGEST"] + ")"
    assert run("upload_illustration", replay=True) == image
    run("draft_illustration")
    saved_revision = str(run("save_draft")["revision"])
    run("upload_illustration", 409)
    run("export_markdown", 409)
    saved_id = env["DRAFT_ID"]
    env["REVISION"] = saved_revision
    # Keep the owner outside the team and invite a second contributor.
    previous = env.copy()
    env.update(
        JAR=str(folder / "cookies"),
        CSRF=owner_csrf,
        MEMBER_EMAIL=f"review-{uuid4()}@example.com",
    )
    env["TOKEN"] = run("invite")["token"]
    env.update(JAR=str(folder / "peer"), PASSWORD=secrets.token_urlsafe(24))
    peer = run("accept")["id"]
    peer_csrf = env["CSRF"]
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf, USER_ID=peer)
    run("update_member")
    env.update(previous)
    assert [item["id"] for item in run("list_reviewers")["items"]] == [peer]
    env.update(REVIEWER_ID=peer, IDEMPOTENCY_KEY=str(uuid4()))
    env["REVIEW_ID"] = run("request_review")["id"]
    assert run("request_review")["id"] == env["REVIEW_ID"]
    env.update(JAR=str(folder / "peer"), CSRF=peer_csrf)
    assert run("list_reviews")["items"][0]["id"] == env["REVIEW_ID"]
    run("read_draft", 404)
    env.update(
        BLOCK_ID=run("read_article_review")["structure"]["blocks"][0]["id"],
        IDEMPOTENCY_KEY=str(uuid4()),
    )
    run("review_illustration")
    assert run("comment_article")["position"] == 1
    assert run("comment_article")["position"] == 1
    run("close_article_review", 404)
    run("logout")
    env.update(previous)
    env["REVIEW_VIEW"] = "sent"
    assert run("list_reviews")["total"] == 1
    assert run("read_article_review")["comments"][0]["text"] == "Atlas P1 OK"
    run("close_article_review")
    run("read_article_review", 404)
    portable = run("export_markdown")
    markdown_file = folder / "import.md"
    markdown_file.write_bytes(portable)
    env.update(
        MARKDOWN_FILE=str(markdown_file),
        MARKDOWN_SHA256=hashlib.sha256(portable).hexdigest(),
    )
    imported = run("import_markdown")
    assert run("import_markdown")["id"] == imported["id"] != saved_id
    env.update(DRAFT_ID=imported["id"], REVISION=str(imported["revision"]))
    run("draft_illustration")
    assert run("export_markdown") == portable
    import_key = env["IDEMPOTENCY_KEY"]
    # Owner policy requires a human decision even for a text file.
    env.update(
        JAR=str(folder / "cookies"),
        CSRF=owner_csrf,
        OCR_REVIEW="all",
        OCR_THRESHOLD="93",
    )
    assert run("set_capture")["validation"] == "all"
    raw_attachment = b"Atlas P1. 15 minutes."
    appendix = folder / "Atlas.txt"
    appendix.write_bytes(raw_attachment)
    env.update(
        JAR=str(folder / "member"),
        CSRF=member_csrf,
        ATTACHMENT_FILE=str(appendix),
        ATTACHMENT_SIZE=str(len(raw_attachment)),
        ATTACHMENT_SHA256=hashlib.sha256(raw_attachment).hexdigest(),
        ALLOW_DOWNLOAD="true",
        IDEMPOTENCY_KEY=str(uuid4()),
    )
    slot = run("declare_attachment")
    assert slot["state"] == "waiting" and run("declare_attachment") == slot
    env.update(ATTACHMENT_ID=slot["id"], REVISION=str(slot["revision"]))
    run("publish_article", 409)
    run("upload_attachment")
    with (folder / "response.headers").open("rb") as headers_file:
        headers_file.readline()
        assert parse_headers(headers_file)["Location"].endswith(
            "/attachments/" + slot["id"]
        )
    run("upload_attachment", replay=True)
    deadline = time.monotonic() + 35
    while (status := run("attachment_status"))["state"] in {"pending", "checking"}:
        assert time.monotonic() < deadline
        time.sleep(0.25)
    assert status["state"] == "review"
    assert run("preview_attachment")["items"][0]["body"] == raw_attachment.decode()
    assert run("download_attachment") == raw_attachment
    env["IDEMPOTENCY_KEY"] = str(uuid4())
    assert run("approve_attachment")["state"] == "ready"
    assert run("approve_attachment")["state"] == "ready"
    env["REVISION"] = str(run("remove_attachment")["revision"])
    run("attachment_status", 404)
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf, OCR_REVIEW="uncertain")
    assert run("set_capture")["validation"] == "uncertain"
    del env["OCR_THRESHOLD"], env["OCR_REVIEW"]
    env.update(JAR=str(folder / "member"), CSRF=member_csrf)
    run("discard_draft")
    env["IDEMPOTENCY_KEY"] = import_key
    run("import_markdown", 404)
    env.update(DRAFT_ID=saved_id, REVISION="1")
    env.update(
        ARTICLE_TEXT="Incident P1. 5 minutes.\n\n![Atlas](media/" + env["DIGEST"] + ")"
    )
    comparison = run("compare_draft")
    assert "15 minutes" in comparison["markdown"] and comparison["local_changes"]
    run("copy_draft", 409)
    source_id = env["DRAFT_ID"]
    env["REVISION"] = str(comparison["revision"])
    run("compare_publication", 404)
    assert env["REVISION"] == saved_revision
    duplicate = run("copy_draft")
    assert duplicate["markdown"] == env["ARTICLE_TEXT"] and duplicate["id"] != source_id
    assert run("copy_draft")["id"] == duplicate["id"]
    blocks = run("read_draft")["structure"]
    assert blocks["schema_version"] == 1
    env.update(DRAFT_ID=duplicate["id"], REVISION=str(duplicate["revision"]))
    run("draft_illustration")
    run("discard_draft")
    env.update(DRAFT_ID=source_id, REVISION=saved_revision)
    del env["ARTICLE_TEXT"]
    # Resolve a text-only attachment by its own position in the published source.
    env.update(IDEMPOTENCY_KEY=str(uuid4()), ALLOW_DOWNLOAD="false")
    evidence = run("declare_attachment")
    saved_revision = str(evidence["revision"])
    env.update(REVISION=saved_revision, ATTACHMENT_ID=evidence["id"])
    run("upload_attachment")
    deadline = time.monotonic() + 35
    while (status := run("attachment_status"))["state"] in {"pending", "checking"}:
        assert time.monotonic() < deadline
        time.sleep(0.25)
    assert status["state"] == "ready"
    env.update(IDEMPOTENCY_KEY=str(uuid4()))
    env.update(
        DOCUMENT_ID=run("publish_article")["id"], VERSION="1", LATEST_VERSION="1"
    )
    assert run("publish_article")["id"] == env["DOCUMENT_ID"]
    with (folder / "response.headers").open("rb") as headers_file:
        headers_file.readline()
        assert parse_headers(headers_file)["Location"].endswith(
            f"/documents/{env['DOCUMENT_ID']}/versions/1/diagnostic"
        )
    env["REVISION"] = "1"
    run("publish_article", 409)
    env["REVISION"] = saved_revision
    run("draft_illustration", 404)
    ready()
    link = run("document_reference")
    env["REFERENCE"] = link["reference"]
    assert link["markdown"] == "[↗](internal/" + env["REFERENCE"] + ")"
    linked = run("resolve_reference")
    assert (
        linked["total"] > 0 and linked["items"][0]["document_id"] == env["DOCUMENT_ID"]
    )
    edition = run("read_article")
    assert env["DIGEST"] in edition["markdown"] and edition["structure"] == blocks
    assert (
        run("preview_document")[0]["origin"]["article_block_id"]
        == blocks["blocks"][0]["id"]
    )
    passage = run("preview_document")[-1]
    ref = {
        "id": evidence["id"],
        "downloadable": False,
        "position": 1,
        "filename": "Atlas.txt",
    }
    assert passage["origin"]["attachment"] == ref
    env["PASSAGE_ID"] = passage["id"]
    assert run("get_citation") == passage
    run("cited_row", 404)
    assert run("version_blocks")["items"][-1]["parts"][0]["attachment"] == ref
    run("article_illustration")
    # Both contributors accepted with the same display name. UUID order is random.
    people = run("list_contributors")
    assert people["total"] == 2
    assert {row["id"] for row in people["items"]} == {env["USER_ID"], peer}
    env.update(POLICY_REVISION=str(run("read_maintenance")["revision"]), RENEW="false")
    planned = run("schedule_maintenance")
    assert run("schedule_maintenance", replay=True) == planned
    run("schedule_maintenance", 409)
    assigned = run("list_maintenance")["items"][0]
    assert assigned["id"] == env["DOCUMENT_ID"]
    env["POLICY_REVISION"] = str(assigned["revision"])
    checked = run("confirm_review")
    assert checked["reviewed_version"] == 1
    assert run("confirm_review", replay=True) == checked
    env["POLICY_REVISION"] = str(checked["revision"])
    expired = run("expire_document")
    assert expired["expired"]
    assert run("expire_document", replay=True) == expired
    run("get_document", 404)
    run("article_illustration", 404)
    run("get_citation", 404)
    env.update(POLICY_REVISION=str(expired["revision"]), RENEW="true")
    planned = run("schedule_maintenance")
    assert run("schedule_maintenance", replay=True) == planned
    env.pop("RENEW")
    run("article_illustration")
    current = run("edit_article")
    assert run("edit_article", replay=True) == current
    env.update(DRAFT_ID=current["id"], REVISION=str(current["revision"]))
    draft_diff = run("compare_publication")
    assert draft_diff["draft"] == draft_diff["published"] == current["markdown"]
    assert draft_diff["draft_attachments"] == draft_diff["published_attachments"]
    assert draft_diff["version"] == 1
    env["REVISION"] = str(current["revision"] + 1)
    run("compare_publication", 409)
    env["REVISION"] = str(current["revision"])
    run("discard_draft")
    run("compare_publication", 404)
    run("edit_article", 404, replay=True)
    assert run("list_drafts")["total"] == 0
    run("delete_document")
    run("get_import_limits", 403)
    # The contributor must not have access to any evaluation operation.
    evaluation = folder / "evaluation.json"
    evaluation.write_text(
        json.dumps(
            {
                "title": "Atlas",
                "language": "fr",
                "documents": {"A": {"title": "Atlas", "sha256": "0" * 64}},
                "questions": [
                    {
                        "id": "Q001",
                        "question": "Atlas ?",
                        "task": "retrieval",
                        "answerable": True,
                        "difficulty": "easy",
                        "document_scope": "single",
                        "expected_document_ids": ["A"],
                        "references": [{"document_id": "A", "position": 1}],
                        "expected_answer": {"content": "Atlas", "format": "Phrase"},
                    }
                ],
            }
        )
    )
    env.update(
        EVALUATION_FILE=str(evaluation), SET_ID=str(uuid4()), JOB_ID=str(uuid4())
    )
    for action in (
        "list_evaluations",
        "generate_evaluation",
        "import_evaluation",
        "export_evaluation",
        "start_evaluation",
        "evaluation_report",
        "resume_evaluation",
        "stop_evaluation",
        "review_evaluation",
        "delete_evaluation",
    ):
        assert run(action, 404)["code"] == "not_found"
    run("logout")
    env.update(JAR=str(folder / "cookies"), CSRF=owner_csrf, EMAIL=env["OWNER_EMAIL"])
    assert run("session")["id"] == owner_id

    # The owner's session can evaluate its own publications, even though
    # none of the contributor's team documents are visible to the owner.
    assert run("list_evaluations") == []
    env.pop("TEAM_ID", None)
    documents = []
    for topic in ("Support", "Escalation"):
        env.update(
            SOURCE_FORMAT="txt",
            SOURCE_BASE64=base64.b64encode(
                f"{topic} P1 response time 15 minutes.".encode()
            ).decode(),
        )
        env["DOCUMENT_ID"] = run("upload_document")["id"]
        ready()
        documents.append(env["DOCUMENT_ID"])

    def finished_evaluation() -> dict[str, Any]:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            report = run("evaluation_report")
            if report["job"]["status"] == "completed":
                assert report["job"]["processed"] == 4
                return dict(report)
            assert report["job"]["status"] == "running"
            time.sleep(1)
        raise TimeoutError("evaluation")

    suite = run("generate_evaluation")
    env.update(SET_ID=suite["id"], JOB_ID=suite["jobs"][0]["id"])
    finished_evaluation()
    assert len(run("export_evaluation")["questions"]) == 4
    shutil.copyfile(out, evaluation)
    env["JOB_ID"] = run("start_evaluation")["id"]
    assert len(finished_evaluation()["results"]) == 4
    assert run("review_evaluation")["results"][0]["override"] is True
    run("delete_evaluation")
    env["SET_ID"] = run("import_evaluation")["id"]
    run("delete_evaluation")
    for doc in documents:
        env["DOCUMENT_ID"] = doc
        run("delete_document")
    run("disconnect_provider")
    assert not run("remove_key")["configured"]
    # Exercise refusal without making an outbound request. Successful calls use MockTransport in pytest.
    assert run("discover_models", 422)["code"] == "key_required"
    assert run("test_connection", 422)["code"] == "key_required"
    env["NEXT_PASSWORD"] = secrets.token_urlsafe(24)
    run("password")
    run("logout")
    assert ran == entries.keys()
    print(f"Verified {len(ran)} documented curl commands.")
    print(f"Verified {len(requests)} refusals with unique request IDs", dict(denials))


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
