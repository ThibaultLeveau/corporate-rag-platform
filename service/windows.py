"""Embed complete evidence in bounded windows without changing citation identity."""

import hashlib
import json
import os
import re
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session
from tokenizers import Tokenizer

from service import embeddings
from service.errors import Problem

type Groups = list[embeddings.Vectors]
type ByteLimit = Annotated[int, Field(ge=256, le=4096, strict=True)]
BOUNDARY = re.compile(r"\n|(?<=[.!?。！？])\s")


@lru_cache(maxsize=1)
def tokenizer() -> Tokenizer:
    # The model snapshot itself requests truncation. Count special tokens too.
    encoder = Tokenizer.from_file(str(embeddings.DIRECTORY / "tokenizer.json"))
    encoder.no_truncation()
    encoder.no_padding()
    return encoder


@lru_cache(maxsize=1)
def remote_limits(setting: str) -> dict[str, int]:
    try:
        return TypeAdapter(dict[str, ByteLimit]).validate_json(setting)
    except ValidationError:
        raise Problem("embedding_missing", 503) from None


def split(space: embeddings.Space, body: str) -> list[str]:
    local = space.provider is None and space.model == embeddings.LOCAL
    limit = (
        128
        if local
        else remote_limits(os.getenv("EMBEDDING_WINDOW_BYTES") or "{}").get(
            space.model, 1024
        )
    )

    def fits(value: str) -> bool:
        if local:
            return len(tokenizer().encode(value).ids) <= limit
        return len(value.encode()) <= limit

    parts: list[str] = []
    remaining = body
    while remaining and not fits(remaining):
        low, high = 0, len(remaining)
        while high - low > 1:
            mid = (low + high) // 2
            if fits(remaining[:mid]):
                low = mid
            else:
                high = mid
        # Prefer paragraph and sentence boundaries. A forced break repeats a
        # short phrase to keep an identifier close to its qualifier or value.
        sentence = list(BOUNDARY.finditer(remaining, low // 2, low))
        end = sentence[-1].start() if sentence else remaining.rfind(" ", low // 2, low)
        if end <= 0 or not fits(remaining[:end]):
            end = low
        if not end:
            raise Problem("embedding_failed", 502)
        part = remaining[:end].rstrip()
        # Byte-level tokenizers can encode trailing whitespace differently.
        if part and not fits(part):
            part = remaining[:end]
        if part:
            parts.append(part)
        resume = end
        if not sentence and end >= 24:
            overlap = remaining.find(" ", end - min(55, end // 5), end)
            if overlap >= 0:
                resume = overlap + 1
            elif end == low:
                resume -= min(24, end // 6)
        remaining = remaining[resume:].lstrip()
    if remaining:
        parts.append(remaining)
    if not parts or len(parts) > 32:
        raise Problem("parser_limit", 422)
    return parts


def digest(parts: list[str]) -> bytes:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).digest()


def encode(
    inputs: list[list[str]], run: Callable[[list[str]], embeddings.Vectors]
) -> Groups:
    flattened = [part for group in inputs for part in group]
    vectors: embeddings.Vectors = []
    for i in range(0, len(flattened), 16):
        batch = flattened[i : i + 16]
        result = run(batch)
        if len(result) != len(batch):
            raise Problem("embedding_failed", 502)
        vectors.extend(result)
    if vectors:
        embeddings.validated(lambda: vectors, len(flattened))
    groups: Groups = []
    start = 0
    for group in inputs:
        groups.append(vectors[start : start + len(group)])
        start += len(group)
    return groups


def additional(
    db: Session, org: UUID, ids: list[UUID], inputs: list[list[str]], groups: Groups
) -> None:
    store_parts(
        db,
        org,
        ids,
        [digest(parts) if len(parts) > 1 else b"" for parts in inputs],
        groups,
    )


def store_parts(
    db: Session, org: UUID, ids: list[UUID], hashes: list[bytes], groups: Groups
) -> None:
    rows = [
        {
            "org": org,
            "id": key,
            "part": i,
            "vector": json.dumps(vector),
            "hash": checksum,
        }
        for key, checksum, vectors in zip(ids, hashes, groups, strict=True)
        for i, vector in enumerate(vectors)
        if i
    ]
    if rows:
        db.execute(
            text("""INSERT INTO passage_parts(org_id,passage_id,part,embedding,input_hash)
           VALUES (:org,:id,:part,CAST(:vector AS vector),:hash)"""),
            rows,
        )
