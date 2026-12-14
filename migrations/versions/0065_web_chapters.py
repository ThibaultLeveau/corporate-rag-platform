"""Recheck markup previews made before visibility checks and chapter isolation."""

import re

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0065"
down_revision = "0064"

BARE = re.compile(
    r"</?(?:html|body|section|article|div|h[1-6]|p|strong|em|b|i|br|span|ol|ul|li|pre|code|blockquote)\s*/?>"
    r"|<!doctype\s+html\s*>",
    re.ASCII | re.IGNORECASE,
)


def suspect(data: bytes) -> bool:
    # Preserve simple attribute-free static HTML. Anything more complicated
    # requires the sandbox. Never unpack EPUB or parse CSS in a migration.
    try:
        raw = decode(data)
    except ValueError:
        return True
    return "<" not in raw or "<" in BARE.sub("", raw)


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, ["html", "htm"], suspect)
    markup_previews.recheck(db, ["xhtml", "epub"], lambda _: True)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('html','htm','xhtml','epub'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE ANY(ARRAY['%.html','%.htm','%.xhtml','%.epub']))
          OR EXISTS (SELECT FROM article_attachments
            WHERE lower(filename) LIKE ANY(ARRAY['%.html','%.htm','%.xhtml','%.epub']))
          THEN RAISE EXCEPTION 'Keep 0065 while HTML, XHTML or EPUB imports remain';
          END IF;
        END $$;
    """)
