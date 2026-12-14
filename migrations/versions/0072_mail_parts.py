"""Withdraw earlier MIME selections until the original has passed the isolated reader."""

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews

revision = "0072"
down_revision = "0071"


def recheck(db: Connection) -> None:
    # Old previews have no MIME part identity. A text match cannot prove which
    # alternative, related resource or attachment actually supplied the passage.
    markup_previews.recheck(db, ["eml"], lambda _: True)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format='eml')
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE '%.eml')
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.eml')
          THEN RAISE EXCEPTION 'Keep 0072 while EML files remain';
          END IF;
        END $$;
    """)
