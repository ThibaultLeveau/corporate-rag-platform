"""An iWork object outside the current Pages body cannot become evidence."""

from dataclasses import replace
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from service import ingestion, office_images
from service.blocks import CaptureSettings, Chunk, Section
from service.errors import Problem
from service.iwork import Archive, Message
from service.pages import Document
from service.pages_styles import Attributes
from service.word_blocks import ordered
from tests.slide_capture import sample
from tests.test_keynote_capture import change
from tests.test_word_sources import document
from tests.xlsb import package

BODY = 1732514
STORY = document("pages")
PICTURE = sample("pages")


def graph(raw: bytes = STORY) -> Archive:
    with ZipFile(BytesIO(raw)) as archive:
        return Archive.load(archive)


def read(source: Archive) -> list[str]:
    with (
        ZipFile(BytesIO(STORY)) as archive,
        patch.object(Archive, "load", return_value=source),
    ):
        return [
            f"{p.location.role} {p.body}"
            for p in ordered(Document(archive).read())
            if isinstance(p, Chunk) and isinstance(p.location, Section)
        ]


def test_notes_follow_the_document_setting_only() -> None:
    data = graph()
    change(data, 1732589, bytes.fromhex("f00100"), bytes.fromhex("f00102"))
    assert [s for s in read(data) if s.startswith("endnote ")] == [
        "endnote Référence INC-0427",
        "endnote Conservation 90 jours",
    ]
    # Extra unattached content, even of the right storage kind, is not a note.
    item = data.objects[45000021]
    assert item.body
    data.objects[51000000] = replace(
        item, body=item.body.replace(b"INC-0427", b"MASKED00")
    )
    assert "MASKED" not in str(read(data))


def test_index_uses_utf16_code_units() -> None:
    data = Message({5: [bytes.fromhex("0a06080212020805")]})
    assert Attributes.read(data, 5, {0: 0, 2: 1, 3: 2}).at(1) == 5
    with pytest.raises(ValueError, match="invalid_file"):
        Attributes.read(data, 5, {0: 0, 1: 1, 3: 2})


@pytest.mark.parametrize(
    ("key", "old", "new"),
    [
        (1, "c00200", "c00201"),  # active changes
        (1, "b80200", "b80201"),  # vertical
        (1732253, "", "0a0508b3e1b915"),  # floating objects
        (BODY, "", "b20100b20100"),  # repeated deletion table
        (BODY, "", "b201040a020800"),  # pending deletion
        (BODY, "", "5a040a020800"),  # dynamic field
        (BODY, "08001204", "08011204"),  # header in place of body
        (BODY, "0a0908651205", "0a0908641205"),  # note outside marker
        (BODY, "089601120508", "089501120508"),  # table outside marker
        (45000021, "08021204", "08041204"),  # private note storage
        (45000022, "120508d5caba15", "120508d7caba15"),  # different note
        (45000002, "120408a2df69", "120408a3df69"),  # different table owner
        (45000003, "", "c00201"),  # active filter
        (1731477, "350000803f", "3500000000"),  # transparent heading
    ],
    ids=[
        "tracking",
        "vertical",
        "floating",
        "duplicate",
        "deleted",
        "dynamic",
        "header",
        "note-cp",
        "attachment-cp",
        "note-storage",
        "different-note",
        "table-owner",
        "filter",
        "hidden-heading",
    ],
)
def test_ambiguous_revision_or_location(key: int, old: str, new: str) -> None:
    source = graph()
    change(source, key, bytes.fromhex(old), bytes.fromhex(new))
    with pytest.raises(ValueError, match="invalid_file"):
        read(source)


@pytest.mark.parametrize(
    "ident", [BODY, 45000001, 45000002, 45000003, 45000021, 45000022]
)
def test_unrelated_components_are_never_resolved(ident: int) -> None:
    data = graph()
    data.objects[ident] = replace(data.objects[ident], component="Index/Notes.iwa")
    with pytest.raises(ValueError, match="invalid_file"):
        read(data)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("180325", "180725"),
        ("2500000000", "250000803f"),
        ("120408a2df69", "120408a3df69"),
        ("", "2a0308bd69"),
        ("", "9a0100"),
        ("", "b00101"),
    ],
)
def test_invalid_image_is_not_replaced_by_a_preview(old: str, new: str) -> None:
    data = graph(PICTURE)
    change(data, 44986547, bytes.fromhex(old), bytes.fromhex(new))
    with (
        patch.object(Archive, "load", return_value=data),
        pytest.raises(ValueError, match="invalid_file"),
    ):
        office_images.preview("pages", PICTURE, 2)


def test_table_cannot_resolve_an_orphaned_string_pool() -> None:
    source = graph()
    # Make the original pool available without declaring it in the model.
    model = source.objects[45000003]
    source.objects[45000003] = replace(model, links=model.links - {45000007})
    with pytest.raises(ValueError, match="invalid_file"):
        read(source)


def test_conflicting_image_and_archive_identity() -> None:
    with ZipFile(BytesIO(PICTURE)) as archive:
        parts = {key: archive.read(key) for key in archive.namelist()}
    name = next(k for k in parts if k.startswith("Data/"))
    for data, reason in [
        (sample("key"), "invalid_file"),
        (package(parts | {".iwpv2": b"locked"}), "encrypted"),
        (
            package(
                parts | {"Index/Document.iwa": bytes.fromhex("000500008080808008")}
            ),
            "parser_limit",
        ),
        (
            package(parts | {name: parts[name] + b"!", "preview.png": parts[name]}),
            "invalid_file",
        ),
    ]:
        with pytest.raises(Problem, match=reason):
            ingestion.extract("pages", data)


def test_unread_attachments_fail_as_a_whole() -> None:
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("pages", PICTURE, CaptureSettings(enabled=False))
