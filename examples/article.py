"""Run with python -m examples.article on a disposable test stack."""

import time
from uuid import UUID

from pydantic import BaseModel

from examples.sandbox import (
    Chat,
    Profile,
    Resource,
    Workspace,
    expect,
    key,
    read,
    workspace,
)


class Draft(Resource):
    revision: int
    title: str
    markdown: str


class Conflict(BaseModel):
    revision: int
    markdown: str
    local_changes: list[dict[str, int]]
    stored_changes: list[dict[str, int]]


class Preview(BaseModel):
    revision: int
    version: int
    draft: str
    published: str
    draft_changes: list[dict[str, int]]
    published_changes: list[dict[str, int]]


class Job(BaseModel):
    document_id: UUID
    number: int
    state: str


class Block(Resource):
    kind: str
    start: int
    end: int


class Layout(BaseModel):
    blocks: list[Block]


class Edition(BaseModel):
    version: int
    structure: Layout
    markdown: str


class Origin(BaseModel):
    method: str
    article_block_id: UUID


class Passage(BaseModel):
    body: str
    version: int
    section: str
    document_id: UUID
    origin: Origin


class Difference(BaseModel):
    kind: str
    before: dict[str, object]
    after: dict[str, object]


class Comparison(BaseModel):
    version: int
    against: int
    changed: int
    items: list[Difference]


def grant_reading(site: Workspace, enabled: bool) -> None:
    member = read(Profile, site.reader.get("session"))
    expect(
        site.owner.put(
            f"{site.org}/members/{member.id}",
            json={
                "role": "member",
                "active": True,
                "teams": [str(site.team)] if enabled else [],
                "grants": {},
            },
        )
    )


def edit(snapshot: Draft, text: str) -> dict[str, object]:
    return {"title": snapshot.title, "revision": snapshot.revision, "markdown": text}


def reconcile(site: Workspace) -> Draft:
    drafts = site.org + "/article-drafts"
    start = {"title": "Support", "team_id": str(site.team), "markdown": "## Astreinte"}
    initial = read(Draft, site.author.post(drafts, json=start, headers=key()), 201)
    path = f"{drafts}/{initial.id}"
    expect(site.reader.get(path), 404)
    second_tab = read(Draft, site.author.get(path))
    server = initial.markdown + "\n\nIncident P1 : 15 minutes."
    saved = read(Draft, site.author.put(path, json=edit(initial, server)))
    assert saved.revision == initial.revision + 1
    addition = "Consigner la prise en charge."
    local = edit(second_tab, second_tab.markdown + "\n\n" + addition)
    conflict = expect(site.author.put(path, json=local), 409)
    assert conflict.json() == {"code": "draft_conflict"}
    changes = read(Conflict, site.author.post(path + "/comparison", json=local))
    assert changes.local_changes and changes.stored_changes
    current = read(Draft, site.author.get(path))
    assert current == saved and changes.revision == saved.revision
    assert changes.markdown == current.markdown == server
    # In this controlled example we keep both independent paragraphs. A real
    # editor shows both changes to the author before applying their decision.
    merged = edit(current, current.markdown + "\n\n" + addition)
    result = read(Draft, site.author.put(path, json=merged))
    assert (
        result.markdown == merged["markdown"] and result.revision == saved.revision + 1
    )
    return result


def publish(site: Workspace, draft: Draft, number: int) -> UUID:
    path = f"{site.org}/article-drafts/{draft.id}"
    headers = key()
    data = {"revision": draft.revision}
    response = site.author.post(path + "/publish", json=data, headers=headers)
    doc = read(Resource, response, 202).id
    job = f"{site.org}/documents/{doc}/versions/{number}/diagnostic"
    assert (
        response.headers["Location"] == "/api/v1/" + job
        and response.headers["Retry-After"] == "2"
    )
    replay = site.author.post(path + "/publish", json=data, headers=headers)
    assert read(Resource, replay, 202).id == doc
    assert replay.headers["Location"] == response.headers["Location"]
    expect(site.author.get(path), 404)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        time.sleep(2)
        status = read(Job, site.author.get(job))
        assert status.number == number and status.document_id == doc
        if status.state == "ready":
            return doc
        if status.state not in ("pending", "indexing"):
            raise RuntimeError("Publication stopped. Check the version diagnostic.")
    raise TimeoutError("Article indexing deadline exceeded")


def expected_section(delay: int) -> str:
    # Each short section includes its heading and both paragraphs.
    return (
        f"Astreinte\n\nIncident P1 : {delay} minutes.\n\nConsigner la prise en charge."
    )


def verify(site: Workspace, doc: UUID, version: int, delay: int) -> tuple[str, UUID]:
    article = f"{site.org}/documents/{doc}/versions/{version}/article"
    edition = read(Edition, site.reader.get(article))
    assert (
        edition.version == version
        and "Consigner la prise en charge." in edition.markdown
    )
    heading = edition.structure.blocks[0]
    assert heading.kind == "heading"
    assert edition.markdown[heading.start : heading.end].strip() == "## Astreinte"
    data = {
        "document_ids": [str(doc)],
        "team_id": str(site.team),
        "question": "Quel délai pour un incident P1 ?",
    }
    chat = read(Chat, site.reader.post(site.org + "/answers", json=data, headers=key()))
    (turn,) = chat.turns
    assert not turn.abstained and f" {delay} minutes" in turn.answer
    (citation,) = turn.citations
    path = f"{site.org}/citations/{citation}"
    source = read(Passage, site.reader.get(path))
    assert source.document_id == doc and source.version == version
    assert source.section == "Astreinte" and source.body == expected_section(delay)
    assert (
        source.origin.method == "article"
        and source.origin.article_block_id == heading.id
    )
    return path, heading.id


def main() -> None:
    with workspace() as site:
        grant_reading(site, True)
        first = reconcile(site)
        doc = publish(site, first, 1)
        path = f"{site.org}/documents/{doc}"
        old, heading = verify(site, doc, 1, 15)
        request = {"expected_latest": 1}
        expect(site.reader.post(path + "/draft", json=request, headers=key()), 403)
        draft = read(
            Draft, site.author.post(path + "/draft", json=request, headers=key())
        )
        private = f"{site.org}/article-drafts/{draft.id}"
        expect(site.reader.get(private), 404)
        change = edit(draft, draft.markdown.replace("15 minutes", "5 minutes"))
        saved = read(Draft, site.author.put(private, json=change))
        preview = private + "/publication-comparison?revision="
        expect(site.reader.get(preview + str(saved.revision)), 404)
        expect(site.author.get(preview + str(draft.revision)), 409)
        diff = read(Preview, site.author.get(preview + str(saved.revision)))
        assert (diff.revision, diff.version) == (saved.revision, 1)
        assert diff.draft == saved.markdown and diff.published == draft.markdown
        (add,) = diff.draft_changes
        (remove,) = diff.published_changes
        assert diff.draft[add["start"] : add["end"]] == "5"
        assert diff.published[remove["start"] : remove["end"]] == "15"
        assert verify(site, doc, 1, 15) == (old, heading)
        assert publish(site, saved, 2) == doc
        expect(site.author.put(private, json=change), 404)
        expect(site.reader.get(old), 404)
        current, anchor = verify(site, doc, 2, 5)
        assert heading == anchor
        comparison = path + "/versions/1/compare?against=2"
        result = read(Comparison, site.author.get(comparison))
        assert (result.version, result.against, result.changed) == (1, 2, 1)
        (line,) = result.items
        assert line.kind == "changed"
        assert line.before["body"] == expected_section(15)
        assert line.after["body"] == expected_section(5)
        grant_reading(site, False)
        for url in (path, path + "/versions/2/article", current, comparison):
            expect(site.reader.get(url), 404)
    print(
        "Article verified: concurrent edit, two publications, stable anchor, comparison and revocation."
    )


if __name__ == "__main__":
    main()
