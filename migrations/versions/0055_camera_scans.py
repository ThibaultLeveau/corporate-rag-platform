"""Allow GIF or HEIF images after all readers have been upgraded."""

from alembic import op

from migrations import visual_reviews

revision = "0055"
down_revision = "0054"

FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt','key'"


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'gif','heic','heif'));
    """)
    visual_reviews.restrict_to(visual_reviews.CAMERA)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('gif','heic','heif'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND lower(path) ~ '[.](gif|heic|heif)$')
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) ~ '[.](gif|heic|heif)$')
          THEN RAISE EXCEPTION 'Keep 0055 while GIF or HEIF images remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
    visual_reviews.restrict_to(visual_reviews.INITIAL)
