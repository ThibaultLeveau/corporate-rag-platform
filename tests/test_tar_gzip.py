"""Round-trip TAR and Gzip entries through the normal rights and publication path."""

import gzip
import io
import tarfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_import_preview import key
from tests.test_knowledge import assign, drain
from tests.test_zip_binary import prepare_archive, stage

TARGET = b"INC-7621. Escalation within seventeen minutes."
NAME = "Équipe/Échéances.txt"
EXTENSIONS = ["tar", "tar.gz", "tgz", "gz"]


def bundle(
    files: dict[str, bytes],
    *,
    dialect: int = tarfile.PAX_FORMAT,
    special: bytes | None = None,
) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:", format=dialect) as tar:
        for path, raw in files.items():
            entry = tarfile.TarInfo(path)
            if special is not None:
                entry.type = special
                entry.linkname = "/outside"
            else:
                entry.size = len(raw)
            tar.addfile(entry, io.BytesIO(raw))
    return stream.getvalue()


def compress(raw: bytes) -> bytes:
    data = io.BytesIO()
    # Ignore the optional gzip name even if a different extension is suggested.
    with gzip.GzipFile("Other.exe", "wb", fileobj=data, mtime=0) as writer:
        writer.write(raw)
    return data.getvalue()


@pytest.mark.parametrize("ext", EXTENSIONS)
def test_authorized_archive_source_after_expansion(
    operator: TestClient, ext: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Services")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Other", root)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [sibling], role="owner")
    path = "Échéances.txt" if ext == "gz" else NAME
    raw = (
        TARGET
        if ext == "gz"
        else bundle(
            {
                NAME: TARGET,
                "Autre/Échéances.txt": b"Second",
                "Bad.pdf": b"Wrong",
                ".skip": b"Hidden",
                "Nested.tar": bundle({"Nested.txt": b"Do not index"}),
            }
        )
    )
    if ext != "tar":
        raw = compress(raw)
    with (
        patch("service.generation.request_provider") as model,
        patch("service.embeddings.remote") as embed,
    ):
        batch = prepare_archive(
            author,
            org,
            raw,
            ("Échéances.txt." if ext == "gz" else "Copies.") + ext.upper(),
            team_id=team,
        )
        stage(author, org, batch, raw)
        assert owner.put(batch + "/expand").status_code == 404
        result = author.put(batch + "/expand").raise_for_status().json()
        assert result["expanded"] and result["archive_format"] == ext
        assert result == author.put(batch + "/expand").json()
        item = result["items"][0]
        assert (
            item["path"] == path
            and item["state"] == "staged"
            and item["received_bytes"] == len(TARGET)
        )
        if ext != "gz":
            assert [i["state"] for i in result["items"]] == [
                "staged",
                "staged",
                "rejected",
                "skipped",
                "rejected",
            ]
            assert not result["items"][1]["collision"]
        choices = {"decisions": [{"position": 1, "action": "publish"}]}
        plan = author.post(batch + "/preview", json=choices).raise_for_status().json()
        assert plan["created"] == 1 and plan["size"] == len(TARGET)
        assert author.get(org + "/documents").json()["total"] == 0
        model.assert_not_called()
        embed.assert_not_called()
    accepted = author.post(
        batch + "/commit",
        headers=key(),
        json={**choices, "confirmation": plan["confirmation"]},
    )
    assert accepted.status_code == 202
    drain()
    live = author.get(batch).json()["items"][0]
    assert live["state"] == "ready"
    query = {"team_id": team, "question": "INC-7621. Quel délai d’escalade ?"}
    hit = author.post(org + "/search", json=query).raise_for_status().json()[0]
    assert hit["document_id"] == live["document_id"] and hit["body"] == TARGET.decode()
    proof = org + "/citations/" + hit["id"]
    assert author.get(proof).json()["location"]["lines"]["start"] == 1
    original = (
        org + "/documents/" + live["document_id"] + "/versions/1/file?original=true"
    )
    assert author.get(original).raise_for_status().content == TARGET
    assert owner.get(original).status_code == 404
    assert owner.get(proof).status_code == 404
    assign(owner, org, author, [])
    for reply in [
        author.get(proof),
        author.get(original),
        author.put(batch + "/expand"),
        author.get(batch),
        author.post(org + "/search", json=query),
    ]:
        assert reply.status_code == 404


@pytest.mark.parametrize(
    "dialect", [tarfile.USTAR_FORMAT, tarfile.GNU_FORMAT, tarfile.PAX_FORMAT]
)
def test_long_path_and_explicit_directory(operator: TestClient, dialect: int) -> None:
    folder = "Operations/" + "A" * 70
    path = folder + "/" + "B" * 50 + ".txt"
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:", format=dialect) as tar:
        directory = tarfile.TarInfo(folder + "/")
        directory.type = tarfile.DIRTYPE
        tar.addfile(directory)
        entry = tarfile.TarInfo(path)
        entry.size = len(TARGET)
        tar.addfile(entry, io.BytesIO(TARGET))
    owner, org = organization(operator)
    raw = data.getvalue()
    batch = prepare_archive(owner, org, raw, "Names.tar")
    stage(owner, org, batch, raw)
    result = owner.put(batch + "/expand").json()
    assert (
        result["total"] == 1
        and result["items"][0]["path"] == path
        and result["items"][0]["state"] == "staged"
    )


@pytest.mark.parametrize(
    "kind",
    [
        tarfile.SYMTYPE,
        tarfile.LNKTYPE,
        tarfile.FIFOTYPE,
        tarfile.CHRTYPE,
        tarfile.GNUTYPE_SPARSE,
    ],
)
def test_never_follow_or_materialize_special_entries(
    operator: TestClient, kind: bytes
) -> None:
    owner, org = organization(operator)
    raw = bundle({"Link.txt": b""}, special=kind)
    batch = prepare_archive(owner, org, raw, "Link.tar")
    stage(owner, org, batch, raw)
    result = owner.put(batch + "/expand").raise_for_status().json()
    assert result["failed"] == 1 and result["items"][0]["error"] == "invalid_file"
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0


BASE = bundle({NAME: TARGET})


@pytest.mark.parametrize(
    ("name", "raw", "code"),
    [
        ("Bad.tar", bundle({"../Entry.txt": TARGET}), "invalid_file"),
        ("Bad.tar", BASE[:1024], "invalid_file"),
        ("Bad.tar", BASE + b"trailing", "invalid_file"),
        ("Bad.tar", BASE + BASE, "invalid_file"),
        ("Bad.tgz", compress(BASE)[:-3], "invalid_file"),
        ("Bad.tar.gz", compress(TARGET), "invalid_file"),
        ("Notice.txt.gz", compress(TARGET)[:-5] + b"0" * 5, "invalid_file"),
        ("Notice.txt.gz", compress(TARGET) + compress(TARGET), "invalid_file"),
        ("Notice.txt.gz", compress(TARGET) + b"extra", "invalid_file"),
        ("Notice.txt.gz", compress(b"x" * 300000), "parser_limit"),
    ],
    ids=[
        "traversal",
        "unfinished",
        "trailing",
        "two-tars",
        "short-gzip",
        "wrong-container",
        "crc",
        "multiple-members",
        "trailing-gzip",
        "ratio",
    ],
)
def test_verify_structure_and_expansion(
    operator: TestClient, name: str, raw: bytes, code: str
) -> None:
    owner, org = organization(operator)
    batch = prepare_archive(owner, org, raw, name)
    stage(owner, org, batch, raw)
    result = owner.put(batch + "/expand").raise_for_status().json()
    assert result["failed"] == 1 and result["items"][0]["error"] == code
    assert (
        not result["remaining"]
        and owner.get(org + "/import-limits").json()["used_bytes"] == 0
    )
