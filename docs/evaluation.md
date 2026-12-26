# Evaluation strategy

The project separates deterministic unit tests, embedding-backed retrieval evaluation, and agent tests that require a live Ollama runtime.

## Fast suite

Run:

```bash
pytest -q
```

This suite does not start Ollama or download the embedding model. It includes unit coverage for the retrieval-metric calculation using controlled fake results; those metric unit tests validate the evaluator code, not the quality of the real retriever.

## Source-labeled retrieval benchmark

The hand-curated benchmark is stored in `benchmarks/retrieval_golden.json`. It contains 20 paraphrased questions grounded in the eight Markdown helpdesk articles, with the relevant source article labeled for each question.

Build the local Chroma index and run the actual configured embedding retriever:

```bash
python -m src.ingest
python -m scripts.evaluate_retrieval --k 3
```

The evaluator reports:

- **Recall@k**: macro-average fraction of each query's labeled relevant source articles found among the top-k retrieved chunks. In this single-relevant-source dataset, Recall@3 is also the fraction of queries whose expected source appears in the top three.
- **MRR@k**: macro-average reciprocal rank of the first retrieved chunk whose source is labeled relevant.
- Per-query ranks and retrieved source names for inspection.

The GitHub Actions workflow `.github/workflows/retrieval-eval.yml` builds a fresh Chroma index using the configured sentence-transformer model and executes this benchmark on pushes to `project/bootstrap`. It can also be started manually from the Actions tab.

### Recorded retrieval result — 26 December 2026

The GitHub Actions retrieval run at commit `2b92d7c8a6ef` completed successfully:

- **Recall@3: 1.000 (20/20 queries)** — every expected source appeared in the top three.
- **MRR@3: 1.000** — the first relevant source ranked first for every query.

See the [successful GitHub Actions run](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/51919343422) for the full per-query output.

This 20-query benchmark is a small, synthetic smoke benchmark curated from the repository's own KB. It is useful for checking regressions in this project, but it is not an independently validated or statistically representative evaluation set. Do not generalize its score to production helpdesk traffic.

## Agent evaluation

Run `pytest -m llm -q` with Ollama running, the configured model pulled, and the Chroma index built. The original agent golden set checks expected tool selection, refusal to invent unavailable policy information, and selected answer keywords.

The first regression run records `tests/baseline.json` and skips the comparison. Commit that file only after reviewing the baseline. Subsequent runs must stay within five percentage points of the recorded pass rate.

## Limitations

- A small golden set is a smoke test, not a comprehensive benchmark.
- Tool-selection and generated-answer checks can be nondeterministic even at temperature zero.
- Keyword matching is a coarse proxy for answer quality and grounding.
- Retrieval labels are single-source judgments authored from the current KB; ambiguous or multi-hop queries need human review and a larger relevance set.
