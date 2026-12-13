"""Content stewardship and publication deadlines independent of background jobs."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documents
      ADD COLUMN steward uuid,
      ADD COLUMN review_at timestamptz,
      ADD COLUMN expires_at timestamptz,
      ADD COLUMN reviewed_by uuid,
      ADD COLUMN reviewed_at timestamptz,
      ADD COLUMN reviewed_version integer,
      ADD COLUMN policy_revision integer NOT NULL DEFAULT 1 CHECK(policy_revision>0),
      ADD FOREIGN KEY (org_id,steward) REFERENCES memberships,
      ADD FOREIGN KEY (org_id,reviewed_by) REFERENCES memberships,
      ADD FOREIGN KEY (org_id,id,reviewed_version) REFERENCES versions DEFERRABLE INITIALLY DEFERRED,
      ADD CONSTRAINT deadlines_in_order CHECK(review_at < expires_at),
      ADD CONSTRAINT complete_review CHECK(num_nonnulls(reviewed_by,reviewed_at,reviewed_version) IN (0,3));
    CREATE INDEX upcoming_reviews ON documents(org_id,review_at,id) WHERE review_at IS NOT NULL;
    CREATE INDEX expiring_documents ON documents(org_id,expires_at,id) WHERE expires_at IS NOT NULL;
    CREATE INDEX assigned_documents ON documents(org_id,steward,id) WHERE steward IS NOT NULL;
    -- Invalidate open forms on a new edition, archive or move. Keep deadlines
    -- across transfers but never expose the names of the previous audience.
    CREATE FUNCTION revise_policy() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.policy_revision=OLD.policy_revision+1;
      IF (OLD.branch_id,OLD.team_id) IS DISTINCT FROM (NEW.branch_id,NEW.team_id) THEN
        NEW.steward=NULL;
        NEW.reviewed_by=NULL;
        NEW.reviewed_at=NULL;
        NEW.reviewed_version=NULL;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER invalidate_policy BEFORE UPDATE OF latest,published,archived,folder_id,title,
      branch_id,team_id,steward,review_at,expires_at,reviewed_version ON documents
      FOR EACH ROW EXECUTE FUNCTION revise_policy();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM documents WHERE num_nonnulls(steward,review_at,expires_at,reviewed_at)>0) THEN
        RAISE EXCEPTION 'Restore a backup to preserve document deadlines and reviews';
      END IF;
    END $$;
    DROP TRIGGER invalidate_policy ON documents;
    DROP FUNCTION revise_policy();
    ALTER TABLE documents DROP COLUMN steward, DROP COLUMN review_at, DROP COLUMN expires_at,
      DROP COLUMN reviewed_by, DROP COLUMN reviewed_at, DROP COLUMN reviewed_version,
      DROP COLUMN policy_revision;
    """)
