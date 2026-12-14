"""Bind private editor actions to their author and exact draft asset."""

from alembic import op

revision = "0084"
down_revision = "0083"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE attachment_keys
      DROP CONSTRAINT attachment_keys_action_check,
      ADD CONSTRAINT attachment_keys_action_check CHECK(action IN ('reserve','approve','send')),
      ADD CONSTRAINT receipt_attachment FOREIGN KEY(org_id,draft_id,attachment_id)
        REFERENCES article_attachments(org_id,draft_id,id) DEFERRABLE INITIALLY DEFERRED;
    CREATE TABLE draft_actions(
      org_id uuid,user_id uuid,operation text,request_id uuid,
      draft_id uuid,digest bytea,fingerprint bytea,
      PRIMARY KEY(org_id,user_id,operation,request_id),
      CHECK(operation IN ('edit','image')),
      CHECK((fingerprint IS NULL)=(draft_id IS NULL)),
      CHECK(octet_length(fingerprint)=32),
      CHECK((digest IS NOT NULL)=(draft_id IS NOT NULL AND operation='image')),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,user_id,draft_id) REFERENCES article_drafts(org_id,user_id,id)
        ON DELETE SET NULL (draft_id),
      FOREIGN KEY(org_id,draft_id,digest) REFERENCES draft_images
        ON DELETE SET NULL (draft_id)
    );
    CREATE INDEX draft_action_targets ON draft_actions(org_id,draft_id,digest)
        WHERE draft_id IS NOT NULL;
    CREATE FUNCTION clear_draft_action() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.digest=NULL;
      NEW.fingerprint=NULL;
      RETURN NEW;
    END $$;
    CREATE TRIGGER clear_draft_action BEFORE UPDATE OF draft_id ON draft_actions
      FOR EACH ROW WHEN (NEW.draft_id IS NULL) EXECUTE FUNCTION clear_draft_action();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM draft_actions) OR EXISTS(SELECT FROM attachment_keys WHERE action='send') THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping draft actions';
      END IF;
    END $$;
    DROP TABLE draft_actions;
    DROP FUNCTION clear_draft_action();
    ALTER TABLE attachment_keys
      DROP CONSTRAINT receipt_attachment,
      DROP CONSTRAINT attachment_keys_action_check,
      ADD CONSTRAINT attachment_keys_action_check CHECK(action IN ('reserve','approve'));
    """)
