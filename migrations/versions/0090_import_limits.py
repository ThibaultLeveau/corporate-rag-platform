"""Retain the public bounds applied to an import, never private storage usage."""

from alembic import op

revision = "0090"
down_revision = "0089"


def upgrade() -> None:
    # Old entries have no trustworthy snapshot. Keep them null, including when
    # a transfer opened before this migration is submitted after it.
    op.execute("""
    CREATE FUNCTION valid_import_bounds(bounds jsonb) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT AS $$
      SELECT (
        bounds=jsonb_build_object(
          'file_mib',(bounds->>'file_mib')::int,
          'reader_mib',(bounds->>'reader_mib')::int,
          'batch_files',(bounds->>'batch_files')::int,
          'batch_mib',(bounds->>'batch_mib')::int)
        AND (bounds->>'file_mib')::int BETWEEN 1 AND 64
        AND ((bounds->>'reader_mib') IS NULL OR (bounds->>'reader_mib')::int IN (8,64))
        AND (((bounds->>'batch_files') IS NULL AND (bounds->>'batch_mib') IS NULL)
             OR ((bounds->>'batch_files')::int BETWEEN 1 AND 500
                 AND (bounds->>'batch_mib')::int BETWEEN 1 AND 1024))
      ) IS TRUE
    $$;
    ALTER TABLE import_items
        ADD COLUMN admission jsonb CHECK(valid_import_bounds(admission)),
        ADD COLUMN submission jsonb CHECK(valid_import_bounds(submission)),
        ADD CHECK(submission IS NULL OR state IN ('sent','rejected'));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_items WHERE admission IS NOT NULL OR submission IS NOT NULL) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping import bounds';
      END IF;
    END $$;
    ALTER TABLE import_items DROP COLUMN admission, DROP COLUMN submission;
    DROP FUNCTION valid_import_bounds(jsonb);
    """)
