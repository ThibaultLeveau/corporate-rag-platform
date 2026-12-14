"""Expire move authorizations and preserve actor-scoped confirmation receipts."""

from alembic import op

revision = "0078"
down_revision = "0077"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE folders ADD COLUMN move_revision bigint NOT NULL DEFAULT 0;
    CREATE FUNCTION revise_move_folder() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.move_revision=OLD.move_revision+1;
      RETURN NEW;
    END $$;
    CREATE TRIGGER revise_move_folder BEFORE UPDATE OF name,parent_id,branch_id,team_id,archive_root ON folders
      FOR EACH ROW EXECUTE FUNCTION revise_move_folder();

    CREATE TABLE move_previews(
      org_id uuid,user_id uuid,proof bytea CHECK(octet_length(proof)=32),
      fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      expires timestamptz NOT NULL DEFAULT clock_timestamp()+interval '10 minutes',
      PRIMARY KEY(org_id,user_id,proof),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE
    );
    CREATE INDEX expire_move_previews ON move_previews(expires);

    -- Losing and later regaining a grant cannot resurrect an authorization.
    CREATE FUNCTION forget_move_previews() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      DELETE FROM move_previews WHERE org_id=OLD.org_id AND user_id=OLD.user_id;
      RETURN NULL;
    END $$;
    CREATE TRIGGER move_actor_grants AFTER DELETE OR UPDATE ON grants
        FOR EACH ROW EXECUTE FUNCTION forget_move_previews();
    CREATE TRIGGER move_actor_assignments AFTER DELETE OR UPDATE ON assignments
        FOR EACH ROW EXECUTE FUNCTION forget_move_previews();
    CREATE TRIGGER move_actor_membership AFTER UPDATE OF active,role ON memberships
        FOR EACH ROW WHEN ((NEW.active,NEW.role) IS DISTINCT FROM (OLD.active,OLD.role))
        EXECUTE FUNCTION forget_move_previews();

    CREATE TABLE move_confirmations(
      org_id uuid,user_id uuid,request_id uuid,
      fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
      selection bytea NOT NULL CHECK(octet_length(selection)=32),
      audiences jsonb NOT NULL CHECK(jsonb_typeof(audiences)='array'),
      summary jsonb NOT NULL CHECK(jsonb_typeof(summary)='object' AND NOT summary ? 'confirmation'),
      PRIMARY KEY(org_id,user_id,request_id),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE
    );
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM move_confirmations) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping move confirmations';
      END IF;
    END $$;
    DROP TRIGGER move_actor_grants ON grants;
    DROP TRIGGER move_actor_assignments ON assignments;
    DROP TRIGGER move_actor_membership ON memberships;
    DROP FUNCTION forget_move_previews();
    DROP TABLE move_previews,move_confirmations;
    DROP TRIGGER revise_move_folder ON folders;
    DROP FUNCTION revise_move_folder();
    ALTER TABLE folders DROP COLUMN move_revision;
    """)
