"""Local MiniLM embeddings through FastEmbed and ONNX Runtime.

The model is loaded once per process. Keyword search does not depend on it.
384 is the published output size of all-MiniLM-L6-v2 and is checked before a
vector is stored. Vectors from another runtime are not queried together with
these, even when the dimension matches.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
RUNTIME = "fastembed"


class EmbeddingUnavailable(Exception):
    def __init__(self) -> None:
        super().__init__("The local embedding model is not available.")


def embedding_space_id(settings: Settings) -> str:
    revision = _revision(settings.embedding_cache_dir)
    return f"{RUNTIME}:{settings.embedding_model}:{revision}"


def _revision(cache_dir: str) -> str:
    root = Path(cache_dir) / "models--qdrant--all-MiniLM-L6-v2-onnx" / "snapshots"
    if not root.is_dir():
        return "unverified"
    snapshots = sorted(path.name for path in root.iterdir() if path.is_dir())
    if len(snapshots) != 1:
        return "unverified"
    return snapshots[0]


def embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    if settings.embedding_model != MODEL_ID or settings.embedding_provider != RUNTIME:
        raise EmbeddingUnavailable()
    model = _model(settings.embedding_cache_dir, settings.embedding_threads)
    rows: list[list[float]] = []
    batch_size = settings.embedding_batch_size
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        for vector in model.embed(batch, batch_size=batch_size):
            row = [float(value) for value in vector]
            valid_length = len(row) == settings.embedding_dimensions
            if not valid_length or not all(math.isfinite(value) for value in row):
                raise EmbeddingUnavailable()
            rows.append(row)
    return rows


@lru_cache(maxsize=1)
def _model(cache_dir: str, threads: int) -> Any:
    try:
        from fastembed import TextEmbedding
    except ImportError as exc:
        raise EmbeddingUnavailable() from exc
    return TextEmbedding(
        model_name=MODEL_ID,
        cache_dir=cache_dir or None,
        threads=threads,
    )
