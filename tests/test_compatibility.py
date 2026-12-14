"""Replay the released V1 contract and a strict client on unextended data."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation
from service.main import app
from tests import fixtures
from tests.price_book import workbook
from tests.test_access import add, create, organization, pwd, signed
from tests.test_knowledge import assign, configured, drain, file, publish

V1 = "dd68192247b986197e18221edb157b23ea82455b"
type Object = dict[str, Any]


def snapshot(filename: str) -> Any:
    # CI already checks out full history for the secret scan. Read only the
    # published JSON artifacts, never run code from the earlier revision.
    return json.loads(
        subprocess.check_output(["git", "show", V1 + ":" + filename], timeout=10)
    )


def strict(original: Object, name: str, value: Object) -> None:
    schema = original["components"]["schemas"][name]
    assert set(schema.get("required", [])) <= value.keys()
    if schema.get("additionalProperties") is False:
        assert not value.keys() - schema["properties"].keys(), name
    for key, prop in schema["properties"].items():
        if "enum" in prop and key in value:
            assert value[key] in prop["enum"]


def test_v1_client_session_to_citation(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    original = snapshot("openapi.json")
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    email = owner.get("/api/v1/session").json()["email"]
    client = signed("/session", email=email, password=pwd)
    strict(original, "Profile", client.get("/api/v1/session").json())
    data = b"Incident P1 : 15 minutes."
    old_body = {**file(data), "title": "Support"}
    strict(original, "Publication", old_body)
    created = client.post(org + "/documents", json=old_body).raise_for_status().json()
    strict(original, "Document", created)
    url = org + "/documents/" + created["id"]
    drain()
    current = client.get(url).raise_for_status().json()
    listed = client.get(org + "/documents?state=ready").raise_for_status().json()
    strict(original, "Library", listed)
    assert listed["items"] == [current]
    strict(original, "Document", current)
    strict(original, "Version", current["latest"])
    assert current["published"] == 1
    question = {"question": "Quel délai pour un incident P1 ?"}
    strict(original, "Ask", question)
    evidence = client.post(org + "/search", json=question).raise_for_status().json()[0]
    strict(original, "Passage", evidence)
    answer = client.post(org + "/answers", json=question).raise_for_status().json()
    strict(original, "Transcript", answer)
    turn = answer["turns"][0]
    strict(original, "Turn", turn)
    assert "15 minutes" in turn["answer"] and turn["citations"] == [evidence["id"]]
    history = client.get(org + "/conversations").json()[0]
    strict(original, "Conversation", history)
    assert history["id"] == answer["id"]
    assert client.get(org + "/citations/" + evidence["id"]).json() == evidence
    download = client.get(url + "/versions/1/file")
    assert download.content == data and "X-Excluded-Pages" not in download.headers
    assert client.delete("/api/v1/session").is_success
    assert client.get(url).status_code == 401


def test_mixed_version_projection_and_revocation(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    original = snapshot("openapi.json")
    owner, org = organization(operator)
    author = add(owner, org)
    reader = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Engineering")
    )
    assign(owner, org, author, [team])
    assign(owner, org, reader, [team])
    data = workbook()
    doc = publish(author, org, "Price", data, "xlsx", team_id=team)
    path = org + "/documents/" + doc
    versions = path + "/versions"
    target = versions + "/1/file"
    for suffix in ("", "?original=true"):
        assert reader.get(target + suffix).status_code == 404
    drain()
    current = reader.get(path).raise_for_status().json()["latest"]
    strict(original, "Version", current)
    assert current["format"] == "txt" and current["state"] == "ready"
    assert current["details"] == {"format": "xlsx", "state": "ready"}
    assert reader.get(versions).json()[0] == current
    preview = reader.get(target).raise_for_status()
    assert preview.headers["content-disposition"].endswith("Price.txt")
    assert int(preview.headers["content-length"]) == len(preview.content)
    assert "149 € HT" in preview.content.decode() and "MASKED" not in preview.text
    native = reader.get(target + "?original=true").raise_for_status()
    assert native.headers["content-disposition"].endswith("Price.xlsx")
    assert native.content == data
    owner.put(org + "/capture", json={"validation": "all"}).raise_for_status()
    author.post(versions, json=file(b"Not yet approved.")).raise_for_status()
    drain()
    pending = author.get(path).raise_for_status().json()["latest"]
    strict(original, "Version", pending)
    assert pending["state"] == "pending" and pending["details"] == {
        "format": "txt",
        "state": "review",
    }
    assert author.get(versions + "/2/file").status_code == 404
    assert reader.get(target).content == preview.content
    assign(owner, org, reader, [])
    for suffix in ("", "?original=true"):
        assert reader.get(target + suffix).status_code == 404
    author.post(
        versions + "/2/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    drain()
    assert author.get(versions + "/2/file").content == b"Not yet approved."
    for suffix in ("", "?original=true"):
        assert author.get(target + suffix).status_code == 404


def verify_field(old: Object, new: Object, *, allow_more: bool = False) -> None:
    """Only incoming requests may accept more enum values."""
    for key in old.keys() | new.keys():
        if key == "enum":
            if allow_more:
                assert set(old[key]) <= set(new[key])
            else:
                assert set(old[key]) == set(new[key])
        elif key == "anyOf":
            for before, after in zip(old[key], new[key], strict=True):
                verify_field(before, after, allow_more=allow_more)
        elif key not in {"description", "title", "examples"}:
            assert old[key] == new[key], key


def parameters(operation: Object) -> dict[tuple[str, str], Object]:
    return {
        (param["in"], param["name"]): param for param in operation.get("parameters", [])
    }


def verify_contract(original: Object, current: Object) -> None:
    for path, methods in original["paths"].items():
        assert path in current["paths"], path
        for method, operation in methods.items():
            assert method in current["paths"][path], (path, method)
            updated = current["paths"][path][method]
            for key in ("operationId", "requestBody", "security"):
                assert operation.get(key) == updated.get(key), (path, method, key)
            for code, response in operation["responses"].items():
                actual = updated["responses"].get(code)
                assert actual is not None, (path, method, code)
                if (
                    method == "get"
                    and code == "200"
                    and path.endswith("/versions/{version}/file")
                    and "headers" in actual
                ):
                    # Only this optional response header can enrich the V1
                    # download. The binary schema and status remain identical.
                    header = actual["headers"].get("X-Excluded-Pages")
                    assert header and set(header) == {"schema", "description"}
                    assert header["schema"] == {"type": "string"}
                    response = {
                        **response,
                        "headers": {
                            **response.get("headers", {}),
                            "X-Excluded-Pages": header,
                        },
                    }
                if (
                    method == "post"
                    and code == "202"
                    and "headers" in actual
                    and path
                    in {
                        "/api/v1/organizations/{org_id}/documents",
                        "/api/v1/organizations/{org_id}/documents/{document_id}/versions",
                        "/api/v1/organizations/{org_id}/documents/{document_id}/retry",
                    }
                ):
                    # Only the two polling headers are additive. Preserve every
                    # field in the original response and its JSON schema.
                    headers = actual["headers"]
                    assert set(headers) == {"Location", "Retry-After"}
                    for header in headers.values():
                        assert set(header) == {"description", "schema"}
                        assert header["description"]
                    assert headers["Location"]["schema"] == {
                        "type": "string",
                        "format": "uri-reference",
                    }
                    assert headers["Retry-After"]["schema"] == {
                        "type": "integer",
                        "minimum": 1,
                        "example": 2,
                    }
                    response = {**response, "headers": headers}
                assert actual == response, (path, method, code)
            old, new = parameters(operation), parameters(updated)
            assert old.keys() <= new.keys(), path
            for identifier, param in new.items():
                if identifier in old:
                    assert old[identifier].get("required", False) == param.get(
                        "required", False
                    )
                    verify_field(
                        old[identifier]["schema"], param["schema"], allow_more=True
                    )
                else:
                    assert not param.get("required", False), identifier
    for name, previous in original["components"]["schemas"].items():
        assert name in current["components"]["schemas"], name
        schema = current["components"]["schemas"][name]
        assert set(previous.get("required", [])) == set(schema.get("required", [])), (
            name
        )
        for key in ("type", "additionalProperties"):
            assert previous.get(key) == schema.get(key), name
        for field, definition in previous.get("properties", {}).items():
            assert field in schema["properties"], (name, field)
            verify_field(
                definition,
                schema["properties"][field],
                allow_more=name in {"Upload", "Publication"},
            )


def test_released_operations_and_instructions() -> None:
    original = snapshot("openapi.json")
    verify_contract(original, app.openapi())
    current = {
        row["id"]: row for row in json.loads(Path("web/src/reference.json").read_text())
    }
    previous = snapshot("web/src/reference.json")
    assert (
        len(previous)
        == sum(len(methods) for methods in original["paths"].values())
        == 52
    )
    for operation in previous:
        for key in ("route", "status", "role"):
            assert current[operation["id"]][key] == operation[key]


@pytest.mark.parametrize(
    "change",
    [
        "route",
        "parameter",
        "format",
        "type",
        "property",
        "status",
        "body",
        "new_state",
        "new_format",
        "required_header",
        "binary_body",
        "job_body",
        "job_header",
    ],
)
def test_breaking_contract_is_rejected(change: str) -> None:
    original = snapshot("openapi.json")
    current = snapshot("openapi.json")
    documents = current["paths"]["/api/v1/organizations/{org_id}/documents"]
    schemas = current["components"]["schemas"]
    match change:
        case "route":
            del documents["post"]
        case "parameter":
            documents["get"]["parameters"].append(
                {"name": "folder", "in": "query", "required": True}
            )
        case "format":
            schemas["Publication"]["properties"]["format"]["enum"].remove("pdf")
        case "type":
            schemas["Document"]["properties"]["title"]["type"] = "integer"
        case "new_state" | "new_format":
            schemas["Version"]["properties"][change.removeprefix("new_")][
                "enum"
            ].append("unknown")
        case "property":
            del schemas["Version"]["properties"]["state"]
        case "required_header" | "binary_body":
            binary = current["paths"][
                "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/file"
            ]["get"]["responses"]["200"]
            binary["headers"] = {
                "X-Excluded-Pages": {
                    "schema": {"type": "string"},
                    "description": "page numbers",
                }
            }
            if change == "required_header":
                binary["headers"]["X-Excluded-Pages"]["required"] = True
            else:
                binary["content"] = {}
        case "job_body" | "job_header":
            job = documents["post"]["responses"]["202"]
            job["headers"] = {
                "Location": {
                    "description": "resource",
                    "schema": {"type": "string", "format": "uri-reference"},
                },
                "Retry-After": {
                    "description": "seconds",
                    "schema": {"type": "integer", "minimum": 1, "example": 2},
                },
            }
            if change == "job_body":
                job["content"] = {}
            else:
                job["headers"]["Location"]["required"] = True
        case "status":
            del documents["post"]["responses"]["202"]
        case "body":
            schemas["Ask"]["required"].append("folder_id")
    with pytest.raises(AssertionError):
        verify_contract(original, current)
