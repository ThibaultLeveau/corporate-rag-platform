"""Prevent non-published DITA nodes and unverified labels from remaining searchable."""

import re

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0070"
down_revision = "0069"


def suspect(data: bytes) -> bool:
    # Preserve simple attribute-free documents. A prefix, attribute, character
    # reference or other construct requires the isolated namespace-aware reader.
    try:
        text = decode(data, preserve=True)
    except ValueError:
        return True
    if re.search(
        r"&|[\x80-\x9f\u00ad\u061c\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]",
        text,
    ):
        return True
    return "<" in re.sub(
        r"</?(?:dita|topic|concept|title|section|p|body|task|taskbody|map|bookmap|steps|step|cmd|info)\s*/?>",
        "",
        text,
    )


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, ["dita", "ditamap"], suspect)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('dita','ditamap'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE ANY(ARRAY['%.dita','%.ditamap']))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE ANY(ARRAY['%.dita','%.ditamap']))
          THEN RAISE EXCEPTION 'Keep 0070 while DITA files remain';
          END IF;
        END $$;
    """)
