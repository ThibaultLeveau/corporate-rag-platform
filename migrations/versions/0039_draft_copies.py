"""Separate draft creation and copy receipts, retaining the original key scope."""

from alembic import op

revision = "0039"
down_revision = "0038"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE draft_creations
        DROP CONSTRAINT draft_creations_pkey,
        ADD COLUMN operation text NOT NULL DEFAULT 'create' CHECK(operation IN ('create','copy')),
        ADD PRIMARY KEY(org_id,user_id,operation,request_id);
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM draft_creations WHERE operation='copy') THEN
        RAISE EXCEPTION 'Cannot remove draft copy receipts. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE draft_creations
        DROP CONSTRAINT draft_creations_pkey,
        DROP COLUMN operation,
        ADD PRIMARY KEY(org_id,user_id,request_id);
    """)
