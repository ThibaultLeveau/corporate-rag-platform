"""An Outlook property is meaningful only inside its owning message or attachment."""

import struct

import pytest

from service import ingestion
from service.errors import Problem
from service.extract import parse
from tests.outlook_files import message
from tests.test_word_sources import document


@pytest.mark.parametrize("markup", [False, True])
def test_mail_fields_and_file_positions(markup: bool) -> None:
    raw = message(html=markup)
    if not markup:
        assert raw == document("msg")
    items = ingestion.extract("msg", raw)
    assert items == parse("msg", raw)
    assert (
        len(items) == 7
        and "MASKED" not in str(items)
        and "hidden@atlas" not in str(items)
    )
    assert items[0].section == "Atlas · Permanence"
    assert [i.body for i in items[1:]] == [
        "Consulter la fiche du pays concerné.",
        "Référence MAIL-782.",
        "Belgique · Support P1 sous 45 minutes.",
        "INC-0472",
        "France · Support P1 sous 15 minutes.",
        "INC-0427",
    ]
    for i, chunk in enumerate(items):
        loc = chunk.model_dump()["location"]
        info = loc["mail"]
        assert (
            info["message"] == 1
            and info["author"] == "Léa Martin <lea@atlas.example.com>"
        )
        assert info["sent"] == "2026-03-17T08:00:00+00:00"
        assert info["part"] == (
            "header" if i == 0 else "body" if i < 3 else "attachment"
        )
        if i >= 3:
            assert info["attachment"] == {
                "number": 1 if i < 5 else 2,
                "name": "Délais.txt",
                "format": "txt",
            }
            assert loc["lines"]["start"] == (1 if i % 2 else 3)


@pytest.mark.parametrize(
    "raw,reason",
    [
        (message(hidden=True), "attachment_hidden"),
        (message(flags=4), "attachment_hidden"),
        (message(flags=1), "attachment_hidden"),
        (message(method=2), "unsupported_format"),
        (message(method=5), "unsupported_format"),
        (message(method=6), "unsupported_format"),
        (message(broken=True), "invalid_file"),
        (
            message([("../MASKED.txt", b"MASKED"), ("C:/MASKED.txt", b"MASKED")]),
            "invalid_file",
        ),
    ],
    ids=["hidden", "related", "html", "by-link", "nested", "object", "size", "names"],
)
def test_hidden_or_unsupported_outlook_files_never_lend_their_name_or_content(
    raw: bytes, reason: str
) -> None:
    pieces = ingestion.extract("msg", raw)
    assert (
        len(pieces) == 3 and "Délais" not in str(pieces) and "MASKED" not in str(pieces)
    )
    assert pieces[0].model_dump()["location"]["mail"]["skipped"] == [
        {"number": i, "reason": reason} for i in (1, 2)
    ]


def test_attachment_property_tables_cannot_disappear_by_zeroing_count() -> None:
    raw = message()
    count = struct.pack("<IIII8x", 0, 2, 0, 2)
    assert raw.count(count) == 1
    inconsistent = raw.replace(count, struct.pack("<IIII8x", 0, 2, 0, 0))
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("msg", inconsistent)


def test_repeated_or_missing_attachment_storage_rejected() -> None:
    raw = message()
    tag = "__attach_version1.0_#00000001".encode("utf-16le")
    for changed in ("__attach_version1.0_#00000000", "__attach_version1.0_#00000003"):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("msg", raw.replace(tag, changed.encode("utf-16le")))
