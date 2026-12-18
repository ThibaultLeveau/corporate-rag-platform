"""Private, recoverable research runs. No snapshot survives a source deletion."""

from alembic import op

revision = "0092"
down_revision = "0091"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE turns ADD requested_mode text NOT NULL DEFAULT 'fast'
      CHECK (requested_mode IN ('fast','auto','deep_think')),
      ADD public_sources jsonb NOT NULL DEFAULT '[]';
    CREATE TABLE research_runs (
      org_id uuid, user_id uuid, id uuid, session_hash text NOT NULL,
      conversation_id uuid, turn_id uuid,
      query jsonb NOT NULL, checkpoint jsonb NOT NULL,
      created timestamptz NOT NULL DEFAULT clock_timestamp(),
      deadline timestamptz NOT NULL, lease uuid, available timestamptz DEFAULT clock_timestamp(),
      PRIMARY KEY(org_id,user_id,id),
      UNIQUE(org_id,turn_id),
      FOREIGN KEY(org_id,user_id,id) REFERENCES answer_requests ON DELETE CASCADE,
      FOREIGN KEY(org_id,user_id,conversation_id) REFERENCES conversations(org_id,user_id,id) ON DELETE CASCADE,
      FOREIGN KEY(org_id,conversation_id,turn_id) REFERENCES turns(org_id,conversation_id,id) ON DELETE CASCADE,
      CHECK(turn_id IS NULL OR (conversation_id IS NOT NULL AND available IS NULL)),
      CHECK(available IS NOT NULL OR lease IS NULL)
    );
    CREATE INDEX research_pending ON research_runs(available,created) WHERE available IS NOT NULL;
    CREATE TABLE research_dependencies (
      org_id uuid, user_id uuid, run_id uuid, document_id uuid, version integer,
      PRIMARY KEY(org_id,user_id,run_id,document_id,version),
      FOREIGN KEY(org_id,user_id,run_id) REFERENCES research_runs ON DELETE CASCADE,
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE INDEX research_versions ON research_dependencies(org_id,document_id,version);
    CREATE FUNCTION forget_research() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      DELETE FROM research_runs r USING research_dependencies d
        WHERE (d.org_id,d.document_id,d.version)=(OLD.org_id,OLD.document_id,OLD.number)
          AND (r.org_id,r.user_id,r.id)=(d.org_id,d.user_id,d.run_id);
      RETURN OLD;
    END $$;
    CREATE TRIGGER purge_research BEFORE DELETE ON versions
      FOR EACH ROW EXECUTE FUNCTION forget_research();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM research_runs) OR EXISTS(SELECT FROM turns WHERE requested_mode <> 'fast') THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping research';
      END IF;
    END $$;
    DROP TRIGGER purge_research ON versions;
    DROP FUNCTION forget_research();
    DROP TABLE research_dependencies,research_runs;
    ALTER TABLE turns DROP COLUMN requested_mode,DROP COLUMN public_sources;
    """)
