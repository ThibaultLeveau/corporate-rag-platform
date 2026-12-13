"""Replay checks for the tagged source without rebuilding its embeddings."""

from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    op.execute("""
    CREATE TRIGGER recheck_tags AFTER UPDATE OF tags ON documents
      FOR EACH ROW WHEN (NEW.published IS NOT NULL AND NEW.tags IS DISTINCT FROM OLD.tags)
      EXECUTE FUNCTION check_publication();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER recheck_tags ON documents")
