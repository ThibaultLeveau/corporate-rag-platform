"""Contributor-only explanations. Never include a note in an inference payload."""

from uuid import UUID

from pydantic import Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import library
from service import schemas as s
from service.errors import Problem
from service.segments import clean
from service.visibility import CURRENT, Visibility


class VersionNote(s.Payload):
    revision: UUID | None = Field(
        description="Current revision, including null on first use."
    )
    text: str | None = Field(
        min_length=1,
        max_length=1000,
        description="Plain text. Pass null to clear the note.",
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = clean(value).strip()
        if not value or len(value) > 1000:
            raise ValueError("invalid")
        return value


# The caller holds the organization lock. Expiry can still occur while it is held.
EDITION = (
    """(d.org_id,d.id)=(v.org_id,v.document_id) AND NOT d.archived
    AND d.org_id=:org AND d.id=:doc AND v.number=:version AND v.number>=d.first_visible AND """
    + CURRENT
)
FIELDS = "v.note_revision AS revision, v.change_note AS text"


def read(db: Session, rights: Visibility, doc: UUID, version: int) -> VersionNote:
    library.document(db, rights, doc, edit=True)
    row = (
        db.execute(
            text(
                "SELECT " + FIELDS + " FROM versions v JOIN documents d ON " + EDITION
            ),
            {"org": rights.org, "doc": doc, "version": version},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    return VersionNote.model_validate(row)


def update(
    db: Session, rights: Visibility, doc: UUID, version: int, data: VersionNote
) -> VersionNote:
    before = read(db, rights, doc, version)
    if data.revision != before.revision:
        raise Problem("note_conflict", 409)
    if data.text == before.text:
        return before
    row = (
        db.execute(
            text(
                """UPDATE versions v SET note_revision=gen_random_uuid(),change_note=:content
          FROM documents d WHERE v.note_revision IS NOT DISTINCT FROM CAST(:revision AS uuid) AND """
                + EDITION
                + " RETURNING "
                + FIELDS
            ),
            {
                "org": rights.org,
                "doc": doc,
                "version": version,
                "content": data.text,
                "revision": data.revision,
            },
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        # Repeat the access check to distinguish a stale revision from expiry.
        read(db, rights, doc, version)
        raise Problem("note_conflict", 409)
    return VersionNote.model_validate(row)
