"""Bind form values to their visible labels and rendered glyphs."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    NumberObject,
    StreamObject,
    TextStringObject,
)
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval
from service.blocks import CaptureSettings, Region
from service.db import engine
from service.pdf_regions import pdf_page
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

SOURCE = Path(__file__).with_name("data") / "fields.pdf"
LABEL = "Délai P1 France / P1 delay"
TARGET = LABEL + "\n15 minutes"


def test_visible_text_choice_and_button() -> None:
    chunks = ingestion.extract("pdf", SOURCE.read_bytes())
    assert "EXCLUDED" not in str(chunks) and "internal_" not in str(chunks)
    fields = [
        (c.page, c.body, c.model_dump()["location"]["field"])
        for c in chunks
        if isinstance(c.location, Region) and c.model_dump()["location"].get("field")
    ]
    assert len(fields) == 6
    assert fields[0][1].endswith("45 minutes") and fields[0][0] == 1
    assert fields[1][2]["value"] == "Standard"
    assert fields[2][2]["checked"] is False
    assert fields[3] == (
        2,
        TARGET,
        {"type": "text", "label": LABEL, "value": "15 minutes"},
    )
    assert fields[4][2] == {
        "type": "choice",
        "label": "Niveau de service",
        "value": "Pro",
    }
    assert fields[5][2]["checked"] is True
    assert fields[5][2]["label"] == "Astreinte de nuit"
    assert all(v[0] == 2 for v in fields[3:])


def form_data(writer: PdfWriter) -> tuple[DictionaryObject, ArrayObject, ArrayObject]:
    form = writer.root_object["/AcroForm"]
    annotations = writer.pages[1]["/Annots"]
    assert isinstance(form, DictionaryObject) and isinstance(annotations, ArrayObject)
    fields = form["/Fields"]
    assert isinstance(fields, ArrayObject)
    return form, fields, annotations


def encode(writer: PdfWriter) -> bytes:
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def read(writer: PdfWriter) -> list[str]:
    return [
        c.body
        for c in pdf_page(encode(writer), CaptureSettings(enabled=False), 2, 0).chunks
    ]


@pytest.mark.parametrize(
    "reason",
    [
        "stale",
        "hidden",
        "password",
        "orphan",
        "wrong_page",
        "regenerate",
        "empty",
        "action",
        "covered",
        "truncated",
        "bad_parent",
    ],
)
def test_untrusted_or_unverifiable_field(reason: str) -> None:
    writer = PdfWriter(clone_from=SOURCE)
    form, fields, annotations = form_data(writer)
    widget = annotations[0].get_object()
    assert isinstance(widget, DictionaryObject)
    if reason == "stale":
        widget[NameObject("/V")] = TextStringObject("600 minutes")
    elif reason == "hidden":
        widget[NameObject("/F")] = NumberObject(32)
    elif reason == "password":
        widget[NameObject("/Ff")] = NumberObject(8192)
    elif reason == "orphan":
        del fields[4]
    elif reason == "wrong_page":
        page_ref = writer.pages[0].indirect_reference
        assert page_ref is not None
        widget[NameObject("/P")] = page_ref
    elif reason == "regenerate":
        form[NameObject("/NeedAppearances")] = BooleanObject(True)
    elif reason == "empty":
        widget[NameObject("/V")] = TextStringObject("")
    elif reason == "action":
        widget[NameObject("/AA")] = DictionaryObject()
    elif reason == "bad_parent":
        widget[NameObject("/Parent")] = annotations[2]
    else:
        appearance = widget["/AP"]
        assert isinstance(appearance, DictionaryObject)
        stream = appearance["/N"]
        assert isinstance(stream, StreamObject)
        original = stream.get_data()
        changed = (
            original + b"\n1 g 0 0 280 30 re f\n"
            if reason == "covered"
            else original.replace(b"2 2 276 26 re", b"2 2 8 26 re")
        )
        assert original != changed
        stream.set_data(changed)
    shown = read(writer)
    assert "15 minutes" not in str(shown) and "600" not in str(shown)
    assert "EXCLUDED" not in str(shown)
    assert any("Support P1 France" in c for c in shown)


def test_parent_and_child_fields_inherit_value_and_protection() -> None:
    writer = PdfWriter(clone_from=SOURCE)
    _, fields, annotations = form_data(writer)
    ref = annotations[0]
    assert isinstance(ref, IndirectObject)
    widget = ref.get_object()
    assert isinstance(widget, DictionaryObject)
    field = DictionaryObject({NameObject("/Kids"): ArrayObject([ref])})
    for key in ("/FT", "/V", "/Ff", "/T"):
        field[NameObject(key)] = widget.pop(key)
    parent = writer._add_object(field)
    widget[NameObject("/Parent")] = parent
    fields[4] = parent
    assert TARGET in read(writer)
    field[NameObject("/Ff")] = NumberObject(8192)
    assert TARGET not in read(writer)


@pytest.mark.parametrize("question", [FR, EN])
def test_visible_field_ranks_and_revokes(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    outside, _ = organization(operator, "Orion")
    configured(owner, org, "atlas")
    author, reader = add(owner, org), add(owner, org)
    branch = create(owner, org, "branches", "Europe")
    team = create(owner, org, "teams", "Support", branch)
    sibling = create(owner, org, "teams", "Sales", branch)
    assign(owner, org, author, [team, sibling])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France P1 support",
        b"France P1 support INC-0427 400 minutes",
        team_id=sibling,
    )
    preview = question == EN
    doc = (
        author.post(
            org + "/documents",
            json={
                "title": "Atlas",
                "team_id": team,
                "preview_only": preview,
                **file(SOURCE.read_bytes(), "pdf"),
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
        ranks = []
        for term in (question, LABEL):
            for hybrid in (False, True):
                hits = retrieval.search(
                    db, rights, Search(question=term), hybrid=hybrid
                )
                assert all(str(p.document_id) == doc for p in hits)
                positions = [
                    i
                    for i, p in enumerate(hits[:5], 1)
                    if p.body == TARGET and p.page == 2
                ]
                print("PDF field", term, hybrid, positions)
                ranks.append(positions)
        assert ranks == [[1]] * 4
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    assert "400 minutes" not in str(outbound.call_args.args[-1])
    assert "EXCLUDED" not in str(outbound.call_args.args[-1])
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    assert data["page"] == 2 and data["location"]["page_label"] == "S-02"
    assert data["location"]["field"]["value"] == "15 minutes"
    assert data["origin"]["method"] == "native"
    version = org + "/documents/" + doc + "/versions/1"
    crop = version + "/regions/" + str(data["position"])
    if preview:
        no_file(reader, version)
        assert reader.get(crop).status_code == 404
    else:
        response = reader.get(crop).raise_for_status()
        assert response.headers["content-type"] == "image/png"
        with Image.open(BytesIO(response.content)) as loaded:
            assert loaded.width > 800 and loaded.height < 210
            # The right-hand field contains ink, not just its printed label.
            assert min(loaded.convert("L").crop((800, 45, 1140, 130)).tobytes()) < 65
    for client in (owner, outside):
        assert client.get(proof).status_code == client.get(crop).status_code == 404
    assign(owner, org, reader, [sibling])
    assert reader.get(proof).status_code == reader.get(crop).status_code == 404
    no_file(reader, version)


@pytest.mark.parametrize(
    "reason",
    [
        "unselected",
        "wrong_choice",
        "wrong_state",
        "no_mark",
        "no_label",
        "overlap",
        "ambiguous_page",
        "form_action",
        "sensitive_name",
    ],
)
def test_require_visible_selection_and_unambiguous_widget(reason: str) -> None:
    writer = PdfWriter(clone_from=SOURCE)
    form, _, annots = form_data(writer)
    delay, plan, night = [r.get_object() for r in annots[:3]]
    assert (
        isinstance(delay, DictionaryObject)
        and isinstance(plan, DictionaryObject)
        and isinstance(night, DictionaryObject)
    )
    if reason == "unselected":
        plan[NameObject("/Opt")] = ArrayObject([TextStringObject("Standard")])
    elif reason == "wrong_choice":
        plan[NameObject("/V")] = TextStringObject("EXCLUDED 777")
    elif reason == "wrong_state":
        night[NameObject("/V")] = NameObject("/Off")
    elif reason == "no_mark":
        appearance = night["/AP"]
        assert isinstance(appearance, DictionaryObject)
        states = appearance["/N"]
        assert isinstance(states, DictionaryObject)
        states[NameObject("/Yes")] = states.raw_get("/Off")
    elif reason == "no_label":
        delay[NameObject("/Rect")] = ArrayObject(
            [NumberObject(x) for x in (245, 15, 470, 40)]
        )
    elif reason == "overlap":
        plan[NameObject("/Rect")] = delay["/Rect"]
    elif reason == "ambiguous_page":
        del delay["/P"]
        others = writer.pages[0]["/Annots"]
        assert isinstance(others, ArrayObject)
        others.append(annots[0])
    elif reason == "form_action":
        form[NameObject("/XFA")] = TextStringObject("EXCLUDED")
    else:
        delay[NameObject("/T")] = TextStringObject("EXCLUDED 666")
    output = read(writer)
    assert "EXCLUDED" not in str(output)
    if reason in ("wrong_state", "no_mark"):
        assert not any("☑" in c for c in output)
    elif reason in ("wrong_choice", "unselected"):
        assert not any(c.endswith("\nPro") for c in output)
    elif reason == "sensitive_name":
        assert TARGET in output
    else:
        assert TARGET not in output and "15 minutes" not in str(output)


def test_bounds_in_large_acroform() -> None:
    writer = PdfWriter(clone_from=SOURCE)
    _, _, annots = form_data(writer)
    annots.extend([annots[0]] * 100)
    with pytest.raises(ValueError, match="parser_limit"):
        read(writer)


def test_no_control_can_supply_covered_page_text() -> None:
    writer = PdfWriter(clone_from=SOURCE)
    page = writer.pages[1]
    content = page.get_contents()
    assert content is not None
    content.set_data(
        content.get_data() + b"\nBT /F1 11 Tf 283 243 Td (EXCLUDED 315) Tj ET\n"
    )
    page.replace_contents(content)
    assert "EXCLUDED" not in str(read(writer))


def test_radio_normal_appearance_must_agree_with_parent() -> None:
    writer = PdfWriter(clone_from=SOURCE)
    _, _, annots = form_data(writer)
    night = annots[2].get_object()
    assert isinstance(night, DictionaryObject)
    night[NameObject("/Ff")] = NumberObject(1 << 15)
    assert any(body.endswith("☑") for body in read(writer))
    night[NameObject("/V")] = NameObject("/Other")
    assert not any(body.endswith("☑") for body in read(writer))


def test_article_with_form_attachment(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Policy")
    slot = reserve(owner, draft, SOURCE.read_bytes(), "Support.pdf", 1, True)
    owner.put(
        slot + "/file?revision=2", content=SOURCE.read_bytes(), headers=BINARY
    ).raise_for_status()
    drain()
    doc = publish_article(owner, draft, revision=2)
    drain()
    base = org + "/documents/" + doc
    data = owner.get(base + "/passages").raise_for_status().json()
    assert len(data) == 17 and "EXCLUDED" not in str(data)
    proof = next(p for p in data if p["body"] == TARGET)
    assert proof["origin"]["attachment"]["id"] == slot.rsplit("/", 1)[1]
    assert proof["page"] == 2
    assert (
        owner.get(base + "/versions/1/regions/" + str(proof["position"])).headers[
            "content-type"
        ]
        == "image/png"
    )
