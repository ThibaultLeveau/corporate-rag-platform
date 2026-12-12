"""Private documents, durable ingestion queue, passages and answer provenance."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE embedding_choice (
      singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), model text
    );
    INSERT INTO embedding_choice DEFAULT VALUES;
    CREATE TABLE documents (
      org_id uuid REFERENCES organizations NOT NULL, id uuid DEFAULT gen_random_uuid(),
      title text NOT NULL, branch_id uuid, team_id uuid,
      latest integer NOT NULL DEFAULT 1 CHECK(latest>0), published integer,
      updated timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(org_id,id), CHECK(num_nonnulls(branch_id,team_id)<=1),
      CHECK(published BETWEEN 1 AND latest),
      FOREIGN KEY(org_id,branch_id) REFERENCES branches,
      FOREIGN KEY(org_id,team_id) REFERENCES teams
    );
    CREATE INDEX documents_by_date ON documents(org_id,updated DESC,id);
    CREATE INDEX documents_by_audience ON documents(org_id,branch_id,team_id);
    CREATE TABLE versions (
      org_id uuid, document_id uuid, number integer CHECK(number>0),
      author uuid NOT NULL, storage uuid UNIQUE NOT NULL DEFAULT gen_random_uuid(),
      format text NOT NULL CHECK(format IN ('pdf','txt','md','docx')),
      size integer NOT NULL CHECK(size BETWEEN 1 AND 8388608),
      state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','indexing','ready','failed')),
      error text, attempts integer NOT NULL DEFAULT 0, lease uuid,
      available timestamptz NOT NULL DEFAULT now(), created timestamptz NOT NULL DEFAULT now(),
      profile text, pending bytea,
      PRIMARY KEY(org_id,document_id,number),
      FOREIGN KEY(org_id,document_id) REFERENCES documents ON DELETE CASCADE,
      FOREIGN KEY(org_id,author) REFERENCES memberships,
      CHECK((state='indexing')=(lease IS NOT NULL)),
      CHECK(state<>'ready' OR (profile IS NOT NULL AND pending IS NULL))
    );
    CREATE INDEX work_queue ON versions(available) WHERE state IN ('pending','indexing');
    ALTER TABLE documents ADD FOREIGN KEY(org_id,id,latest)
      REFERENCES versions DEFERRABLE INITIALLY DEFERRED;
    ALTER TABLE documents ADD FOREIGN KEY(org_id,id,published)
      REFERENCES versions DEFERRABLE INITIALLY DEFERRED;
    CREATE TABLE passages (
      org_id uuid, document_id uuid NOT NULL, version integer NOT NULL,
      id uuid DEFAULT gen_random_uuid(), position integer NOT NULL,
      page integer, section text, body text NOT NULL, embedding vector NOT NULL,
      words tsvector GENERATED ALWAYS AS (to_tsvector('simple',body)) STORED,
      PRIMARY KEY(org_id,id), UNIQUE(org_id,document_id,version,position),
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE INDEX passage_words ON passages USING gin(words);
    CREATE TABLE conversations (
      org_id uuid, id uuid DEFAULT gen_random_uuid(), user_id uuid NOT NULL,
      branch_id uuid, team_id uuid, updated timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(org_id,id), CHECK(num_nonnulls(branch_id,team_id)<=1),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships,
      FOREIGN KEY(org_id,branch_id) REFERENCES branches ON DELETE CASCADE,
      FOREIGN KEY(org_id,team_id) REFERENCES teams ON DELETE CASCADE
    );
    CREATE INDEX private_history ON conversations(org_id,user_id,updated DESC);
    CREATE TABLE turns (
      org_id uuid, conversation_id uuid NOT NULL, id uuid DEFAULT gen_random_uuid(),
      question text NOT NULL, answer text NOT NULL, abstained boolean NOT NULL,
      citations uuid[] NOT NULL, created timestamptz NOT NULL DEFAULT clock_timestamp(),
      PRIMARY KEY(org_id,id),
      FOREIGN KEY(org_id,conversation_id) REFERENCES conversations ON DELETE CASCADE
    );
    CREATE INDEX transcript ON turns(org_id,conversation_id,created);
    CREATE TABLE dependencies (
      org_id uuid, turn_id uuid, document_id uuid, version integer,
      PRIMARY KEY(org_id,turn_id,document_id,version),
      FOREIGN KEY(org_id,turn_id) REFERENCES turns ON DELETE CASCADE,
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE INDEX dependent_turns ON dependencies(org_id,document_id,version);
    CREATE TABLE file_purges (storage uuid PRIMARY KEY, created timestamptz NOT NULL DEFAULT now());
    CREATE FUNCTION forget_version() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      DELETE FROM turns t USING dependencies d
        WHERE (d.org_id,d.document_id,d.version)=(OLD.org_id,OLD.document_id,OLD.number)
          AND (t.org_id,t.id)=(d.org_id,d.turn_id);
      INSERT INTO file_purges(storage) VALUES(OLD.storage);
      RETURN OLD;
    END $$;
    CREATE TRIGGER purge_version BEFORE DELETE ON versions
      FOR EACH ROW EXECUTE FUNCTION forget_version();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE dependencies,turns,conversations,passages,documents,versions,
      embedding_choice,file_purges;
    DROP FUNCTION forget_version();
    """)
