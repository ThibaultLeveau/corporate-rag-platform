"""Support structured sources without rewriting existing citations."""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions DROP CONSTRAINT versions_format_check,
      ADD CONSTRAINT versions_format_check CHECK (format IN ('pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc'));
    ALTER TABLE passages ADD COLUMN location jsonb
      CHECK (location IS NULL OR (jsonb_typeof(location)='object'
      AND location ? 'kind' AND location->>'kind' IN ('cell','slide','lines')));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE format NOT IN ('pdf','txt','md','docx'))
        OR EXISTS(SELECT FROM passages WHERE location IS NOT NULL) THEN
          RAISE EXCEPTION 'Restore a backup to preserve structured sources';
      END IF;
    END $$;
    ALTER TABLE passages DROP COLUMN location;
    ALTER TABLE versions DROP CONSTRAINT versions_format_check,
        ADD CONSTRAINT versions_format_check CHECK(format IN ('pdf','txt','md','docx'));
    """)
