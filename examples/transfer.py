"""Run with python -m examples.transfer against a disposable test stack."""

import hashlib
import time
from io import BytesIO
from typing import Literal
from uuid import UUID

import httpx2
from PIL import Image
from pydantic import BaseModel

from examples.sandbox import (
    Resource,
    Workspace,
    authenticate,
    expect,
    key,
    read,
    workspace,
)
from tests.corpus import scan
from tests.price_book import workbook


class Upload(Resource):
    part_size: int
    received: list[int]
    missing: list[int]
    received_bytes: int
    verified: bool


class Entry(BaseModel):
    position: int
    path: str
    document_id: UUID | None


class Batch(Resource):
    items: list[Entry]
    processing: int
    failed: int
    ready: int
    review: int


class ReportItem(BaseModel):
    path: str
    size: int
    version: int
    error: str | None
    state: str


class Report(BaseModel):
    total: int
    outcome: str
    items: list[ReportItem]


class Cell(BaseModel):
    address: str
    value: str


class RowItem(BaseModel):
    cell: Cell


class Row(BaseModel):
    items: list[RowItem]
    target: int
    range: str


class Preview(BaseModel):
    confirmation: UUID
    created: int
    duplicates: int
    rejected: int


class Chunk(BaseModel):
    body: str
    page: int
    location: dict[str, object]


class Line(BaseModel):
    position: int
    chunk: Chunk


class Review(BaseModel):
    revision: int
    items: list[Line]
    has_corrections: bool


class Passage(Resource):
    origin: dict[str, object]
    body: str
    position: int
    page: int | None
    document_id: UUID
    version: int
    location: dict[str, object]


class Answer(BaseModel):
    answer: str
    citations: list[UUID]
    abstained: bool


class Chat(Resource):
    turns: list[Answer]


def files() -> dict[str, bytes]:
    # The same synthetic material as the UI tests. Disable compression so
    # closing the session really interrupts a multi-part upload.
    output = BytesIO()
    with Image.open(BytesIO(scan())) as image:
        image.convert("RGB").save(output, "PNG", compress_level=0)
    return {"Notice.png": output.getvalue(), "Prices.xlsx": workbook()}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def send(client: httpx2.Client, path: str, index: int, part: bytes) -> Upload:
    return read(
        Upload,
        client.put(
            f"{path}/parts/{index}",
            content=part,
            headers={
                "Content-Type": "application/octet-stream",
                "X-Part-SHA256": digest(part),
            },
        ),
    )


def transfer(site: Workspace, batch: str, entry: Entry, data: bytes) -> None:
    client = site.author
    slot = read(
        Upload, client.put(f"{batch}/items/{entry.position}/upload", headers=key())
    )
    path = f"{site.org}/uploads/{slot.id}"
    size = slot.part_size
    if entry.path == "Notice.png":
        assert slot.missing == [1, 2]
        first = send(client, path, 1, data[:size])
        assert first.received_bytes == size
        expect(client.delete("session"))
        del client.headers["X-CSRF-Token"]
        expect(client.get(path), 401)
        expect(site.reader.get(path), 404)
        profile = authenticate(client, site.credentials)
        assert not profile.operator and site.org == f"organizations/{profile.selected}"
        slot = read(Upload, client.get(path))
        assert slot.received == [1] and slot.missing == [2] and slot.part_size == size
    # Resume from the server's receipt, never from a browser-side offset.
    for index in slot.missing:
        part = data[(index - 1) * size : index * size]
        assert index in send(client, path, index, part).received
    completed = read(Upload, client.put(path + "/complete", headers=key()))
    assert (
        completed.verified
        and not completed.missing
        and completed.received_bytes == len(data)
    )


def submit(
    site: Workspace, scope: dict[str, str], sources: dict[str, bytes]
) -> tuple[str, dict[str, UUID]]:
    manifest = [
        {"path": path, "size": len(data), "sha256": digest(data)}
        for path, data in sources.items()
    ]
    client = site.author
    batch = read(
        Batch,
        client.post(
            site.org + "/imports", json={**scope, "files": manifest}, headers=key()
        ),
        201,
    )
    path = f"{site.org}/imports/{batch.id}"
    assert [entry.path for entry in batch.items] == list(sources)
    for entry in batch.items:
        transfer(site, path, entry, sources[entry.path])
    choices = {
        "decisions": [
            {"position": item.position, "action": "publish"} for item in batch.items
        ]
    }
    preview = read(Preview, client.post(path + "/preview", json=choices))
    assert preview.created == 2 and not preview.rejected and not preview.duplicates
    data = {**choices, "confirmation": str(preview.confirmation)}
    receipt = key()
    response = client.post(path + "/commit", headers=receipt, json=data)
    result = read(Batch, response, 202)
    assert (
        response.headers["Location"] == "/api/v1/" + path
        and response.headers["Retry-After"] == "2"
    )
    replay = read(Batch, client.post(path + "/commit", headers=receipt, json=data), 202)
    assert result.id == replay.id == batch.id
    docs = {item.path: item.document_id for item in result.items if item.document_id}
    assert len(set(docs.values())) == 2
    assert {item.path: item.document_id for item in replay.items} == docs
    return path, docs


def wait_for_report(
    site: Workspace,
    path: str,
    sources: dict[str, bytes],
    outcome: Literal["review", "published"],
) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        time.sleep(2)
        batch = read(Batch, site.author.get(path))
        if batch.failed:
            raise RuntimeError("Import failed. Check the per-item report.")
        if batch.processing == 0 and batch.ready == (1 if outcome == "review" else 2):
            assert batch.review == (1 if outcome == "review" else 0)
            report = read(Report, site.author.get(path + "/report.json"))
            assert report.total == 2 and report.outcome == outcome
            assert {row.path: row.size for row in report.items} == {
                name: len(data) for name, data in sources.items()
            }
            for row in report.items:
                assert row.version == 1 and not row.error
                assert row.state == (
                    "review"
                    if outcome == "review" and row.path == "Notice.png"
                    else "ready"
                )
            expect(site.reader.get(path + "/report.json"), 404)
            return
    raise TimeoutError("Import has not reached " + outcome)


def correct(site: Workspace, doc: UUID) -> tuple[Line, bytes]:
    version = f"{site.org}/documents/{doc}/versions/1"
    client = site.author
    review = version + "/review"
    current = read(Review, client.get(review))
    line = next(item for item in current.items if "15 minutes" in item.chunk.body)
    assert line.chunk.page == 1 and line.chunk.location["kind"] == "region"
    image = version + f"/regions/{line.position}"
    original = expect(client.get(image)).content
    assert original.startswith(b"\x89PNG")
    expect(site.reader.get(image), 404)
    # This fixture has a known transcript. A human would compare the
    # highlighted region with the original before accepting this edit.
    approved = "Incident P1 : 15 minutes."
    change = {
        "action": "correct",
        "revision": current.revision,
        "position": line.position,
        "body": approved,
        "reason": "wording",
    }
    expect(client.post(review, json=change, headers=key()))
    updated = read(Review, client.get(review))
    assert updated.revision == current.revision + 1 and updated.has_corrections
    changed = next(item for item in updated.items if item.position == line.position)
    assert changed.chunk.body == approved and not line.chunk.location["corrected"]
    assert changed.chunk.location == {**line.chunk.location, "corrected": True}
    expect(
        client.post(
            review,
            json={"action": "approve", "revision": updated.revision},
            headers=key(),
        )
    )
    return changed, original


def cite(
    site: Workspace, scope: dict[str, str], doc: UUID, question: str, expected: str
) -> Passage:
    data = {
        **scope,
        "recursive": True,
        "document_ids": [str(doc)],
        "question": question,
    }
    expect(site.reader.post(site.org + "/answers", json=data, headers=key()), 404)
    result = read(
        Chat, site.author.post(site.org + "/answers", json=data, headers=key())
    )
    (turn,) = result.turns
    assert expected in turn.answer and not turn.abstained
    (citation,) = turn.citations
    url = f"{site.org}/citations/{citation}"
    source = read(Passage, site.author.get(url))
    assert source.id == citation and source.document_id == doc and source.version == 1
    expect(site.reader.get(url), 404)
    return source


def main() -> None:
    with workspace() as site:
        expect(
            site.owner.put(
                site.org + "/capture",
                json={"enabled": True, "languages": "fr+en", "validation": "scans"},
            )
        )
        folder = read(
            Resource,
            site.author.post(
                site.org + "/folders",
                json={"name": "Procédures", "team_id": str(site.team)},
                headers=key(),
            ),
            201,
        )
        scope = {"team_id": str(site.team), "folder_id": str(folder.id)}
        sources = files()
        path, docs = submit(site, scope, sources)
        wait_for_report(site, path, sources, "review")
        scan_id = docs["Notice.png"]
        line, image = correct(site, scan_id)
        wait_for_report(site, path, sources, "published")
        proof = cite(
            site, scope, scan_id, "Quel délai pour un incident P1 ?", "15 minutes"
        )
        assert proof.body == line.chunk.body and proof.position == line.position
        assert proof.page == 1 and proof.location == line.chunk.location
        assert proof.origin["method"] == "corrected"
        region = f"{site.org}/documents/{scan_id}/versions/1/regions/{proof.position}"
        assert expect(site.author.get(region)).content == image
        price = cite(
            site, scope, docs["Prices.xlsx"], "Quel est le tarif Pro 2026 ?", "149 € HT"
        )
        assert (
            price.location["sheet"] == "Tarifs 2026"
            and price.location["address"] == "D12"
        )
        url = f"{site.org}/citations/{price.id}/row"
        row = read(Row, site.author.get(url))
        assert 0 <= row.target < len(row.items)
        cell = row.items[row.target].cell
        assert (
            row.range == "A12:E12"
            and cell.address == "D12"
            and cell.value == "149 € HT"
        )
        expect(site.reader.get(url), 404)
    print(
        "Transfer verified: resumed part 2, two reports, corrected scan region, workbook cell and denials."
    )


if __name__ == "__main__":
    main()
