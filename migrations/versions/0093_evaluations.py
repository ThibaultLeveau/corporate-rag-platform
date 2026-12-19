"""Private, version-bound evaluation sets and repeatable runs."""

from alembic import op

revision = "0093"
down_revision = "0092"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE evaluation_sets(
        org_id uuid, user_id uuid, id uuid DEFAULT gen_random_uuid(),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        plan jsonb NOT NULL, documents jsonb NOT NULL, questions jsonb NOT NULL DEFAULT '[]',
        PRIMARY KEY(org_id,user_id,id),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships(org_id,user_id) ON DELETE CASCADE
    );
    CREATE TABLE evaluation_sources(
        org_id uuid,user_id uuid,set_id uuid, document_id uuid, version integer NOT NULL,
        PRIMARY KEY(org_id,user_id,set_id,document_id),
        FOREIGN KEY(org_id,user_id,set_id) REFERENCES evaluation_sets ON DELETE CASCADE,
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE INDEX evaluation_versions ON evaluation_sources(org_id,document_id,version);
    CREATE FUNCTION purge_evaluations() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM evaluation_sets e USING evaluation_sources s
        WHERE (s.org_id,s.document_id,s.version)=(OLD.org_id,OLD.document_id,OLD.number)
          AND (e.org_id,e.user_id,e.id)=(s.org_id,s.user_id,s.set_id);
        RETURN OLD;
    END $$;
    CREATE TRIGGER purge_evaluations BEFORE DELETE ON versions
      FOR EACH ROW EXECUTE FUNCTION purge_evaluations();
    CREATE TABLE evaluation_jobs(
        org_id uuid, user_id uuid, set_id uuid NOT NULL, id uuid DEFAULT gen_random_uuid(),
        session_hash text NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp(),
        config jsonb NOT NULL, mode text CHECK(mode IN ('auto','fast','deep_think')),
        status text NOT NULL DEFAULT 'running' CHECK(status IN ('running','completed','stopped','failed')),
        processed integer NOT NULL DEFAULT 0, correct integer NOT NULL DEFAULT 0, errors integer NOT NULL DEFAULT 0,
        results jsonb NOT NULL DEFAULT '[]', error text, attempts integer NOT NULL DEFAULT 0,
        available timestamptz NOT NULL DEFAULT clock_timestamp(), lease uuid,
        PRIMARY KEY(org_id,user_id,id),
        FOREIGN KEY(org_id,user_id,set_id) REFERENCES evaluation_sets ON DELETE CASCADE
    );
    CREATE INDEX evaluation_queue ON evaluation_jobs(available) WHERE status='running';
    CREATE UNIQUE INDEX evaluation_active ON evaluation_jobs(org_id,user_id,set_id) WHERE status='running';
    CREATE INDEX evaluation_history ON evaluation_jobs(org_id,user_id,set_id,created DESC);
    ALTER TABLE research_runs ADD evaluation_id uuid, ADD evaluation_output jsonb,
      ADD FOREIGN KEY (org_id,user_id,evaluation_id) REFERENCES evaluation_jobs ON DELETE CASCADE;
    CREATE UNIQUE INDEX evaluation_research ON research_runs(org_id,user_id,evaluation_id) WHERE evaluation_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM evaluation_sets) THEN
        RAISE EXCEPTION 'Restore the paired backup before dropping evaluations';
      END IF;
    END $$;
    ALTER TABLE research_runs DROP COLUMN evaluation_id, DROP COLUMN evaluation_output;
    DROP TRIGGER purge_evaluations ON versions;
    DROP FUNCTION purge_evaluations();
    DROP TABLE evaluation_jobs,evaluation_sources,evaluation_sets;
    """)
