"""Allow long AsciiDoc names and withdraw uncertain historical markup."""

import re

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0066"
down_revision = "0065"
FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt','key','gif','heic','heif','doc','pages','svg','drawio','vsdx','tex','latex'"


def suspect(data: bytes) -> bool:
    # Plain text or uncomplicated headings may retain their original
    # references. Leave markup interpretation to the isolated worker.
    try:
        text = decode(data)
    except ValueError:
        return True
    return bool(re.search(r"(?m)^[ \t]*(?:\.\.|[/=:]|\[)|//|::|[<>|\x60\[\]{}]", text))


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, ["rst", "adoc"], suspect)


def upgrade() -> None:
    recheck(op.get_bind())
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'asciidoc'));
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('rst','adoc','asciidoc'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE ANY(ARRAY['%.rst','%.adoc','%.asciidoc']))
          OR EXISTS (SELECT FROM article_attachments
            WHERE lower(filename) LIKE ANY(ARRAY['%.rst','%.adoc','%.asciidoc']))
          THEN RAISE EXCEPTION 'Keep 0066 while AsciiDoc or reStructuredText files remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
