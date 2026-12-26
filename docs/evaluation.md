# Evaluation strategy

The project separates deterministic tests from tests that need external runtime components.

## Fast suite

`pytest -q` runs database and Markdown chunking tests. These tests do not start Ollama or download an embedding model.

## Retrieval integration

Build the index with `python -m src.ingest`, then run `pytest -m integration -q`. The initial retrieval check verifies that a known password-reset question retrieves its source article in the top three results.

## Agent evaluation

Run `pytest -m llm -q` with Ollama running, the configured model pulled, and the Chroma index built. The golden set checks expected tool selection, refusal to invent unavailable policy information, and selected answer keywords.

The first regression run records `tests/baseline.json` and skips the comparison. Commit that file only after reviewing the baseline. Subsequent runs must stay within five percentage points of the recorded pass rate.

## Limitations

- A small golden set is a smoke test, not a comprehensive benchmark.
- Tool-selection and generated-answer checks can be nondeterministic even at temperature zero.
- Keyword matching is a coarse proxy for answer quality and grounding.
- Retrieval quality should later be measured with a larger labeled query set and recall@k / MRR.
