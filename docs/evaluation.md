# Evaluation strategy

The repository has three kinds of evidence: deterministic workflow tests, the original synthetic KB smoke benchmark, and an embedding-backed evaluation on real historical helpdesk records. A separate optional Ollama test remains necessary for generated-answer quality.

## Fast workflow suite

Run:

```bash
pytest -q
```

This suite does not start Ollama or download the embedding model. It exercises ticket persistence, input validation, audit events, graph context delivery, ticket tool execution, and blocking tool calls suggested only by retrieved text. Fake models and records in unit tests check the code paths; they do not establish real-model answer quality.

## Synthetic KB smoke benchmark

The hand-curated benchmark in `benchmarks/retrieval_golden.json` contains 20 paraphrased questions grounded in the eight Markdown helpdesk articles in `kb/`.

This remains available as a quick local smoke check and is not run by GitHub Actions.

```bash
python -m src.ingest
python -m scripts.evaluate_retrieval --k 3
```

It reports macro Recall@k and MRR@k over labeled source articles. The earlier perfect score is a small synthetic smoke result; it is not independent evidence of real support retrieval.

## Real historical helpdesk evaluation

Run the real-data evaluation with:

```bash
python -m scripts.evaluate_real_helpdesk --k 3 --output build/real-data-evaluation.json
```

The script downloads `issues.csv` and `sample_utterances.csv` from the [pinned mirror commit](https://huggingface.co/datasets/tasksource/help-desk-tickets/commit/bedf7676d8611877f7c401462abe467a9c33bc67) of Mohammad Abdellatif’s Mendeley Data v3 record, joins public utterances to issue metadata by ticket ID, and uses actual reporter text as queries and public staff replies as indexed evidence. The source is [Help Desk Tickets, Mendeley Data v3](https://doi.org/10.17632/btm76zndnt.3), licensed CC BY 4.0. The mirror says the CSV files are copied unchanged. Source records are cached under ignored `data/real_helpdesk_cache/`; they are not committed and are not uploaded as an artifact.

The split is chronological. Training cases must have been created and resolved before the cutoff; held-out queries come from tickets at or after it. A 5-character shingle Jaccard threshold keeps exact and very similar reporter requests in the same partition. One representative is used per duplicate group. The index is built from training ticket staff replies only.

The evaluation reports:

- **Recall@3, Hit@3, and MRR@3** for historical analogs labeled by the same source `issue_type` and `issue_resolution` as the held-out ticket. Recall@3 is the fraction of all matching training cases retrieved; Hit@3 is the fraction of queries with any matching case in the top three.
- **Issue type, priority, and resolution accuracy@1** from the nearest retrieved historical case.
- **Majority-class accuracy baselines** for the same labels, plus train/test label counts to expose class imbalance.
- **Warm retrieval p50/p95 latency**, excluding index/model startup and Ollama response generation.
- **Mean count of matching training cases** and **no historical analog rate** for held-out type/resolution pairs absent from the earlier index.

These are source-label proxies. In this dataset `issue_type` is a ticket/work-item type, not the seven-class category described in the initial proposal. A common source-label pair can match many historical tickets, so Hit@3 and MRR@3 must be read alongside the number of matching cases and the majority baseline. The sample utterances cover only a curated subset of source issues, so the test is independent of this repository’s eight synthetic KB articles but not representative of every helpdesk. The score does not establish whether an LLM answer is factually correct, grounded, or safe, and the no-analog rate does not test model abstention.

GitHub Actions runs this evaluation on relevant pushes to `project/bootstrap` and uploads only the aggregate JSON report. It can also be started with the workflow’s manual dispatch.

## Optional live-model evaluation

Run `pytest -m llm -q -rs` with Ollama, the configured model, and an indexed KB. Golden cases check expected tool selection, refusal to invent unavailable policy information, and selected answer keywords.

The regression test never writes a baseline. When `tests/baseline.json` is absent, it reports an observed candidate pass rate and skips. Review the exact model and environment before adding an approved baseline. Do not compare scores across different models as if they were equivalent.

## Limits and next evidence

- The real-data retrieval benchmark measures finding historical analogs using source metadata as a relevance proxy; it does not provide human-judged relevance labels.
- No generated-answer correctness or citation-groundedness score is reported.
- Dataset issue type, priority, and resolution labels are metadata proxies, not a human-authored issue taxonomy or a set of verified solutions.
- The Mendeley utterance table is curated and multilingual. This evaluation does not establish coverage of the full source ticket population.
- Ticket tool execution is verified by model-free end-to-end tests with SQLite; the real-data benchmark does not invoke ticket tools.
- Agent tests can be nondeterministic even at temperature zero. Keyword matching is a coarse proxy for answer quality.
- The tool-action gate checks explicit request text; it does not authenticate users or prove full prompt-injection resistance.

