"""Reserve actor-scoped import keys after the target is gone."""

from alembic import op

revision = "0083"
down_revision = "0082"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE upload_sessions ADD CONSTRAINT upload_in_batch UNIQUE(org_id,batch_id,position,id);
    CREATE TABLE import_actions (
      org_id uuid,user_id uuid,operation text,request_id uuid,
      batch_id uuid,position integer,upload_id uuid,fingerprint bytea,
      PRIMARY KEY(org_id,user_id,operation,request_id),
      CHECK(operation IN ('open','seal','expand','submit','cancel')),
      CHECK((fingerprint IS NULL)=(batch_id IS NULL)),
      CHECK(octet_length(fingerprint)=32),
      CHECK((position IS NOT NULL)=(batch_id IS NOT NULL AND operation IN ('open','seal','submit'))),
      CHECK((upload_id IS NOT NULL)=(batch_id IS NOT NULL AND operation IN ('open','seal'))),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,batch_id,user_id) REFERENCES import_batches(org_id,id,user_id)
        ON DELETE SET NULL (batch_id),
      FOREIGN KEY(org_id,batch_id,position) REFERENCES import_items ON DELETE SET NULL (position),
      FOREIGN KEY(org_id,batch_id,position,upload_id) REFERENCES upload_sessions(org_id,batch_id,position,id)
        ON DELETE SET NULL (upload_id)
    );
    CREATE INDEX import_action_targets ON import_actions(org_id,batch_id,position,upload_id)
      WHERE batch_id IS NOT NULL;

    -- Each foreign key erases only its own target. Erase the full association
    -- before checking the row, whatever order the cascades take.
    CREATE FUNCTION clear_import_action() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.batch_id=NULL;
      NEW.position=NULL;
      NEW.upload_id=NULL;
      NEW.fingerprint=NULL;
      RETURN NEW;
    END $$;
    CREATE TRIGGER clear_import_action BEFORE UPDATE OF batch_id,position,upload_id ON import_actions
      FOR EACH ROW WHEN (NEW.batch_id IS NULL OR (OLD.position IS NOT NULL AND NEW.position IS NULL)
        OR (OLD.upload_id IS NOT NULL AND NEW.upload_id IS NULL))
      EXECUTE FUNCTION clear_import_action();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM import_actions) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping import actions';
      END IF;
    END $$;
    DROP TABLE import_actions;
    DROP FUNCTION clear_import_action();
    ALTER TABLE upload_sessions DROP CONSTRAINT upload_in_batch;
    """)
