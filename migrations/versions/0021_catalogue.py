"""Declared document language and publication filters."""

from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documents ADD COLUMN language text
        CHECK (language ~ '^[a-z]{2,3}(-[A-Z]{2})?$');
    CREATE INDEX document_language ON documents(org_id,language)
        WHERE language IS NOT NULL;
    CREATE INDEX version_author ON versions(org_id,author,document_id,number);
    CREATE INDEX version_created ON versions(org_id,created DESC,document_id);
    CREATE TRIGGER invalidate_language BEFORE UPDATE OF language ON documents
        FOR EACH ROW EXECUTE FUNCTION revise_policy();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM documents WHERE language IS NOT NULL) THEN
        RAISE EXCEPTION 'Restore a snapshot to preserve language declarations';
      END IF;
    END $$;
    DROP TRIGGER invalidate_language ON documents;
    DROP INDEX version_created,version_author,document_language;
    ALTER TABLE documents DROP COLUMN language;
    """)
