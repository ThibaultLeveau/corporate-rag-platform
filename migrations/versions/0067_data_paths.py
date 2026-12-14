"""Prevent old raw settings and ambiguous JSON keys from reaching readers."""

import re

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0067"
down_revision = "0066"


def suspect(data: bytes) -> bool:
    # Formerly JSON syntax was checked, but repeating a member was allowed.
    # Preserve simple JSON readings when keys are unescaped and unique
    # across the file. Do not execute a new parser in the migration.
    try:
        text = decode(data)
    except ValueError:
        return True
    if "\\" in text or any(word in text for word in ("NaN", "Infinity")):
        return True
    names = re.findall(r'"([^"]*)"\s*:', text)
    return len(set(names)) != len(names)


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, ["json", "jsonl"], suspect)
    # Legacy YAML was unrestricted text. The other two readers also
    # exposed comments. Revalidate those originals in isolated workers.
    markup_previews.recheck(db, ["yaml", "yml", "toml", "ini"], lambda _: True)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('json','jsonl','yaml','yml','toml','ini'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE ANY(ARRAY['%.json','%.jsonl','%.yaml','%.yml','%.toml','%.ini']))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename)
            LIKE ANY(ARRAY['%.json','%.jsonl','%.yaml','%.yml','%.toml','%.ini']))
          THEN RAISE EXCEPTION 'Keep 0067 while structured data remain';
          END IF;
        END $$;
    """)
