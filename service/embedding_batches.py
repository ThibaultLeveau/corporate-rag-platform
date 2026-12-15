"""Resume the exact ordered inputs for a version without a searchable partial index."""

import hashlib
import struct

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, review, windows
from service.blocks import Chunk
from service.checkpoints import Job
from service.diagnostics import EmbeddingProgress
from service.errors import Problem

MAX_BYTES = 64 * 1024**2


class BatchRun:
    """Used only under the current version lock, before and after each network call."""

    def __init__(
        self,
        job: Job,
        space: embeddings.Space,
        chunks: list[Chunk],
        groups: list[list[str]],
    ) -> None:
        self.job = job
        self.space = space
        self.size = 0
        self.progress = EmbeddingProgress(
            planned=sum(len(group) for group in groups),
            tokens=0
            if space.provider is None and space.model == embeddings.LOCAL
            else None,
        )
        self.profile = hashlib.sha256(
            b"embedding-batch-v1\0"
            + job.org.bytes
            + job.doc.bytes
            + job.number.to_bytes(4)
            + job.sha256
            + space.fingerprint().encode()
            + hashlib.sha256(review.CHUNKS.dump_json(chunks)).digest()
            + b"".join(windows.digest(group) for group in groups)
        ).digest()

    def params(self) -> dict[str, object]:
        return {
            "org": self.job.org,
            "doc": self.job.doc,
            "number": self.job.number,
            "lease": self.job.lease,
            "profile": self.profile,
            "first": self.progress.completed + self.progress.resumed,
        }

    def check_model(self, db: Session) -> None:
        if embeddings.configured(db, self.job.org) != self.space:
            raise Problem("reindex_required", 409)

    def start(self, db: Session) -> None:
        self.check_model(db)
        db.execute(
            text("""DELETE FROM embedding_batches
          WHERE org_id=:org AND document_id=:doc AND version=:number
          AND (profile<>:profile OR created<=clock_timestamp()-interval '24 hours')"""),
            self.params(),
        )
        self.record(db)

    def record(self, db: Session) -> None:
        if not db.scalar(
            text("""UPDATE versions SET embedding_progress=CAST(:data AS jsonb)
           WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease
           AND state='indexing' AND available>clock_timestamp() RETURNING number"""),
            {**self.params(), "data": self.progress.model_dump_json(exclude={"saved"})},
        ):
            raise Problem()

    def checksum(self, batch: list[str], payload: bytes) -> bytes:
        offset = self.progress.completed + self.progress.resumed
        return hashlib.sha256(
            self.profile + offset.to_bytes(4) + windows.digest(batch) + payload
        ).digest()

    def restore(self, db: Session, batch: list[str]) -> embeddings.Vectors | None:
        self.check_model(db)
        row = db.execute(
            text("""SELECT entries,checksum,payload FROM embedding_batches
            WHERE org_id=:org AND document_id=:doc AND version=:number AND first_window=:first
            AND profile=:profile AND created>clock_timestamp()-interval '24 hours'"""),
            self.params(),
        ).one_or_none()
        if row is None:
            return None
        payload: bytes = row.payload
        if row.entries != len(batch) or row.checksum != self.checksum(batch, payload):
            raise Problem("integrity_failed", 503)
        self.size += len(payload)
        if self.size > MAX_BYTES:
            raise Problem("parser_limit", 422)
        dimension = len(payload) // (8 * len(batch))
        vectors = [
            list(values) for values in struct.iter_unpack(f"!{dimension}d", payload)
        ]
        embeddings.validated(lambda: vectors, len(batch))
        self.progress.resumed += len(batch)
        self.record(db)
        return vectors

    def save(self, db: Session, batch: list[str], vectors: embeddings.Vectors) -> None:
        self.check_model(db)
        embeddings.validated(lambda: vectors, len(batch))
        # Network-order doubles preserve exactly the values passed to pgvector.
        payload = b"".join(struct.pack(f"!{len(v)}d", *v) for v in vectors)
        self.size += len(payload)
        if self.size > MAX_BYTES:
            raise Problem("parser_limit", 422)
        db.execute(
            text("""INSERT INTO embedding_batches(org_id,document_id,version,first_window,entries,profile,checksum,payload)
            VALUES(:org,:doc,:number,:first,:entries,:profile,:checksum,:data)
            ON CONFLICT(org_id,document_id,version,first_window) DO UPDATE SET
            profile=excluded.profile,checksum=excluded.checksum,payload=excluded.payload,
            entries=excluded.entries,created=clock_timestamp()"""),
            {
                **self.params(),
                "checksum": self.checksum(batch, payload),
                "entries": len(batch),
                "data": payload,
            },
        )
        self.progress.completed += len(batch)
        self.progress.input_bytes += sum(len(s.encode()) for s in batch)
        if self.space.provider is not None or self.space.model != embeddings.LOCAL:
            if not isinstance(vectors, embeddings.ReportedVectors):
                self.progress.tokens = None
            elif self.progress.completed == len(batch):
                self.progress.tokens = vectors.tokens
            elif self.progress.tokens is not None:
                self.progress.tokens += vectors.tokens
        elif self.progress.tokens is not None:
            self.progress.tokens += sum(
                len(embeddings.local_tokenizer().encode(s).ids) for s in batch
            )
        self.record(db)
