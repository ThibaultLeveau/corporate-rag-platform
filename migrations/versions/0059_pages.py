"""Allow Pages files once all readers are upgraded."""

from alembic import op

revision = "0059"
down_revision = "0058"
FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt','key','gif','heic','heif','doc'"


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'pages'));
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('pages'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND (lower(path) LIKE '%.pages'))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.pages')
          THEN RAISE EXCEPTION 'Keep 0059 while Pages files remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
