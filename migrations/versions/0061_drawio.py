"""Allow Draw.io files once all readers are upgraded."""

from alembic import op
from sqlalchemy import Connection

from migrations import embedded_drawings

revision = "0061"
down_revision = "0060"
FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt','key','gif','heic','heif','doc','pages','svg'"


def recheck(db: Connection) -> None:
    embedded_drawings.recheck(db, "mxfile|mxGraphModel")


def upgrade() -> None:
    recheck(op.get_bind())
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'drawio'));
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('drawio'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND (lower(path) LIKE '%.drawio'))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.drawio')
          THEN RAISE EXCEPTION 'Keep 0061 while Draw.io files remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
