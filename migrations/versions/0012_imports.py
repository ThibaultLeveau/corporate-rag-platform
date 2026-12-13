"""Private import manifests, resumable receipts and per-organization quotas."""

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE organizations ADD COLUMN import_limits jsonb NOT NULL DEFAULT '{}';
    CREATE TABLE import_batches (
      org_id uuid, id uuid DEFAULT gen_random_uuid(), user_id uuid NOT NULL,
      request_id uuid NOT NULL, fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      source text NOT NULL CHECK(source IN ('files','zip','direct')),
      created timestamptz NOT NULL DEFAULT now(),
      branch_id uuid, team_id uuid, folder_id uuid,
      PRIMARY KEY(org_id,id), UNIQUE(org_id,user_id,request_id),
      CHECK(num_nonnulls(branch_id,team_id)<=1),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,branch_id) REFERENCES branches ON DELETE CASCADE,
      FOREIGN KEY(org_id,team_id) REFERENCES teams ON DELETE CASCADE,
      FOREIGN KEY(org_id,folder_id) REFERENCES folders ON DELETE CASCADE
    );
    CREATE INDEX recent_imports ON import_batches(org_id,user_id,created DESC);
    CREATE INDEX expired_imports ON import_batches(created);
    CREATE TABLE import_items (
      org_id uuid, batch_id uuid, position integer CHECK(position BETWEEN 1 AND 500),
      path text NOT NULL CHECK(length(path) BETWEEN 1 AND 1400),
      title text NOT NULL CHECK(length(title) BETWEEN 1 AND 96),
      size integer NOT NULL CHECK(size BETWEEN 0 AND 8388608),
      digest bytea NOT NULL CHECK(octet_length(digest)=32),
      state text NOT NULL CHECK(state IN ('waiting','staged','skipped','rejected','sent')),
      error text, staged bytea, document_id uuid, version integer,
      PRIMARY KEY(org_id,batch_id,position),
      FOREIGN KEY(org_id,batch_id) REFERENCES import_batches ON DELETE CASCADE,
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE,
      CHECK((state='sent')=(document_id IS NOT NULL)),
      CHECK((document_id IS NULL)=(version IS NULL)),
      CHECK((state='rejected')=(error IS NOT NULL)),
      CHECK((state='staged')=(staged IS NOT NULL)),
      CHECK(staged IS NULL OR (size=octet_length(staged) AND size>0))
    );
    CREATE INDEX imported_documents ON import_items(org_id,document_id,version);
    CREATE INDEX staged_files ON import_items(org_id,size) WHERE state='staged';
    CREATE INDEX current_import_titles ON documents(org_id,audience,folder_id,lower(title)) WHERE NOT archived;
    CREATE INDEX current_import_hashes ON versions(org_id,sha256) WHERE state<>'failed';

    -- Receipts are private even if a document later returns to its former audience.
    CREATE FUNCTION forget_imports() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='documents' THEN
        DELETE FROM import_items WHERE org_id=OLD.org_id AND document_id=OLD.id;
      ELSE
        DELETE FROM import_batches WHERE org_id=OLD.org_id AND folder_id=OLD.id;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER forget_receipts AFTER UPDATE OF branch_id,team_id ON documents
      FOR EACH ROW WHEN (OLD.audience IS DISTINCT FROM NEW.audience) EXECUTE FUNCTION forget_imports();
    CREATE TRIGGER forget_manifests AFTER UPDATE OF branch_id,team_id ON folders
      FOR EACH ROW WHEN (OLD.audience IS DISTINCT FROM NEW.audience) EXECUTE FUNCTION forget_imports();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_items) OR EXISTS(SELECT FROM organizations WHERE import_limits<>'{}'::jsonb) THEN
        RAISE EXCEPTION 'Restore a backup to preserve import receipts and limits';
      END IF;
    END $$;
    DROP TRIGGER forget_receipts ON documents;
    DROP TRIGGER forget_manifests ON folders;
    DROP FUNCTION forget_imports();
    DROP INDEX current_import_titles,current_import_hashes;
    DROP TABLE import_items,import_batches;
    ALTER TABLE organizations DROP COLUMN import_limits;
    """)
