"""Preserve private transcription copies for Office files with a page report."""

from alembic import op

from migrations import visual_reviews

revision = "0055a"
down_revision = "0055"

# This only allows a receipt. versions_format_check still limits file formats.
# The service additionally requires an enabled visual reader and page evidence.
OFFICE = "'pptx','odp','ppt','key','docx','odt','rtf','doc','pages'"


def upgrade() -> None:
    visual_reviews.restrict_to(visual_reviews.CAMERA + "," + OFFICE)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ({OFFICE})
            AND (review_copy_id IS NOT NULL OR working_copy='[]'))
          THEN RAISE EXCEPTION 'Keep 0055a while Office review copies remain';
          END IF;
        END $$;
    """)
    visual_reviews.restrict_to(visual_reviews.CAMERA)
