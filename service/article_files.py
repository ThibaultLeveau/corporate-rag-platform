"""Validate portable Markdown before opening an atomic, personal draft."""

import base64
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter
from sqlalchemy.orm import Session

from service import (
    article_structure,
    articles,
    edition,
    folders,
    library,
    parsers,
    quotas,
)
from service import schemas as s
from service.blocks import INLINE_SIZE, CaptureSettings
from service.errors import Problem
from service.visibility import Visibility


class MarkdownFields(s.Destination, s.Title):
    format: Literal["md"]
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class MarkdownUpload(MarkdownFields, s.FilePayload):
    pass


class MarkdownFile(MarkdownFields):
    content: bytes = Field(
        strict=True,
        min_length=1,
        max_length=INLINE_SIZE,
        json_schema_extra={"format": "binary"},
    )


type MarkdownSource = MarkdownUpload | MarkdownFile


def check_limit(db: Session, rights: Visibility, size: int) -> None:
    if size > quotas.limits(db, rights.org).file_mib * quotas.MIB:
        raise Problem("file_limit", 413)


def parse(db: Session, rights: Visibility, data: MarkdownSource) -> edition.Portable:
    folders.destination(db, rights, data, data.folder_id)
    raw, _ = (
        library.decode(data)
        if isinstance(data, MarkdownUpload)
        else library.verify_upload(data.format, data.content, data.sha256)
    )
    check_limit(db, rights, len(raw))
    db.close()
    if not articles.PARSERS.acquire(blocking=False):
        raise Problem("busy", 503)
    try:
        return parsers.run(
            "article-import", raw, CaptureSettings(), TypeAdapter(edition.Portable)
        )
    finally:
        articles.PARSERS.release()


def create(
    db: Session,
    rights: Visibility,
    data: MarkdownSource,
    portable: edition.Portable,
    key: UUID,
) -> articles.ArticleDraft:
    check_limit(db, rights, portable.size)
    draft = articles.ArticleStart(
        title=data.title,
        markdown=portable.source,
        branch_id=data.branch_id,
        team_id=data.team_id,
        folder_id=data.folder_id,
    )
    return articles.start(
        db,
        rights,
        draft,
        blocks=article_structure.build(portable.spans, portable.source),
        key=key,
        imported=articles.Imported(
            bytes.fromhex(data.sha256),
            [base64.b64decode(image, validate=True) for image in portable.images],
        ),
    )
