"""Keyword search, with semantic and hybrid modes when local embeddings exist."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.models.records import User
from app.search.embeddings import EmbeddingUnavailable, embed_texts, embedding_space_id
from app.search.keyword import search_keywords
from app.services.auth import get_current_user, require_csrf
from app.services.documents import owned_document
from app.services.indexing import index_document_chunks
from app.services.indexing import split_chunks as _chunks

router = APIRouter(tags=["search"])

__all__ = ["_chunks", "router"]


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
    status: str
    detail: str | None = None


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
    semantic = _semantic(session, user.id, vector, payload.limit, embedding_space_id(settings))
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
    outcome = index_document_chunks(session, document, settings)
    session.commit()
    return IndexResponse(
        document_id=document.id,
        chunks=outcome.chunks,
        embeddings=outcome.embeddings,
        status=outcome.status,
        detail=outcome.detail,
    )


def _keyword(session: Session, owner_id: uuid.UUID, payload: SearchRequest) -> list[SearchHit]:
    return [
        SearchHit.model_validate(item)
        for item in search_keywords(session, owner_id, payload.query, limit=payload.limit, offset=0)
    ]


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
