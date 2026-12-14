"""Preserve review and receipt invariants when new visual formats are introduced."""

from alembic import op

INITIAL = "'pdf','png','jpg','jpeg','tif','tiff','bmp','webp'"
CAMERA = INITIAL + ",'gif','heic','heif'"


def restrict_to(formats: str) -> None:
    # Each migration passes a frozen SQL literal. Never derive historical
    # constraints from the application's current registry.
    op.execute(f"""
        ALTER TABLE versions
          DROP CONSTRAINT copy_receipt,
          DROP CONSTRAINT review_copy,
          ADD CONSTRAINT copy_receipt CHECK (
             num_nonnulls(review_copy_id,copy_actor,copy_request,copy_audience)=0
             OR (num_nonnulls(review_copy_id,copy_actor,copy_request,copy_audience)=4
                 AND restored_from IS NOT NULL AND restored_from=number-1
                 AND format IN ({formats}))),
          ADD CONSTRAINT review_copy CHECK(
            (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND state<>'ready'
              AND (jsonb_array_length(working_copy) BETWEEN 1 AND 1200
                   OR (working_copy='[]' AND reviewer IS NULL AND revision>0
                    AND format IN ({formats})
                    AND (pending IS NOT NULL OR disk_original)))))
            AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL
                 AND (pending IS NOT NULL OR disk_original))));
    """)
