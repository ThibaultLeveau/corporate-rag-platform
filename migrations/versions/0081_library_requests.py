"""Retain only actor-scoped key tombstones after folder or check deletion."""

from alembic import op

revision = "0081"
down_revision = "0080"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE search_checks ADD CONSTRAINT search_check_author UNIQUE(org_id,user_id,id);
    CREATE TABLE library_requests(
      org_id uuid,user_id uuid,operation text,request_id uuid,
      folder_id uuid,check_id uuid,fingerprint bytea,
      PRIMARY KEY(org_id,user_id,operation,request_id),
      CHECK(operation IN ('folder','check','run')),
      CHECK(folder_id IS NULL OR operation='folder'),
      CHECK(check_id IS NULL OR operation IN ('check','run')),
      CHECK((fingerprint IS NULL)=(folder_id IS NULL AND check_id IS NULL)),
      CHECK(octet_length(fingerprint)=32),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,folder_id) REFERENCES folders ON DELETE SET NULL (folder_id),
      FOREIGN KEY(org_id,user_id,check_id) REFERENCES search_checks(org_id,user_id,id)
        ON DELETE SET NULL (check_id)
    );
    CREATE INDEX library_request_folders ON library_requests(org_id,folder_id) WHERE folder_id IS NOT NULL;
    CREATE INDEX library_request_checks ON library_requests(org_id,user_id,check_id) WHERE check_id IS NOT NULL;

    CREATE FUNCTION clear_library_request() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.fingerprint=NULL;
      RETURN NEW;
    END $$;
    CREATE TRIGGER clear_library_request BEFORE UPDATE OF folder_id,check_id ON library_requests
      FOR EACH ROW WHEN (NEW.folder_id IS NULL AND NEW.check_id IS NULL)
      EXECUTE FUNCTION clear_library_request();

    CREATE FUNCTION forget_folder_requests() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      UPDATE library_requests SET folder_id=NULL WHERE org_id=OLD.org_id AND folder_id=OLD.id;
      RETURN NULL;
    END $$;
    CREATE TRIGGER forget_folder_requests AFTER UPDATE OF branch_id,team_id ON folders
      FOR EACH ROW WHEN ((NEW.branch_id,NEW.team_id) IS DISTINCT FROM (OLD.branch_id,OLD.team_id))
      EXECUTE FUNCTION forget_folder_requests();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM library_requests) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping library requests';
      END IF;
    END $$;
    DROP TRIGGER forget_folder_requests ON folders;
    DROP FUNCTION forget_folder_requests();
    DROP TABLE library_requests;
    DROP FUNCTION clear_library_request();
    ALTER TABLE search_checks DROP CONSTRAINT search_check_author;
    """)
