"""Allow Keynote presentations after all readers have been upgraded."""

from alembic import op

revision = "0054"
down_revision = "0053"

FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt'"


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'key'));
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format='key')
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND lower(path) LIKE '%.key')
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.key')
          THEN RAISE EXCEPTION 'Keep 0054 while Keynote presentations remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
