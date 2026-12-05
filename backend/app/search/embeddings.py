"""Local MiniLM embeddings.

The model is loaded once per process. Keyword search does not depend on it.
384 is the published output size of all-MiniLM-L6-v2 and is checked on the
first vector before it is stored.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.core.config import Settings

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"


class EmbeddingUnavailable(Exception):
    def __init__(self) -> None:
        super().__init__("The local embedding model is not available.")


def embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    if settings.embedding_model != MODEL_ID:
        raise EmbeddingUnavailable()
    model = _model()
    vectors = model.encode(texts, normalize_embeddings=True)
    rows = [list(map(float, vector)) for vector in vectors]
    for row in rows:
        if len(row) != settings.embedding_dimensions:
            raise EmbeddingUnavailable()
    return rows


@lru_cache(maxsize=1)
def _model() -> Any:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise EmbeddingUnavailable() from exc
    return SentenceTransformer(MODEL_ID)
