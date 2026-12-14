"""Withdraw unverifiable RTF text and recheck draft attachments."""

from alembic import op
from sqlalchemy import Connection

from migrations import visible_documents

revision = "0057"
down_revision = "0056"


def recheck(db: Connection) -> None:
    visible_documents.recheck(db, ["rtf"])


def upgrade() -> None:
    recheck(op.get_bind())


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE format='rtf')
      OR EXISTS(SELECT FROM article_attachments WHERE lower(filename) LIKE '%.rtf')
      OR EXISTS(SELECT FROM import_items WHERE state IN ('waiting','staged') AND lower(path) LIKE '%.rtf')
      THEN RAISE EXCEPTION 'Cannot downgrade with RTF data. Restore a paired backup offline.';
      END IF;
    END $$;""")
