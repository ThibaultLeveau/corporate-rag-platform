"""Allow an unapproved comparison with no initial transcription."""

from alembic import op

revision = "0037"
down_revision = "0036"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE versions DROP CONSTRAINT review_copy,
      ADD CONSTRAINT review_copy CHECK(
        (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND state<>'ready'
          AND (jsonb_array_length(working_copy) BETWEEN 1 AND 1200
               OR (working_copy='[]' AND reviewer IS NULL AND revision>0
                AND format IN ('pdf','png','jpg','jpeg','tif','tiff','bmp','webp')
                AND (pending IS NOT NULL OR disk_original)))))
        AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL AND (pending IS NOT NULL OR disk_original))));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE working_copy='[]') THEN
          RAISE EXCEPTION 'Cannot remove unread reviews. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE versions DROP CONSTRAINT review_copy,
      ADD CONSTRAINT review_copy CHECK(
        (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND jsonb_array_length(working_copy) BETWEEN 1 AND 1200 AND state<>'ready'))
        AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL AND (pending IS NOT NULL OR disk_original))));
    """)
