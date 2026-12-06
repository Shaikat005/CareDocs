"""Document-level keyword, semantic, and hybrid retrieval on the held-out texts.

Judgments come from the ground-truth labels. The extraction model is not used.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.search.embeddings import embed_texts
from tests.unit.test_manual_qa import _parse

DATASET = Path(__file__).resolve().parent / "v1"


def main() -> None:
    truth = json.loads((DATASET / "ground_truth.json").read_text(encoding="utf-8"))
    documents = []
    for item in truth["documents"]:
        if item.get("expected_failure"):
            continue
        path = DATASET / "documents" / item["filename"]
        text = "\n".join(segment.text or "" for segment in _parse(path))
        documents.append({"id": item["id"], "text": text.casefold(), "raw": text[:2000], "item": item})
    settings = get_settings()
    vectors = embed_texts(settings, [document["raw"] for document in documents])
    queries = _queries(documents)
    query_vectors = embed_texts(settings, [query["text"] for query in queries])
    scores = {"keyword": [], "semantic": [], "hybrid": []}
    for query, query_vector in zip(queries, query_vectors, strict=True):
        keyword = _keyword_rank(query["text"], documents)
        semantic = _cosine_rank(query_vector, vectors, documents)
        hybrid = _fuse(keyword, semantic)
        for name, ranking in (("keyword", keyword), ("semantic", semantic), ("hybrid", hybrid)):
            scores[name].append(_metrics(ranking, query["relevant"]))
    result = {
        "dataset": truth["version"],
        "documents_indexed": len(documents),
        "queries": len(queries),
        "modes": {name: _average(rows) for name, rows in scores.items()},
    }
    (DATASET / "retrieval_score.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["modes"], indent=2))


def _queries(documents: list[dict[str, object]]) -> list[dict[str, object]]:
    queries: list[dict[str, object]] = []
    seen_suppliers: set[str] = set()
    for document in documents:
        item = document["item"]
        for invoice in item["invoices"]:
            number = invoice.get("invoice_number")
            if number:
                queries.append({"text": str(number), "relevant": {document["id"]}})
                break
        supplier = next(
            (invoice.get("supplier_name") for invoice in item["invoices"] if invoice.get("supplier_name")),
            None,
        )
        if supplier and item["category"] == "digital_invoice" and str(supplier) not in seen_suppliers:
            seen_suppliers.add(str(supplier))
            relevant = {
                other["id"]
                for other in documents
                if any(invoice.get("supplier_name") == supplier for invoice in other["item"]["invoices"])
            }
            queries.append({"text": str(supplier), "relevant": relevant})
    credit = {document["id"] for document in documents if document["item"]["category"] == "credit_note"}
    queries.append({"text": "credit note", "relevant": credit})
    return queries


def _keyword_rank(query: str, documents: list[dict[str, object]]) -> list[str]:
    needle = query.casefold()
    ranked = sorted(
        documents,
        key=lambda document: document["text"].count(needle),
        reverse=True,
    )
    return [str(document["id"]) for document in ranked if needle in str(document["text"])]


def _cosine_rank(query: list[float], vectors: list[list[float]], documents: list[dict[str, object]]) -> list[str]:
    scored = [(_cosine(query, vector), str(document["id"])) for vector, document in zip(vectors, documents, strict=True)]
    scored.sort(reverse=True)
    return [document_id for _score, document_id in scored]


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
