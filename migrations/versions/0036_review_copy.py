"""Mark an append-only transcription review and retain its actor-scoped receipt."""

from alembic import op

revision = "0036"
down_revision = "0035"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions
      ADD COLUMN review_copy_id uuid,
      ADD COLUMN copy_actor uuid,
      ADD COLUMN copy_request uuid,
      ADD COLUMN copy_audience text,
      ADD CONSTRAINT copy_receipt CHECK (
         num_nonnulls(review_copy_id,copy_actor,copy_request,copy_audience)=0
         OR (num_nonnulls(review_copy_id,copy_actor,copy_request,copy_audience)=4
             AND restored_from IS NOT NULL AND restored_from=number-1
             AND format IN ('pdf','png','jpg','jpeg','tif','tiff','bmp','webp'))),
      ADD FOREIGN KEY (org_id,copy_actor) REFERENCES memberships;
    CREATE UNIQUE INDEX transcription_receipts ON versions(org_id,copy_actor,copy_request)
      WHERE copy_request IS NOT NULL;
    CREATE UNIQUE INDEX transcription_jobs ON versions(org_id,review_copy_id)
      WHERE review_copy_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE review_copy_id IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot remove transcription reviews. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE versions DROP COLUMN review_copy_id, DROP COLUMN copy_actor,
        DROP COLUMN copy_request, DROP COLUMN copy_audience;
    """)
