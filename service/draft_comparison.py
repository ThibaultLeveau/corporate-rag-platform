"""Return changed Unicode spans in the author's two private Markdown texts."""

from difflib import SequenceMatcher
from itertools import accumulate
from uuid import UUID

from sqlalchemy.orm import Session

from service import articles
from service import schemas as s
from service.article_structure import ArticleStructure
from service.visibility import Visibility


class DraftSpan(s.Payload):
    start: int
    end: int


class DraftComparison(articles.DraftUpdate):
    local_changes: list[DraftSpan]
    stored_changes: list[DraftSpan]


def ranges(local: str, stored: str) -> tuple[list[DraftSpan], list[DraftSpan]]:
    left: list[DraftSpan] = []
    right: list[DraftSpan] = []

    def mark(i: int, j: int, k: int, m: int) -> None:
        while i < j and k < m and local[i] == stored[k]:
            i += 1
            k += 1
        while i < j and k < m and local[j - 1] == stored[m - 1]:
            j -= 1
            m -= 1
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
