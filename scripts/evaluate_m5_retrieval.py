"""Evaluate M5 hybrid retrieval against the frozen source-labeled benchmark.

Requires an explicitly seeded sample organization and a verified admin member:
DATABASE_URL, AWD_SAMPLE_USER_ID, AWD_SAMPLE_ORG_ID.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse
from uuid import UUID

from src.ingest import get_onnx_embeddings
from src.m5_knowledge import retrieve_hybrid_for_org
from src.tenant_db import TenantConnectionPool
from scripts.evaluate_retrieval import DEFAULT_BENCHMARK, evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("build/m5-retrieval.json"))
    args = parser.parse_args()
    if not 1 <= args.k <= 5:
        raise SystemExit("--k must be between 1 and 5")

    database_url = __import__("os").getenv("DATABASE_URL", "").strip()
    user_id = __import__("os").getenv("AWD_SAMPLE_USER_ID", "").strip()
    org_id = __import__("os").getenv("AWD_SAMPLE_ORG_ID", "").strip()
    if not database_url or not user_id or not org_id:
        raise SystemExit("DATABASE_URL, AWD_SAMPLE_USER_ID and AWD_SAMPLE_ORG_ID are required.")
    try:
        actor, organization = UUID(user_id), UUID(org_id)
    except ValueError as error:
        raise SystemExit("Sample user and organization IDs must be UUIDs.") from error

    host = urlparse(database_url).hostname or ""
    sslmode = "disable" if host in {"localhost", "127.0.0.1", "::1"} else "require"
    pool = TenantConnectionPool(database_url, min_size=1, max_size=2, sslmode=sslmode)
    try:
        embedder = get_onnx_embeddings()

        def retrieve_fn(query: str, k: int):
            vector = embedder.embed_query(query)
            documents = retrieve_hybrid_for_org(
                pool, actor, organization, query, vector, k=min(k, 5)
            )
            return [
                SimpleNamespace(
                    page_content=document.page_content,
                    metadata={"source": document.metadata["title"]},
                )
                for document in documents
            ]

        cases = json.loads(args.benchmark.read_text(encoding="utf-8"))
        result = evaluate(cases, retrieve_fn, k=args.k)
        comparison = None
        if args.baseline is not None:
            baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
            comparison = {
                "baseline_recall_at_k": baseline["recall_at_k"],
                "baseline_mrr_at_k": baseline["mrr_at_k"],
                "recall_non_regression": result["recall_at_k"] >= baseline["recall_at_k"],
                "mrr_non_regression": result["mrr_at_k"] >= baseline["mrr_at_k"],
            }
            result["baseline_comparison"] = comparison

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\\n", encoding="utf-8")
        print(f"Queries: {result['query_count']}")
        print(f"Recall@{args.k}: {result['recall_at_k']:.3f}")
        print(f"MRR@{args.k}: {result['mrr_at_k']:.3f}")
        print(f"Full-source hits: {result['queries_with_all_relevant_sources_retrieved']}/{result['query_count']}")
        if comparison:
            print(f"Recall non-regression: {comparison['recall_non_regression']}")
            print(f"MRR non-regression: {comparison['mrr_non_regression']}")
            if not comparison["recall_non_regression"] or not comparison["mrr_non_regression"]:
                raise SystemExit("M5 retrieval quality regressed against the supplied baseline.")
        print(f"Report: {args.output}")
    finally:
        pool.close()


if __name__ == "__main__":
    main()
