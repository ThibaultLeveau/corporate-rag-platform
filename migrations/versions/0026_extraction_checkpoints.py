"""Keep a verified, private parser result until a version is ready or retired."""

from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE organizations ADD COLUMN last_dispatch timestamptz;
    ALTER TABLE versions ADD COLUMN extraction_reused boolean NOT NULL DEFAULT false;
    CREATE INDEX active_ingestion ON versions(org_id,available) WHERE state='indexing';
    CREATE TABLE extraction_checkpoints(
        org_id uuid, document_id uuid, version integer,
        profile bytea NOT NULL CHECK(octet_length(profile)=32),
        checksum bytea NOT NULL CHECK(octet_length(checksum)=32),
        payload bytea NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 4194304),
        elapsed_ms bigint NOT NULL CHECK(elapsed_ms>=0),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(org_id,document_id,version),
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions(org_id,document_id,number) ON DELETE CASCADE
    );
    CREATE INDEX extraction_expiry ON extraction_checkpoints(created);
    CREATE FUNCTION clear_extraction() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM extraction_checkpoints WHERE org_id=NEW.org_id AND document_id=NEW.document_id AND version=NEW.number;
        RETURN NEW;
    END $$;
    CREATE TRIGGER retire_extraction AFTER UPDATE OF state ON versions FOR EACH ROW
        WHEN (NEW.state IN ('review','ready') OR NEW.error IN
        ('forbidden','not_found','superseded','content_expired','integrity_failed'))
        EXECUTE FUNCTION clear_extraction();
    """)


def downgrade() -> None:
    # Each checkpoint can be regenerated from a version's verified original.
    op.execute("""
    DROP TRIGGER retire_extraction ON versions;
    DROP FUNCTION clear_extraction;
    DROP TABLE extraction_checkpoints;
    DROP INDEX active_ingestion;
    ALTER TABLE versions DROP COLUMN extraction_reused;
    ALTER TABLE organizations DROP COLUMN last_dispatch;
    """)
