"""A replay can recover an existing draft or image, never recreate one."""

import hashlib
from dataclasses import dataclass
from functools import cached_property
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_files, articles
from service.errors import Problem
from service.visibility import Visibility

type Operation = Literal["edit", "image"]


def prior(
    db: Session,
    rights: Visibility,
    operation: Operation,
    key: UUID,
    fingerprint: bytes,
    previous: bytes | None = None,
) -> tuple[articles.ArticleDraft, bytes | None] | None:
    row = db.execute(
        text("""SELECT draft_id,digest,fingerprint FROM draft_actions
        WHERE org_id=:org AND user_id=:user AND operation=:op AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "op": operation, "key": key},
    ).one_or_none()
    if row is None:
        return None
    if row.draft_id is None:
        raise Problem()
    draft = articles.read(db, rights, row.draft_id)
    if row.fingerprint is None or row.fingerprint not in (fingerprint, previous):
        raise Problem("conflict", 409)
    return draft, row.digest


def remember(
    db: Session,
    rights: Visibility,
    operation: Operation,
    key: UUID,
    draft: UUID,
    fingerprint: bytes,
    digest: bytes | None = None,
) -> None:
    db.execute(
        text("""INSERT INTO draft_actions
        (org_id,user_id,operation,request_id,draft_id,digest,fingerprint)
        VALUES (:org,:user,:op,:key,:draft,:digest,:hash)"""),
        {
            "org": rights.org,
            "user": rights.user,
            "op": operation,
            "key": key,
            "draft": draft,
            "digest": digest,
            "hash": fingerprint,
        },
    )


def edit(
    db: Session, rights: Visibility, doc: UUID, expected: int, key: UUID | None
) -> articles.ArticleDraft:
    if key is None:
        return articles.edit(db, rights, doc, expected)
    fingerprint = hashlib.sha256(doc.bytes + expected.to_bytes(4, "big")).digest()
    if saved := prior(db, rights, "edit", key, fingerprint):
        return saved[0]
    draft = articles.edit(db, rights, doc, expected)
    remember(db, rights, "edit", key, draft.id, fingerprint)
    return draft


@dataclass(frozen=True)
class Illustration:
    draft: UUID
    data: articles.ImageSource
    key: UUID | None

    @cached_property
    def fingerprint(self) -> bytes:
        # Bind the original bytes, including any stripped metadata. A change of
        # transport alone must not repeat a successful conversion.
        metadata = self.data.model_dump_json(exclude={"content"}).encode()
        digest = hashlib.sha256(self.draft.bytes + metadata + b"\x00")
        digest.update(self.data.original)
        return digest.digest()

    @cached_property
    def previous(self) -> bytes | None:
        # Older JSON clients can replay a receipt written before multipart support.
        if isinstance(self.data, articles.ArticleImage):
            return hashlib.sha256(
                self.draft.bytes + self.data.model_dump_json().encode()
            ).digest()
        return None

    def replay(self, db: Session, rights: Visibility) -> articles.ImageReference | None:
        if self.key is not None and (
            saved := prior(
                db, rights, "image", self.key, self.fingerprint, self.previous
            )
        ):
            draft, digest = saved
            if digest is None:
                raise Problem()
            articles.image_bytes(db, rights, draft.id, digest.hex())
            return articles.reference(digest, self.data.alternative)
        articles.read(db, rights, self.draft, self.data.revision)
        article_files.check_limit(db, rights, len(self.data.original))
        return None

    def store(
        self, db: Session, rights: Visibility, raw: bytes
    ) -> articles.ImageReference:
        # A concurrent request may have finished during isolated parsing.
        if saved := self.replay(db, rights):
            return saved
        result = articles.store(db, rights, self.draft, raw, self.data.alternative)
        if self.key is not None:
            remember(
                db,
                rights,
                "image",
                self.key,
                self.draft,
                self.fingerprint,
                bytes.fromhex(result.sha256),
            )
        return result
