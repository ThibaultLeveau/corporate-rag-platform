"""Preserve alphabetic underscore references alongside numeric technical IDs."""

from alembic import op

revision = "0091"
down_revision = "0090"


def refresh(condition: str) -> None:
    # Replacing an immutable function alone would leave the stored columns
    # stale for previous publications. Recompute both in this transaction.
    op.execute(f"""
        CREATE OR REPLACE FUNCTION technical_ids(value text) RETURNS text[]
        LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
          SELECT ARRAY(SELECT DISTINCT m[1] FROM
            regexp_matches(lower(value), '[[:alnum:]]+(?:[._/-][[:alnum:]]+)*','g') AS m
            WHERE length(m[1])>=4 AND ({condition}) ORDER BY 1)
        $$;
        ALTER TABLE documents ALTER COLUMN title_ids SET EXPRESSION AS (technical_ids(title));
        ALTER TABLE passages ALTER COLUMN identifiers SET EXPRESSION AS
            (technical_ids(body || ' ' || coalesce(section,'')));
    """)


NUMERIC = "m[1] ~ '[0-9]' AND m[1] ~ '[[:alpha:]]'"


def upgrade() -> None:
    refresh(NUMERIC + """ OR m[1] COLLATE "C" ~ '^[a-z]+(_[a-z]+)+$'""")


def downgrade() -> None:
    refresh(NUMERIC)
