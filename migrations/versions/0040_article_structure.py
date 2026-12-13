"""Store the ordered block map with each draft and immutable article edition."""

from alembic import op

revision = "0040"
down_revision = "0039"


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION valid_article_layout(layout jsonb) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
      SELECT coalesce(
        jsonb_typeof(layout)='object' AND layout->'schema_version'='1'::jsonb AND
        jsonb_typeof(layout->'blocks')='array' AND
        jsonb_array_length(layout->'blocks')<=2400 AND
        layout->>'checksum' ~ '^[0-9a-f]{64}$',false)
    $$;
    ALTER TABLE article_drafts ADD COLUMN article_layout jsonb CHECK(valid_article_layout(article_layout));
    ALTER TABLE versions ADD COLUMN article_layout jsonb
      CHECK (article_layout IS NULL OR (format='md' AND valid_article_layout(article_layout)));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM article_drafts WHERE article_layout IS NOT NULL)
        OR EXISTS(SELECT FROM versions WHERE article_layout IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove article block identities. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE article_drafts DROP COLUMN article_layout;
    ALTER TABLE versions DROP COLUMN article_layout;
    DROP FUNCTION valid_article_layout(jsonb);
    """)
