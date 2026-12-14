"""Check legacy Word and Writer extracts against the verified private originals."""

from alembic import op
from sqlalchemy import Connection

from migrations import visible_documents

revision = "0056"
down_revision = "0055a"


def recheck(db: Connection) -> None:
    visible_documents.recheck(db, ["docx", "odt"])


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
