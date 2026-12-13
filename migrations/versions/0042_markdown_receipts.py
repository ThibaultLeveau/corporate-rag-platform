"""Keep standalone Markdown creation receipts scoped to that operation."""

from alembic import op

revision = "0042"
down_revision = "0041"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE draft_creations
        DROP CONSTRAINT draft_creations_operation_check,
        ADD CONSTRAINT draft_creations_operation_check CHECK(operation IN ('create','copy','markdown'));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM draft_creations WHERE operation='markdown') THEN
        RAISE EXCEPTION 'Cannot remove Markdown import receipts. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE draft_creations
        DROP CONSTRAINT draft_creations_operation_check,
        ADD CONSTRAINT draft_creations_operation_check CHECK(operation IN ('create','copy'));
    """)
