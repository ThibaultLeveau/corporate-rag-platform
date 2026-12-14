"""Retrieve a live turn without retaining any additional question or answer."""

from alembic import op

revision = "0085"
down_revision = "0084"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE conversations ADD CONSTRAINT conversation_owner UNIQUE(org_id,user_id,id);
    ALTER TABLE turns ADD CONSTRAINT conversation_turn UNIQUE(org_id,conversation_id,id);
    CREATE TABLE answer_requests(
      org_id uuid,user_id uuid,request_id uuid,
      conversation_id uuid,turn_id uuid,started boolean,updated timestamptz,
      lease uuid,expires_at timestamptz,
      CHECK((lease IS NULL)=(expires_at IS NULL)),
      CHECK(lease IS NULL OR turn_id IS NULL),
      PRIMARY KEY(org_id,user_id,request_id),
      CHECK(num_nonnulls(conversation_id,turn_id,started,updated) IN (0,4)),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,user_id,conversation_id) REFERENCES conversations(org_id,user_id,id)
        DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(org_id,conversation_id,turn_id) REFERENCES turns(org_id,conversation_id,id)
        ON DELETE SET NULL (conversation_id,turn_id)
    );
    CREATE INDEX requested_turns ON answer_requests(org_id,conversation_id,turn_id)
      WHERE conversation_id IS NOT NULL;
    CREATE FUNCTION clear_answer_request() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.started=NULL;
      NEW.updated=NULL;
      RETURN NEW;
    END $$;
    CREATE TRIGGER clear_answer_request BEFORE UPDATE OF turn_id ON answer_requests
      FOR EACH ROW WHEN (NEW.turn_id IS NULL) EXECUTE FUNCTION clear_answer_request();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM answer_requests) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping answer requests';
      END IF;
    END $$;
    DROP TABLE answer_requests;
    DROP FUNCTION clear_answer_request();
    ALTER TABLE turns DROP CONSTRAINT conversation_turn;
    ALTER TABLE conversations DROP CONSTRAINT conversation_owner;
    """)
