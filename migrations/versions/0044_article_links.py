"""Give each document an opaque, organization-scoped navigation reference."""

from alembic import op

revision = "0044"
down_revision = "0043"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documents ADD COLUMN link_ref uuid NOT NULL DEFAULT gen_random_uuid(),
      ADD CONSTRAINT article_link_reference UNIQUE(org_id,link_ref),
      ADD CONSTRAINT separate_reference CHECK(link_ref<>id);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM documents WHERE article)
         OR EXISTS(SELECT FROM article_drafts WHERE markdown LIKE '%](internal/%') THEN
          RAISE EXCEPTION 'Cannot remove document link references. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE documents DROP COLUMN link_ref;
    """)
