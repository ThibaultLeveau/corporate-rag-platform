"""Distinguish a sealed transfer from its independently publishable entries."""

from alembic import op

revision = "0075"
down_revision = "0074"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE import_batches
        ADD COLUMN archive_format text,
        ADD CONSTRAINT import_batches_archive_format_check CHECK(archive_format IS NULL OR (source='files' AND archive_format='zip')),
        ADD COLUMN expanded boolean NOT NULL DEFAULT false CHECK(NOT expanded OR archive_format IS NOT NULL),
        DROP CONSTRAINT creation_operation;
    CREATE UNIQUE INDEX creation_operation ON import_batches
        (org_id,user_id,source,request_id,(archive_format IS NOT NULL));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_batches WHERE archive_format IS NOT NULL) THEN
        RAISE EXCEPTION 'Finish and forget binary archives or restore a paired backup';
      END IF;
    END $$;
    DROP INDEX creation_operation;
    ALTER TABLE import_batches DROP COLUMN expanded, DROP COLUMN archive_format,
      ADD CONSTRAINT creation_operation UNIQUE(org_id,user_id,source,request_id);
    """)
