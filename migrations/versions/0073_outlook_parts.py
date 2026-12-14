"""Withdraw earlier Outlook selections until the original has passed the isolated reader."""

from alembic import op
from sqlalchemy import Connection

from migrations import markup_previews

revision = "0073"
down_revision = "0072"


def recheck(db: Connection) -> None:
    # Previous readings cannot establish which storage supplied a passage.
    markup_previews.recheck(db, ["msg"], lambda _: True)


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format='msg')
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged')
            AND lower(path) LIKE '%.msg')
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.msg')
          THEN RAISE EXCEPTION 'Keep 0073 while MSG files remain';
          END IF;
        END $$;
    """)
