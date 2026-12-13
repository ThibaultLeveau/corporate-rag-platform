"""Require explicit review of incomplete publications and preserve page numbers."""

from alembic import op

revision = "0033"
down_revision = "0032"


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION ordered_exclusions(pages integer[]) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
      SELECT cardinality(pages)<300 AND pages=ARRAY(
         SELECT DISTINCT n FROM unnest(pages) n WHERE n BETWEEN 1 AND 300 ORDER BY n)
    $$;
    ALTER TABLE versions ADD COLUMN excluded_pages integer[] NOT NULL DEFAULT '{}',
      ADD CONSTRAINT checked_coverage CHECK (ordered_exclusions(excluded_pages)
        AND (state<>'ready' OR cardinality(excluded_pages)=0 OR reviewer IS NOT NULL));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE cardinality(excluded_pages)>0) THEN
          RAISE EXCEPTION 'Cannot conceal excluded pages. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE versions DROP COLUMN excluded_pages;
    DROP FUNCTION ordered_exclusions;
    """)
