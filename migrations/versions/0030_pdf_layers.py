"""Distinguish an absent text layer from one rejected by visual checks."""

from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade() -> None:
    op.execute("""
      ALTER TABLE pdf_pages ADD COLUMN layer_warning text CHECK(layer_warning IN ('hidden','incoherent'));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM pdf_pages WHERE layer_warning IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot discard PDF layer warnings. Restore the earlier snapshot.';
      END IF;
    END $$;
    ALTER TABLE pdf_pages DROP COLUMN layer_warning;
    """)
