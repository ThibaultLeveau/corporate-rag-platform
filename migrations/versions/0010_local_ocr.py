"""Preserve local OCR, human review and normalized page coordinates."""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE organizations ADD COLUMN capture_settings jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(capture_settings)='object');
    ALTER TABLE versions DROP CONSTRAINT versions_format_check,
      ADD CONSTRAINT versions_format_check CHECK(format IN ('pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp')),
      DROP CONSTRAINT versions_state_check,
      ADD CONSTRAINT versions_state_check CHECK(state IN ('pending','indexing','review','ready','failed')),
      ADD COLUMN working_copy jsonb,
      ADD COLUMN revision integer NOT NULL DEFAULT 0 CHECK(revision>=0),
      ADD COLUMN reviewer uuid,
      ADD COLUMN ocr_count integer CHECK(ocr_count>=0),
      ADD COLUMN corrected_count integer CHECK(corrected_count>=0 AND corrected_count<=ocr_count),
      ADD CONSTRAINT review_membership FOREIGN KEY (org_id,reviewer) REFERENCES memberships,
      ADD CONSTRAINT review_copy CHECK(
        (working_copy IS NULL OR (jsonb_typeof(working_copy)='array' AND jsonb_array_length(working_copy) BETWEEN 1 AND 1200 AND state<>'ready'))
        AND (state<>'review' OR (working_copy IS NOT NULL AND reviewer IS NULL AND pending IS NOT NULL)));
    ALTER TABLE passages DROP CONSTRAINT passages_location_check,
      ADD CONSTRAINT passages_location_check CHECK (
          location IS NULL OR (jsonb_typeof(location)='object' AND
          coalesce(location->>'kind','') IN ('cell','slide','lines','region')
          AND (location->>'kind'<>'region' OR page IS NOT NULL)));
    CREATE INDEX awaiting_review ON versions(org_id,document_id) WHERE state='review';
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE working_copy IS NOT NULL OR reviewer IS NOT NULL OR format IN ('png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp'))
        OR EXISTS(SELECT FROM passages WHERE location->>'kind'='region')
        OR EXISTS(SELECT FROM organizations WHERE capture_settings<>'{}'::jsonb) THEN
          RAISE EXCEPTION 'Restore a backup to preserve OCR reviews';
      END IF;
    END $$;
    DROP INDEX awaiting_review;
    ALTER TABLE passages DROP CONSTRAINT passages_location_check,
      ADD CONSTRAINT passages_location_check CHECK (location IS NULL OR
      (jsonb_typeof(location)='object' AND location ? 'kind' AND location->>'kind' IN ('cell','slide','lines')));
    ALTER TABLE versions DROP CONSTRAINT review_membership,DROP CONSTRAINT review_copy,
      DROP COLUMN reviewer,DROP COLUMN revision,DROP COLUMN working_copy,
      DROP COLUMN ocr_count,DROP COLUMN corrected_count,
      DROP CONSTRAINT versions_format_check,
      ADD CONSTRAINT versions_format_check CHECK(format IN ('pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc')),
      DROP CONSTRAINT versions_state_check,
      ADD CONSTRAINT versions_state_check CHECK(state IN ('pending','indexing','ready','failed'));
    ALTER TABLE organizations DROP COLUMN capture_settings;
    """)
