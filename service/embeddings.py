"""Platform-wide embedding space. Never read or reuse organization credentials."""

import asyncio
import hashlib
import json
import math
import os
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.generation import Destination, request_provider
from service.schemas import EmbeddingOptions, Name

LOCAL = "paraphrase-multilingual-MiniLM-L12-v2"
DIRECTORY = Path(os.getenv("MODEL_DIR", "/models"))
type Vectors = list[list[float]]


def available() -> list[str]:
    names = TypeAdapter(list[Name]).validate_json(os.getenv("EMBEDDING_MODELS") or "[]")
    if (DIRECTORY / "model_quantized.onnx").is_file() and (
        DIRECTORY / "tokenizer.json"
    ).is_file():
        return [LOCAL, *names]
    return [name for name in names if name != LOCAL]


def selected(db: Session, *, exclusive: bool = False) -> str | None:
    lock = " FOR UPDATE" if exclusive else " FOR SHARE"
    value = db.scalar(text("SELECT model FROM embedding_choice WHERE singleton" + lock))
    return str(value or os.getenv("EMBEDDING_MODEL") or "") or None


def options(db: Session, choice: str | None = None) -> EmbeddingOptions:
    model = selected(db, exclusive=choice is not None)
    indexed = bool(
        db.scalar(text("SELECT EXISTS(SELECT FROM versions WHERE state != 'failed')"))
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


def configured(db: Session) -> str:
    model = selected(db)
    if not model or model not in available():
        raise Problem("embedding_missing", 503)
    return model


@lru_cache(maxsize=1)
def local_encoder() -> Callable[[list[str]], Vectors]:
    import numpy as np
    import onnxruntime as rt  # type: ignore[import-untyped]
    from tokenizers import Tokenizer

    rt.disable_telemetry_events()
    tokenizer = Tokenizer.from_file(str(DIRECTORY / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    settings = rt.SessionOptions()
    settings.intra_op_num_threads = 2
    session = rt.InferenceSession(
        str(DIRECTORY / "model_quantized.onnx"),
        settings,
        providers=["CPUExecutionProvider"],
    )

    def encode(inputs: list[str]) -> Vectors:
        batch = tokenizer.encode_batch(inputs)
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
    destination = Destination.model_validate({"endpoint": endpoint, "models": [model]})
    data: Any = asyncio.run(
        request_provider(
            destination, key, {"model": model, "input": inputs}, limit_bytes=4_194_304
        )
    )["data"]
    if not isinstance(data, list) or sorted(item["index"] for item in data) != list(
        range(len(inputs))
    ):
        raise ValueError
    return TypeAdapter(list[list[float]]).validate_python(
        [item["embedding"] for item in sorted(data, key=lambda item: item["index"])],
        strict=True,
    )


def embed(model: str, inputs: list[str]) -> Vectors:
    try:
        result = local_encoder()(inputs) if model == LOCAL else remote(model, inputs)
        if len(result) != len(inputs) or not result or not 1 <= len(result[0]) <= 4096:
            raise ValueError
        for row in result:
            if len(row) != len(result[0]) or not 1e-12 < math.hypot(*row) < 1e12:
                raise ValueError
        return result
    except Problem as exc:
        if exc.code == "embedding_missing":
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
