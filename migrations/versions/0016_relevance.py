"""Accent-insensitive lexical search over the current title, section and passage."""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION search_fold(value text) RETURNS text LANGUAGE sql
      IMMUTABLE STRICT PARALLEL SAFE AS $$
      SELECT replace(replace(translate(lower(normalize(value, NFC)),
         'àáâäãåçèéêëìíîïñòóôöõùúûüýÿ','aaaaaaceeeeiiiinooooouuuuyy'),'œ','oe'),'æ','ae')
    $$;

    ALTER TABLE documents
      ADD COLUMN title_words tsvector GENERATED ALWAYS AS
        (to_tsvector('simple',search_fold(title))) STORED,
      ADD COLUMN title_ids text[] GENERATED ALWAYS AS (technical_ids(title)) STORED;

    ALTER TABLE passages
      ALTER COLUMN words SET EXPRESSION AS (
        to_tsvector('simple',search_fold(body)) ||
        setweight(to_tsvector('simple',search_fold(coalesce(section,''))),'C')
      ),
      ALTER COLUMN identifiers SET EXPRESSION AS
        (technical_ids(body || ' ' || coalesce(section,'')));

    CREATE TRIGGER recheck_title AFTER UPDATE OF title ON documents
      FOR EACH ROW WHEN (NEW.published IS NOT NULL AND NEW.title IS DISTINCT FROM OLD.title)
      EXECUTE FUNCTION check_publication();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TRIGGER recheck_title ON documents;
    ALTER TABLE passages
      ALTER COLUMN words SET EXPRESSION AS (to_tsvector('simple',body)),
      ALTER COLUMN identifiers SET EXPRESSION AS (technical_ids(body));
    ALTER TABLE documents DROP COLUMN title_words, DROP COLUMN title_ids;
    DROP FUNCTION search_fold(text);
    """)
