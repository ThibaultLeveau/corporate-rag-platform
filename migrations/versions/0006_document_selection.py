"""Persist the exact document set of each restricted conversation."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE conversations ADD COLUMN selected_count smallint NOT NULL DEFAULT 0
        CHECK (selected_count BETWEEN 0 AND 50);
    CREATE TABLE conversation_documents (
      org_id uuid, conversation_id uuid, document_id uuid,
      PRIMARY KEY (org_id,conversation_id,document_id),
      FOREIGN KEY (org_id,conversation_id) REFERENCES conversations ON DELETE CASCADE,
      FOREIGN KEY (org_id,document_id) REFERENCES documents
    );
    CREATE INDEX conversations_by_document ON conversation_documents(org_id,document_id);

    -- Removing a selected document must never turn a restricted chat into an unrestricted one.
    CREATE FUNCTION forget_selection() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      DELETE FROM conversations c USING conversation_documents s
        WHERE (s.org_id,s.document_id)=(OLD.org_id,OLD.id)
          AND (c.org_id,c.id)=(s.org_id,s.conversation_id);
      RETURN OLD;
    END $$;
    CREATE TRIGGER purge_selection BEFORE DELETE ON documents
      FOR EACH ROW EXECUTE FUNCTION forget_selection();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM conversations WHERE selected_count>0)
         OR EXISTS(SELECT FROM conversation_documents)
      THEN RAISE EXCEPTION 'Restore the pre-upgrade backup to preserve restricted conversations';
      END IF;
    END $$;
    DROP TRIGGER purge_selection ON documents;
    DROP FUNCTION forget_selection();
    DROP TABLE conversation_documents;
    ALTER TABLE conversations DROP COLUMN selected_count;
    """)
