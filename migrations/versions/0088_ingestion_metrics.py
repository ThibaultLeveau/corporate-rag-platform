"""Non-authorizing attempt identifiers, queue time and observed version high water mark."""

from alembic import op

revision = "0088"
down_revision = "0087"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions
      ADD COLUMN processing_id uuid,
      ADD COLUMN wait_ms bigint CHECK (wait_ms >= 0),
      ADD COLUMN peak_rss_bytes bigint CHECK (peak_rss_bytes > 0),
      ADD CONSTRAINT separate_attempt_id CHECK (processing_id IS DISTINCT FROM lease OR processing_id IS NULL),
      ADD CONSTRAINT complete_wait CHECK ((processing_id IS NULL) = (wait_ms IS NULL));
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE versions DROP COLUMN processing_id, DROP COLUMN wait_ms, DROP COLUMN peak_rss_bytes;
    """)
