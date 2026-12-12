"""Preserve multi-vector evidence and personal retrieval checks."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM embedding_jobs WHERE state<>'failed') THEN
        RAISE EXCEPTION 'Finish or cancel the current reindex before upgrading';
      END IF;
    END $$;
    CREATE TABLE passage_parts (
      org_id uuid, passage_id uuid, part smallint CHECK(part BETWEEN 1 AND 31),
      embedding vector NOT NULL, input_hash bytea NOT NULL CHECK(octet_length(input_hash)=32),
      PRIMARY KEY(org_id,passage_id,part),
      FOREIGN KEY(org_id,passage_id) REFERENCES passages ON DELETE CASCADE
    );
    ALTER TABLE staged_vectors DROP CONSTRAINT staged_vectors_pkey,
       ADD COLUMN part smallint NOT NULL DEFAULT 0 CHECK(part BETWEEN 0 AND 31),
       ADD COLUMN input_hash bytea CHECK(part=0 OR (input_hash IS NOT NULL AND octet_length(input_hash)=32)),
       ADD PRIMARY KEY(org_id,passage_id,part);

    CREATE FUNCTION technical_ids(value text) RETURNS text[] LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
       SELECT ARRAY(SELECT DISTINCT m[1] FROM
         regexp_matches(lower(value), '[[:alnum:]]+(?:[._/-][[:alnum:]]+)*','g') AS m
         WHERE length(m[1])>=4 AND m[1] ~ '[0-9]' AND m[1] ~ '[[:alpha:]]' ORDER BY 1)
    $$;
    ALTER TABLE passages ADD COLUMN identifiers text[] GENERATED ALWAYS AS (technical_ids(body)) STORED;

    CREATE TABLE search_checks (
      org_id uuid, id uuid DEFAULT gen_random_uuid(), user_id uuid NOT NULL,
      passage_id uuid NOT NULL, question text NOT NULL CHECK(length(question) BETWEEN 1 AND 1500),
      branch_id uuid, team_id uuid, folder_id uuid, include_subfolders boolean NOT NULL DEFAULT false,
      selected_count smallint NOT NULL DEFAULT 0 CHECK(selected_count BETWEEN 0 AND 50),
      created timestamptz NOT NULL DEFAULT now(), checked timestamptz,
      state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','hit','miss','changed','failed')),
      rank smallint CHECK(rank BETWEEN 1 AND 5), attempts smallint NOT NULL DEFAULT 0,
      lease uuid, available timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(org_id,id), CHECK(num_nonnulls(branch_id,team_id)<=1),
      CHECK(NOT include_subfolders OR folder_id IS NOT NULL),
      CHECK((state='hit')=(rank IS NOT NULL)),
      CHECK((state='running')=(lease IS NOT NULL)),
      CHECK((state IN ('pending','running'))=(checked IS NULL)),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships,
      FOREIGN KEY(org_id,passage_id) REFERENCES passages ON DELETE CASCADE,
      FOREIGN KEY(org_id,branch_id) REFERENCES branches ON DELETE CASCADE,
      FOREIGN KEY(org_id,team_id) REFERENCES teams ON DELETE CASCADE,
      FOREIGN KEY(org_id,folder_id) REFERENCES folders ON DELETE CASCADE
    );
    CREATE INDEX personal_checks ON search_checks(org_id,user_id,created DESC);
    CREATE INDEX checked_passages ON search_checks(org_id,passage_id);
    CREATE INDEX pending_checks ON search_checks(available) WHERE state IN ('pending','running');
    CREATE TABLE check_documents (
      org_id uuid, check_id uuid, document_id uuid,
      PRIMARY KEY(org_id,check_id,document_id),
      FOREIGN KEY(org_id,check_id) REFERENCES search_checks ON DELETE CASCADE,
      FOREIGN KEY(org_id,document_id) REFERENCES documents
    );
    CREATE INDEX checked_documents ON check_documents(org_id,document_id);

    CREATE FUNCTION forget_check_selection() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      DELETE FROM search_checks c USING check_documents s
        WHERE (s.org_id,s.document_id)=(OLD.org_id,OLD.id)
          AND (c.org_id,c.id)=(s.org_id,s.check_id);
      RETURN OLD;
    END $$;
    CREATE TRIGGER purge_checks BEFORE DELETE ON documents
      FOR EACH ROW EXECUTE FUNCTION forget_check_selection();

    CREATE FUNCTION check_publication() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      UPDATE search_checks c SET state='pending',rank=NULL,checked=NULL,
        attempts=0,lease=NULL,available=now()
        FROM passages p WHERE (p.org_id,p.document_id)=(NEW.org_id,NEW.id)
        AND (c.org_id,c.passage_id)=(p.org_id,p.id);
      RETURN NEW;
    END $$;
    CREATE TRIGGER recheck_publication AFTER UPDATE OF published ON documents
      FOR EACH ROW WHEN (NEW.published IS NOT NULL AND NEW.published IS DISTINCT FROM OLD.published)
      EXECUTE FUNCTION check_publication();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM search_checks) OR EXISTS(SELECT FROM passage_parts)
        OR EXISTS(SELECT FROM embedding_jobs WHERE state<>'failed') THEN
        RAISE EXCEPTION 'Restore a backup to preserve retrieval checks and vectors';
      END IF;
    END $$;
    DROP TRIGGER recheck_publication ON documents;
    DROP FUNCTION check_publication();
    DROP TRIGGER purge_checks ON documents;
    DROP FUNCTION forget_check_selection();
    DROP TABLE check_documents,search_checks;
    ALTER TABLE passages DROP COLUMN identifiers;
    DROP FUNCTION technical_ids(text);
    ALTER TABLE staged_vectors DROP CONSTRAINT staged_vectors_pkey,
      DROP COLUMN input_hash,DROP COLUMN part,ADD PRIMARY KEY(org_id,passage_id);
    DROP TABLE passage_parts;
    """)
