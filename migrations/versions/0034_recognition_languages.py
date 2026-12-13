"""Distinguish the requested OCR policy from retained readings."""

from alembic import op

revision = "0034"
down_revision = "0033"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE extraction_pages
        ADD COLUMN automatic_language boolean,
        ADD COLUMN recognized_languages text[] NOT NULL DEFAULT '{}',
        ADD CONSTRAINT measured_languages CHECK (
            (automatic_language IS NULL OR scanned)
            AND (automatic_language IS NOT TRUE OR languages='fr+en')
            AND cardinality(recognized_languages)<=3
            AND recognized_languages <@ ARRAY['fr','en','fr+en']
            AND (cardinality(recognized_languages)=0 OR scanned));
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM organizations WHERE capture_settings ? 'automatic_language')
        OR EXISTS(SELECT FROM extraction_pages WHERE automatic_language IS TRUE) THEN
          RAISE EXCEPTION 'Cannot conceal automatic OCR language choices. Restore a paired backup.';
      END IF;
    END $$;
    ALTER TABLE extraction_pages DROP COLUMN automatic_language,DROP COLUMN recognized_languages;
    """)
