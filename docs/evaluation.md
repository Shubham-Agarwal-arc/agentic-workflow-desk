# Evaluation strategy

The project separates deterministic model-free workflow tests, embedding-backed retrieval evaluation, and agent tests that require a live Ollama runtime.

## Fast suite

Run:

```bash
pytest -q
```

This suite does not start Ollama or download the embedding model. It exercises ticket persistence, input validation, audit events, graph context delivery, ticket tool execution, and blocking tool calls that are suggested only by retrieved text. The fake model makes these workflow tests deterministic; they do not measure real model answer quality.

## Source-labeled retrieval benchmark

The hand-curated benchmark is stored in `benchmarks/retrieval_golden.json`. It contains 20 paraphrased questions grounded in the eight Markdown helpdesk articles, with the relevant source article labeled for each question.

Build the local Chroma index and run the configured embedding retriever:

```bash
python -m src.ingest
python -m scripts.evaluate_retrieval --k 3
```

The evaluator reports:

- **Recall@k**: macro-average fraction of each query's labeled relevant source articles found among the top-k retrieved chunks.
- **MRR@k**: macro-average reciprocal rank of the first retrieved chunk whose source is labeled relevant.
- Per-query ranks and retrieved source names.

The GitHub Actions workflow builds a fresh index and runs this benchmark on pushes to `project/bootstrap`.

The recorded result of Recall@3 = 1.000 and MRR@3 = 1.000 is a small synthetic smoke result from 20 queries authored against the current KB. It is useful for finding project regressions, but it is not independent or statistically representative.

## Agent evaluation

Run `pytest -m llm -q -rs` with Ollama, the configured model, and an indexed KB. The golden cases check expected tool selection, refusal to invent unavailable policy information, and selected answer keywords.

The regression test never writes a baseline. When `tests/baseline.json` is absent, it reports an observed candidate pass rate and skips. Review results for the exact model and environment, then add a JSON file containing the approved `pass_rate`. Do not treat a score from another model as comparable.

## Limitations

- The retrieval benchmark has one labeled source per query and only 20 examples.
- The model-free workflow tests verify routing and persistence, not language-model reasoning.
- Tool-selection and generated-answer checks can be nondeterministic even at temperature zero.
- Keyword matching is a coarse proxy for answer quality and grounding.
- The tool-action gate checks explicit request text; it does not authenticate users or prove full prompt-injection resistance.
- The project has no measured citation accuracy, hallucination rate, latency, or realistic end-to-end success rate.
