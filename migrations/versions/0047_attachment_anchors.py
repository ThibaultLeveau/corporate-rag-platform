"""Identify the precise passage of a versioned article attachment."""

from alembic import op

revision = "0047"
down_revision = "0046"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE passages ADD COLUMN attachment_id uuid,
        ADD COLUMN attachment_position smallint,
        ADD CONSTRAINT article_attachment_origin CHECK(
            (attachment_id IS NULL)=(attachment_position IS NULL)
            AND (attachment_id IS NULL OR (block_id IS NOT NULL AND article_index IS NULL AND attachment_position BETWEEN 1 AND 1200))),
        ADD CONSTRAINT article_attachment_parent FOREIGN KEY(org_id,document_id,version,attachment_id)
            REFERENCES article_attachments(org_id,document_id,version,id);
    CREATE UNIQUE INDEX attachment_positions ON passages(org_id,document_id,version,attachment_id,attachment_position)
      WHERE attachment_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM passages WHERE attachment_id IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove attachment anchors. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE passages DROP COLUMN attachment_id, DROP COLUMN attachment_position;
    """)
