import json
from unittest.mock import patch

import httpx2
import pytest

from service import embeddings
from service.errors import Problem


def test_independent_credentials_and_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "EMBEDDING_ENDPOINT", "https://embedding.example.com/v1/embeddings"
    )
    monkeypatch.setenv("EMBEDDING_KEY", "embedding-only")
    requests = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        assert str(request.url) == "https://embedding.example.com/v1/embeddings"
        assert request.headers["authorization"] == "Bearer embedding-only"
        assert json.loads(request.content) == {"model": "private", "input": ["A", "B"]}
        return httpx2.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            },
        )

    client = httpx2.AsyncClient
    with patch.object(
        httpx2,
        "AsyncClient",
        lambda **options: client(**options, transport=httpx2.MockTransport(handler)),
    ):
        assert embeddings.embed("private", ["A", "B"]) == [[1.0, 0.0], [0.0, 1.0]]
        monkeypatch.delenv("EMBEDDING_KEY")
        with pytest.raises(Problem, match="embedding_missing"):
            embeddings.embed("private", ["A"])
    assert len(requests) == 1


@pytest.mark.parametrize(
    "invalid", [[[]], [[0.0, 0.0]], [[float("nan")]], [[1.0], [2.0, 3.0]]]
)
def test_bad_vectors(invalid: list[list[float]]) -> None:
    with (
        patch.object(embeddings, "remote", return_value=invalid),
        pytest.raises(Problem, match="embedding_failed"),
    ):
        embeddings.embed("private", ["A"] * len(invalid))
