"""Keep a scoped creation key after discarding all private text and its digest."""

from alembic import op

revision = "0038"
down_revision = "0037"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE article_drafts
        ADD COLUMN creation_hash bytea CHECK(octet_length(creation_hash)=32),
        ADD CONSTRAINT draft_creator UNIQUE(org_id,user_id,id);
    CREATE TABLE draft_creations (
        org_id uuid, user_id uuid, request_id uuid, draft_id uuid,
        PRIMARY KEY(org_id,user_id,request_id),
        UNIQUE(org_id,user_id,draft_id),
        FOREIGN KEY(org_id,user_id) REFERENCES memberships ON DELETE CASCADE,
        FOREIGN KEY(org_id,user_id,draft_id) REFERENCES article_drafts(org_id,user_id,id)
            ON DELETE SET NULL (draft_id)
    );
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM draft_creations) THEN
          RAISE EXCEPTION 'Cannot remove draft creation receipts. Restore a paired backup.';
      END IF;
    END $$;
    DROP TABLE draft_creations;
    ALTER TABLE article_drafts DROP COLUMN creation_hash, DROP CONSTRAINT draft_creator;
    """)
