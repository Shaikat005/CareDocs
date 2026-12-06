"""Keyword search, with semantic and hybrid modes when local embeddings exist."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.reconciliation import DocumentChunk
from app.models.records import DocumentSegment, User
from app.search.embeddings import (
    EmbeddingUnavailable,
    count_tokens,
    embed_texts,
    embedding_space_id,
)
from app.search.keyword import search_keywords
from app.services.auth import get_current_user, require_csrf
from app.services.documents import owned_document

router = APIRouter(tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    mode: str = Field(pattern="^(keyword|semantic|hybrid)$")
    limit: int = Field(default=20, ge=1, le=50)


class SearchHit(BaseModel):
    document_id: uuid.UUID
    filename: str
    invoice_id: uuid.UUID | None
    invoice_number: str | None
    snippet: str
    kind: str
    mode: str


class SearchResponse(BaseModel):
    mode: str
    hits: list[SearchHit]


class IndexResponse(BaseModel):
    document_id: uuid.UUID
    chunks: int
    embeddings: int


@router.post("/search", response_model=SearchResponse)
def post_search(
    payload: SearchRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SearchResponse:
    if payload.mode == "keyword":
        return SearchResponse(mode="keyword", hits=_keyword(session, user.id, payload))
    try:
        vector = embed_texts(settings, [payload.query])[0]
    except EmbeddingUnavailable as exc:
        raise AppError(
            "Semantic search is unavailable until the local embedding model is installed.",
            code="semantic_unavailable",
            status_code=503,
        ) from exc
    semantic = _semantic(
        session, user.id, vector, payload.limit, embedding_space_id(settings)
    )
    if payload.mode == "semantic":
        return SearchResponse(mode="semantic", hits=semantic)
    keyword = _keyword(session, user.id, payload)
    return SearchResponse(mode="hybrid", hits=_fuse(keyword, semantic, payload.limit))


@router.post("/documents/{document_id}/index", response_model=IndexResponse)
def index_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IndexResponse:
    document = owned_document(session, user.id, document_id)
    if document is None:
        raise AppError("The document was not found.", code="not_found", status_code=404)
    session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    segments = session.scalars(
        select(DocumentSegment)
        .where(DocumentSegment.document_id == document.id)
        .order_by(DocumentSegment.sequence)
    )
    chunks: list[tuple[str, str]] = []
    for segment in segments:
        chunks.extend(_chunks(settings, segment.segment_key, segment.text or ""))
    chunks = [item for item in chunks if item[1].strip()]
    vectors: list[list[float] | None] = [None] * len(chunks)
    try:
        if chunks:
            encoded = embed_texts(settings, [text_value for _key, text_value in chunks])
            for index, row in enumerate(encoded):
                vectors[index] = row
    except EmbeddingUnavailable:
        vectors = [None] * len(chunks)
    for (segment_key, text_value), vector in zip(chunks, vectors, strict=True):
        session.add(
            DocumentChunk(
                document_id=document.id,
                owner_id=user.id,
                segment_key=segment_key,
                chunk_text=text_value[:2000],
                embedding=vector,
                model_name=embedding_space_id(settings) if vector is not None else None,
            )
        )
    session.commit()
    stored = sum(vector is not None for vector in vectors)
    return IndexResponse(document_id=document.id, chunks=len(chunks), embeddings=stored)


def _keyword(session: Session, owner_id: uuid.UUID, payload: SearchRequest) -> list[SearchHit]:
    return [SearchHit.model_validate(item) for item in search_keywords(
        session, owner_id, payload.query, limit=payload.limit, offset=0
    )]


def _semantic(
    session: Session, owner_id: uuid.UUID, vector: list[float], limit: int, model_name: str
) -> list[SearchHit]:
    literal = "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
    rows = session.execute(
        text(
            """
            SELECT document_id, filename, chunk_text
            FROM (
                SELECT DISTINCT ON (c.document_id)
                       c.document_id,
                       d.original_filename AS filename,
                       c.chunk_text,
                       c.embedding <=> CAST(:vector AS vector) AS distance
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.owner_id = :owner_id
                  AND c.embedding IS NOT NULL
                  AND c.model_name = :model_name
                ORDER BY c.document_id, distance
            ) best
            ORDER BY distance
            LIMIT :limit
            """
        ),
        {
            "owner_id": owner_id,
            "vector": literal,
            "limit": limit,
            "model_name": model_name,
        },
    )
    return [
        SearchHit(
            document_id=row.document_id,
            filename=row.filename,
            invoice_id=None,
            invoice_number=None,
            snippet=row.chunk_text[:240],
            kind="embedding",
            mode="semantic",
        )
        for row in rows
    ]


def _fuse(keyword: list[SearchHit], semantic: list[SearchHit], limit: int) -> list[SearchHit]:
    scores: dict[uuid.UUID, float] = {}
    chosen: dict[uuid.UUID, SearchHit] = {}
    for rank, hit in enumerate(keyword, start=1):
        scores[hit.document_id] = scores.get(hit.document_id, 0) + 1 / (60 + rank)
        chosen.setdefault(hit.document_id, hit)
    for rank, hit in enumerate(semantic, start=1):
        scores[hit.document_id] = scores.get(hit.document_id, 0) + 1 / (60 + rank)
        chosen.setdefault(hit.document_id, hit)
    ordered = sorted(scores, key=lambda item: (-scores[item], str(item)))
    hits = []
    for document_id in ordered[:limit]:
        hit = chosen[document_id]
        hits.append(hit.model_copy(update={"mode": "hybrid"}))
    return hits


CHUNK_TOKEN_BUDGET = 200


def _chunks(settings: Settings, segment_key: str, text_value: str) -> list[tuple[str, str]]:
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
