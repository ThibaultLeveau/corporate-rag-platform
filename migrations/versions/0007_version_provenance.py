"""Keep restoration provenance and per-version indexing counters."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE versions
          ADD COLUMN restored_from integer CHECK(restored_from < number),
          ADD COLUMN passage_count integer CHECK(passage_count > 0),
          ADD COLUMN reused_count integer,
          ADD CONSTRAINT valid_reuse CHECK (
            (passage_count IS NULL AND reused_count IS NULL) OR
            (passage_count IS NOT NULL AND reused_count IS NOT NULL AND
             state='ready' AND reused_count BETWEEN 0 AND passage_count)),
          ADD CONSTRAINT restoration_source
            FOREIGN KEY (org_id,document_id,restored_from)
            REFERENCES versions(org_id,document_id,number) DEFERRABLE INITIALLY DEFERRED;
        CREATE INDEX source_versions ON versions(org_id,document_id,restored_from)
          WHERE restored_from IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE restored_from IS NOT NULL)
          THEN RAISE EXCEPTION 'Restore the backup to preserve version provenance';
          END IF;
        END $$;
        ALTER TABLE versions DROP COLUMN restored_from, DROP COLUMN passage_count,
                             DROP COLUMN reused_count;
    """)
