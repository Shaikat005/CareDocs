"""Store searchable chunks for one document.

The same function serves the index route and the extraction worker.
A missing embedding model still stores the text and reports the failure.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.reconciliation import DocumentChunk
from app.models.records import Document, DocumentSegment
from app.search.embeddings import (
    EmbeddingUnavailable,
    count_tokens,
    embed_texts,
    embedding_space_id,
)

logger = logging.getLogger(__name__)

CHUNK_TOKEN_BUDGET = 200


@dataclass(frozen=True)
class IndexOutcome:
    chunks: int
    embeddings: int
    status: str
    detail: str | None


def index_document_chunks(session: Session, document: Document, settings: Settings) -> IndexOutcome:
    if document.owner_id is None:
        return IndexOutcome(
            chunks=0,
            embeddings=0,
            status="failed",
            detail="The document has no owner.",
        )
    session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    segments = session.scalars(
        select(DocumentSegment)
        .where(DocumentSegment.document_id == document.id)
        .order_by(DocumentSegment.sequence)
    )
    pieces: list[tuple[str, str]] = []
    for segment in segments:
        pieces.extend(split_chunks(settings, segment.segment_key, segment.text or ""))
    pieces = [item for item in pieces if item[1].strip()]
    vectors: list[list[float] | None] = [None] * len(pieces)
    detail: str | None = None
    try:
        if pieces:
            encoded = embed_texts(settings, [text_value for _key, text_value in pieces])
            for index, row in enumerate(encoded):
                vectors[index] = row
    except EmbeddingUnavailable:
        vectors = [None] * len(pieces)
        detail = "The local embedding model is unavailable."
    except Exception:
        logger.exception("search indexing failed", extra={"document_id": str(document.id)})
        vectors = [None] * len(pieces)
        detail = "Search indexing failed before embeddings were stored."
    if not pieces:
        detail = "This document has no extracted text to index."
    owner_id: uuid.UUID = document.owner_id
    for (segment_key, text_value), vector in zip(pieces, vectors, strict=True):
        session.add(
            DocumentChunk(
                document_id=document.id,
                owner_id=owner_id,
                segment_key=segment_key,
                chunk_text=text_value[:2000],
                embedding=vector,
                model_name=embedding_space_id(settings) if vector is not None else None,
            )
        )
    stored = sum(vector is not None for vector in vectors)
    status = "ready" if stored else "failed"
    return IndexOutcome(chunks=len(pieces), embeddings=stored, status=status, detail=detail)


def split_chunks(settings: Settings, segment_key: str, text_value: str) -> list[tuple[str, str]]:
    """Split a page into MiniLM-sized pieces. The model truncates at 256 tokens."""
    lines = [line.strip() for line in text_value.splitlines() if line.strip()]
    if not lines:
        return []
    if len(text_value.split()) <= CHUNK_TOKEN_BUDGET:
        return [(f"{segment_key}#0", text_value.strip())]
    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for line in lines:
        count = count_tokens(settings, line)
        if count is None:
            count = max(1, len(line.split()))
        if current and current_tokens + count > CHUNK_TOKEN_BUDGET:
            pieces.append("\n".join(current))
            current = []
            current_tokens = 0
        current.append(line)
        current_tokens += count
    if current:
        pieces.append("\n".join(current))
    return [(f"{segment_key}#{index}", piece) for index, piece in enumerate(pieces)]
