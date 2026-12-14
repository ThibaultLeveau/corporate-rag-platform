"""An empty layout, notes and skipped slides never supply evidence."""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from service import ingestion
from service.blocks import CaptureSettings, Cell, Slide
from service.errors import Problem
from service.iwork import Archive, Object
from service.keynote import Deck, Presentation
from tests import xlsb
from tests.test_presentations import deck


def test_keynote_price() -> None:
    result = ingestion.extract("key", deck("key"))
    assert len(result) == 10
    assert "MASKED" not in str(result) and "809" not in str(result)
    assert "Title Text" not in str(result)
    assert result[0].body == "Offres Atlas"
    assert result[0].location == Slide(number=2, block=1)
    assert result[5].location == Cell(
        address="B2",
        label="Pro France",
        heading="Tarif 2026 / Price 2026",
        value="149 € HT",
        slide=2,
        block=2,
    )


def test_wrong_or_incomplete_iwork_package() -> None:
    with ZipFile(BytesIO(deck("key"))) as archive:
        parts = {key: archive.read(key) for key in archive.namelist()}
    del parts["Index/Slide-9368.iwa"]
    for raw in (deck("numbers"), deck("pptx"), xlsb.package(parts)):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("key", raw)
    parts["Index/Password.iwpv2"] = b"password check"
    with pytest.raises(Problem, match="encrypted"):
        ingestion.extract("key", xlsb.package(parts))


def source() -> Archive:
    with ZipFile(BytesIO(deck("key"))) as package:
        return Archive.load(package)


def replace(a: Archive, key: int, old: str, new: str) -> None:
    obj = a.objects[key]
    assert obj.body and bytes.fromhex(old) in obj.body
    a.objects[key] = Object(
        obj.kind,
        obj.body.replace(bytes.fromhex(old), bytes.fromhex(new), 1),
        obj.component,
    )


def visible(a: Archive) -> list[str]:
    with (
        patch.object(Archive, "load", return_value=a),
        ZipFile(BytesIO(deck("key"))) as package,
    ):
        return [
            c.body
            for c in Presentation(package).layout(2).read(CaptureSettings(), 0).chunks
        ]


@pytest.mark.parametrize(
    ("key", "old", "new"),
    [
        (
            8769,
            "1d0000803f",
            "1d00000000",
        ),  # zero opacity inherited from the base style
        (9371, "0d00c0ce44", "0d00000000"),  # zero width
        (9371, "0d00000543", "0d00004045"),  # outside the canvas
        (9370, "5001", "5000"),  # detached storage
    ],
)
def test_hidden_title(key: int, old: str, new: str) -> None:
    graph = source()
    replace(graph, key, old, new)
    shown = visible(graph)
    assert len(shown) == 9 and "Offres Atlas" not in str(shown)


@pytest.mark.parametrize(
    ("key", "old", "new"),
    [
        (
            9368,
            "d20203089b49",
            "d20203089d49",
        ),  # z-order references a detached placeholder
        (9371, "1203089849", "120308e15d"),  # title claims another slide as parent
        (
            9371,
            "1203089a492203089a49",
            "120308a149220308a149",
        ),  # presenter note as regular text
        (
            9371,
            "2203089a49",
            "220308e35d",
        ),  # skipped title substituted only in owned storage
        (
            9371,
            "1203089a492203089a49",
            "120308e35d220308e35d",
        ),  # both pointers reach a skipped slide
        (
            9371,
            "1203089a492203089a49",
            "1203088f492203088f49",
        ),  # text from the master slide
        (9370, "", "b20100"),  # tracked deletion
        (9367, "", "0a03089749"),  # slide node refers to itself
    ],
)
def test_ambiguous_or_damaged_object(key: int, old: str, new: str) -> None:
    graph = source()
    replace(graph, key, old, new)
    with pytest.raises(ValueError, match="invalid_file"):
        visible(graph)


def test_group_order_and_cycles() -> None:
    graph = source()
    # Group 9390 replaces the title, references the same shape and owns it.
    drawable = graph.read(9371, 7).child(1).child(1).data(1)
    group = b"\x0a" + bytes([len(drawable)]) + drawable
    graph.objects[9390] = Object(
        3008, group + bytes.fromhex("1203089b49"), graph.objects[9368].component
    )
    replace(graph, 9368, "3a03089b49", "3a0308ae49")
    replace(graph, 9368, "d20203089b49", "d2020308ae49")
    replace(graph, 9371, "1203089849", "120308ae49")
    assert visible(graph)[0] == "Offres Atlas"
    replace(graph, 9390, "1203089b49", "120308ae49")
    with pytest.raises(ValueError, match="invalid_file"):
        visible(graph)
    with pytest.raises(ValueError, match="parser_limit"):
        list(Deck(graph, (1920, 1080)).shapes(9368, [9390], depth=33))
