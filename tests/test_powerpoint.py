"""Exercise PowerPoint edit history, hidden groups, bad offsets and opaque text boxes."""

from io import BytesIO
from struct import pack, pack_into, unpack_from

import olefile  # type: ignore[import-untyped]
import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.errors import Problem
from service.ppt_records import Record, active, streams
from service.ppt_shapes import textbox
from tests import fixtures
from tests.publications import msg
from tests.test_access import organization
from tests.test_knowledge import configured, drain, file
from tests.test_presentations import FR, deck
from tests.test_preview_only import no_file


def replace(stream: str, original: bytes, update: bytes) -> bytes:
    assert len(original) == len(update)
    file = BytesIO(deck("ppt"))
    with olefile.OleFileIO(file, write_mode=True) as storage:
        content = storage.openstream(stream).read()
        assert original in content
        storage.write_stream(stream, content.replace(original, update, 1))
    return file.getvalue()


def test_encrypted_truncated_and_wrong_ole_type() -> None:
    encrypted = replace("Current User", pack("<I", 0xE391C05F), pack("<I", 0xF3D1C4DF))
    with pytest.raises(Problem, match="encrypted"):
        ingestion.extract("ppt", encrypted)
    for data in (deck("ppt")[:1500], deck("xlsb"), deck("pptx"), msg()):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("ppt", data)


def test_refuse_ambiguous_grid() -> None:
    # Move B2 across the first column boundary without adjusting B1.
    anchor = pack("<HHIiiii", 0, 0xF00F, 16, 2268, 2381, 4082, 2721)
    bad = replace(
        "PowerPoint Document", anchor, anchor[:8] + pack("<i", 2267) + anchor[12:]
    )
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("ppt", bad)


def test_hide_shape_group_and_skip_deleted_text() -> None:
    # Mark the first table as hidden using Group Shape Boolean Properties.
    meta = pack("<HHI", 0x13, 0xF00B, 6)
    group = replace(
        "PowerPoint Document",
        meta + pack("<HI", 0x007F, 0x01000100),
        meta + pack("<HI", 0x03BF, 0x00020002),
    )
    items = str(ingestion.extract("ppt", group))
    assert "Belgique" not in items and "179 €" not in items
    assert "Pro France" in items and "149 €" in items
    # Delete one cell without removing its grid position.
    flags = pack("<HHII", 0x12, 0xF00A, 8, 0x140E)
    removed = replace(
        "PowerPoint Document", flags + pack("<I", 0xA02), flags + pack("<I", 0xA0A)
    )
    items = str(ingestion.extract("ppt", removed))
    assert "149 €" not in items and "12 mois" in items


def test_newest_edit_wins_and_cycles_are_invalid() -> None:
    current, stream = streams(deck("ppt"))
    user = bytearray(current)
    previous = unpack_from("<I", current, 16)[0]
    _, before = active(current, stream)
    appended = bytearray(stream)
    moved = len(appended)
    appended.extend(stream[before[6] : before[7]])
    pointer = len(appended)
    appended.extend(pack("<HHIII", 0, 6002, 8, (1 << 20) | 6, moved))
    latest = len(appended)
    appended.extend(stream[previous:])
    pack_into("<II", appended, latest + 16, previous, pointer)
    pack_into("<I", user, 16, latest)
    _, after = active(memoryview(user), memoryview(appended))
    assert after == {**before, 6: moved}
    pack_into("<I", appended, latest + 16, latest)
    with pytest.raises(ValueError, match="invalid_file"):
        active(memoryview(user), memoryview(appended))
    with pytest.raises(ValueError, match="invalid_file"):
        active(current, stream[:-1])


def test_select_only_the_referenced_outline_and_preserve_accented_bytes() -> None:
    box = Record(0xF00D, 0, memoryview(pack("<HHII", 0, 3998, 4, 1)))
    assert textbox(box, ["unused", "Procédure"]) == "Procédure"
    with pytest.raises(ValueError, match="invalid_file"):
        textbox(box, ["unused"])
    raw = pack("<HHI", 0, 3999, 4) + bytes(4) + pack("<HHI", 0, 4008, 4) + b"\xe9t\xe9!"
    assert textbox(Record(0xF00D, 0, memoryview(raw)), []) == "été!"


@pytest.mark.parametrize("fmt", ["ppt", "key"])
def test_binary_preview_only_and_unrelated_organization(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    outside, other = organization(operator)
    configured(owner, org, "prices")
    publication = owner.post(
        org + "/documents",
        json={"title": "Atlas", "preview_only": True, **file(deck(fmt), fmt)},
    )
    assert publication.status_code == 202
    path = "/documents/" + publication.json()["id"]
    drain()
    assert owner.get(org + path).json()["published_preview_only"]
    hit = (
        owner.post(org + "/search", json={"question": FR}).raise_for_status().json()[0]
    )
    assert hit["preview_only"] and hit["location"]["value"] == "149 € HT"
    proof = "/citations/" + hit["id"]
    assert owner.get(org + proof + "/row").is_success
    no_file(owner, org + path + "/versions/1")
    for base in (org, other):
        no_file(outside, base + path + "/versions/1")
        for route in (proof, proof + "/row", path + "/passages"):
            assert outside.get(base + route).status_code == 404


def test_bound_record_count() -> None:
    stream = memoryview(pack("<HHI", 0, 1, 0) * 20001)
    with pytest.raises(ValueError, match="parser_limit"):
        list(Record(1000, 0, stream).children())
