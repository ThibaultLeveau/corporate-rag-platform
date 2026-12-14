"""Enable one 7-Zip container per resumable batch."""

from alembic import op

revision = "0077"
down_revision = "0076"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE import_batches DROP CONSTRAINT import_batches_archive_format_check,
       ADD CONSTRAINT import_batches_archive_format_check CHECK(archive_format IS NULL OR
        (source='files' AND archive_format IN ('zip','tar','tar.gz','tgz','gz','7z')));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_batches WHERE archive_format='7z') THEN
        RAISE EXCEPTION 'Finish and forget 7z archives or restore a paired backup';
      END IF;
    END $$;
    ALTER TABLE import_batches DROP CONSTRAINT import_batches_archive_format_check,
       ADD CONSTRAINT import_batches_archive_format_check CHECK(archive_format IS NULL OR
        (source='files' AND archive_format IN ('zip','tar','tar.gz','tgz','gz')));
    """)
