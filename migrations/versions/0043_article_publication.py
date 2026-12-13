"""Preserve article publication keys after the private draft is consumed."""

from alembic import op

revision = "0043"
down_revision = "0042"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions
      ADD COLUMN submitted_draft uuid,
      ADD COLUMN submitted_revision integer,
      ADD COLUMN submitted_audience text,
      ADD CONSTRAINT article_submission CHECK (
        num_nonnulls(submitted_draft,submitted_revision,submitted_audience)=0
        OR (num_nonnulls(submitted_draft,submitted_revision,submitted_audience)=3
          AND submitted_revision>0 AND format='md')
      );
    CREATE TABLE article_publications (
      org_id uuid, user_id uuid, request_id uuid, document_id uuid, version integer,
      PRIMARY KEY(org_id,user_id,request_id),
      UNIQUE(org_id,document_id,version),
      CHECK ((document_id IS NULL)=(version IS NULL)),
      FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
      FOREIGN KEY(org_id,document_id,version) REFERENCES versions
        ON DELETE SET NULL (document_id,version)
    );
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM article_publications)
         OR EXISTS(SELECT FROM versions WHERE submitted_draft IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove article publication receipts. Restore a paired backup.';
      END IF;
    END $$;
    DROP TABLE article_publications;
    ALTER TABLE versions DROP CONSTRAINT article_submission,
      DROP COLUMN submitted_draft, DROP COLUMN submitted_revision, DROP COLUMN submitted_audience;
    """)
