"""Preserve private DITA addressing independently of an import receipt."""

from alembic import op

revision = "0071"
down_revision = "0070"


def upgrade() -> None:
    # Batch and position are immutable provenance. A user can erase the
    # receipt or move a document without touching a published version.
    op.execute("""
    CREATE TABLE dita_files (
        org_id uuid, document_id uuid, version integer,
        batch_id uuid NOT NULL, position integer NOT NULL CHECK(position BETWEEN 1 AND 500),
        members integer[] NOT NULL CHECK(cardinality(members) BETWEEN 1 AND 500
            AND position=ANY(members) AND array_position(members,NULL) IS NULL),
        address text[] NOT NULL CHECK(cardinality(address) BETWEEN 2 AND 14
            AND array_position(address,NULL) IS NULL),
        links jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(links)='object'),
        definitions jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(definitions)='object'),
        PRIMARY KEY(org_id,document_id,version),
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions ON DELETE CASCADE,
        UNIQUE(org_id,batch_id,position)
    )
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM dita_files)
          THEN RAISE EXCEPTION 'Keep 0071 while DITA references remain';
          END IF;
        END $$;
        DROP TABLE dita_files;
    """)
