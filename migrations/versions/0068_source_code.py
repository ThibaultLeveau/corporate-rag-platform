"""Withdraw uncertain legacy code excerpts before switching to static grammars."""

import re

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0068"
down_revision = "0067"

FORMATS = [
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "sql",
    "java",
    "sh",
    "css",
    "go",
    "rs",
    "c",
    "cpp",
    "h",
    "cs",
    "php",
    "rb",
]


def suspect(data: bytes) -> bool:
    # Do not parse a project in the migration. Even an apparent marker
    # inside a string calls for an isolated re-read of the original.
    try:
        text = decode(data, preserve=True)
    except ValueError:
        return True
    return bool(
        re.search(
            r"//|/\*|#|--|<!--|=begin|__END__|\\|[\x80-\x9f\u00ad\u061c\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]",
            text,
        )
    )


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, FORMATS, suspect)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('py','js','ts','tsx','jsx','sql','java','sh','css','go','rs','c','cpp','h','cs','php','rb'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE ANY(ARRAY['%.py','%.js','%.ts','%.tsx','%.jsx','%.sql','%.java','%.sh','%.css','%.go','%.rs','%.c','%.cpp','%.h','%.cs','%.php','%.rb']))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename)
            LIKE ANY(ARRAY['%.py','%.js','%.ts','%.tsx','%.jsx','%.sql','%.java','%.sh','%.css','%.go','%.rs','%.c','%.cpp','%.h','%.cs','%.php','%.rb']))
          THEN RAISE EXCEPTION 'Keep 0068 while source code files remain';
          END IF;
        END $$;
    """)
