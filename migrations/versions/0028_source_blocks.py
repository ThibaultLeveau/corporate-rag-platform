"""Trace passage offsets to their version-bound extracted source."""

from alembic import op

revision = "0028"
down_revision = "0027"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE source_blocks(
        org_id uuid, document_id uuid, version integer, id uuid,
        position integer NOT NULL CHECK(position>=1),
        kind text NOT NULL CHECK(kind IN ('paragraph','section','cell','slide','lines','region')),
        method text NOT NULL CHECK(method IN ('article','native','ocr','corrected')),
        page integer, section text, location jsonb,
        source_text text NOT NULL CHECK(length(source_text) BETWEEN 1 AND 160000),
        normalized text NOT NULL CHECK(length(normalized) BETWEEN 1 AND 160000),
        transformations text[] NOT NULL,
        PRIMARY KEY(org_id,document_id,version,id),
        UNIQUE(org_id,document_id,version,position),
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    ALTER TABLE passages ADD COLUMN block_id uuid,ADD COLUMN source_start integer, ADD COLUMN source_end integer,
        ADD CONSTRAINT block_range CHECK(num_nonnulls(block_id,source_start,source_end)=0 OR
          (num_nonnulls(block_id,source_start,source_end)=3 AND source_start>=0 AND
               source_end>source_start AND source_end<=160000)),
        ADD FOREIGN KEY(org_id,document_id,version,block_id) REFERENCES source_blocks DEFERRABLE INITIALLY DEFERRED;
    CREATE INDEX block_passages ON passages(org_id,document_id,version,block_id,position);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM source_blocks) THEN
          RAISE EXCEPTION 'Restore the paired backup before dropping source blocks';
      END IF;
    END $$;
    ALTER TABLE passages DROP COLUMN block_id,DROP COLUMN source_start,DROP COLUMN source_end;
    DROP TABLE source_blocks;
    """)
