"""Keep the HTTP contract, interactive reference and authorization policy aligned."""

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from tests.test_access import add, client, organization

PUBLIC = {
    "GET /api/v1/health",
    "POST /api/v1/session",
    "POST /api/v1/invitations/preview",
    "POST /api/v1/invitations/accept",
}


def reference() -> list[dict[str, Any]]:
    return list(json.loads(Path("web/src/reference.json").read_text()))


def verify_policy(spec: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    operations = {
        f"{method.upper()} {path}": operation
        for path, methods in spec["paths"].items()
        for method, operation in methods.items()
    }
    assert {row["route"] for row in entries} == operations.keys()
    assert len({row["id"] for row in entries}) == len(operations) == len(entries)
    assert {row["route"] for row in entries if row["role"] == "public"} == PUBLIC
    for row in entries:
        route = row["route"]
        operation = operations[route]
        assert operation["operationId"] == row["operationId"], route
        assert operation["operationId"].split("_api_v1_")[0] == row["id"], route
        if "202" in operation["responses"]:
            assert {"Location", "Retry-After"} <= operation["responses"]["202"][
                "headers"
            ].keys(), route
            assert (
                row["status"] == ("200" if row["id"] == "ask" else "202")
                and ' -D "$OUT.headers"' in row["curl"]
            ), route
        if route in PUBLIC:
            assert not operation.get("security"), route
            continue
        if route == "POST /api/v1/integrations/servicenow/dispatch":
            assert row["role"] == "servicenow"
            assert operation.get("security") == [{"ServiceNowDispatch": []}]
            assert (
                spec["components"]["securitySchemes"]["ServiceNowDispatch"]["scheme"]
                == "basic"
            )
        else:
            assert operation.get("security") == [{"APIKeyCookie": []}], route
        assert {"401", "403", "404"} <= operation["responses"].keys(), route
        assert {"401", "403", "404"} <= set(row["errors"]), route


def test_reference_distinguishes_inputs_and_required_fields() -> None:
    spec = json.loads(Path("openapi.json").read_text())
    for entry in reference():
        method, path = entry["route"].split()
        op = spec["paths"][path][method.lower()]
        expected = {
            (field["in"], field["name"]): field.get("required", False)
            for field in op.get("parameters", [])
        }
        if entry["id"] == "upload_part":
            body = op["requestBody"]["content"]["application/octet-stream"]["schema"]
            assert body["format"] == "binary" and body["maxLength"] == 1048576
            assert op["requestBody"]["required"] and expected["header", "X-Part-SHA256"]
            expected["binary", "application/octet-stream"] = True
        elif entry["id"] == "upload_attachment":
            body = op["requestBody"]["content"]["application/octet-stream"]["schema"]
            assert body["format"] == "binary" and op["requestBody"]["required"]
            assert body["minLength"] == 1 and body["maxLength"] == 8388608
            assert expected["query", "revision"]
            expected["binary", "application/octet-stream"] = True
        elif "requestBody" in op:
            body = op["requestBody"]["content"]["application/json"]["schema"]
            model = spec["components"]["schemas"][body["$ref"].split("/")[-1]]
            for name in model["properties"]:
                expected[("body", name)] = name in model.get("required", [])
        if entry["id"] in {"import_markdown", "upload_illustration"}:
            form = op["requestBody"]["content"]["multipart/form-data"]["schema"]
            file = form["properties"]["content"]
            assert file["minLength"] == 1 and file["format"] == "binary"
            assert file["maxLength"] == (
                8388608 if entry["id"] == "import_markdown" else 2097152
            )
            assert "content" in form["required"]
            assert ' -F "content=@' in entry["curl"] and "base64" not in entry["curl"]
            assert set(form["properties"]) == set(model["properties"])
            for name in form["properties"]:
                expected[("form", name)] = name in form["required"]
        fields = entry["inputs"]
        assert len(fields) == len(expected), entry["id"]
        assert {
            (field["source"], field["name"]): field["required"] for field in fields
        } == expected, entry["id"]
        assert all(field["type"] for field in fields)

    types = {
        (item["id"], field["name"]): field["type"]
        for item in reference()
        for field in item["inputs"]
    }
    assert types["upload_attachment", "application/octet-stream"] == "binary"
    assert types["declare_attachment", "sha256"] == "string"
    assert types["ask", "question"] == "string"
    assert types["ask", "org_id"] == "uuid"
    assert types["ask", "document_ids"] == "uuid[] | null"
    for endpoint in (
        "list_documents",
        "list_facets",
        "list_tags",
        "ingestion_queue",
        "ask",
        "search",
        "create_search_check",
        "cited_references",
    ):
        assert types[endpoint, "include_subfolders"] == "boolean"
        assert types[endpoint, "recursive"] == "boolean"
        assert types[endpoint, "document_ids"] == "uuid[] | null"
    for output in ("Conversation", "Transcript", "SearchCheck"):
        props = spec["components"]["schemas"][output]["properties"]
        assert "recursive" not in props and "include_subfolders" in props
    assert types["list_documents", "limit"] == "integer"
    assert types["list_documents", "batch_ids"] == "uuid[] | null"
    assert {route for route, key in types if key == "batch_ids"} == {"list_documents"}
    assert types["create_import", "files"] == "Entry[]"
    assert types["add_import_items", "files"] == "Entry[]"
    assert types["add_import_items", "Idempotency-Key"] == "uuid"
    assert types["preview_import", "decisions"] == "ImportDecision[]"
    assert types["commit_import", "Idempotency-Key"] == "uuid"
    assert types["preview_transfer", "destination"] == "MoveTarget"
    assert types["schedule_maintenance", "revision"] == "integer"
    assert types["schedule_maintenance", "expires_at"] == "date-time | null"


def test_served_policy_matches_documentation() -> None:
    spec = client().get("/api/v1/openapi.json").raise_for_status().json()
    assert spec == json.loads(Path("openapi.json").read_text())
    verify_policy(spec, reference())


def test_unreviewed_public_route_is_rejected() -> None:
    spec = json.loads(Path("openapi.json").read_text())
    entries = reference()
    # Even matching changes to the contract and guide require an explicit decision.
    spec["paths"]["/api/v1/organizations/{org_id}/capture"]["get"].pop("security")
    next(row for row in entries if row["id"] == "get_capture")["role"] = "public"
    with pytest.raises(AssertionError):
        verify_policy(spec, entries)


def test_owner_settings_require_an_active_owner(operator: TestClient) -> None:
    owner, org = organization(operator)
    readers = [add(owner, org, role) for role in ("member", "admin")]
    requests: set[UUID] = set()
    for entry in reference():
        method, path = entry["route"].split()
        if entry["role"] != "owner" or method != "GET":
            continue
        url = path.format(org_id=org.rsplit("/", 1)[1])
        assert owner.get(url).status_code == 200
        for reader in readers:
            response = reader.get(url)
            assert response.status_code == 403, path
            assert response.json() == {"code": "forbidden"}, path
            assert response.headers["Cache-Control"] == "private, no-store"
            correlation = UUID(response.headers["X-Request-ID"])
            assert correlation not in requests
            requests.add(correlation)
    assert requests
