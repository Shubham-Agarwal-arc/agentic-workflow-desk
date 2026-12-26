# Real helpdesk data evaluation — 2026-12-26

This is one reproducible retrieval run on the public, masked **Help Desk Tickets** dataset by Mohammad Abdellatif, Mendeley Data v3, DOI [10.17632/btm76zndnt.3](https://doi.org/10.17632/btm76zndnt.3), CC BY 4.0. The Mendeley v3 source record describes data from January 2007 through March 2023. The workflow fetched `issues.csv` and `sample_utterances.csv` from the immutable [tasksource mirror commit](https://huggingface.co/datasets/tasksource/help-desk-tickets/commit/bedf7676d8611877f7c401462abe467a9c33bc67). No source records were committed or uploaded.

## Split

- 356 tickets had a public reporter request, public staff response, structured labels, and timestamps.
- Near-duplicate grouping produced 351 groups; five duplicate ticket rows were collapsed.
- Time cutoff: **2022-10-17 04:59:31 UTC**.
- Training index: **207** earlier tickets resolved by the cutoff.
- Held-out set: **72** later reporter queries, one per duplicate group.
- 72 earlier groups had no resolved example eligible for the training index.

The held-out set has 69 `Ticket` records and 3 `Deployment` records, with resolution label `Done` on 69 of 72 tickets. These label distributions matter when interpreting accuracy.

## Results

| Metric | Result |
| --- | ---: |
| Recall@3 over same-type and same-resolution training cases | 1.81% |
| Hit@3: queries with any matching case in top 3 | 93.06% |
| MRR@3 | 0.887 |
| Mean matching training cases per query | 172.6 |
| Nearest-case issue type accuracy | 91.67% |
| Majority baseline issue type accuracy | 95.83% |
| Nearest-case priority accuracy | 37.50% |
| Majority baseline priority accuracy | 43.06% |
| Nearest-case resolution accuracy | 93.06% |
| Majority baseline resolution accuracy | 95.83% |
| Warm retrieval latency p50 / p95 | 15.1 ms / 23.4 ms |

All three nearest-case label accuracies were below the corresponding majority-class baselines. Hit@3 and MRR look high because the same broad `issue_type`/`issue_resolution` pair labels an average of 173 training tickets per query. The retrieval relevance labels are too coarse to establish that a retrieved case is actually useful for solving the held-out issue.

## What this establishes

The pinned source downloads, ticket join, chronological split, near-duplicate grouping, Chroma indexing, and real-data metrics ran successfully in GitHub Actions. The evaluation is independent of the repository’s eight synthetic KB articles.

It does **not** establish generated-answer correctness, groundedness, citation quality, no-answer refusal behavior, or ticket-tool performance. `issue_type` is a ticket/work-item type, not the seven-class issue category proposed earlier. The source utterances are a curated subset, not the full ticket population. The synthetic KB benchmark’s perfect score is not directly comparable to these coarse metadata-proxy metrics.

Reproduce with:

```bash
python -m scripts.evaluate_real_helpdesk --k 3 --output build/real-data-evaluation.json
```

Run details and the aggregate JSON artifact are available in [GitHub Actions run 51938963016](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/51938963016).

