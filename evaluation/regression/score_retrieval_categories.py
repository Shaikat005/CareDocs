"""Categorized retrieval using the application chunking and document-level ranking.

The original 54-query file is left unchanged. Semantic scores use vectors only.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.api.v1.search import _chunks
from app.core.config import get_settings
from app.search.embeddings import embed_texts

DATASET = ROOT / "evaluation" / "heldout" / "v1"
from tests.unit.test_manual_qa import _parse


def main() -> None:
    truth = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    settings = get_settings()
    documents = []
    chunks: list[tuple[int, str]] = []
    for item in truth["documents"]:
        if item.get("expected_failure"):
            continue
        path = DATASET / "documents" / item["filename"]
        text = "\n".join(segment.text or "" for segment in _parse(path))
        documents.append({"id": item["id"], "text": text.casefold(), "item": item})
        index = len(documents) - 1
        for _key, piece in _chunks(settings, item["id"], text):
            chunks.append((index, piece))
    started = time.perf_counter()
    vectors = embed_texts(settings, [piece for _index, piece in chunks])
    index_seconds = time.perf_counter() - started
    queries = _queries(documents)
    query_vectors = embed_texts(settings, [query["text"] for query in queries])
    grouped: dict[str, list[dict[str, float]]] = {}
    for query, query_vector in zip(queries, query_vectors, strict=True):
        keyword = _keyword(query["text"], documents)
        semantic = _semantic(query_vector, vectors, chunks, documents)
        hybrid = _fuse(keyword, semantic)
        started = time.perf_counter()
        _semantic(query_vector, vectors, chunks, documents)
        elapsed = time.perf_counter() - started
        for mode, ranking in (("keyword", keyword), ("semantic", semantic), ("hybrid", hybrid)):
            metrics = _metrics(ranking, query["relevant"])
            metrics["seconds"] = elapsed if mode == "semantic" else 0.0
            grouped.setdefault(f"{query['category']}:{mode}", []).append(metrics)
    result = {
        "dataset": truth["version"],
        "note": "Diagnostic comparison on the original held-out text. Labels were not edited.",
        "documents": len(documents),
        "chunks": len(chunks),
        "index_seconds": round(index_seconds, 3),
        "embedding_space": "fastembed:sentence-transformers/all-MiniLM-L6-v2:d13954661f83248295ba75c1ed411eef3b7b936e",
        "normalization": "FastEmbed pooled normalized vectors. Semantic mode does not use keywords.",
        "categories": {name: _average(rows) for name, rows in sorted(grouped.items())},
    }
    output = ROOT / "evaluation" / "regression" / "retrieval_categories.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["categories"], indent=2))


def _queries(documents: list[dict[str, object]]) -> list[dict[str, object]]:
    queries: list[dict[str, object]] = []
    suppliers: set[str] = set()
    for document in documents:
        item = document["item"]
        number = next((invoice.get("invoice_number") for invoice in item["invoices"] if invoice.get("invoice_number")), None)
        if number:
            queries.append({"category": "exact_identifier", "text": str(number), "relevant": {document["id"]}})
        supplier = next((invoice.get("supplier_name") for invoice in item["invoices"] if invoice.get("supplier_name")), None)
        if supplier and item["category"] == "digital_invoice" and str(supplier) not in suppliers:
            suppliers.add(str(supplier))
            relevant = {
                other["id"]
                for other in documents
                if any(invoice.get("supplier_name") == supplier for invoice in other["item"]["invoices"])
            }
            queries.append({"category": "entity_name", "text": str(supplier), "relevant": relevant})
            queries.append(
                {
                    "category": "paraphrase",
                    "text": f"a bill requesting payment from {supplier}",
                    "relevant": relevant,
                }
            )
    credit = {document["id"] for document in documents if document["item"]["category"] == "credit_note"}
    receipts = {document["id"] for document in documents if document["item"]["category"] == "receipt"}
    queries.append({"category": "conceptual", "text": "credit note", "relevant": credit})
    queries.append({"category": "conceptual", "text": "receipt for a completed payment", "relevant": receipts})
    return queries


def _keyword(query: str, documents: list[dict[str, object]]) -> list[str]:
    needle = query.casefold()
    ranked = sorted(documents, key=lambda document: str(document["text"]).count(needle), reverse=True)
    return [str(document["id"]) for document in ranked if needle in str(document["text"])]


def _semantic(
    query: list[float],
    vectors: list[list[float]],
    chunks: list[tuple[int, str]],
    documents: list[dict[str, object]],
) -> list[str]:
    best: dict[int, float] = {}
    for (index, _piece), vector in zip(chunks, vectors, strict=True):
        score = _cosine(query, vector)
        if index not in best or score > best[index]:
            best[index] = score
    ordered = sorted(best, key=lambda index: best[index], reverse=True)
    return [str(documents[index]["id"]) for index in ordered]


def _fuse(keyword: list[str], semantic: list[str]) -> list[str]:
    scores: dict[str, float] = {}
    for rank, document_id in enumerate(keyword, start=1):
        scores[document_id] = scores.get(document_id, 0) + 1 / (60 + rank)
    for rank, document_id in enumerate(semantic, start=1):
        scores[document_id] = scores.get(document_id, 0) + 1 / (60 + rank)
    return [document_id for document_id, _score in sorted(scores.items(), key=lambda item: item[1], reverse=True)]


def _metrics(ranking: list[str], relevant: set[str]) -> dict[str, float]:
    top = ranking[:5]
    hits = [document_id for document_id in top if document_id in relevant]
    precision = len(hits) / 5
    recall = len(set(hits)) / len(relevant) if relevant else 0
    reciprocal = 0.0
    for index, document_id in enumerate(ranking, start=1):
        if document_id in relevant:
            reciprocal = 1 / index
            break
    return {"precision_at_5": precision, "recall_at_5": recall, "mrr": reciprocal}


def _average(rows: list[dict[str, float]]) -> dict[str, float | int]:
    count = len(rows)
    return {
        "queries": count,
        "precision_at_5": sum(row["precision_at_5"] for row in rows) / count,
        "recall_at_5": sum(row["recall_at_5"] for row in rows) / count,
        "mrr": sum(row["mrr"] for row in rows) / count,
    }


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = sum(value * value for value in left) ** 0.5
    right_norm = sum(value * value for value in right) ** 0.5
    return dot / (left_norm * right_norm)


if __name__ == "__main__":
    main()
