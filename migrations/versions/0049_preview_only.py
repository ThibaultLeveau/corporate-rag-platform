"""Keep a version's raw bytes private independently of its published text."""

from alembic import op

revision = "0049"
down_revision = "0048"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions ADD COLUMN preview_only boolean NOT NULL DEFAULT false;
    ALTER TABLE import_batches ADD COLUMN preview_only boolean NOT NULL DEFAULT false;
    CREATE FUNCTION freeze_preview_policy() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF NEW.preview_only IS DISTINCT FROM OLD.preview_only THEN
            RAISE EXCEPTION 'Immutable preview policy';
        END IF;
        RETURN NEW;
    END $$;
    CREATE TRIGGER freeze_version_policy BEFORE UPDATE OF preview_only ON versions
        FOR EACH ROW EXECUTE FUNCTION freeze_preview_policy();
    CREATE TRIGGER freeze_import_policy BEFORE UPDATE OF preview_only ON import_batches
        FOR EACH ROW EXECUTE FUNCTION freeze_preview_policy();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
        IF EXISTS(SELECT FROM versions WHERE preview_only)
        OR EXISTS(SELECT FROM import_batches WHERE preview_only) THEN
            RAISE EXCEPTION 'Cannot remove preview restrictions. Restore a paired backup.';
        END IF;
    END $$;
    DROP TRIGGER freeze_import_policy ON import_batches;
    DROP TRIGGER freeze_version_policy ON versions;
    DROP FUNCTION freeze_preview_policy();
    ALTER TABLE import_batches DROP COLUMN preview_only;
    ALTER TABLE versions DROP COLUMN preview_only;
    """)
