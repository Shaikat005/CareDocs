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
    revision = _revision(resolved_cache_dir(settings))
    return f"{RUNTIME}:{settings.embedding_model}:{revision}"


def resolved_cache_dir(settings: Settings) -> str:
    """Use the configured cache, or a persistent directory outside /tmp."""
    if settings.embedding_cache_dir.strip():
        return settings.embedding_cache_dir
    path = Path.home() / ".cache" / "caredocs" / "fastembed"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def _revision(cache_dir: str) -> str:
    root = Path(cache_dir) / "models--qdrant--all-MiniLM-L6-v2-onnx" / "snapshots"
    if not root.is_dir():
        return "unverified"
    snapshots = sorted(path for path in root.iterdir() if path.is_dir())
    if len(snapshots) != 1:
        return "unverified"
    return snapshots[0].name


def embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    if settings.embedding_model != MODEL_ID or settings.embedding_provider != RUNTIME:
        raise EmbeddingUnavailable()
    model = _model(resolved_cache_dir(settings), settings.embedding_threads)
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
def count_tokens(settings: Settings, text: str) -> int | None:
    """Return the MiniLM token count, or None when the model cannot be loaded."""
    try:
        model = _model(resolved_cache_dir(settings), settings.embedding_threads)
        counter = getattr(model, "model", None)
        token_count = getattr(counter, "token_count", None)
        if token_count is None:
            return None
        return int(token_count(text))
    except (EmbeddingUnavailable, OSError, RuntimeError, ValueError):
        return None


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
