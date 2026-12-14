"""Check legacy Word and Writer extracts against the verified private originals."""

import os
from pathlib import Path

from alembic import op
from pydantic import TypeAdapter
from sqlalchemy import Connection, text

from service import originals, parsers
from service.blocks import INLINE_SIZE, CaptureSettings, Chunk, Section
from service.errors import Problem

revision = "0056"
down_revision = "0055a"


def normalized(value: str) -> str:
    return " ".join(value.split())


def matches(
    visible: list[Chunk], old: list[tuple[str | None, str, str | None]]
) -> bool:
    # V1 has no block IDs and used a 55-character overlap. Require the complete
    # sequence, covering all text in order. Never accept isolated substring hits.
    lines = [
        normalized(c.fragment.text) for c in visible if c.fragment and c.fragment.text
    ]
    headings = {
        normalized(c.fragment.text)[:160]
        for c in visible
        if isinstance(c.location, Section)
        and c.location.role == "heading"
        and c.fragment
        and c.fragment.text
    }
    content = " ".join(lines)
    cursor = 0
    for heading, body, parent in old:
        item = normalized(body)
        if not item or (heading is not None and normalized(heading) not in headings):
            return False
        if parent is not None and normalized(parent) not in content:
            return False
        # Prefer an exact continuation before testing overlap.
        for start in range(min(cursor + 1, len(content)), max(-1, cursor - 56), -1):
            if start > cursor and content[cursor:start] != " ":
                continue
            if content.startswith(item, start) and start + len(item) > cursor:
                cursor = start + len(item)
                break
        else:
            return False
    return bool(cursor) and cursor == len(content)


def recheck(db: Connection) -> None:
    # Offline migration, writers stopped, matching private volume mounted.
    # No provider, network or OCR. One authenticated original at a time.
    directory = Path(os.getenv("FILES_DIR", "/private-files"))
    for v in db.execute(
        text("""SELECT org_id,document_id,number,format,storage,size,sha256 FROM versions
          WHERE format IN ('docx','odt') AND state='ready'""").execution_options(
            yield_per=25
        )
    ):
        key = {"org": v.org_id, "doc": v.document_id, "number": v.number}
        if not 0 < v.size <= INLINE_SIZE:
            raise RuntimeError("Invalid Word original size. Check the paired backup.")
        try:
            raw = originals.read(directory / str(v.storage), v.size, v.sha256)
        except Problem:
            raise RuntimeError(
                "Missing or damaged Word original. Restore the matching private volume."
            ) from None
        try:
            visible = parsers.run(
                v.format, raw, CaptureSettings(enabled=False), TypeAdapter(list[Chunk])
            )
        except Problem:
            visible = []
        previous = db.execute(
            text("""SELECT p.section,p.body,b.source_text
            FROM passages p LEFT JOIN source_blocks b ON
             (p.org_id,p.document_id,p.version,p.block_id)=(b.org_id,b.document_id,b.version,b.id)
            WHERE p.org_id=:org AND p.document_id=:doc AND p.version=:number ORDER BY p.position"""),
            key,
        )
        if not matches(visible, [(p.section, p.body, p.source_text) for p in previous]):
            db.execute(
                text("""UPDATE versions SET state='failed',error='document_review',
                lease=NULL,disk_original=true,passage_count=NULL,reused_count=NULL
                WHERE org_id=:org AND document_id=:doc AND number=:number"""),
                key,
            )

    db.execute(
        text("""
    UPDATE versions SET state='failed',error='document_reupload',lease=NULL,
        passage_count=NULL,reused_count=NULL,working_copy=NULL,reviewer=NULL
        WHERE format IN ('docx','odt') AND working_copy IS NOT NULL;

    -- Sealed attachment previews have their own digest and may have no bytes
    -- left. Never change those signed snapshots or reuse them as a new draft.
    UPDATE versions v SET state='failed',error='document_review',lease=NULL,
        disk_original=disk_original OR state='ready',passage_count=NULL,reused_count=NULL
      WHERE error IS DISTINCT FROM 'superseded' AND EXISTS (
        SELECT FROM article_attachments a WHERE
          (a.org_id,a.document_id,a.version)=(v.org_id,v.document_id,v.number)
          AND lower(a.filename) LIKE ANY(ARRAY['%.odt','%.docx'])
      );

    UPDATE documents d SET published=NULL,archived_version=NULL,updated=clock_timestamp()
      FROM versions v WHERE (v.org_id,v.document_id)=(d.org_id,d.id)
        AND v.number=coalesce(d.published,d.archived_version)
        AND v.error IN ('document_review','document_reupload');

    UPDATE article_attachments SET
      state=CASE WHEN content IS NULL THEN 'failed' ELSE 'pending' END,
      error=CASE WHEN content IS NULL THEN 'document_review' END,
      attempts=0,available=clock_timestamp(),lease=NULL,preview=NULL,checksum=NULL
      WHERE draft_id IS NOT NULL AND state IN ('review','ready') AND lower(filename) LIKE ANY(ARRAY['%.odt','%.docx']);
    """)
    )


def upgrade() -> None:
    op.execute("""ALTER TABLE passages DROP CONSTRAINT passages_location_check,
      ADD CONSTRAINT passages_location_check CHECK (
          location IS NULL OR (jsonb_typeof(location)='object' AND
          coalesce(location->>'kind','') IN ('cell','slide','lines','region','section')
          AND (location->>'kind'<>'region' OR page IS NOT NULL)
          AND (location->>'kind'<>'section' OR (block_id IS NOT NULL AND
            location ?& ARRAY['block','heading','role','path'] AND jsonb_typeof(location->'path')='array'))));""")
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE error IN ('document_review','document_reupload') OR format IN ('docx','odt'))
        OR EXISTS(SELECT FROM article_attachments WHERE lower(filename) LIKE ANY(ARRAY['%.odt','%.docx']))
        OR EXISTS(SELECT FROM passages WHERE location->>'kind'='section') THEN
        RAISE EXCEPTION 'Cannot downgrade with Word or Writer data. Restore a paired backup offline.';
      END IF;
    END $$;
    ALTER TABLE passages DROP CONSTRAINT passages_location_check,
      ADD CONSTRAINT passages_location_check CHECK (
          location IS NULL OR (jsonb_typeof(location)='object' AND
          coalesce(location->>'kind','') IN ('cell','slide','lines','region')
          AND (location->>'kind'<>'region' OR page IS NOT NULL)));
    """)
