"""Visible diagram labels must keep their geometry and their audience."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval, review
from service.blocks import Region
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import publish as publish_article
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_preview_only import no_file
from tests.test_word_sources import EN, FR

SVG = Path(__file__).with_name("data").joinpath("support.svg").read_bytes()
TARGET = "France · Support P1 sous 15 minutes."


def test_shapes_are_visible_and_located() -> None:
    chunks = ingestion.extract("svg", SVG)
    assert [c.body for c in chunks] == [
        "Atlas / Support",
        "INC-0427",
        "Incident P1",
        "Belgique · Support P1 sous 45 minutes.",
        TARGET,
    ]
    assert all(c.page == 1 for c in chunks)
    assert "SECRET" not in str(chunks)
    target = chunks[-1].location
    assert isinstance(target, Region) and target.confidence is None
    assert target.model_dump()["shape"] == "fr-escalation"
    assert 0.53 < target.left < 0.58 and 0.85 < target.right < 0.94
    assert 0.72 < target.top < target.bottom < 0.84
    preview = review.render("svg", SVG, 1, target)
    with Image.open(BytesIO(preview)) as source:
        assert source.format == "PNG" and source.size == (960, 420)
        assert not source.info
        assert source.convert("RGB").getpixel(
            (round(target.left * 960) - 5, round(target.top * 420) - 5)
        ) == (0, 120, 109)


def svg(body: str) -> bytes:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="120">'
        + body
        + "</svg>"
    ).encode()


@pytest.mark.parametrize(
    "body",
    [
        '<script type="text/javascript">alert(1)</script>',
        '<image href="https://invalid.example/a.png"/>',
        '<text onload="void(0)" y="90">secret</text>',
        '<a href="relative.xml"><text y="90">secret</text></a>',
        '<use href="#unknown"/>',
        "<style>text {display:none}</style>",
        "<foreignObject><p>secret</p></foreignObject>",
        '<text y="90" style="fill:url(file:///example.svg)">secret</text>',
        '<text id="a" y="90">secret</text><g id="a"/>',
        '<path d="M 0 0 L 10 5" filter="url(#shadow)"/>',
        '<animate attributeName="fill"/>',
    ],
)
def test_unsupported_content_cannot_publish_even_a_safe_title(body: str) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("svg", svg('<text x="10" y="20">Atlas</text>' + body))


def test_spaced_digits_and_single_characters_are_kept_when_visible() -> None:
    raw = svg(
        '<text x="10" y="95" font-size="24" letter-spacing="25">1 999</text>'
        '<text x="24" y="42" font-size="24">A</text>'
    )
    assert [c.body for c in ingestion.extract("svg", raw)] == ["1 999", "A"]


def test_unrendered_or_obscured_digits_are_never_completed() -> None:
    text = '<text x="28" y="90" font-size="24">SECRET 999</text>'
    for hidden in [
        text + '<rect x="147" y="65" width="48" height="35" fill="white"/>',
        text.replace('x="28"', 'x="312"'),
        text.replace('x="28"', 'x="-10"'),
        text.replace('x="28"', 'x="490"'),
        text.replace('x="28"', 'fill="#fff" x="28"'),
        '<g style="display:none">' + text + "</g>",
        "<defs>" + text + "</defs>",
        '<text x="200" y="95" font-size="24" letter-spacing="80">1 999</text>',
        '<text x="310" y="95" font-size="90">1 999</text>',
        '<text x="100" y="25" font-size="24" transform="translate(-60 0) scale(3.75)">1 999</text>',
        '<text x="40" y="95" font-size="90" text-anchor="end">999 1</text>',
    ]:
        chunks = ingestion.extract(
            "svg", svg('<text y="30" x="16">Atlas</text>' + hidden)
        )
        assert [c.body for c in chunks] == ["Atlas"]
    with pytest.raises(Problem, match="no_text"):
        ingestion.extract(
            "svg", svg('<title>SECRET</title><rect width="15" height="50"/>')
        )
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("svg", b'<!DOCTYPE svg SYSTEM "file:///test">' + SVG)
    for payload in [
        SVG.replace(b'width="960"', b'width="1000000"'),
        svg("<g>" * 50 + '<text y="40">Atlas</text>' + "</g>" * 50),
        svg('<text x="10" y="20">Atlas</text>' * 1500),
    ]:
        with pytest.raises(Problem, match="parser_limit"):
            ingestion.extract("svg", payload)


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@dataclass(frozen=True)
class Diagram:
    fmt: str
    source: bytes
    page: int
    position: int
    shape: str

    @property
    def zone(self) -> str:
        return "/regions/" + str(self.position)


@pytest.fixture(
    params=[
        Diagram("svg", SVG, 1, 5, "fr-escalation"),
        Diagram(
            "drawio",
            Path(__file__).with_name("data").joinpath("compact.drawio").read_bytes(),
            2,
            8,
            "response",
        ),
        Diagram(
            "vsdx",
            Path(__file__).with_name("data").joinpath("support.vsdx").read_bytes(),
            2,
            6,
            "5",
        ),
    ],
    ids=lambda d: d.fmt,
)
def drawing(request: pytest.FixtureRequest) -> Diagram:
    assert isinstance(request.param, Diagram)
    return request.param


@pytest.mark.parametrize("question", [FR, EN])
def test_diagram_proof_and_revocation(
    operator: TestClient, question: str, drawing: Diagram
) -> None:
    owner, org = organization(operator)
    outside, _ = organization(operator, "Orion")
    configured(owner, org, "atlas")
    author, reader = add(owner, org), add(owner, org)
    branch = create(owner, org, "branches", "Europe")
    team = create(owner, org, "teams", "Atlas", branch)
    other = create(owner, org, "teams", "Private", branch)
    assign(owner, org, author, [team, other])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France support",
        b"Support P1 France sous 400 minutes",
        team_id=other,
    )
    preview = question == EN
    doc = (
        author.post(
            org + "/documents",
            json={
                "title": "Atlas",
                "team_id": team,
                "preview_only": preview,
                **file(drawing.source, drawing.fmt),
            },
        )
        .raise_for_status()
        .json()["id"]
    )
    drain()
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(
                str(p.document_id) == doc and "SECRET" not in p.body for p in hits
            )
            found = [
                i
                for i, p in enumerate(hits[:5], 1)
                if p.body == TARGET
                and p.page == drawing.page
                and p.position == drawing.position
                and isinstance(p.location, Region)
                and p.location.model_dump()["shape"] == drawing.shape
            ]
            print(drawing.fmt, question, hybrid, found)
            assert found == [1]
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        chat = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()
        )
    assert "400 minutes" not in str(
        outbound.call_args.args[-1]
    ) and "SECRET" not in str(outbound.call_args.args[-1])
    turn = chat["turns"][0]
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    assert (
        data["location"]["shape"] == drawing.shape
        and data["origin"]["method"] == "native"
    )
    version = org + "/documents/" + doc + "/versions/1"
    region = version + "/regions/" + str(data["position"])
    if preview:
        no_file(reader, version)
        assert reader.get(region).status_code == 404
    else:
        response = reader.get(region).raise_for_status()
        assert response.headers["content-type"] == "image/png"
        original = reader.get(version + "/file?original=true").raise_for_status()
        assert original.content == drawing.source
        assert original.headers["content-type"] == "application/octet-stream"
        assert original.headers["content-disposition"].startswith("attachment")
    assign(owner, org, reader, [other])
    for actor in (reader, owner, outside):
        for url in (
            proof,
            region,
            version + "/file?original=true",
            org + "/conversations/" + chat["id"],
        ):
            assert actor.get(url).status_code == 404


def test_private_approval_then_replacement_and_restoration(
    operator: TestClient,
    drawing: Diagram,
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    owner.put(org + "/capture", json={"validation": "all"}).raise_for_status()
    doc = (
        org
        + "/documents/"
        + publish(owner, org, "Support", drawing.source, drawing.fmt)
    )
    drain()
    version = doc + "/versions/1"
    response = owner.get(version + "/review").raise_for_status().json()
    assert len(response["items"]) == drawing.position and "SECRET" not in str(response)
    zone = version + drawing.zone
    assert owner.get(zone).headers["content-type"] == "image/png"
    assert reader.get(zone).status_code in (403, 404)
    owner.post(
        version + "/review",
        json={"revision": response["revision"], "action": "approve"},
    ).raise_for_status()
    drain()
    pixels = reader.get(zone).raise_for_status().content
    owner.put(org + "/capture", json={"validation": "uncertain"}).raise_for_status()
    owner.post(doc + "/versions", json=file(b"Updated version")).raise_for_status()
    drain()
    # A member who can read the replacement cannot open any private
    # version of this document. Do not distinguish past and unknown IDs.
    for number in [1, 999]:
        denied = reader.get(doc + f"/versions/{number}" + drawing.zone)
        assert denied.status_code == 403 and denied.json()["code"] == "forbidden"
    owner.post(version + "/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    assert (
        reader.get(doc + "/versions/3" + drawing.zone).raise_for_status().content
        == pixels
    )


@pytest.mark.parametrize("shared", [True, False])
def test_diagram_in_attachment(
    operator: TestClient, shared: bool, drawing: Diagram
) -> None:
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Policies")
    slot = reserve(
        owner, draft, drawing.source, "Flow." + drawing.fmt, downloadable=shared
    )
    owner.put(
        slot + "/file?revision=2", content=drawing.source, headers=BINARY
    ).raise_for_status()
    drain()
    doc = publish_article(owner, draft)
    drain()
    path = org + "/documents/" + doc
    proof = owner.get(path + "/passages").raise_for_status().json()[-1]
    assert (
        proof["body"] == TARGET
        and proof["page"] == drawing.page
        and proof["location"]["shape"] == drawing.shape
        and proof["origin"]["attachment"]["downloadable"] is shared
    )
    resp = owner.get(path + "/versions/1/regions/" + str(proof["position"]))
    assert resp.status_code == (200 if shared else 404)


def test_transform_and_separate_spans_keep_their_group_and_page() -> None:
    raw = svg(
        '<g id="flow" transform="translate(40 10)"><text font-size="16"><tspan x="4" y="21">Atlas</tspan><tspan id="fine" x="4" y="51">Vérifier 15 € HT</tspan></text></g>'
    ).replace(
        b'width="360" height="120"', b'width="720" height="240" viewBox="0 0 360 120"'
    )
    first, second = ingestion.extract("svg", raw)
    assert first.body == "Atlas" and second.body == "Vérifier 15 € HT"
    loc = first.model_dump()["location"]
    assert loc["shape"] == "flow" and 0.11 < loc["left"] < 0.14
    assert second.model_dump()["location"]["shape"] == "fine"
    assert isinstance(second.location, Region)
    assert 0.32 < second.location.top < second.location.bottom < 0.6


def test_reject_dependency_loss_and_unverified_appearances(
    operator: TestClient,
) -> None:
    from service import capabilities

    owner, org = organization(operator)
    check = capabilities.installed
    with patch.object(
        capabilities,
        "installed",
        side_effect=lambda name: name != "resvg_py" and check(name),
    ):
        live = owner.get(org + "/ingestion/capabilities").raise_for_status().json()
        svg_rule = next(
            item for item in live["formats"] if "svg" in item["rule"]["extensions"]
        )
        assert not svg_rule["available"] and svg_rule["reason"] == "dependency_missing"
    for body in [
        '<g transform="translate(not-valid)"><text>Private</text></g>',
        '<text x="10" y="30" style="fill:rgb(400,0,0)">Secret</text>',
        '<text x="10" y="30">Private<tspan display="none">999</tspan></text>',
        '<text y="30" x="10">未表示</text>',
        '<g style="transform:translate(1 1)"><text>Missing</text></g>',
        '<rect width="1234" height="44" clip-path="url(#clip)"/>',
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("svg", svg(body))
    for raw in [
        b'<?xml-stylesheet type="text/css" href="relative.css"?>' + SVG,
        SVG.replace(b"<svg ", b'<svg xml:base="/input/" '),
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("svg", raw)


def test_isolated_scene_work_and_preview_limits() -> None:
    raw = svg('<text x="30" y="60">Atlas</text>' * 100).replace(
        b'width="360" height="120"', b'width="1800" height="900"'
    )
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("svg", raw)
    first = ingestion.extract("svg", SVG)[0]
    assert isinstance(first.location, Region)
    with pytest.raises(Problem, match="preview_failed"):
        review.render("svg", SVG, 2, first.location)
