"""Keep verified, unsearchable vector batches for an interrupted version."""

from alembic import op

revision = "0027"
down_revision = "0026"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions ADD COLUMN embedding_progress jsonb
        CHECK (jsonb_typeof(embedding_progress)='object');
    CREATE TABLE embedding_batches (
        org_id uuid, document_id uuid, version integer,
        first_window integer CHECK(first_window BETWEEN 0 AND 38399),
        entries integer NOT NULL CHECK(entries BETWEEN 1 AND 16),
        profile bytea NOT NULL CHECK(octet_length(profile)=32),
        checksum bytea NOT NULL CHECK(octet_length(checksum)=32),
        payload bytea NOT NULL CHECK(octet_length(payload) BETWEEN 8 AND 524288
            AND octet_length(payload) % (8*entries)=0 AND octet_length(payload)<=32768*entries),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(org_id,document_id,version,first_window),
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions(org_id,document_id,number) ON DELETE CASCADE
    );
    CREATE INDEX embedding_expiry ON embedding_batches(created);
    CREATE FUNCTION clear_embedding_batches() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM embedding_batches WHERE org_id=NEW.org_id AND document_id=NEW.document_id AND version=NEW.number;
        RETURN NEW;
    END $$;
    CREATE TRIGGER retire_batches AFTER UPDATE OF state ON versions FOR EACH ROW
        WHEN (NEW.state IN ('review','ready') OR NEW.error IN
        ('forbidden','not_found','superseded','content_expired','integrity_failed','import_cancelled','reindex_required'))
        EXECUTE FUNCTION clear_embedding_batches();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TRIGGER retire_batches ON versions;
    DROP FUNCTION clear_embedding_batches;
    DROP TABLE embedding_batches;
    ALTER TABLE versions DROP COLUMN embedding_progress;
    """)
