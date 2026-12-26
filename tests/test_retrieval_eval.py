from types import SimpleNamespace

import pytest

from scripts.evaluate_retrieval import evaluate


def test_recall_and_mrr_are_computed_from_ranked_sources():
    cases = [
        {"id": "one", "query": "q1", "relevant_sources": ["a.md"]},
        {"id": "two", "query": "q2", "relevant_sources": ["b.md"]},
    ]
    responses = {
        "q1": ["x.md", "a.md", "z.md"],
        "q2": ["b.md", "a.md", "z.md"],
    }

    def fake_retrieve(query, k):
        return [
            SimpleNamespace(metadata={"source": source})
            for source in responses[query][:k]
        ]

    result = evaluate(cases, fake_retrieve, k=3)

    assert result["recall_at_k"] == 1.0
    assert result["mrr_at_k"] == pytest.approx((1 / 2 + 1) / 2)
    assert result["queries_with_all_relevant_sources_retrieved"] == 2


def test_relevant_source_outside_top_k_is_a_miss():
    cases = [{"id": "one", "query": "q", "relevant_sources": ["target.md"]}]

    def fake_retrieve(query, k):
        return [
            SimpleNamespace(metadata={"source": source})
            for source in ["a.md", "b.md", "target.md"]
        ]

    result = evaluate(cases, fake_retrieve, k=2)

    assert result["recall_at_k"] == 0.0
    assert result["mrr_at_k"] == 0.0
    assert result["queries_with_all_relevant_sources_retrieved"] == 0


def test_invalid_cutoff_is_rejected():
    with pytest.raises(ValueError, match="k must be at least 1"):
        evaluate([{"id": "x", "query": "q", "relevant_sources": ["a.md"]}], lambda q, k: [], k=0)
