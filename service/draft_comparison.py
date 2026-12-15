"""Return changed Unicode spans between a draft and private or published Markdown."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import accumulate
from uuid import UUID

from sqlalchemy.orm import Session

from service import article_assets, articles, library, originals
from service import schemas as s
from service.article_structure import ArticleStructure
from service.errors import Problem
from service.visibility import Visibility


class DraftSpan(s.Payload):
    start: int
    end: int


class DraftComparison(articles.DraftUpdate):
    local_changes: list[DraftSpan]
    stored_changes: list[DraftSpan]


def ranges(
    local: str, stored: str, *, whole_numbers: bool = False
) -> tuple[list[DraftSpan], list[DraftSpan]]:
    left: list[DraftSpan] = []
    right: list[DraftSpan] = []

    def mark(i: int, j: int, k: int, m: int) -> None:
        start, end = i, j
        while i < j and k < m and local[i] == stored[k]:
            i += 1
            k += 1
        while i < j and k < m and local[j - 1] == stored[m - 1]:
            j -= 1
            m -= 1
        if whole_numbers:
            # Show both 15 and 5, even when only the leading 1 was removed.
            if local[i : i + 1].isdecimal() or stored[k : k + 1].isdecimal():
                while i > start and local[i - 1].isdecimal():
                    i -= 1
                    k -= 1
            if local[j - 1 : j].isdecimal() or stored[m - 1 : m].isdecimal():
                while j < end and local[j].isdecimal():
                    j += 1
                    m += 1
        if i < j:
            left.append(DraftSpan(start=i, end=j))
        if k < m:
            right.append(DraftSpan(start=k, end=m))

    # Bound quadratic line matching. Long documents retain an exact common
    # prefix and suffix with one contiguous change in between.
    a, b = local.splitlines(True), stored.splitlines(True)
    if max(len(a), len(b)) > 400:
        mark(0, len(local), 0, len(stored))
    else:
        x = list(accumulate(map(len, a), initial=0))
        y = list(accumulate(map(len, b), initial=0))
        for op, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op != "equal":
                mark(x[i], x[j], y[k], y[m])
    return left, right


def compare(
    db: Session, rights: Visibility, ident: UUID, local: articles.DraftUpdate
) -> DraftComparison:
    stored = articles.read(db, rights, ident)
    left, right = ranges(local.markdown, stored.markdown)
    articles.read(db, rights, ident, stored.revision)
    return DraftComparison(
        title=stored.title,
        revision=stored.revision,
        markdown=stored.markdown,
        local_changes=left,
        stored_changes=right,
    )


class ComparedAttachment(s.Payload):
    filename: str
    downloadable: bool
    changed: bool


class PublicationComparison(articles.DraftRevision):
    version: int
    draft: str
    published: str
    draft_changes: list[DraftSpan]
    published_changes: list[DraftSpan]
    draft_attachments: list[ComparedAttachment]
    published_attachments: list[ComparedAttachment]


@dataclass(frozen=True)
class Snapshot:
    draft: articles.ArticleDraft
    version: int
    source: originals.Stored
    files: list[article_assets.Attachment]


def before_publication(
    db: Session, rights: Visibility, ident: UUID, revision: int
) -> Snapshot:
    draft = articles.read(db, rights, ident, revision)
    if draft.outdated:
        raise Problem("draft_outdated", 409)
    doc = draft.document_id
    if doc is None:
        raise Problem()
    # The latest attempt may have failed. Compare against what readers can open.
    version = library.document(db, rights, doc, edit=True).published
    if version is None:
        raise Problem()
    _, source, excluded = library.original(db, rights, doc, version)
    if excluded:
        raise Problem()
    return Snapshot(
        draft, version, source, article_assets.published(db, rights.org, doc, version)
    )


def attachments(
    files: list[article_assets.Attachment], other: list[article_assets.Attachment]
) -> list[ComparedAttachment]:
    # Cloning a version preserves attachment IDs. Replacing the same name does not.
    return [
        ComparedAttachment(
            filename=item.filename,
            downloadable=item.downloadable,
            changed=item not in other,
        )
        for item in files
    ]


def compare_publication(snapshot: Snapshot) -> PublicationComparison:
    source = snapshot.source
    published, _ = articles.unpack(
        originals.read(source.path, source.size, source.digest)
    )
    draft = snapshot.draft
    left, right = ranges(draft.markdown, published, whole_numbers=True)
    return PublicationComparison(
        revision=draft.revision,
        version=snapshot.version,
        draft=draft.markdown,
        published=published,
        draft_changes=left,
        published_changes=right,
        draft_attachments=attachments(draft.attachments, snapshot.files),
        published_attachments=attachments(snapshot.files, draft.attachments),
    )


def copy(
    db: Session,
    rights: Visibility,
    ident: UUID,
    local: articles.DraftUpdate,
    key: UUID,
    blocks: ArticleStructure,
) -> articles.ArticleDraft:
    source = articles.read(db, rights, ident)
    data = articles.ArticleStart(
        title=local.title,
        markdown=local.markdown,
        folder_id=source.folder_id,
        branch_id=source.branch_id,
        team_id=source.team_id,
    )
    return articles.start(
        db, rights, data, blocks=blocks, key=key, copy_from=(source, local.revision)
    )
