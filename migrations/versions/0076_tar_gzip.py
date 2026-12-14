"""Support TAR and single-member gzip containers alongside ZIP uploads."""

from alembic import op

revision = "0076"
down_revision = "0075"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE import_batches DROP CONSTRAINT import_batches_archive_format_check,
       ADD CONSTRAINT import_batches_archive_format_check CHECK(archive_format IS NULL OR
        (source='files' AND archive_format IN ('zip','tar','tar.gz','tgz','gz')));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_batches WHERE archive_format IN ('tar','tar.gz','tgz','gz')) THEN
        RAISE EXCEPTION 'Finish and forget tar and gzip archives or restore a paired backup';
      END IF;
    END $$;
    ALTER TABLE import_batches DROP CONSTRAINT import_batches_archive_format_check,
       ADD CONSTRAINT import_batches_archive_format_check CHECK(archive_format IS NULL OR
        (source='files' AND archive_format='zip'));
    """)
