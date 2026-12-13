"""Bind private previews and commit receipts to the owning batch."""

from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE import_batches ADD CONSTRAINT import_actor UNIQUE(org_id,id,user_id);
    CREATE TABLE import_previews (
      org_id uuid, batch_id uuid, id uuid NOT NULL DEFAULT gen_random_uuid(),
      fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      expires timestamptz NOT NULL DEFAULT clock_timestamp()+interval '10 minutes',
      PRIMARY KEY(org_id,batch_id),
      FOREIGN KEY(org_id,batch_id) REFERENCES import_batches ON DELETE CASCADE
    );
    CREATE TABLE import_confirmations (
      org_id uuid, batch_id uuid NOT NULL, user_id uuid, request_id uuid,
      fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      PRIMARY KEY(org_id,user_id,request_id),
      FOREIGN KEY(org_id,batch_id,user_id) REFERENCES import_batches(org_id,id,user_id) ON DELETE CASCADE
    );
    CREATE INDEX committed_batches ON import_confirmations(org_id,batch_id);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_confirmations) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping import confirmations';
      END IF;
    END $$;
    DROP TABLE import_confirmations,import_previews;
    ALTER TABLE import_batches DROP CONSTRAINT import_actor;
    """)
