"""Store outgoing reference counts without recording any target identity."""

import os
from pathlib import Path

from alembic import op
from pydantic import TypeAdapter
from sqlalchemy import text

from service import originals, parsers
from service.blocks import INLINE_SIZE, CaptureSettings
from service.errors import Problem

revision = "0079"
down_revision = "0078"


def upgrade() -> None:
    db = op.get_bind()
    db.execute(
        text("""
        ALTER TABLE versions ADD COLUMN outgoing_links integer NOT NULL DEFAULT 0
            CONSTRAINT bounded_outgoing_links CHECK(outgoing_links BETWEEN 0 AND 120000);
        UPDATE versions v SET outgoing_links=(
            SELECT coalesce(sum(jsonb_array_length(value)),0) FROM jsonb_each(f.links)
        )
        FROM dita_files f WHERE (v.org_id,v.document_id,v.number)=(f.org_id,f.document_id,f.version);
    """)
    )
    # Historical editions can be restored only as a new, checked publication.
    # An archived edition can be made visible without another parser run.
    directory = Path(os.environ.get("FILES_DIR", "/private-files"))
    for v in db.execute(
        text("""SELECT v.org_id,v.document_id,v.number,v.size,v.storage,v.sha256
        FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
        WHERE d.article AND v.state='ready' AND v.number IN (d.published,d.archived_version)
        """).execution_options(yield_per=1)
    ):
        try:
            if not 0 < v.size <= INLINE_SIZE:
                raise RuntimeError("Unexpected article size")
            raw = originals.read(directory / str(v.storage), v.size, v.sha256)
            count = parsers.run(
                "article-links", raw, CaptureSettings(), TypeAdapter(int)
            )
        except Problem:
            raise RuntimeError(
                "Unable to verify an article. Check the matching private volume and parser."
            ) from None
        if count:
            db.execute(
                text("""UPDATE versions SET outgoing_links=:count
               WHERE org_id=:org AND document_id=:doc AND number=:number"""),
                {
                    "count": count,
                    "org": v.org_id,
                    "doc": v.document_id,
                    "number": v.number,
                },
            )
    # Proofs issued before the impact was visible must be renewed.
    db.execute(text("DELETE FROM move_previews"))


def downgrade() -> None:
    op.execute(
        "DELETE FROM move_previews; ALTER TABLE versions DROP COLUMN outgoing_links"
    )
