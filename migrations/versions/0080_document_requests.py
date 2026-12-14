"""Preserve an actor's request key but erase its result on deletion or transfer."""

from alembic import op

revision = "0080"
down_revision = "0079"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE document_requests(
        org_id uuid,user_id uuid,operation text,request_id uuid,
        document_id uuid,version integer,fingerprint bytea,
        PRIMARY KEY(org_id,user_id,operation,request_id),
        CHECK(operation IN ('upload','replace','restore','retry')),
        CHECK(num_nonnulls(document_id,version,fingerprint) IN (0,3)),
        CHECK(octet_length(fingerprint)=32),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions
          ON DELETE SET NULL (document_id,version)
    );
    CREATE INDEX document_request_versions ON document_requests(org_id,document_id,version)
        WHERE document_id IS NOT NULL;

    CREATE FUNCTION clear_document_request() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.fingerprint=NULL;
      RETURN NEW;
    END $$;
    CREATE TRIGGER clear_document_request BEFORE UPDATE OF document_id ON document_requests
      FOR EACH ROW WHEN (NEW.document_id IS NULL) EXECUTE FUNCTION clear_document_request();

    -- A later transfer back to the original audience must not revive the receipt.
    CREATE FUNCTION forget_document_requests() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      UPDATE document_requests SET document_id=NULL,version=NULL
        WHERE org_id=OLD.org_id AND document_id=OLD.id;
      RETURN NULL;
    END $$;
    CREATE TRIGGER forget_document_requests AFTER UPDATE OF branch_id,team_id ON documents
      FOR EACH ROW WHEN ((NEW.branch_id,NEW.team_id) IS DISTINCT FROM (OLD.branch_id,OLD.team_id))
      EXECUTE FUNCTION forget_document_requests();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM document_requests) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping document requests';
      END IF;
    END $$;
    DROP TRIGGER forget_document_requests ON documents;
    DROP FUNCTION forget_document_requests();
    DROP TABLE document_requests;
    DROP FUNCTION clear_document_request();
    """)
