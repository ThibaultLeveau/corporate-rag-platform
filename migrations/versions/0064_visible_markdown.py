"""Withdraw legacy Markdown imports with potential non-visible text."""

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode

revision = "0064"
down_revision = "0063"


def suspect(data: bytes) -> bool:
    # Be conservative even inside code. Keep the migration independent of
    # Markdown syntax parsing and never evaluate an untrusted source here.
    try:
        text = decode(data)
    except ValueError:
        return True
    return (
        text.lstrip().startswith(("---", "+++"))
        or any(token in text for token in ("<", "[", "]", "~~"))
        or "data:image/" in text.lower()
    )


def recheck(db: Connection) -> None:
    markup_previews.recheck(db, ["md"], suspect)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions v JOIN documents d
            ON (d.org_id,d.id)=(v.org_id,v.document_id) WHERE v.format='md' AND NOT d.article)
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND lower(path) LIKE '%.md')
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.md')
          THEN RAISE EXCEPTION 'Keep 0064 while Markdown imports remain';
          END IF;
        END $$;
    """)
