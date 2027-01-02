# M8 — Release documentation and configuration audit

Baseline: `product/v1` at `a00cf92d557682c0e7fc090fb386146ae891f146`.
Candidate branch: `product/m8-release-hardening`.
Candidate commit audited: `573a669f0d792d976006c60a8e165d5c3dfc8159`.

## Verified acceptance evidence

| Gate | Evidence | Result |
|---|---|---|
| M3 transactional PostgreSQL/API | [run 53253528222](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528222) | PASS |
| M3 one-hour soak | [run 53253528114](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528114) | PASS — 60,000 requests, concurrency 25, zero failures; p50 54.44 ms, p95 100.49 ms, p99 197.73 ms; memory +2.52 MB |
| M4 unit + clean PostgreSQL acceptance | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS — 25/25 M4 unit tests and M4 PostgreSQL acceptance; full run on candidate SHA |
| M5 lifecycle/RLS/hybrid acceptance | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS |
| M5 same-corpus Chroma comparison | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS — 20 queries; baseline and hybrid Recall@3 1.000, MRR@3 1.000, full-source hits 20/20; both non-regression checks true |
| M6 browser black-box W1–W8 | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS |
| M7 lifecycle, email and observability | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS — local PostgreSQL acceptance; live scheduler/provider not provisioned |
| M0–M7 clean-runner regression | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS — 14 migrations replayed from empty local DB; 21 application tables, RLS + FORCE RLS, role/grant checks; backend regression 179 passed, 2 skipped, 6 deselected |
| Firestore emulator compatibility | [run 53262870304](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260524987) | PASS |
| Full-history secret scan, frontend audit/lint/build/E2E | [consolidated run 53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | PASS |
| M5 comparison reports | [run artifacts](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53260525005) | Uploaded as `m5-retrieval-comparison` |

The final consolidated workflow ran on a fresh GitHub-hosted runner checkout of
candidate SHA `573a669f0d792d976006c60a8e165d5c3dfc8159` and completed
successfully (run 53262870264). The Firestore emulator compatibility workflow
also completed successfully on that exact candidate SHA (run 53262870304).
These checks do not prove
live scheduler, email, monitoring, backup/restore or hosted-region readiness.

## Legacy Firestore and Chroma decision

**Do not delete either adapter in M8.** The code trace found:
- `src.db` still exposes the `firestore` backend selector and imports
  `src.firestore_repository`; the emulator and repository contract tests pass.
  This is an implemented compatibility backend, not dead code.
- The current agent graph still imports `src.retriever`, which imports
  `langchain_chroma.Chroma` and `src.ingest`. Deleting Chroma would break the
  current graph even though the M5 versioned KB API uses PostgreSQL hybrid
  retrieval.
- The same-corpus 20-query comparison is now complete and shows no retrieval
  regression. It is necessary evidence for a future cutover, but it does not
  replace switching the graph to M5 retrieval and migrating/removing Firestore
  consumers.

Safe follow-up sequence:
1. Switch the agent graph to the M5 PostgreSQL knowledge service and add
   black-box coverage proving the graph no longer imports or calls Chroma.
2. Migrate the legacy MCP ticket repository to the M3 PostgreSQL service
   contract; remove the Firestore selector only after consumer and data
   migration sign-off.
3. Remove Chroma/Firestore packages, adapters, emulator workflow, config and
   stale docs in a separate cleanup commit.
4. Run clean-clone full regression and a repository-wide stale-reference scan.

## Configuration audit

See [CONFIGURATION.md](CONFIGURATION.md). The frontend example previously
contained a real project URL and publishable key; the candidate replaces them
with placeholders. Publishable keys are not service-role secrets, but examples
should not silently point at a real project. The production example now uses
the least-privileged `app_api` database role rather than the PostgreSQL
superuser. Server-only credentials are explicitly separated from browser build
variables.

Render remains on `product/v1`, Free plan, Singapore, with public ingress and
`/healthz`; it was not redeployed from this candidate. Production readiness
remains **NOT APPROVED**.

## M8 technical status

- [x] Consolidated full M0–M7 acceptance workflow; redundant product-branch
  push workflows are manual-only to avoid duplicate CI.
- [x] Fresh-runner clean migration replay, frontend build/E2E, secret scan and
  dependency audit.
- [x] M4, M5, M6 and M7 acceptance evidence.
- [x] M5 same-corpus Chroma comparison.
- [x] Firestore compatibility check; unsafe retirement explicitly deferred.
- [x] Runtime/browser configuration examples audited and placeholders corrected.
- [x] Human handoff blockers recorded in `docs/HANDOFF.md`.

## Remaining release blockers

M8 technical audit does not approve production. Scheduler credentials, email
provider/domain authentication, privacy/legal decisions, backup/restore policy
and drill, monitoring/on-call, staging/production separation, auth abuse
controls, legal/support contacts, MFA/branch protection, independent security
test, model data terms/spend cap and pilot approval remain human-owned.
