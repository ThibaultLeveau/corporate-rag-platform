"""Keep binary versions on the private volume across review and publication."""

from alembic import op

revision = "0023"
down_revision = "0022"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions
      DROP CONSTRAINT versions_size_check, DROP CONSTRAINT review_copy,
      ADD COLUMN disk_original boolean NOT NULL DEFAULT false,
      ADD CONSTRAINT versions_size_check CHECK(size BETWEEN 1 AND 67108864),
      ADD CONSTRAINT private_contents CHECK (
        (NOT disk_original OR pending IS NULL) AND
        (size<=8388608 OR (pending IS NULL AND (disk_original OR restored_from IS NOT NULL OR error IS NOT DISTINCT FROM 'superseded')))),
      ADD CONSTRAINT review_copy CHECK(
        (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND jsonb_array_length(working_copy) BETWEEN 1 AND 1200 AND state<>'ready'))
        AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL AND (pending IS NOT NULL OR disk_original))));
    ALTER TABLE import_items DROP CONSTRAINT import_items_size_check,
      ADD CONSTRAINT import_items_size_check CHECK(size BETWEEN 0 AND 67108864);
    -- A confirmed session hands its key to the new version. Cancellation
    -- and every other form of removal still enqueue the private file.
    CREATE OR REPLACE FUNCTION purge_upload() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (SELECT FROM versions WHERE storage=OLD.storage AND org_id=OLD.org_id AND disk_original) THEN
        INSERT INTO file_purges(storage) VALUES (OLD.storage);
      END IF;
      RETURN OLD;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE size>8388608 OR (disk_original AND state<>'ready'))
         OR EXISTS(SELECT FROM import_items WHERE size>8388608)
         OR EXISTS(SELECT FROM organizations WHERE (import_limits->>'file_mib')::int>8) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping private binary versions';
      END IF;
    END $$;
    CREATE OR REPLACE FUNCTION purge_upload() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      INSERT INTO file_purges(storage) VALUES (OLD.storage);
      RETURN OLD;
    END $$;
    ALTER TABLE import_items DROP CONSTRAINT import_items_size_check,
      ADD CONSTRAINT import_items_size_check CHECK(size BETWEEN 0 AND 8388608);
    ALTER TABLE versions
      DROP CONSTRAINT versions_size_check, DROP CONSTRAINT review_copy,
      DROP CONSTRAINT private_contents, DROP COLUMN disk_original,
      ADD CONSTRAINT versions_size_check CHECK(size BETWEEN 1 AND 8388608),
      ADD CONSTRAINT review_copy CHECK(
        (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND jsonb_array_length(working_copy) BETWEEN 1 AND 1200 AND state<>'ready'))
        AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL AND pending IS NOT NULL)));
    """)
