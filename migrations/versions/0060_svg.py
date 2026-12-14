"""Allow SVG files once all readers are upgraded."""

import os
import re
from pathlib import Path

from alembic import op
from sqlalchemy import Connection, text

from service import originals
from service.blocks import INLINE_SIZE
from service.errors import Problem
from service.text_sources import decode

revision = "0060"
down_revision = "0059"
FORMATS = "'pdf', 'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp', 'md', 'txt', 'csv', 'tsv', 'html', 'htm', 'eml', 'xml', 'dita', 'ditamap', 'json', 'jsonl', 'yaml', 'yml', 'toml', 'ini', 'log', 'py', 'js', 'ts', 'tsx', 'jsx', 'sql', 'java', 'sh', 'css', 'go', 'rs', 'c', 'cpp', 'h', 'cs', 'php', 'rb', 'rst', 'adoc', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff', 'bmp', 'xls','epub','msg','rtf','xhtml','xlsb','numbers','ppt','key','gif','heic','heif','doc','pages'"


def suspect(raw: bytes) -> bool:
    # XML names are literal, including in namespace-qualified tags.
    # Do not parse XML inside the migration. False positives such as
    # comments are safe to re-read with the isolated current adapter.
    try:
        return bool(re.search(r"(?:<|:)svg(?=[\s/>])", decode(raw)))
    except ValueError:
        return True


def recheck(db: Connection) -> None:
    directory = Path(os.environ.get("FILES_DIR", "/private-files"))
    for v in db.execute(
        text("""SELECT org_id,document_id,number,state,size,storage,sha256,disk_original,pending
        FROM versions WHERE format IN ('xml','dita','ditamap') AND (state='ready' OR working_copy IS NOT NULL)""").execution_options(
            yield_per=1
        )
    ):
        try:
            if not 0 < v.size <= INLINE_SIZE:
                raise RuntimeError("Unexpected XML file size")
            if v.state == "ready" or v.disk_original:
                raw = originals.read(directory / str(v.storage), v.size, v.sha256)
            else:
                raw = bytes(v.pending or b"")
                originals.verify(raw, v.size, v.sha256)
        except Problem:
            raise RuntimeError(
                "Missing or damaged markup. Restore the matching private volume."
            ) from None
        if suspect(raw):
            db.execute(
                text("""UPDATE versions SET state='failed',lease=NULL,
                error=CASE WHEN state='ready' THEN 'document_review' ELSE 'document_reupload' END,
                disk_original=disk_original OR state='ready', working_copy=NULL,reviewer=NULL,passage_count=NULL,reused_count=NULL
                WHERE org_id=:org AND document_id=:doc AND number=:number"""),
                {"org": v.org_id, "doc": v.document_id, "number": v.number},
            )

    # Sealed previews may lack original bytes. They cannot be trusted
    # without checking the source, or changed under an existing signature.
    for a in db.execute(
        text("""SELECT org_id,id,document_id,version,content,size,digest FROM article_attachments
        WHERE state IN ('review','ready') AND lower(filename) LIKE ANY(ARRAY['%.xml','%.dita','%.ditamap'])""").execution_options(
            yield_per=1
        )
    ):
        if a.content is not None:
            data = bytes(a.content)
            originals.verify(data, a.size, a.digest)
            if not suspect(data):
                continue
        if a.document_id:
            db.execute(
                text("""UPDATE versions SET state='failed',error='document_review',lease=NULL,
                disk_original=disk_original OR state='ready',passage_count=NULL,reused_count=NULL
                WHERE org_id=:org AND document_id=:doc AND number=:number AND error IS DISTINCT FROM 'superseded'"""),
                {"org": a.org_id, "doc": a.document_id, "number": a.version},
            )
        else:
            db.execute(
                text("""UPDATE article_attachments SET
                state=CASE WHEN content IS NULL THEN 'failed' ELSE 'pending' END,
                error=CASE WHEN content IS NULL THEN 'document_review' END,
                attempts=0,available=clock_timestamp(),lease=NULL,preview=NULL,checksum=NULL
                WHERE org_id=:org AND id=:id AND draft_id IS NOT NULL"""),
                {"org": a.org_id, "id": a.id},
            )
    db.execute(
        text("""UPDATE documents d SET published=NULL,archived_version=NULL,updated=clock_timestamp()
        FROM versions v WHERE (v.org_id,v.document_id)=(d.org_id,d.id)
        AND v.number=coalesce(d.published,d.archived_version)
        AND v.error IN ('document_review','document_reupload')""")
    )


def upgrade() -> None:
    recheck(op.get_bind())
    op.execute(f"""
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS},'svg'));
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM versions WHERE format IN ('svg'))
          OR EXISTS (SELECT FROM import_items WHERE state IN ('waiting','staged') AND (lower(path) LIKE '%.svg'))
          OR EXISTS (SELECT FROM article_attachments WHERE lower(filename) LIKE '%.svg')
          THEN RAISE EXCEPTION 'Keep 0060 while SVG files remain';
          END IF;
        END $$;
        ALTER TABLE versions DROP CONSTRAINT versions_format_check,
            ADD CONSTRAINT versions_format_check CHECK(format IN ({FORMATS}));
    """)
