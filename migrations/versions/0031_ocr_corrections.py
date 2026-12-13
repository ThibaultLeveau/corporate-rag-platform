"""Bind private correction evidence to the exact original and its audience."""

from alembic import op

revision = "0031"
down_revision = "0030"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE ocr_corrections (
      org_id uuid, document_id uuid, version integer, revision integer CHECK(revision>1),
      audience text NOT NULL, digest bytea NOT NULL CHECK(octet_length(digest)=32),
      position integer NOT NULL CHECK(position BETWEEN 1 AND 1200),
      page integer NOT NULL CHECK(page BETWEEN 1 AND 300),
      location jsonb NOT NULL CHECK(location->>'kind' IS NOT DISTINCT FROM 'region'),
      previous_text text NOT NULL CHECK(char_length(previous_text) BETWEEN 1 AND 550),
      revised_text text NOT NULL CHECK(char_length(revised_text) BETWEEN 1 AND 550),
      CHECK(previous_text<>revised_text),
      reason text CHECK(reason IN ('number','reference','wording','spacing')),
      author_id uuid NOT NULL, author_name text NOT NULL,
      created timestamptz NOT NULL DEFAULT clock_timestamp(),
      PRIMARY KEY(org_id,document_id,version,revision),
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE,
      FOREIGN KEY(org_id,author_id) REFERENCES memberships
    );
    CREATE INDEX corrections_by_position ON ocr_corrections(org_id,document_id,version,position,revision);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM ocr_corrections) THEN
          RAISE EXCEPTION 'Cannot remove OCR correction history. Restore a paired backup.';
      END IF;
    END $$;
    DROP TABLE ocr_corrections;
    """)
