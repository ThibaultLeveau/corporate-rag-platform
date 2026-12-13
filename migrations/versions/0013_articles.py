"""Private article drafts, isolated images and the article document type."""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documents ADD COLUMN article boolean NOT NULL DEFAULT false;
    CREATE TABLE article_drafts (
      org_id uuid, id uuid DEFAULT gen_random_uuid(), user_id uuid NOT NULL,
      title text NOT NULL CHECK(length(btrim(title)) BETWEEN 1 AND 96),
      branch_id uuid, team_id uuid, folder_id uuid, document_id uuid, base_version integer,
      revision integer NOT NULL DEFAULT 1 CHECK(revision>0), updated timestamptz NOT NULL DEFAULT now(),
      markdown text NOT NULL DEFAULT '' CHECK(length(markdown)<=120000),
      audience text GENERATED ALWAYS AS (
        CASE WHEN team_id IS NOT NULL THEN 't' || team_id::text
             WHEN branch_id IS NOT NULL THEN 'b' || branch_id::text
             ELSE 'o' END) STORED NOT NULL,
      PRIMARY KEY(org_id,id), UNIQUE(org_id,user_id,document_id),
      CHECK(num_nonnulls(branch_id,team_id)<=1),
      CHECK((document_id IS NULL)=(base_version IS NULL)),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,branch_id) REFERENCES branches ON DELETE CASCADE,
      FOREIGN KEY(org_id,team_id) REFERENCES teams ON DELETE CASCADE,
      FOREIGN KEY(org_id,folder_id,audience) REFERENCES folders(org_id,id,audience)
        DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(org_id,document_id,base_version) REFERENCES versions ON DELETE CASCADE
    );
    CREATE INDEX recent_drafts ON article_drafts(org_id,user_id,updated DESC);
    CREATE INDEX drafts_by_folder ON article_drafts(org_id,folder_id);
    CREATE INDEX drafts_by_document ON article_drafts(org_id,document_id);
    CREATE TABLE draft_images (
      org_id uuid, draft_id uuid, digest bytea CHECK(octet_length(digest)=32),
      content bytea NOT NULL CHECK(octet_length(content) BETWEEN 1 AND 2097152 AND sha256(content)=digest),
      PRIMARY KEY(org_id,draft_id,digest),
      FOREIGN KEY(org_id,draft_id) REFERENCES article_drafts ON DELETE CASCADE
    );
    -- Existing article drafts follow same-audience moves. Never carry an
    -- unpublished edition to a new audience. Unpublished new work stays
    -- private to the original author and audience if its folder disappears.
    CREATE FUNCTION move_drafts() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='documents' THEN
        IF OLD.audience IS DISTINCT FROM NEW.audience THEN
          DELETE FROM article_drafts WHERE org_id=OLD.org_id AND document_id=OLD.id;
        ELSE
          UPDATE article_drafts SET folder_id=NEW.folder_id,revision=revision+1
             WHERE org_id=OLD.org_id AND document_id=OLD.id AND folder_id IS DISTINCT FROM NEW.folder_id;
        END IF;
      ELSE
        UPDATE article_drafts SET folder_id=NULL,revision=revision+1
          WHERE org_id=OLD.org_id AND folder_id=OLD.id AND document_id IS NULL;
      END IF;
      RETURN NULL;
    END $$;
    CREATE TRIGGER move_article_drafts AFTER UPDATE OF folder_id,branch_id,team_id ON documents
      FOR EACH ROW WHEN (OLD.article) EXECUTE FUNCTION move_drafts();
    CREATE TRIGGER detach_private_drafts AFTER UPDATE OF branch_id,team_id ON folders
      FOR EACH ROW WHEN (OLD.audience IS DISTINCT FROM NEW.audience) EXECUTE FUNCTION move_drafts();
    CREATE TRIGGER keep_private_drafts AFTER DELETE ON folders FOR EACH ROW EXECUTE FUNCTION move_drafts();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM article_drafts) OR EXISTS(SELECT FROM documents WHERE article) THEN
        RAISE EXCEPTION 'Restore a backup to preserve articles and drafts';
      END IF;
    END $$;
    DROP TRIGGER keep_private_drafts ON folders;
    DROP TRIGGER detach_private_drafts ON folders;
    DROP TRIGGER move_article_drafts ON documents;
    DROP FUNCTION move_drafts();
    DROP TABLE draft_images,article_drafts;
    ALTER TABLE documents DROP COLUMN article;
    """)
