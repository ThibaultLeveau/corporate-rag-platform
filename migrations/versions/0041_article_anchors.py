"""Store the article-block position in the same edition as its passage."""

from alembic import op

revision = "0041"
down_revision = "0040"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE passages ADD COLUMN article_index smallint,
        ADD CONSTRAINT article_position CHECK (
            article_index IS NULL OR (article_index BETWEEN 0 AND 2399 AND block_id IS NOT NULL));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM passages WHERE article_index IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove article citation targets. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE passages DROP COLUMN article_index;
    """)
