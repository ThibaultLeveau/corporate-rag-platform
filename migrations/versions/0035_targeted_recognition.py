"""Stage selected rereads separately from the contributor's current draft."""

from alembic import op

revision = "0035"
down_revision = "0034"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE ocr_runs (
        org_id uuid, id uuid DEFAULT gen_random_uuid(),
        document_id uuid NOT NULL, version integer NOT NULL,
        audience text NOT NULL, digest bytea NOT NULL CHECK(octet_length(digest)=32),
        actor uuid NOT NULL, request_id uuid NOT NULL,
        revision integer NOT NULL CHECK(revision>0), total integer NOT NULL CHECK(total BETWEEN 1 AND 300),
        pages integer[] NOT NULL CHECK(cardinality(pages) BETWEEN 1 AND 100
            AND ordered_exclusions(pages) AND total>=ALL(pages)),
        mode text NOT NULL CHECK(mode IN ('auto','force','disabled')),
        language text NOT NULL CHECK(language IN ('auto','fr','en','fr+en')),
        policy jsonb NOT NULL CHECK(jsonb_typeof(policy)='object'),
        state text NOT NULL DEFAULT 'pending'
            CHECK(state IN ('pending','ready','applied','discarded','expired','failed')),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '24 hours',
        decided_by uuid, decision_id uuid, decided_at timestamptz,
        CHECK (num_nonnulls(decided_by,decision_id,decided_at)=
            CASE WHEN state IN ('applied','discarded') THEN 3 ELSE 0 END),
        PRIMARY KEY(org_id,id),
        UNIQUE(org_id,actor,request_id),
        UNIQUE(org_id,decided_by,decision_id),
        FOREIGN KEY(org_id,actor) REFERENCES memberships,
        FOREIGN KEY(org_id,decided_by) REFERENCES memberships,
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE UNIQUE INDEX open_recognition ON ocr_runs(org_id,document_id,version)
        WHERE state IN ('pending','ready');
    CREATE INDEX expire_recognition ON ocr_runs(expires_at) WHERE state IN ('pending','ready');
    CREATE INDEX version_recognitions ON ocr_runs(org_id,document_id,version);
    CREATE TABLE ocr_run_pages (
        org_id uuid, run_id uuid, number integer CHECK(number BETWEEN 1 AND 300),
        payload bytea NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 4194304),
        checksum bytea NOT NULL CHECK(octet_length(checksum)=32),
        elapsed_ms bigint NOT NULL CHECK(elapsed_ms>=0),
        PRIMARY KEY(org_id,run_id,number),
        FOREIGN KEY(org_id,run_id) REFERENCES ocr_runs ON DELETE CASCADE
    );
    CREATE FUNCTION clear_recognition() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        DELETE FROM ocr_run_pages WHERE org_id=NEW.org_id AND run_id=NEW.id;
        RETURN NEW;
    END $$;
    CREATE TRIGGER retire_recognition AFTER UPDATE OF state ON ocr_runs FOR EACH ROW
        WHEN (NEW.state NOT IN ('pending','ready')) EXECUTE FUNCTION clear_recognition();
    CREATE FUNCTION fail_recognition() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE ocr_runs SET state='failed' WHERE org_id=NEW.org_id AND document_id=NEW.document_id
            AND version=NEW.number AND state IN ('pending','ready');
        RETURN NEW;
    END $$;
    CREATE TRIGGER cancel_recognition AFTER UPDATE OF state ON versions FOR EACH ROW
        WHEN (NEW.state='failed') EXECUTE FUNCTION fail_recognition();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM ocr_runs) THEN
          RAISE EXCEPTION 'Cannot remove OCR decisions. Restore a paired backup.';
      END IF;
    END $$;
    DROP TRIGGER cancel_recognition ON versions;
    DROP FUNCTION fail_recognition;
    DROP TABLE ocr_run_pages,ocr_runs;
    DROP FUNCTION clear_recognition;
    """)
