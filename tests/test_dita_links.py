"""Deny DITA navigation outside the reader selection and pinned batch members."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_imports import archive, encoded, request, zipped
from tests.test_knowledge import assign, drain, file, publish
from tests.test_word_sources import document


def test_private_references() -> None:
    from service.dita_references import read

    found = read(document("ditamap").decode(), "ditamap")
    assert len(found) == 4
    assert found[2].source == ["map[1]", "topichead[2]", "topicref[1]"]
    assert found[2].path == "support.dita" and found[2].fragment == "support/fr"
    assert found[3].source[-1] == "topicref[2]"
    xml = """<topic id="t"><title>T</title><body>
    <p>Click <xref href="#./line">this</xref> or <xref href="../legal%20docs/prix.dita#prices"/>.</p>
    <p conref="other.dita#a/b">Do not index</p>
    <p><xref keyref="rates/eu">K</xref></p>
    <p id="line">Here</p>
    <draft-comment><xref href="never.dita"/></draft-comment>
    </body></topic>"""
    links = read(xml, "dita")
    assert [(r.path, r.fragment, r.key) for r in links] == [
        ("", "t/line", ""),
        ("../legal docs/prix.dita", "prices", ""),
        ("other.dita", "a/b", ""),
        ("", "eu", "rates"),
    ]
    assert links[0].source == ["topic[1]", "body[1]", "p[1]"]
    assert links[1].source == links[0].source


@pytest.mark.parametrize(
    "value",
    [
        "/support.dita",
        "//host/a.dita",
        "file:///tmp/a.dita",
        "data:a.dita",
        "https://example.invalid/a.dita",
        r"a\support.dita",
        "%2fother.dita",
        "a%5cb.dita",
        "%2e%2e/a.dita",
        "a.dita?download",
        "a.dita#topic/id/third",
        "a.dita#./local",
        "a.dita#",
        "a.dita#topic/%00",
        "a%00.dita",
        "a%09.dita",
        "a%0.dita",
        "a%ZZ.dita",
        "a%252fb.dita",
        "a%ff.dita",
        "a.txt",
        "a//b.dita",
        " a.dita",
        "a%3Ab.dita",
        "a.dita#bad%23name",
    ],
)
def test_private_paths(value: str) -> None:
    from service.dita_references import read

    assert not read(f'<map><topicref href="{value}" navtitle="A"/></map>', "ditamap")


@pytest.mark.parametrize(
    "attr",
    [
        'scope="external"',
        'scope="peer"',
        'xml:base="https://example.invalid/"',
        'processing-role="resource-only"',
        'keyscope="altered"',
        'format="html"',
        'hidden="true"',
        'class="- topic/draft-comment "',
    ],
)
def test_private_inheritance(attr: str) -> None:
    from service.dita_references import read

    assert not read(
        f'<map><topichead {attr}><topicref href="a.dita" navtitle="A"/></topichead></map>',
        "ditamap",
    )


def test_private_paths_are_manifest_relative() -> None:
    from service.dita_references import address, resolve

    batch = uuid4()
    base = address(batch, "Atlas/cartes/France.ditamap")
    dest = address(batch, "Atlas/support.dita")
    assert resolve(base, "../support.dita") == dest[-1]
    assert resolve(base, "./../support.dita") == dest[-1]
    assert resolve(base, "../Support.dita") != dest[-1]
    assert resolve(base, "../../../support.dita") is None
    assert (
        resolve(base, "../support.dita") != address(uuid4(), "Atlas/support.dita")[-1]
    )
    assert resolve(base, "") == base[-1]


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


EMPTY = {"items": [], "total": 0}


def citation(client: TestClient, org: str, doc: str, index: int) -> str:
    passages = (
        client.get(org + "/documents/" + doc + "/passages").raise_for_status().json()
    )
    return org + "/citations/" + str(passages[index]["id"])


@pytest.mark.parametrize("zip_file", [False, True])
def test_links_are_scoped_before_resolution(
    operator: TestClient, zip_file: bool
) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Outside")
    branch = create(owner, org, "branches", "Support")
    team = create(owner, org, "teams", "Atlas", branch)
    peer = create(owner, org, "teams", "Sister", branch)
    reader = add(owner, org)
    assign(owner, org, owner, [team, peer], role="owner", common=True)
    assign(owner, org, reader, [team])
    files = {
        "Guides/Maps/atlas.ditamap": document("ditamap").replace(
            b'"support.dita#', b'"../support.dita#'
        ),
        "Guides/support.dita": document("dita"),
    }
    plan = {
        **(zipped(archive(files)) if zip_file else request(files)),
        "team_id": team,
        "preview_only": True,
    }
    result = (
        owner.post(org + "/imports" + ("/zip" if zip_file else ""), json=plan)
        .raise_for_status()
        .json()
    )
    batch = org + "/imports/" + result["id"]

    def send(position: int) -> str:
        data = (
            {} if zip_file else {"content": encoded(list(files.values())[position - 1])}
        )
        return str(
            owner.put(f"{batch}/items/{position}", json=data)
            .raise_for_status()
            .json()["document_id"]
        )

    source = send(1)
    drain()
    proof = citation(reader, org, source, 5)
    endpoint = proof + "/references"
    assert reader.post(endpoint, json={}).raise_for_status().json() == EMPTY

    def count_links(denial: int = 403) -> None:
        plan = {
            "source": {"document_ids": [source]},
            "destination": {"folder_id": None},
            "intent": "transfer",
        }
        report = reader.post(org + "/library/moves/preview", json=plan)
        assert report.status_code == denial and "outgoing_links" not in report.text
        summary = owner.post(
            org + "/library/moves/preview", json=plan
        ).raise_for_status()
        assert summary.json()["outgoing_links"] == 4
        assert "support" not in summary.text.lower() and "Guides" not in summary.text

    count_links()
    target = send(2)
    drain()
    count_links()
    wanted = citation(reader, org, target, 5)
    expected = reader.get(wanted).raise_for_status().json()
    assert expected["preview_only"] and expected["location"]["lines"]["start"] == 14
    assert expected["location"]["dita"] == {
        "map": False,
        "topic": "support",
        "id": "fr",
    }
    assert (
        reader.get(org + "/documents/" + target + "/versions/1/file").status_code == 404
    )
    assert owner.delete(batch).is_success
    answer = {"items": [expected], "total": 1}
    selected = {"team_id": team}
    assert reader.post(endpoint, json=selected).json() == answer
    assert (
        reader.post(endpoint, json={"document_ids": [source, target]}).json() == answer
    )
    assert reader.post(endpoint, json={"document_ids": [source]}).json() == EMPTY
    assert reader.post(endpoint, json={"document_ids": [target]}).status_code == 404
    assert reader.post(endpoint, json={"team_id": peer}).status_code == 404
    assert reader.post(endpoint, json={"path": "../support.dita"}).status_code == 422
    assert outsider.post(endpoint.replace(org, other), json={}).status_code == 404
    assert (
        reader.post(citation(reader, org, source, 7) + "/references", json={}).json()
        == EMPTY
    )
    for archived in (True, False):
        assert owner.put(
            org + "/library/archive",
            json={"document_ids": [target], "archived": archived},
        ).is_success
        assert reader.post(endpoint, json=selected).json() == (
            EMPTY if archived else answer
        )
    move = {
        "source": {"document_ids": [target]},
        "destination": {"team_id": peer, "folder_id": None},
    }
    preview = (
        owner.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert reader.post(endpoint, json={}).json() == EMPTY
    assert owner.post(endpoint, json=selected).json() == EMPTY
    assert owner.post(endpoint, json={}).json() == answer
    assert owner.post(endpoint, json={"branch_id": branch}).json() == answer
    assert reader.get(wanted).status_code == 404
    assign(owner, org, reader, [peer])
    assert reader.post(endpoint, json={}).status_code == 404
    assert owner.delete(org + "/documents/" + target).is_success
    count_links(404)
    assert owner.post(endpoint, json={}).json() == EMPTY
    assert owner.delete(org + "/documents/" + source).is_success
    assert owner.post(endpoint, json={}).status_code == 404
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM dita_files WHERE org_id=:org"),
            {"org": org.split("/")[-1]},
        )


def test_local_sections_and_authorized_pagination(operator: TestClient) -> None:
    owner, org = organization(operator)
    parts = "".join(f'<xref href="#./e{i}">Step {i}</xref>' for i in range(12))
    body = "".join(f'<p id="e{i}">Value {i}.</p>' for i in range(12))
    raw = f'<topic id="t"><title>Atlas</title><body><p>{parts}<xref href="#t/e1">same</xref><xref href="#t/hide">skip</xref></p>{body}<p id="hide" hidden="true">MASKED</p></body></topic>'
    source = publish(owner, org, "Atlas", raw.encode(), "dita")
    drain()
    url = citation(owner, org, source, 1) + "/references"
    for start in [0, 10, 12]:
        response = (
            owner.post(url + "?offset=" + str(start), json={}).raise_for_status().json()
        )
        assert response["total"] == 12
        assert [x["body"] for x in response["items"]] == [
            f"Value {i}." for i in range(start, min(12, start + 10))
        ]
        assert "MASKED" not in str(response)
    assert owner.post(url + "?offset=-1", json={}).status_code == 422
    assert owner.post(url, json={"include_subfolders": True}).status_code == 422


def test_key_requires_visible_binding_map_and_exact_target_version(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    files = {
        "start.dita": b'<topic id="start"><title>Atlas</title><body><p>Select <xref keyref="rate/fr">the rate</xref>.</p><p><xref keyref="loop">Loop</xref></p><p conref="support.dita#support/fr">MASKED</p></body></topic>',
        "keys.ditamap": b'<map id="index"><title>Keys</title><keydef keys="rate" href="support.dita#support"/><keydef keys="loop" keyref="loop"/></map>',
        "support.dita": document("dita"),
    }
    receipt = (
        owner.post(org + "/imports", json=request(files)).raise_for_status().json()
    )
    batch = org + "/imports/" + receipt["id"]
    docs = []
    for i, raw in enumerate(files.values(), 1):
        row = (
            owner.put(f"{batch}/items/{i}", json={"content": encoded(raw)})
            .raise_for_status()
            .json()
        )
        docs.append(row["document_id"])
    # The receipt is dispensable even before extraction starts.
    assert owner.delete(batch).is_success
    drain()
    source, binding, target = docs
    url = citation(owner, org, source, 1) + "/references"
    answer = owner.post(url, json={}).raise_for_status().json()
    assert (
        answer["total"] == 1
        and answer["items"][0]["body"] == "France · Support P1 sous 15 minutes."
    )
    assert owner.post(url, json={"document_ids": [source, target]}).json() == EMPTY
    assert (
        owner.post(url, json={"document_ids": [binding, source, target]}).json()
        == answer
    )
    assert (
        owner.post(citation(owner, org, source, 2) + "/references", json={}).json()
        == EMPTY
    )
    reuse = citation(owner, org, source, 0) + "/references"
    assert owner.post(reuse, json={}).json() == answer
    assert "MASKED" not in owner.get(org + "/documents/" + source + "/passages").text
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT count(*) FROM dita_files WHERE org_id=:org AND (links::text LIKE '%support.dita%' OR definitions::text LIKE '%support.dita%')"
            ),
            {"org": org.split("/")[-1]},
        )
    versions = org + "/documents/" + target + "/versions"
    assert owner.post(versions, json=file(b"<topic>", "dita")).status_code == 202
    drain()
    assert owner.post(url, json={}).json() == answer
    assert (
        owner.post(
            versions,
            json=file(document("dita").replace(b"15 minutes", b"30 minutes"), "dita"),
        ).status_code
        == 202
    )
    drain()
    assert owner.post(url, json={}).json() == EMPTY
    assert owner.post(reuse, json={}).json() == EMPTY
    assert (
        "30 minutes" not in owner.get(org + "/documents/" + source + "/passages").text
    )


def test_no_fallback_to_another_import_and_failed_target(operator: TestClient) -> None:
    owner, org = organization(operator)
    publish(owner, org, "support", document("dita"), "dita")
    batch = (
        org
        + "/imports/"
        + owner.post(
            org + "/imports",
            json=request(
                {"Guide.ditamap": document("ditamap"), "missing.dita": b"<topic>"}
            ),
        )
        .raise_for_status()
        .json()["id"]
    )
    source = (
        owner.put(batch + "/items/1", json={"content": encoded(document("ditamap"))})
        .raise_for_status()
        .json()["document_id"]
    )
    owner.put(
        batch + "/items/2", json={"content": encoded(b"<topic>")}
    ).raise_for_status()
    drain()
    url = citation(owner, org, source, 5) + "/references"
    assert owner.post(url, json={}).raise_for_status().json() == EMPTY
    assert owner.get(batch).json()["failed"] == 1
