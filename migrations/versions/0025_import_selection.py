"""Make file selection editable without reusing retired part destinations."""

from alembic import op

revision = "0025"
down_revision = "0024"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE import_batches
        DROP CONSTRAINT import_batches_org_id_user_id_request_id_key,
        ADD CONSTRAINT creation_operation UNIQUE(org_id,user_id,source,request_id),
        ADD COLUMN last_position integer DEFAULT 0 NOT NULL CHECK(last_position BETWEEN 0 AND 500);
    -- A missing item in a legacy batch may already have been deleted or
    -- transferred. Never assign its position to a different file.
    UPDATE import_batches b SET last_position=500 WHERE source='files';
    CREATE TABLE import_additions(
        org_id uuid, user_id uuid, batch_id uuid NOT NULL, request_id uuid,
        fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
        PRIMARY KEY(org_id,user_id,request_id),
        FOREIGN KEY(org_id,batch_id,user_id) REFERENCES import_batches(org_id,id,user_id) ON DELETE CASCADE
    );
    CREATE INDEX added_batches ON import_additions(org_id,batch_id);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_additions) OR EXISTS(
        SELECT FROM import_batches GROUP BY org_id,user_id,request_id HAVING count(*)>1
      ) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping import additions';
      END IF;
    END $$;
    DROP TABLE import_additions;
    ALTER TABLE import_batches
        DROP COLUMN last_position,
        DROP CONSTRAINT creation_operation,
        ADD UNIQUE(org_id,user_id,request_id);
    """)
