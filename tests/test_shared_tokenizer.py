"""Check a concurrent cold start and MiniLM padding without downloading weights."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from time import sleep
from unittest.mock import patch

import numpy as np
import pytest
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace
from tokenizers.processors import TemplateProcessing

from service import embeddings, windows


def test_single_vocabulary_preserves_evidence_and_padding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vocabulary = Tokenizer(
        WordLevel(
            {"[UNK]": 0, "<pad>": 1, "[CLS]": 2, "[SEP]": 3, "test": 4, "P1": 5},
            unk_token="[UNK]",
        )
    )
    vocabulary.pre_tokenizer = Whitespace()
    vocabulary.post_processor = TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)]
    )
    vocabulary.enable_truncation(max_length=128)
    vocabulary.save(str(tmp_path / "tokenizer.json"))
    monkeypatch.setattr(embeddings, "DIRECTORY", tmp_path)
    original = Tokenizer.from_file
    calls = []

    def load(path: str) -> Tokenizer:
        calls.append(path)
        # Keep the first load open while the other callers arrive.
        sleep(0.03)
        return original(path)

    barrier = Barrier(6, timeout=10)
    sentence = "test " * 192 + "P1"

    def run(i: int) -> None:
        barrier.wait()
        if i % 2:
            parts = windows.split(embeddings.Space(None, embeddings.LOCAL), sentence)
            assert len(parts) == 2 and parts[-1].endswith("P1")
        else:
            assert embeddings.local_encoder()(["test P1", "test"]) == [[2.5], [3.0]]

    embeddings._load_encoder.cache_clear()
    try:
        with (
            patch.object(Tokenizer, "from_file", side_effect=load),
            patch("onnxruntime.InferenceSession") as session,
        ):
            session.return_value.run.return_value = [
                np.array([[[1], [2], [3], [4]], [[2], [3], [4], [99]]])
            ]
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(run, range(6)))
            assert calls == [str(tmp_path / "tokenizer.json")]
            session.assert_called_once()
            assert session.return_value.run.call_count == 3
            for inference in session.return_value.run.call_args_list:
                batch = inference.args[1]
                assert batch["input_ids"].tolist() == [[2, 4, 5, 3], [2, 4, 3, 1]]
                assert batch["attention_mask"].tolist() == [[1, 1, 1, 1], [1, 1, 1, 0]]
                assert not batch["token_type_ids"].any()
            with pytest.raises(ValueError, match="capacity"):
                embeddings.local_encoder()([sentence])
    finally:
        embeddings._load_encoder.cache_clear()
