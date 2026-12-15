"""Resolve one compatible embedding space without using generation credentials."""

import asyncio
import hashlib
import json
import math
import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import UUID

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session
from tokenizers import Tokenizer

from service import generation, provider_budget, providers
from service.errors import Problem
from service.providers import Destination
from service.schemas import EmbeddingOptions, Name

LOCAL = "paraphrase-multilingual-MiniLM-L12-v2"
DIRECTORY = Path(os.getenv("MODEL_DIR", "/models"))
type Vectors = list[list[float]]


MODEL_NAMES = TypeAdapter(list[Name])


def available() -> list[str]:
    names = MODEL_NAMES.validate_json(os.getenv("EMBEDDING_MODELS") or "[]")
    if (DIRECTORY / "model_quantized.onnx").is_file() and (
        DIRECTORY / "tokenizer.json"
    ).is_file():
        return [LOCAL, *names]
    return [name for name in names if name != LOCAL]


def selected(db: Session, *, exclusive: bool = False) -> str | None:
    lock = " FOR UPDATE" if exclusive else " FOR SHARE"
    value = db.scalar(text("SELECT model FROM embedding_choice WHERE singleton" + lock))
    return platform_model(value)


def platform_model(value: object) -> str | None:
    return str(value or os.getenv("EMBEDDING_MODEL") or "") or None


def options(db: Session, choice: str | None = None) -> EmbeddingOptions:
    model = selected(db, exclusive=choice is not None)
    indexed = bool(
        db.scalar(
            text("""SELECT EXISTS(SELECT FROM versions v JOIN organizations o ON o.id=v.org_id
               WHERE o.embedding_provider IS NULL AND v.state != 'failed')
             OR EXISTS(SELECT FROM embedding_jobs WHERE provider IS NULL AND state <> 'failed')""")
        )
    )
    names = available()
    if choice is not None:
        if choice not in names:
            raise Problem("unapproved", 422)
        if indexed and model != choice:
            raise Problem("reindex_required", 409)
        db.execute(
            text("UPDATE embedding_choice SET model=:choice"), {"choice": choice}
        )
        model = choice
    return EmbeddingOptions(models=names, model=model, indexed=indexed)


def profile(model: str) -> str:
    location = (
        "minilm-2c4055b" if model == LOCAL else os.getenv("EMBEDDING_ENDPOINT", "")
    )
    return hashlib.sha256(json.dumps([model, location]).encode()).hexdigest()


@dataclass(frozen=True)
class Space:
    provider: str | None
    model: str

    def fingerprint(self) -> str:
        if self.provider is None:
            return profile(self.model)
        dest = providers.destination("embedding", self.provider, self.model)
        return hashlib.sha256(
            json.dumps([self.provider, self.model, str(dest.endpoint)]).encode()
        ).hexdigest()


# Lock the shared choice only if this organization uses it. Never fetch
# ciphertext or fall back when a dedicated key disappears.
BINDING = """SELECT o.embedding_provider,o.embedding_model,
    CASE WHEN o.embedding_provider IS NULL THEN
        (SELECT model FROM embedding_choice WHERE singleton FOR SHARE)
    END AS shared_model,
    EXISTS (SELECT FROM provider_keys k WHERE k.org_id=o.id
        AND k.purpose='embedding' AND k.provider=o.embedding_provider) AS connected
    FROM organizations o WHERE o.id=:org"""
READ_BINDING = text(BINDING)


class Binding(BaseModel):
    embedding_provider: str | None
    embedding_model: str | None
    shared_model: str | None
    connected: bool

    def space(self) -> Space:
        if self.embedding_provider is None:
            return checked_platform(platform_model(self.shared_model))
        dest = providers.catalog("embedding").get(self.embedding_provider)
        model = self.embedding_model
        if not self.connected or not dest or not model or model not in dest.models:
            raise Problem("embedding_missing", 503)
        return Space(self.embedding_provider, model)


def configured(db: Session, org: UUID) -> Space:
    row = db.execute(READ_BINDING, {"org": org}).mappings().one()
    return Binding.model_validate(row).space()


def platform_space(db: Session) -> Space:
    return checked_platform(selected(db))


def checked_platform(model: str | None) -> Space:
    if not model or model not in available():
        raise Problem("embedding_missing", 503)
    return Space(None, model)


_load_lock = Lock()
_vocabulary_lock = Lock()


def local_tokenizer() -> Tokenizer:
    # Counting can start before the first inference. Serialize both entry
    # points and configure the vocabulary exactly once, before sharing it.
    with _vocabulary_lock:
        return _load_tokenizer(DIRECTORY)


@lru_cache(maxsize=1)
def _load_tokenizer(directory: Path) -> Tokenizer:
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.no_truncation()
    # Pad only to the longest input in this batch. Encoding a single
    # window still gives its exact length including special tokens.
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    return tokenizer


def local_encoder() -> Callable[[list[str]], Vectors]:
    # lru_cache alone may run concurrent cold starts of the same ONNX model.
    with _load_lock:
        return _load_encoder()


@lru_cache(maxsize=1)
def _load_encoder() -> Callable[[list[str]], Vectors]:
    import numpy as np
    import onnxruntime as rt  # type: ignore[import-untyped]

    rt.disable_telemetry_events()
    tokenizer = local_tokenizer()
    settings = rt.SessionOptions()
    settings.intra_op_num_threads = 2
    session = rt.InferenceSession(
        str(DIRECTORY / "model_quantized.onnx"),
        settings,
        providers=["CPUExecutionProvider"],
    )

    def encode(inputs: list[str]) -> Vectors:
        batch = tokenizer.encode_batch(inputs)
        if any(len(item.ids) > 128 for item in batch):
            raise ValueError("Embedding window exceeds model capacity")
        ids = np.asarray([item.ids for item in batch], dtype=np.int64)
        mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
        hidden = session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        # Mean pooling excludes batch padding. Cosine distance normalizes the result.
        vectors = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]
        return [[float(x) for x in row] for row in vectors]

    return encode


def remote(model: str, inputs: list[str]) -> Vectors:
    key = os.getenv("EMBEDDING_KEY")
    endpoint = os.getenv("EMBEDDING_ENDPOINT")
    if not key or not endpoint:
        raise Problem("embedding_missing", 503)
    destination = Destination.model_validate(
        {"endpoint": endpoint, "models": [model], "protocol": "embeddings"}
    )
    provider_budget.charge_platform()
    return request_vectors(destination, key, model, inputs)


class ReportedVectors(list[list[float]]):
    """The provider counted this successful call's input tokens."""

    def __init__(self, values: Vectors, tokens: int) -> None:
        super().__init__(values)
        self.tokens = tokens


def request_vectors(
    destination: Destination, key: str, model: str, inputs: list[str]
) -> Vectors:
    response = asyncio.run(
        generation.request_provider(
            destination, key, {"model": model, "input": inputs}, limit_bytes=4_194_304
        )
    )
    data: Any = response["data"]
    if not isinstance(data, list) or sorted(item["index"] for item in data) != list(
        range(len(inputs))
    ):
        raise ValueError
    vectors = TypeAdapter(list[list[float]]).validate_python(
        [item["embedding"] for item in sorted(data, key=lambda item: item["index"])],
        strict=True,
    )
    usage = response.get("usage")
    tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    # Some compatible endpoints omit usage. Never infer a token count from bytes.
    if type(tokens) is int and 0 < tokens <= 2**31 - 1:
        return ReportedVectors(vectors, tokens)
    return vectors


def encode(
    db: Session,
    org: UUID,
    space: Space,
    inputs: list[str],
    *,
    finish_read: bool = False,
    lane: provider_budget.Lane = "interactive",
) -> Vectors:
    # Workers have a dedicated read session for this batch. The caller must
    # revalidate the claim after inference and before persisting its result.
    if space.provider is None:
        if finish_read:
            db.close()
        with provider_budget.platform(org, lane):
            return embed(space.model, inputs)
    dest = providers.destination("embedding", space.provider, space.model)
    key = providers.open_key(db, org, "embedding", space.provider, dest)
    if finish_read:
        db.close()
    provider_budget.consume(org, lane, shared=False)
    return validated(
        lambda: request_vectors(dest, key, space.model, inputs), len(inputs)
    )


def embed(model: str, inputs: list[str]) -> Vectors:
    return validated(
        lambda: local_encoder()(inputs) if model == LOCAL else remote(model, inputs),
        len(inputs),
    )


def validated(
    run: Callable[[], Vectors], count: int, *, probe: bool = False
) -> Vectors:
    try:
        result = run()
        if len(result) != count or not result or not 1 <= len(result[0]) <= 4096:
            raise ValueError
        for row in result:
            if len(row) != len(result[0]) or not 1e-12 < math.hypot(*row) < 1e12:
                raise ValueError
        return result
    except Problem as exc:
        if probe or exc.code in ("embedding_missing", "rate_limit"):
            raise
        raise Problem("embedding_failed", 502) from None
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        OverflowError,
    ):
        raise Problem("embedding_failed", 502) from None


def check_local() -> None:
    """Exercise the actual container mount independently of HTTP health."""
    if LOCAL not in available():
        raise SystemExit("Local model missing in /models. Check Docker file sharing.")
    if len(embed(LOCAL, ["Atlas"])[0]) != 384:
        raise SystemExit("Expected a 384-dimensional local embedding.")
    print("Local multilingual MiniLM ready (384 dimensions).")


if __name__ == "__main__":
    check_local()
