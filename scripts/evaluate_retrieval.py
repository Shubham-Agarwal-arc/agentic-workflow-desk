"""Evaluate the Chroma retriever against a small source-labeled query set.

Run after building the index:
    python -m src.ingest
    python -m scripts.evaluate_retrieval --k 3

Recall@k is macro-averaged over queries. Each benchmark query lists one or more
relevant KB source files. MRR@k uses the rank of the first retrieved relevant
chunk. This is a smoke benchmark, not a substitute for a larger human-labeled
retrieval dataset.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Callable, Iterable

from src.retriever import retrieve

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = ROOT / "benchmarks" / "retrieval_golden.json"


def evaluate(
    cases: list[dict],
    retrieve_fn: Callable[[str, int], Iterable],
    k: int = 3,
) -> dict:
    """Calculate macro Recall@k and MRR@k from source-level relevance labels."""
    if k < 1:
        raise ValueError("k must be at least 1")
    if not cases:
        raise ValueError("benchmark must contain at least one query")

    per_query = []
    recall_sum = 0.0
    reciprocal_rank_sum = 0.0
    total_relevant = 0

    for case in cases:
        relevant = set(case["relevant_sources"])
        if not relevant:
            raise ValueError(f"{case.get('id', '<unknown>')}: no relevant_sources")

        docs = list(retrieve_fn(case["query"], k))[:k]
        retrieved_sources = [
            doc.metadata.get("source")
            for doc in docs
            if doc.metadata.get("source")
        ]
        found = relevant.intersection(retrieved_sources)
        recall = len(found) / len(relevant)
        first_rank = next(
            (rank for rank, source in enumerate(retrieved_sources, start=1)
             if source in relevant),
            None,
        )
        reciprocal_rank = 1.0 / first_rank if first_rank else 0.0

        recall_sum += recall
        reciprocal_rank_sum += reciprocal_rank
        total_relevant += len(relevant)
        per_query.append({
            "id": case["id"],
            "recall": recall,
            "first_relevant_rank": first_rank,
            "retrieved_sources": retrieved_sources,
            "relevant_sources": sorted(relevant),
            "pass": found == relevant,
        })

    count = len(cases)
    return {
        "k": k,
        "query_count": count,
        "recall_at_k": recall_sum / count,
        "mrr_at_k": reciprocal_rank_sum / count,
        "queries_with_all_relevant_sources_retrieved": sum(
            item["pass"] for item in per_query
        ),
        "per_query": per_query,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=3, help="retrieval cutoff (default: 3)")
    parser.add_argument(
        "--benchmark",
        type=Path,
        default=DEFAULT_BENCHMARK,
        help="path to the source-labeled JSON benchmark",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="optional JSON file for reproducible aggregate and per-query results",
    )
    args = parser.parse_args()

    cases = json.loads(args.benchmark.read_text(encoding="utf-8"))
    result = evaluate(cases, retrieve, k=args.k)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\\n", encoding="utf-8")

    hits = result["queries_with_all_relevant_sources_retrieved"]
    total = result["query_count"]
    print(f"Queries: {total}")
    print(f"Recall@{args.k}: {result['recall_at_k']:.3f} ({hits}/{total} full-source hits)")
    print(f"MRR@{args.k}: {result['mrr_at_k']:.3f}")
    print("\nPer-query results:")
    for item in result["per_query"]:
        status = "PASS" if item["pass"] else "MISS"
        rank = item["first_relevant_rank"] or "-"
        print(
            f"{status:4} {item['id']}: first relevant rank={rank}; "
            f"retrieved={item['retrieved_sources']}"
        )


if __name__ == "__main__":
    main()
