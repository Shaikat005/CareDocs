"""Owner-scoped keyword search.

Queries are bound parameters. Full-text search uses PostgreSQL `simple`
configuration so identifiers are not stemmed away. Match snippets are plain
text, not HTML.
"""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def search_keywords(
    session: Session,
    owner_id: uuid.UUID,
    query: str,
    *,
    limit: int,
    offset: int,
) -> list[dict[str, object]]:
    statement = text(
        """
        SELECT document_id, filename, invoice_id, invoice_number, snippet, kind
        FROM (
            SELECT d.id AS document_id,
                   d.original_filename AS filename,
                   NULL::uuid AS invoice_id,
                   NULL::text AS invoice_number,
                   left(s.text, 240) AS snippet,
                   'document_text' AS kind,
                   ts_rank(to_tsvector('simple', s.text), plainto_tsquery('simple', :query)) AS rank
            FROM document_segments s
            JOIN documents d ON d.id = s.document_id
            WHERE d.owner_id = :owner_id
              AND d.quarantined = false
              AND to_tsvector('simple', s.text) @@ plainto_tsquery('simple', :query)
            UNION ALL
            SELECT d.id, d.original_filename, i.id, i.invoice_number,
                   coalesce(i.supplier_name, '') || ' ' || coalesce(i.invoice_number, ''),
                   'invoice',
                   1
            FROM invoices i
            JOIN documents d ON d.id = i.document_id
            WHERE d.owner_id = :owner_id
              AND d.quarantined = false
              AND i.superseded_at IS NULL
              AND (
                    i.invoice_number ILIKE :like ESCAPE '\\'
                    OR i.supplier_name ILIKE :like ESCAPE '\\'
                    OR i.customer_name ILIKE :like ESCAPE '\\'
                    OR d.original_filename ILIKE :like ESCAPE '\\'
                  )
        ) hits
        ORDER BY rank DESC, filename
        LIMIT :limit OFFSET :offset
        """
    )
    rows = session.execute(
        statement,
        {
            "owner_id": owner_id,
            "query": query,
            "like": f"%{query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%",
            "limit": limit,
            "offset": offset,
        },
    )
    return [
        {
            "document_id": row.document_id,
            "filename": row.filename,
            "invoice_id": row.invoice_id,
            "invoice_number": row.invoice_number,
            "snippet": row.snippet,
            "kind": row.kind,
            "mode": "keyword",
        }
        for row in rows
    ]
