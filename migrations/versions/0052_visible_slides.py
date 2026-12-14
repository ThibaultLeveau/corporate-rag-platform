"""Withdraw earlier slide text before a reader can use it again."""

from alembic import op

revision = "0052"
down_revision = "0051"


# Older releases did not inspect page styles or zero-width columns. The database cannot
# distinguish an affected extract from a safe one without parsing the file.
WITHDRAW = """
    UPDATE versions v SET state='failed',lease=NULL,
      passage_count=NULL,reused_count=NULL,
      disk_original=disk_original OR state='ready',
      error=CASE WHEN v.format IN ('odp','pptx') AND v.state<>'ready'
                 THEN 'presentation_reupload' ELSE 'presentation_review' END
    WHERE (format IN ('odp','pptx') AND (state='ready' OR working_copy IS NOT NULL))
      OR (error IS DISTINCT FROM 'superseded' AND EXISTS (
        SELECT FROM article_attachments a WHERE
          (a.org_id,a.document_id,a.version)=(v.org_id,v.document_id,v.number)
          AND lower(a.filename) LIKE ANY(ARRAY['%.odp','%.pptx'])
      ));

    UPDATE documents d SET published=NULL,archived_version=NULL,updated=clock_timestamp()
      FROM versions v WHERE (v.org_id,v.document_id)=(d.org_id,d.id)
        AND v.number=coalesce(d.published,d.archived_version)
        AND v.error='presentation_review';

    -- A sealed version keeps its bytes. Unsealed draft transcripts must
    -- be checked again, even if a reviewer previously approved them.
    UPDATE article_attachments SET
      state=CASE WHEN content IS NULL THEN 'failed' ELSE 'pending' END,
      error=CASE WHEN content IS NULL THEN 'presentation_review' END,
      attempts=0,available=clock_timestamp(),lease=NULL,preview=NULL,checksum=NULL
      WHERE draft_id IS NOT NULL AND state IN ('review','ready') AND lower(filename) LIKE ANY(ARRAY['%.odp','%.pptx']);
"""


def upgrade() -> None:
    op.execute(WITHDRAW)


def downgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS(SELECT FROM versions WHERE error IN ('presentation_review','presentation_reupload') OR format IN ('odp','pptx'))
        OR EXISTS(SELECT FROM article_attachments WHERE lower(filename) LIKE '%.odp'
          OR lower(filename) LIKE '%.pptx') THEN
        RAISE EXCEPTION 'Cannot downgrade with presentation data. Restore a paired backup offline.';
      END IF;
    END $$;
    """)
