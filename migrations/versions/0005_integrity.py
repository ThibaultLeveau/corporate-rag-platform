"""Bind private originals and queued bytes to the version that received them."""

import hashlib
import os
import stat
from pathlib import Path
from uuid import UUID

from alembic import op
from sqlalchemy import Column, LargeBinary, text

revision = "0005"
down_revision = "0004"


def original_digest(storage: UUID, size: int) -> bytes:
    path = Path(os.getenv("FILES_DIR", "/private-files")) / str(storage)
    # The migration runs with both writers stopped and the matching volume mounted.
    try:
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as source:
            info = os.fstat(source.fileno())
            if stat.S_ISREG(info.st_mode) and info.st_size == size:
                data = source.read(size + 1)
                if len(data) == size:
                    return hashlib.sha256(data).digest()
    except OSError:
        pass
    raise RuntimeError(
        "Missing or invalid original. Restore the matching private volume before migration."
    )


def upgrade() -> None:
    db = op.get_bind()
    op.add_column("versions", Column("sha256", LargeBinary()))
    # Keep batches bounded on existing installations, including large pending files.
    for batch in db.execute(
        text(
            """SELECT storage, size, state, sha256(pending) AS digest,
                  octet_length(pending) AS received
           FROM versions WHERE pending IS NOT NULL OR state='ready'"""
        ).execution_options(yield_per=100)
    ).partitions(100):
        updates = []
        for row in batch:
            digest = row.digest
            if row.state == "ready":
                digest = original_digest(row.storage, row.size)
            elif row.size != row.received:
                raise RuntimeError(
                    "Invalid pending file size. Restore the database before migration."
                )
            updates.append({"key": row.storage, "digest": digest})
        db.execute(
            text("UPDATE versions SET sha256=:digest WHERE storage=:key"), updates
        )
    # V1 discarded superseded jobs before they reached storage.
    op.execute("""
        ALTER TABLE versions ADD CONSTRAINT version_digest CHECK (
            CASE WHEN sha256 IS NULL THEN
                state = 'failed' AND error IS NOT DISTINCT FROM 'superseded' AND pending IS NULL
            ELSE octet_length(sha256) = 32 END
        )
    """)


def downgrade() -> None:
    op.drop_column("versions", "sha256")
