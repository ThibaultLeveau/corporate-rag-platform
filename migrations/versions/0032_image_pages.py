"""Keep the existing PDF reports and allow the same lifecycle for image frames."""

from alembic import op

revision = "0032"
down_revision = "0031"


def rename(*, forward: bool) -> None:
    old, new = ("pdf", "extraction") if forward else ("extraction", "pdf")
    op.execute(f"""
        ALTER TABLE {old}_pages RENAME TO {new}_pages;
        ALTER INDEX {old}_page_expiry RENAME TO {new}_page_expiry;
        ALTER TRIGGER retire_{old}_payloads ON versions RENAME TO retire_{new}_payloads;
        ALTER FUNCTION clear_{old}_payloads() RENAME TO clear_{new}_payloads;
        CREATE OR REPLACE FUNCTION clear_{new}_payloads() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE {new}_pages SET payload=NULL,checksum=NULL
             WHERE org_id=NEW.org_id AND document_id=NEW.document_id AND version=NEW.number AND payload IS NOT NULL
               AND (NEW.error NOT IN ('ocr_disabled','ocr_failed','ocr_missing') OR NEW.error IS NULL
                 OR status IN ('disabled','unreadable','failed'));
            RETURN NEW;
        END $$;
    """)


def upgrade() -> None:
    rename(forward=True)
    op.execute("""ALTER TABLE extraction_pages ADD COLUMN reading_rotation double precision
        CHECK (reading_rotation IS NULL OR (reading_rotation BETWEEN -360 AND 360 AND scanned))""")


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM extraction_pages p JOIN versions v ON
        (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
        WHERE v.format<>'pdf' OR p.reading_rotation IS NOT NULL) THEN
          RAISE EXCEPTION 'Cannot hide image page reports. Restore a paired backup.';
      END IF;
    END $$;
    """)
    op.execute("ALTER TABLE extraction_pages DROP COLUMN reading_rotation")
    rename(forward=False)
