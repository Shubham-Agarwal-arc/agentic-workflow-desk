# M8 — Release documentation and configuration audit

Baseline: product/v1 at a00cf92d557682c0e7fc090fb386146ae891f146 (2 January 2027).
Working branch: product/m8-release-hardening. Kept separate from the active M3 soak.

## Verified CI evidence

- M3 transactional API: [run 53253528222](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528222) passed.
- M3 performance/one-hour soak: [run 53253528114](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528114) was still running at audit time; not accepted.
- M4 dedicated workflow: no exact-head run found; acceptance remains pending.
- M5 knowledge: [run 53253528247](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528247), both jobs passed.
- M6 combined full M0–M6 acceptance: [run 53253528259](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528259) passed.
- M7 full white-box lifecycle/security: [run 53253528250](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528250) passed.
- M0 baseline: [run 53253528231](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53253528231), all four jobs passed.
- Render deployment dep-dcs8iiifngtc73f1r7b0 was live on the baseline commit; this is not production approval.

A workflow pass only proves its declared checks. M5 still requires the frozen-corpus Chroma-vs-hybrid retrieval comparison. M7 CI does not prove live scheduler, email, monitoring or restore readiness.

## Legacy retirement

Do not delete Firestore or Chroma yet. Firestore still has an adapter, optional dependency, emulator tests and workflow; its remaining selector/import consumers have not yet been proven absent. Chroma remains imported by src/ingest.py and the original ingestion/evaluation path. M5_KNOWLEDGE.md explicitly requires a same-corpus 20-query baseline comparison before Chroma removal. Removing either now risks breaking a compatibility path or destroying the comparison baseline.

Retirement gate:
1. Trace every import, backend selector, command and deployment reference.
2. Capture Chroma baseline and compare with M5 hybrid using identical corpus and queries; record Recall@k, MRR@k and full-source hits.
3. Prove Firestore consumers are retired and replace emulator coverage with equivalent PostgreSQL coverage.
4. Remove adapters, dependencies, emulator workflow and stale docs in a separate change.
5. Run clean-clone regression and verify no stale references remain.

## M8 acceptance still open

- [ ] M4 exact-head unit and clean PostgreSQL acceptance.
- [ ] M3 one-hour soak success on compatible product branch head.
- [ ] M5 frozen-corpus retrieval comparison.
- [ ] Safe Firestore/Chroma retirement after parity evidence.
- [ ] Consolidated release CI for backend, migration, frontend build/E2E, dependency audit and secret scan.
- [ ] Clean-clone build and full release regression.
- [ ] Human handoff blockers resolved before production release.
