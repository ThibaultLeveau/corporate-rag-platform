"""Persist the successful cutover without inventing timestamps for old editions."""

from alembic import op

revision = "0089"
down_revision = "0088"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE publication_records (
            org_id uuid,
            document_id uuid,
            version integer,
            activated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            publisher uuid NOT NULL,
            audience text NOT NULL CHECK (audience='o' OR audience ~ '^[tb][0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'),
            PRIMARY KEY(org_id,document_id,version),
            FOREIGN KEY(org_id,document_id,version)
                REFERENCES versions(org_id,document_id,number) ON DELETE CASCADE,
            FOREIGN KEY(org_id,publisher) REFERENCES memberships
        );
        CREATE INDEX publication_members ON publication_records(org_id,publisher);
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM publication_records) THEN
            RAISE EXCEPTION 'Restore the paired backup before dropping publication records';
          END IF;
        END $$;
        DROP TABLE publication_records;
    """)
