"""Private binary upload checkpoints. File contents stay outside PostgreSQL."""

from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE upload_sessions (
        org_id uuid, id uuid DEFAULT gen_random_uuid(),
        batch_id uuid NOT NULL, position integer NOT NULL,
        storage uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
        verified boolean NOT NULL DEFAULT false,
        PRIMARY KEY(org_id,id), UNIQUE(org_id,batch_id,position),
        FOREIGN KEY(org_id,batch_id,position) REFERENCES import_items ON DELETE CASCADE
    );
    CREATE TABLE upload_parts (
        org_id uuid, upload_id uuid, part integer CHECK(part BETWEEN 1 AND 1024),
        size integer NOT NULL CHECK(size BETWEEN 1 AND 1048576),
        digest bytea NOT NULL CHECK(octet_length(digest)=32),
        PRIMARY KEY(org_id,upload_id,part),
        FOREIGN KEY(org_id,upload_id) REFERENCES upload_sessions ON DELETE CASCADE
    );

    -- The file has a durable owner before its first write. All paths that
    -- remove or consume an entry also schedule removal after commit.
    CREATE FUNCTION release_upload() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM upload_sessions WHERE (org_id,batch_id,position)=
            (OLD.org_id,OLD.batch_id,OLD.position);
        RETURN NEW;
    END $$;
    CREATE TRIGGER release_upload AFTER UPDATE OF state ON import_items
        FOR EACH ROW WHEN (OLD.state='waiting' AND NEW.state<>'waiting')
        EXECUTE FUNCTION release_upload();
    CREATE FUNCTION purge_upload() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        INSERT INTO file_purges(storage) VALUES (OLD.storage);
        RETURN OLD;
    END $$;
    CREATE TRIGGER purge_upload AFTER DELETE ON upload_sessions
        FOR EACH ROW EXECUTE FUNCTION purge_upload();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM upload_sessions) THEN
        RAISE EXCEPTION 'Finish or abandon binary uploads before downgrade';
      END IF;
    END $$;
    DROP TRIGGER release_upload ON import_items;
    DROP TABLE upload_parts,upload_sessions;
    DROP FUNCTION release_upload(),purge_upload();
    """)
