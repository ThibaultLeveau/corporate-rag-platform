"""Resume verified page reads privately and keep the coverage report."""

from alembic import op

revision = "0029"
down_revision = "0028"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE pdf_pages (
        org_id uuid, document_id uuid, version integer, number integer,
        total integer NOT NULL CHECK(total BETWEEN 1 AND 300 AND number BETWEEN 1 AND total),
        status text NOT NULL CHECK(status IN ('native','mixed','ocr','blank','disabled','unreadable','failed')),
        scanned boolean NOT NULL,
        languages text CHECK(languages IN ('fr','en','fr+en')),
        passages integer NOT NULL CHECK(passages BETWEEN 0 AND 1200),
        characters integer NOT NULL CHECK(characters BETWEEN 0 AND 160000),
        confidence_min smallint CHECK(confidence_min BETWEEN 0 AND 100),
        low_confidence boolean NOT NULL,
        elapsed_ms bigint NOT NULL CHECK(elapsed_ms>=0),
        reused boolean NOT NULL DEFAULT false,
        profile bytea NOT NULL CHECK(octet_length(profile)=32),
        checksum bytea CHECK(octet_length(checksum)=32),
        payload bytea CHECK(octet_length(payload) BETWEEN 1 AND 4194304),
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        CHECK((payload IS NULL)=(checksum IS NULL)),
        CHECK(scanned=(languages IS NOT NULL)),
        PRIMARY KEY(org_id,document_id,version,number),
        FOREIGN KEY(org_id,document_id,version) REFERENCES versions(org_id,document_id,number) ON DELETE CASCADE
    );
    CREATE INDEX pdf_page_expiry ON pdf_pages(created) WHERE payload IS NOT NULL;
    CREATE FUNCTION clear_pdf_payloads() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE pdf_pages SET payload=NULL,checksum=NULL
         WHERE org_id=NEW.org_id AND document_id=NEW.document_id AND version=NEW.number AND payload IS NOT NULL
           AND (NEW.error NOT IN ('ocr_disabled','ocr_failed','ocr_missing') OR NEW.error IS NULL
             OR status IN ('disabled','unreadable','failed'));
        RETURN NEW;
    END $$;
    CREATE TRIGGER retire_pdf_payloads AFTER UPDATE OF state ON versions FOR EACH ROW
        WHEN (NEW.state IN ('review','ready') OR NEW.error IN
        ('forbidden','not_found','superseded','content_expired','integrity_failed','import_cancelled',
         'ocr_disabled','ocr_failed','ocr_missing','parser_limit','invalid_file','encrypted','no_text'))
        EXECUTE FUNCTION clear_pdf_payloads();
    """)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM pdf_pages) THEN
          RAISE EXCEPTION 'Cannot discard PDF page reports. Restore the earlier snapshot.';
      END IF;
    END $$;
    DROP TRIGGER retire_pdf_payloads ON versions;
    DROP FUNCTION clear_pdf_payloads;
    DROP TABLE pdf_pages;
    """)
