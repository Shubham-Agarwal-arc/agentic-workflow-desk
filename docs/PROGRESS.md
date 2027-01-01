# Agentic Workflow Desk — Product v1 Progress

**Last updated:** 1 January 2027  
**Source of truth:** `AWD_PRODUCT_BUILD_SPEC.md`, Version 1.0 (31 December 2026)  
**Repository:** `Shubham-Agarwal-arc/agentic-workflow-desk`  
**Working branch:** `product/v1`  
**Base snapshot:** `project/bootstrap` at `25c624d10cf5c64a7b04882882fae62ec19f6bd6`  
**Overall status:** M0, M1, and M2 complete; M3 services and versioned API in progress. Production readiness not established.

> This file is the living execution ledger. Update it after every meaningful task, record evidence, and resume from the first unfinished item. A checkbox is complete only when its stated evidence exists. Tests must pass; code presence alone is not completion.

---

## 1. Operating rules

- [x] Treat the Product Build Specification as the delivery contract.
- [x] Use one continuous milestone-by-milestone execution plan; do not make the user prepare a series of prompts.
- [x] Work only on `product/v1`; do not merge to `main`.
- [x] Keep the current bootstrap work and pull request untouched.
- [x] Do not deploy to production, change hosted services, or run migrations against any hosted database.
- [x] Use a local/test PostgreSQL or Supabase environment for database implementation and integration tests.
- [x] Never create, print, or commit secrets. Commit placeholders only.
- [x] Do not weaken or delete tests, RLS policies, authorization checks, or security controls to obtain green CI.
- [x] A milestone is complete only after its acceptance tests pass and evidence is recorded.
- [x] Record assumptions and code/spec differences here; trust inspected code for current behavior.
- [ ] Before any production release, complete all human tasks in Section 14 of the specification and obtain the required human approval.
- [ ] Keep this ledger, `docs/HANDOFF.md`, and the release documentation synchronized.

## 2. Current repository baseline (observed 31 Dec 2026)

### Repository and CI evidence

- [x] Located the connected repository and confirmed write permissions.
- [x] Inspected the branch list: `main` and `project/bootstrap` existed; `product/v1` did not.
- [x] Created `product/v1` from `project/bootstrap`.
- [x] Confirmed bootstrap PR #1 is still open and unmerged: [PR #1](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/pull/1).
- [x] Inspected the recursive repository tree and the key application, test, migration, CI, environment, and deployment files.
- [x] Inspected recent CI results for commit `25c624d10cf5c64a7b04882882fae62ec19f6bd6`:
  - [x] Backend `tests` workflow passed (run #151).
  - [x] Firestore emulator workflow passed (run #86).
  - [x] Frontend workflow passed (run #16).
- [ ] Re-run the full existing test suite from a clean checkout. The existing `tests.yml` job runs `pytest -q -m "not llm and not integration and not firestore_integration"`; it is not evidence that every test category passed.
- [ ] Inspect complete job logs and record test counts, skipped tests, runtime, and warnings.

### Known architecture and code observations

- [x] The current application is still a single-user helpdesk prototype, not the multi-organization product specified here.
- [x] The current ticket model is owner/user based; no organization membership and role model was present in the inspected schema.
- [x] The current retrieval implementation uses Chroma and local sentence-transformer embeddings.
- [x] The current agent uses LangGraph and an MCP stdio subprocess adapter.
- [x] The current backend validates Supabase access tokens by calling the Auth user endpoint; local JWKS validation is not yet implemented.
- [x] A Next.js frontend exists, but the inspected tree and code do not establish the complete requester/agent/admin/owner product.
- [x] Existing docs describe conflicting hosting and architecture directions and need reconciliation.
- [x] The current audit event schema uses a nullable foreign-key ticket reference. The current ticket lookup path writes the requested ID into that foreign-key field even when the ticket does not exist; this can make the missing-ticket audit insert fail.
- [ ] Complete a line-by-line security and behavior review of every source module and test before changing its contracts.

### Source and evidence gaps

- [x] Copy the uploaded specification verbatim to `docs/PRODUCT_SPEC.md`.
- [ ] Locate and add the referenced technical dossier as `docs/DOSSIER.md`, if available.
- [x] Recovered the complete technical dossier from Library and preserved it verbatim as `docs/DOSSIER.md` (1,303 lines).
- [ ] Verify the hosted Supabase project configuration from an authorized dashboard/API view before relying on historical notes. No hosted DB changes are authorized by this plan.
- [x] Run full-history Gitleaks secret scan; CI passed with no reported findings.
- [x] Started isolated local Supabase, replayed both migrations, verified tables/RLS/indexes/migration ledger/empty baseline, and stopped the local stack.
- [ ] Record all differences between the current repository and the specification/dossier in a baseline discrepancy table.

---

## 3. Milestone M0 — Audit

**Status: ✅ COMPLETE — baseline evidence recorded; product readiness not established**

- [x] Identify repository, base branch, latest commit, and working permissions.
- [x] Create isolated `product/v1` branch.
- [x] Inventory the complete tracked file tree.
- [x] Inspect current README, readiness/deployment docs, environment templates, core API/auth code, ticket repositories, agent/retrieval modules, migrations, tests, and CI workflows.
- [x] Record current successful CI workflow results and their limitations.
- [x] Read the complete dossier and compare it against actual code; findings are in `docs/M0_AUDIT.md`.
- [x] Store the complete specification and dossier under `docs/`.
- [x] Run the non-live-LLM Python suite on a clean checkout (63 passed, 1 skipped, 6 deselected); the fast suite also passed. Live-LLM tests remain excluded.
- [x] Start local Supabase and verify migration history/schema from an empty local database.
- [x] Confirm both existing migrations replay cleanly on an empty local database; no applied migration was edited.
- [x] Run full-history Gitleaks scan; no findings were reported. No secret values were printed or added.
- [x] Capture frontend lint/type-check/build, backend tests, Firestore emulator test selection, migration replay, and scan evidence in `docs/M0_AUDIT.md`.
- [x] Produce the code/spec/dossier discrepancy and risk register in `docs/M0_AUDIT.md`.
- [x] Baseline facts and scope are recorded in `docs/M0_AUDIT.md`; README was intentionally left unchanged to avoid premature product claims.
- [x] M0 acceptance: baseline results, code/spec differences, local DB status, secret scan, assumptions, and blockers are recorded.
- [x] Commit M0 audit evidence after acceptance checks passed.

**M0 residual exclusions:** live-LLM tests were not run; 69 Firestore tests remain deselected by the existing marker selection. These are recorded limitations, not passing claims.

**Final replacement-baseline confirmation (1 January 2027):** M0 audit baseline workflow [#215](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53137946005) passed on `befe1efd9c19c636ee606a10e91b5baf41eaad63`. All four jobs passed: Python non-live-model baseline, clean local Supabase migration replay/schema verification, frontend lint/type-check/production build, and full-history Gitleaks scan. The replacement run validates the later M1–M4 code present at this SHA; it does not remove the documented live-LLM and Firestore-selection exclusions.

## 4. Milestone M1 — Hotfix and PostgreSQL integration tests

**Status: ✅ COMPLETE — PostgreSQL/SQLite regression and migration acceptance passed**

**Evidence:** [M1 hotfix report](M1_HOTFIX.md) · [Passing PostgreSQL acceptance run #53022194697](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53022194697)

- [x] Reproduce the legacy missing-ticket audit foreign-key rejection in SQLite and PostgreSQL.
- [x] Design the audit lookup reference as nullable plain-text `target_id`; keep actor identity in `subject`, so a failed lookup can always be audited.
- [x] Preserve immutable migration history; add `20270101000100_fix_ticket_audit_target_id.sql` as a forward-only migration. Existing migrations were not edited.
- [x] Ensure a failed ticket lookup still emits a safe audit event without leaking ticket contents.
- [x] Add PostgreSQL integration tests for an owned ticket, an unowned ticket, and a missing ticket.
- [x] Assert that an unowned lookup returns the correct non-disclosing result and that missing lookup audit logging succeeds.
- [x] Verify transaction rollback behavior and foreign-key constraints.
- [x] Run the complete relevant SQLite and PostgreSQL test suites.
- [x] M1 acceptance: all owned, unowned, and missing-ID behaviors pass; no audit FK exception; no test weakened.
- [x] Commit M1 only after tests pass.

## 5. Milestone M2 — Multi-organization tenancy and database security

**Status: ✅ COMPLETE — local PostgreSQL acceptance passed**

**Evidence:** [M2 tenant-isolation and database-security run #53046888533](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53046888533) · [M0 clean migration/schema run #53046888529](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53046888529) · [general tests #53046888549](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53046888549) · [Firestore emulator #53046888534](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53046888534)

### Schema and constraints

- [x] Verify both legacy prototype tables exist and contain zero rows in disposable local Supabase before replacement.
- [x] Add all 15 application relations: organizations, profiles, memberships, invitations, conversations, messages, pending actions, tickets, ticket comments, KB documents, KB chunks, idempotency keys, audit events, daily usage, and email outbox.
- [x] Scope tenant-owned rows with `org_id` and organization-scoped composite foreign keys.
- [x] Add unique constraints, supporting indexes, timestamps, status/version checks, soft-deletion fields, and required cascades.
- [x] Keep audit `target_id` as plain text; the audit actor uses a separate same-organization membership reference.
- [x] Add a serialized last-active-owner guard and requester ticket-content update guard.

### Roles, grants, RLS, and connection handling

- [x] Create the backend-only `app_api` login role with `NOSUPERUSER NOBYPASSRLS NOINHERIT`; keep migration/table ownership separate.
- [x] Create transaction-local identity helpers and safe role/membership helpers.
- [x] Enable and FORCE RLS on all 15 application tables.
- [x] Add operation-specific policies with tenant, user, and role conditions for the supported operations.
- [x] Keep browser roles `anon` and `authenticated` at zero application-table grants.
- [x] Grant `app_api` only the table and function privileges required by the backend; audit events are append-only for this role.
- [x] Set user and organization identity with transaction-local settings.
- [x] Prove the bounded psycopg pool clears identity/organization context between checkouts.
- [x] Disable prepared statements for transaction-pool compatibility.
- [x] Add narrow SECURITY DEFINER bootstrap and invitation-acceptance functions and revoke public/browser execution.
- [x] Enforce at least one active owner and prohibit admins from changing an owner membership.
- [x] Run tenant isolation, role, cross-organization FK, invitation, owner, and pool-reuse tests as the actual `app_api` login.
- [x] M2 acceptance: schema verifier and all 13 PostgreSQL security tests pass on local Supabase.

**M2 validation note:** the acceptance workflow uses a disposable local Supabase stack. No hosted database was migrated, no production/preview deployment was triggered, and no change was merged to `main`. API route authorization is intentionally completed in M3; M2 proves the database-side security boundary.

## 6. Milestone M3 — Services and versioned API

**Status: 🔄 IN PROGRESS — implementation fixes committed; full-chain PostgreSQL/HTTP acceptance pending**

### Identity, membership and HTTP contract
- [ ] Keep remote Supabase Auth validation as the default until the human handoff confirms asymmetric signing-key mode; test optional JWKS verification with generated test keys.
- [ ] Verify every organization-scoped handler derives the actor from a verified bearer token and checks active membership in the service/database layer.
- [ ] Prove requester, agent, admin and owner behavior, including owner-protection 403 and non-member/cross-org 404, through HTTP and real app_api PostgreSQL tests.
- [ ] Enforce strict Pydantic request models, bounded request bodies, safe generic errors with request IDs, and keyset pagination (maximum 100; 90 days for usage).
- [ ] Exercise mounted /v1 route handlers with an ASGI client; do not count model-validation unit tests alone as API acceptance.

### Transactional service behavior
- [ ] Ticket create/update/comment, state transitions, assignment, stale-version conflicts and requester reopen/close rules pass on PostgreSQL.
- [ ] Workspace bootstrap, role/membership governance, owner transfer, invitation create/accept/revoke and conversation CRUD/message persistence pass on PostgreSQL.
- [ ] All outbox payloads are serialized as typed JSONB; ticket-created/updated/comment and invitation notification paths pass with exact payload assertions.
- [ ] Business rows, audit rows, idempotency responses and outbox rows commit or roll back together.
- [ ] Missing/denied ticket read and update audit events persist without exposing cross-tenant existence.
- [ ] Idempotency, ticket numbering, membership/owner governance, quota and global token-budget reservation races are covered by concurrency tests.
- [ ] Persistent per-user/per-organization quotas prove boundary behavior, atomic rollback across buckets and concurrent enforcement.
- [ ] Audit remains append-only for app_api; invitations remain hashed, email-bound, expiring, single-use, and unsent mail is cancelled on acceptance/revocation.

### Explicitly deferred, still required by the product
- KB document create/edit/publish/rollback APIs and governance move to M5 with retrieval and knowledge lifecycle.
- Organization export, account deletion, organization deletion and retention/deletion workflow move to M7 with operations and data lifecycle.
- Model-call token-budget reservation/settlement is integrated by M4 around inference, with release on failure/timeout.
- Edge/IP abuse controls, Supabase Auth limits, production SMTP and provider credentials remain external/human handoff tasks; no hosted configuration is changed in M3.

### CI and closeout
- [ ] Keep full clean local Supabase migration replay, schema verifier and M2 regression as the real app_api role.
- [ ] Keep M0/M1/M2 historical isolation workflows unchanged and green.
- [ ] M3 full-chain workflow passes without weakening or skipping any required test.
- [ ] Record the tested SHA, run URLs, pass/fail counts, queue wait, job runtime and pytest runtime.
- [ ] Commit/close M3 only after the complete acceptance gate passes.

---

## 7. Milestone M5 — Knowledge, retrieval and citations

**Status: 🟡 IN PROGRESS — first backend slice committed; acceptance and retrieval-quality evidence pending**

**Current implementation head:** see the latest `product/v1` commit. The first slice adds migration `20270101001000_m5_kb_versions_hybrid.sql`, `src/m5_knowledge.py`, `src/m5_api.py`, authenticated routes in `src/web_app.py`, and an ONNX embedding adapter. M5 CI is defined in `.github/workflows/m5-knowledge.yml`.

**Predecessor note:** M4 remains in progress. M5 discovery and design can proceed without changing the M4 confirmation boundary; M5 acceptance will include the final M4 regression suite and must not claim M4 complete by implication.

### M5 acceptance scope

- [ ] Complete the cutover from the shared, filesystem-persisted Chroma path; retain it only until M5 retrieval and legacy-chat regression acceptance passes.
- [x] Add a 384-dimensional ONNX embedding adapter using the existing MiniLM model contract; runtime/model artifact verification is pending.
- [x] Add heading-aware Markdown chunking with a 1,500-character target and 150-character overlap.
- [x] Enforce UTF-8 text, 1 MB maximum document content, and a serialized 200-document organization cap.
- [x] Add authenticated tenant-scoped KB create, edit, list/read, preview, publish, archive and rollback handlers; create/edit use idempotency and writes add audit events.
- [x] Add immutable version metadata, versioned chunks, a draft-to-published-only version transition trigger, and transactional version indexing.
- [x] Add tenant-scoped pgvector + full-text reciprocal-rank-fusion retrieval, capped at five passages.
- [x] Tighten chunk RLS so requesters can read only the active published version; admin/owner preview retains draft/history access.
- [x] Add a tenant-checked exact-passage citation API endpoint; [ ] complete model-output citation validation, frontend citation UI and adversarial cross-tenant citation tests.
- [ ] Add controlled sample-KB seeding and compare hybrid retrieval against the frozen 20-query baseline.
- [x] Add local PostgreSQL acceptance coverage for tenant isolation, roles, versioning, publication/rollback, idempotency, immutable metadata, archived retrieval and citation access; [ ] run it green and extend atomic-indexing/concurrency coverage.
- [x] Add a dedicated M5 CI workflow for unit checks, ONNX runtime smoke, clean local Supabase migration/security assertions and PostgreSQL lifecycle tests; [ ] verify corrected workflow green and add M0–M4 regression evidence before M5 closeout.

### First implementation slice — committed, validation pending

- Added forward-only migration `20270101001000_m5_kb_versions_hybrid.sql`: immutable `kb_document_versions` metadata, forced RLS, app_api SELECT/INSERT/UPDATE only, a draft-to-published transition trigger, HNSW cosine index and GIN full-text index.
- Tightened `kb_chunks_read` so requesters see only the active published version; admins/owners can inspect drafts and historical chunks.
- Added `src/m5_knowledge.py`: UTF-8/1 MB validation, heading-aware chunking, 384-dimensional finite-vector validation, serialized tenant document/version writes, draft publication, immediate rollback-as-new-version, archive, and org-filtered RRF retrieval.
- Added `src/m5_api.py` and mounted KB document routes in `src/web_app.py`. The M4 agent adapter now calls the hybrid retriever and ONNX query embedder; the legacy Chroma path is not yet removed.
- Added `get_onnx_embeddings()` using the existing `onnxruntime` dependency, plus unit tests for document validation, chunking, vector validation, strict request models and retrieval SQL tenant/published-version predicates.
- Added `.github/workflows/m5-knowledge.yml`; extended the local schema verifier to account for M3 migrations 009 and M5 migration 010 and assert version-table RLS/grants and hybrid indexes.
- **Not yet proven:** local migration replay, tests, ONNX model loading, live hybrid retrieval quality, tenant/role PostgreSQL behavior, atomic indexing under concurrency, citation UI, and baseline parity. Do not call M5 complete until these are evidenced.

### Initial architecture findings

- M2 migration already creates `kb_documents` and `kb_chunks`, including `vector(384)`, `tsvector`, organization-scoped composite foreign keys, and RLS foundations. M5 must extend these structures with forward-only migrations; do not edit applied migrations.
- Existing `src/retriever.py` opens a persistent Chroma collection and is not tenant-scoped. It is the legacy path to replace only after the PostgreSQL retriever is validated.
- Existing `scripts/evaluate_retrieval.py` and `benchmarks/retrieval_golden.json` provide a 20-query source-labeled Recall@k/MRR@k smoke baseline. First capture a reproducible baseline; expand labels if the current benchmark is too coarse to support passage-level quality claims.
- The M4 agent retrieval adapter now calls the M5 organization-filtered pgvector + full-text RRF retriever; end-to-end model/citation regression remains pending.
- Existing knowledge content under `kb/` is a sample corpus. Import it as controlled sample data; do not make it globally visible across organizations.

### First implementation sequence

1. Capture the existing 20-query retrieval baseline and record environment/model details.
2. Inspect all KB-related RLS policies, grants, service helpers, embedding configuration, and M4 retrieval call sites.
3. Design forward-only schema changes for immutable version metadata, indexing state, and safe publication/rollback.
4. Complete tenant-scoped KB service/API PostgreSQL tests and atomic indexing/race coverage.
5. Validate ONNX embeddings and compare hybrid retrieval against the frozen baseline on the same sample corpus.
6. Complete request-scoped citation validation and M6 citation/passage UI after authorization tests pass.

### 2027-01-01 — M5 first backend slice

- Added migration `20270101001000_m5_kb_versions_hybrid.sql` on `product/v1`; it is forward-only and does not edit earlier migrations.
- Added immutable KB version metadata, transition enforcement, HNSW/GIN indexes and requester-only-current-published-chunk RLS.
- Implemented tenant-scoped KB service and authenticated API handlers for document lifecycle operations.
- Added ONNX embedding adapter, bounded Markdown chunking, 1 MB and 200-document limits, and RRF hybrid retrieval; switched the M4 retrieval adapter to use it.
- Added initial unit tests and a dedicated M5 CI workflow. CI runs are queued/in progress at this log point; no pass claim is made.
- No hosted database, deployment, or `main` branch changes.

## 16. Execution log

### 2026-12-31 — Initial intake and M0 reconnaissance

- Read the complete uploaded Product Build Specification (523 lines).
- Saved the project objective and quality rules to persistent assistant memory.
- Located GitHub repository `Shubham-Agarwal-arc/agentic-workflow-desk`; confirmed administrative write permission.
- Inspected branch list and current tree. Bootstrap branch HEAD: `25c624d10cf5c64a7b04882882fae62ec19f6bd6`.
- Confirmed PR #1 remains open/unmerged.
- Created `product/v1` from `project/bootstrap`.
- Created and verified this living ledger at `docs/PROGRESS.md`; initial ledger commit: `5a28fee9109d839d573a50a243467e6bf25fb1dd`.
- Inspected README, deployment/readiness docs, auth/API, ticket DB adapters, graph, retrieval, ingestion, migrations, environment templates, tests, and workflows.
- Verified latest available CI at that SHA: backend fast tests passed, Firestore emulator passed, frontend build passed. Existing backend workflow excludes integration, LLM, and Firestore-integration tests.
- Identified that `docs/DOSSIER.md` and `docs/PRODUCT_SPEC.md` are absent from the inspected repository tree.
- Confirmed current app remains a single-user prototype and found the missing-ticket audit FK defect.
- No application source code changed, no hosted database modified, and no deployment performed.
- **M0 closeout:** recovered and committed the full dossier and specification; local Supabase clean replay and schema assertions passed; Gitleaks full-history scan passed; frontend lint/type-check/build passed; Python baseline passed (63 passed, 1 skipped, 6 deselected); Firestore emulator selection passed (2 passed, 69 deselected). Discrepancy register committed in `docs/M0_AUDIT.md`. No hosted DB/service was changed and no production deployment or merge was performed.
- **Next exact action:** implement a forward-only audit `target_id` migration and repository changes; add SQLite legacy-schema migration tests and PostgreSQL integration tests; verify the migration against a disposable local Supabase stack.


### 2027-01-01 — M1 acceptance and closeout

- Final M1 PostgreSQL regression workflow [#53022194697](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53022194697) completed **success** on branch `product/v1` at code/test head `020852ae2c06eadc75733abd2301b5184d0b850a`.
- The workflow reset to the original migrations, reproduced the prior missing-ticket FK failure, inserted a real ticket and audit event, applied the M1 migration with `supabase migration up --local` without resetting the database, and passed assertions for text target_id, legacy ticket_id removal, no resource FK, target index, RLS, all three migration versions and historical audit backfill.
- SQLite/PostgreSQL/non-live-LLM test run: **74 passed, 1 skipped, 6 deselected in 8.85s**. Local Supabase cleanup passed.
- Added explicit SQLite failure-injection coverage for rollback of the schema rebuild, in addition to missing-ticket FK reproduction and ticket/audit write rollback. This test was included in the passing run.
- Added `docs/M1_HOTFIX.md` and updated the checklist. No tests/security controls were weakened; no existing migration was edited.
- No hosted Supabase migration, production/preview deployment, merge to `main`, or hosted service change was performed.
- **Next exact action:** begin M2 with organization/membership/role schema, tenant constraints, RLS policy design and app_api role on isolated local Supabase only.

### Future log entry template

For each task performed, append:
- **Task / milestone:**
- **Change made:**
- **Files / systems affected:**
- **Tests executed and exact results:**
- **Security / regression review:**
- **Commit / CI evidence:**
- **Remaining blockers:**
- **Checklist items changed:**

### 2027-01-01 — M1 started: source review and defect confirmation

- Confirmed branch HEAD `aaa465a5857c5fd43a4588c20d3a40f042912f14`; M0 tracker and audit report are present.
- Re-read M1 acceptance criteria and inspected `src/supabase_repository.py`, `src/db.py`, both existing immutable SQL migrations, repository tests, Supabase local config, and the M0 validation workflow.
- Confirmed the concrete defect: `get_ticket_for_user()` writes a caller-supplied `ticket_id` into `ticket_audit_events.ticket_id` even when no matching owned ticket exists; the existing PostgreSQL FK rejects the insert. The SQLite schema did not enforce the FK, so it failed to model this production behavior.
- Design selected: add a forward-only migration that backfills and replaces the audit FK column with nullable plain-text `target_id`; preserve actor in `subject`, and preserve historical numeric targets as text. Migrate existing SQLite files without dropping audit history, and turn on SQLite FK enforcement for the legacy reproduction test.
- No hosted database or deployment has been touched.


### 2027-01-01 — M1 implementation and regression coverage committed (verification pending)

- Added forward-only migration `supabase/migrations/20270101000100_fix_ticket_audit_target_id.sql`: backfill previous ticket IDs as text, remove the audit FK column, add nullable `target_id`, enforce a bounded target length, and add a target index. RLS is preserved.
- Updated PostgreSQL repository writes and audit reads to use `target_id`; actor remains in `subject`. Existing ticket response contracts are unchanged.
- Updated SQLite storage to enable FK enforcement, migrate legacy SQLite audit tables without losing events, and use the same `target_id` event contract.
- Added SQLite tests that reproduce a legacy FK rejection with enforcement on, then verify the upgrade preserves the historical event and allows a missing-ticket lookup to be audited.
- Added loopback-only PostgreSQL integration tests for owned, unowned and missing IDs, audit schema/FK shape, and transaction rollback when audit insertion fails. Tests skip rather than infer a database URL; they explicitly reject non-loopback hosts.
- Added a dedicated M1 CI workflow: reset to legacy migrations, reproduce the old PostgreSQL FK failure, seed a pre-migration audit event, apply the pending migration without resetting data, assert backfill/schema/history, and run the broader non-live-LLM test suite against local Supabase/PostgreSQL.
- No hosted Supabase connection, production migration, deployment, or main-branch merge was performed.
- **Pending:** CI must prove CLI migration application, data backfill, PostgreSQL tests, SQLite regression tests, and the full non-live-LLM regression suite before M1 can close.

### 2027-01-01 — M1 test-harness safety and rollback hardening

- Kept the runtime PostgreSQL adapter TLS-required by default; added an explicit no-TLS option only for loopback test hosts, with a unit test proving remote hosts cannot use it and environment configuration still defaults to `sslmode=require`.
- Moved SQLite initialization and legacy table migration inside the connection rollback/close guard.
- Added SQLite atomicity coverage proving a ticket insert rolls back when its audit insert fails.
- Updated the PostgreSQL integration harness to use the explicit loopback-only connection mode; no production environment setting is relaxed.
- M1 CI runs are queued/in progress; no pass claim recorded yet.

### 2027-01-01 — M1 first CI feedback and correction

- First M1 workflow run (commit `d64a24ab`) reproduced the legacy PostgreSQL FK rejection, applied the forward migration, and passed new-schema/migration-history assertions.
- Its combined test step reported **66 passed, 1 skipped, 6 deselected, 4 errors**. All four errors were PostgreSQL connection setup errors: the first version of the test fixture used the production TLS-required default against local Supabase Postgres, which does not expose TLS on its loopback port. This is a test-harness mismatch, not a reason to weaken production TLS.
- Corrected the repository to allow `sslmode=disable` only when an explicit constructor call targets `localhost`, `127.0.0.1`, or `::1`. `from_environment()` still uses `sslmode=require`.
- Corrected PostgreSQL integration fixtures to use loopback-only no-TLS and added unit coverage that rejects SSL downgrade for non-loopback hosts and confirms environment configuration remains TLS-required.
- A fresh full M1 CI run on the corrected commit is pending; M1 remains open until it passes.

### 2027-01-01 — M1 hotfix documentation

- Added `docs/M1_HOTFIX.md` describing the confirmed root cause, forward-only migration, SQLite compatibility path, PostgreSQL adapter changes, regression coverage, CI strategy, prior failed-run diagnosis, and explicit hosted-service safety boundary.
- Current M1 acceptance run is workflow [53020891265](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53020891265) on commit `583361bdf86a7d3619aefd4a7fdcd7ca6621f234`; it is still in progress. No M1 completion claim is made.

### 2027-01-01 — M1 PostgreSQL CI made self-contained

- Added `scripts/verify_m1_migration.py`, which uses the test-only psycopg dependency and refuses any non-loopback database host. It reproduces the legacy FK failure, seeds a pre-migration audit row, and verifies target_id type, absence of FKs, index, RLS, migration ledger, and historical-event backfill.
- Removed the workflow's apt-installed `psql` dependency. The database verifier now runs in Python against the same local-only DSN as integration tests.
- Added branch-scoped CI concurrency to cancel stale M1 workflow runs, preventing intermediate commits from competing with the current acceptance run.
- **Pending:** the current head's M1 workflow must still pass before closing M1.

### 2027-01-01 — M1 SQL-shell verification issue and correction

- The intermediate workflow run `53020891265` passed local stack start and legacy migration reset, but failed in the inline `psql DO $$` reproduction block: GitHub Actions shell logging/execution reduced the dollar-quoted delimiter and PostgreSQL received `DO $`. The migration itself was not reached in that run.
- Replaced inline shell SQL/apt-installed `psql` with `scripts/verify_m1_migration.py`, using psycopg, loopback-only URL enforcement, and explicit `sslmode=disable`. The script seeds legacy audit history, reproduces the expected FK rejection, and validates the migrated schema/history.
- Updated the M1 workflow to use the verifier; the new workflow run is pending/in progress. No acceptance claim recorded yet.

### 2027-01-01 — M0/M1 database verifier consolidation

- Updated the M0 clean-reset workflow to validate the current M1 schema and all three migrations. Its fresh database assertions now use `scripts/verify_m1_migration.py assert-empty`, so the workflow is no longer tied to the removed `ticket_id` FK index.
- Added an `assert-empty` mode to the shared verifier for tables, RLS flags, current indexes, target_id text column, three migration versions, and zero ticket/audit rows.
- Both M0 and M1 DB verification now avoid inline dollar-quoted SQL and apt-installed `psql`; both use loopback-only psycopg.
- Existing fast backend and Firestore workflows passed again on the product branch (runs [53021371609](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53021371609) and [53021371588](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53021371588)). M1-specific PostgreSQL acceptance is still pending.

### 2027-01-01 — SQLite schema-upgrade atomicity

- Code review found that SQLite DDL must be explicitly enclosed in a transaction for the audit-table rebuild to roll back if the data-copy step fails.
- Added an explicit transaction immediately after enabling SQLite foreign keys; the existing context manager commits on success and rolls back/closes on error.
- Added failure-injection coverage using a malformed legacy audit table: the copy must fail, the original schema must remain, and the temporary replacement table must not remain.
- This is additional M1 durability coverage; the current M1 acceptance run will include these changes through branch-scoped rerun.

### 2027-01-01 — M0 clean-reset verifier dependency fix

- The clean-reset M0 workflow successfully started local Supabase and applied all three migrations, but the Python verifier failed at import because that job did not install psycopg.
- Added Python 3.11 setup and `requirements.supabase.txt` installation to the M0 local database job. The M1 job already installs the same dependency.
- The schema/migration itself passed reset; only the verifier process lacked its driver. A fresh M0 run is triggered by the workflow change.


### 2027-01-01 — M2 implementation draft resumed

- Recovered the M2 draft blobs from the previous session and confirmed they were not committed to `product/v1`.
- Reviewed the original bootstrap and M1 migrations before extending the schema. The M2 migration retains a zero-row guard and replaces only the empty prototype tables.
- Strengthened the implementation with composite organization-scoped references for audit actors and usage users, a serialized last-owner guard, and requester ticket-content update protection.
- Updated CI orchestration so the M0 clean rebuild validates the latest M2 schema, the M1 workflow isolates its original three-migration chain, and M2 has a dedicated disposable local Supabase job.
- **Validation status:** implementation remains in progress. No M2 CI result is claimed yet. No hosted Supabase database, production deployment, or `main` branch has been changed.
- **Next exact action:** run M2, M1 and M0 workflows against disposable local Supabase stacks and fix any failures before accepting M2.


---

## 16. 2027-01-01 execution log

- M2 accepted on `product/v1` after the dedicated local-Supabase workflow passed all 13 `app_api` PostgreSQL security tests, schema/role/grant/RLS verification, and the legacy-table empty preflight.
- M0 clean migration/schema workflow and general test/Firestore workflows passed on the same M2 implementation commit.
- Triggered a fresh M1 regression workflow on the latest branch commit to re-check the preserved three-migration path; that workflow is in progress while M3 work begins.
- M3 starts with the current Starlette/Pydantic application and the new M2 tenant pool. The legacy `/api/chat` endpoint remains unchanged until the replacement workflows are integrated and tested.
- No hosted Supabase, Vercel, Render, production/preview deploy, or `main` branch changes are authorized or performed.


### 2027-01-01 — M3 first service/API slice implemented; acceptance pending

- Re-verified the product branch before M3 work: M0 baseline audit, M1 forward-only audit fix, and M2 multi-tenant schema/security all have recorded acceptance evidence. M0 residual exclusions (live-model and most Firestore integration coverage) remain explicitly excluded, not silently promoted to passing.
- Confirmed M2 local PostgreSQL workflow, M0 clean migration/schema workflow, general Python workflow, and Firestore workflow were green on the M2 closeout head. M1's dedicated workflow was re-triggered by later migration changes and must be checked again.
- Added forward-only migration 20270101000300_m3_service_primitives.sql. It adds a private RLS-protected quota counter table, atomic quota function, safe current-user membership listing, organization-scoped auth email lookup, race-safe ticket numbering, and requester resolved-ticket reopen RLS support.
- Added src/m3_services.py with tenant-bound membership checks, ticket create/list/detail/update/comment, version conflict handling, state transitions, transactional idempotency for ticket/comment creation, ticket quota enforcement, persistent chat quota reservation primitive, audit events, and transactional notification outbox writes.
- Added src/m3_api.py with strict Pydantic models, generic request-ID error envelopes, optional JWKS verification with conservative remote Auth fallback, and the current versioned /v1/me and ticket endpoints. Mounted these routes in src/web_app.py and included PATCH/CORS headers.
- Added unit and local PostgreSQL tests for strict validation, role hierarchy, idempotency body conflicts, concurrent duplicate ticket creation, state transitions, stale versions, requester restrictions, non-member 404 behavior, audit/outbox rows, and persistent quota buckets.
- Added .github/workflows/m3-services.yml to apply the complete migration chain to disposable local Supabase and run the M2/M3 security and service tests. Updated M0/M2 schema verification for the fifth migration and 16th application table. Updated the M1 workflow to keep the M3 migration out of its isolated three-migration regression path.
- Added docs/M3_SERVICES_API.md and docs/HANDOFF.md. Signing-key confirmation and production app_api credential remain human-managed blockers; no secret was written.
- **Not accepted yet:** workspace/invitation/conversation/member/admin/export/deletion routes; full route × role matrix; global token budget and coordinated CHAT_ENABLED switch; edge/Auth IP limits; full idempotency coverage for every create; full API quota enforcement at the chat entry point; and passing M3 acceptance evidence. These remain unchecked.
- CI run for the initial M3 workflow was queued as run 53083705918. Later source/test changes were committed after that run was queued; inspect the latest branch-head run before using it as acceptance evidence.
- No hosted database migration, production/preview deployment, hosted configuration change, or merge to main was performed.
- **Next exact action:** inspect M3 workflow output on the latest branch head, fix failures without weakening controls, then add the remaining M3 route/service workflows and role/concurrency acceptance tests before closing M3.


### 2027-01-01 — M3 workspace/invitation slice and CI isolation hardening

- Extended M3 with idempotent workspace creation, serialized three-owner-workspace quota, invitation creation, seven-day token expiry, SHA-256 token-hash storage, email-bound single-use invitation acceptance, and an invitation email-outbox record. Added user-scoped idempotency storage for pre-membership flows.
- Added migration 20270101000400_m3_user_idempotency.sql and 20270101000500_m3_revoke_browser_idempotency_grants.sql. The latter explicitly revokes browser-role access to the new idempotency table.
- Added API routes POST /v1/orgs, POST /v1/invitations/accept, and POST /v1/orgs/{org_id}/invitations.
- Added PostgreSQL acceptance coverage for workspace idempotency, invitation acceptance, agent assignment, requester close/reopen permissions, concurrent duplicate ticket creates, persistent quota buckets, and denied ticket-read audit records.
- Important CI isolation correction: M2 must test only its own migration, while M3 tests the full seven-migration chain. The M2 workflow now moves M3 migrations aside for its legacy-empty preflight and excludes tests marked m3_services. The schema verifier now supports both the isolated four-migration M2 state and the full seven-migration M3 state. M1 isolates all M3 migrations.
- The first M3 CI attempt failed before database startup because requirements.supabase.txt contained literal escaped newline characters. This was corrected to real line breaks. No database or test had run in that failed attempt.
- M3 remains **in progress**: invitation revocation/list, member/role management, conversation CRUD, remaining ticket/comment reads, full role × route matrix, all-create idempotency, global token budget/kill switch, edge/Auth rate controls, and full CI acceptance remain open.


### 2027-01-01 — M3 expanded API surface and quota controls

- Added organization administration services and routes for member listing, role/status updates, member suspension, owner transfer, invitation listing/revocation, audit reads and usage reads. Member removal suspends access rather than deleting membership history; self-suspension/removal is blocked.
- Added conversation create/list/read/delete and idempotent user-message persistence. Ticket detail now returns RLS-filtered comments.
- Added migration 20270101000600_m3_global_token_budget.sql with global daily token reservation and settlement tables/functions. The tables have RLS/FORCE RLS and no direct app_api table grants; app_api can execute only the narrow reservation/settlement functions.
- Added global token budget service and PostgreSQL acceptance test for atomic reservation exhaustion/settlement. Added CHAT_ENABLED environment kill switch to the legacy chat endpoint; M4 must integrate reservation/settlement around model inference and release reservations on failures/timeouts.
- Expanded M3 PostgreSQL tests for workspace idempotency, invitation creation/acceptance/revocation, conversation persistence, member governance, owner transfer, audit/usage reads and global token budgets.
- The schema verifier now supports the isolated M2 chain (4 migrations / 15 tenant tables) and full M3 chain (8 migrations / 19 application tables). M2 and M1 CI workflows isolate later M3 migrations; M2 excludes tests marked m3_services. M3 CI runs the complete eight-migration chain.
- **M3 is still not closed:** the latest full eight-migration CI run must pass, and any failures must be fixed. The global token budget reservation is a service primitive but not yet wired around model calls; edge/IP and Auth provider limits remain external configuration; organization export/deletion and account deletion are later release work.


### 2027-01-01 — M3 invitation outbox cancellation hardening

- Added migration 20270101000700_m3_cancel_revoked_invitation_email.sql. Accepting an invitation automatically cancels any unsent invitation email; admin revocation uses a narrow SECURITY DEFINER function that cancels the outbox entry and deletes the pending invitation atomically.
- Updated InvitationService to use the database revocation function and added regression assertions for cancellation on both acceptance and revocation.
- Updated M1/M2 CI isolation to exclude migration 007 from their historical milestone runs; the full M3 workflow applies all nine migrations.
- M3 remains open pending current CI results and any fixes they require. No hosted services were changed.


### 2027-01-01 — M3 workspace/membership audit completion

- Added migration 20270101000800_m3_membership_audit.sql. Workspace creation now records organization.created, and invitation acceptance records membership.joined in the same transaction as the membership insert.
- Added acceptance assertions for both audit events.
- The full M3 schema now contains ten forward migrations (M0–M2 chain plus six M3 migrations) and 19 application tables; M2/M1 regression workflows explicitly move all M3 migrations aside.
- M3 acceptance is still pending the current full-chain CI run; no milestone is marked complete solely from code being committed.


### 2027-01-01 — Current CI queue snapshot (not acceptance)

- M3 full-chain service/API workflow: run 53085107982 — queued.
- M2 isolated PostgreSQL security regression: run 53085324661 — queued.
- M1 isolated PostgreSQL audit regression: run 53085320892 — pending.
- M0 clean baseline workflow: run 53085321011 — queued.
- These are not passing results. Keep M3 open until the M3 job completes successfully and the M0/M1/M2 regression jobs confirm the isolation changes.


### 2027-01-01 — Revised M3 implementation

- Updated M3 outbox writes to serialize JSON in Python and bind it as typed JSONB; added exact outbox payload and transactional rollback assertions.
- Corrected RLS-aware owner governance, durable denied-update audits, quota isolation/rollback/concurrency, route/JWKS validation, UUID path normalization and keyset pagination.
- Reconciled product scope: KB lifecycle is M5; export and account/organization deletion are M7; actual inference token-budget integration is M4. These remain product requirements, not M3 completion claims.
- CI remains one disposable local Supabase/app_api job; pip cache is scoped to requirements.supabase.txt and concurrency is branch-scoped.
- Acceptance remains pending the full ten-migration M3 workflow and relevant isolated M0/M1/M2 regressions. No hosted database, provider configuration, production deployment or main merge was performed.


### 2027-01-01 — M4 foundation started while M3 one-hour soak runs

- Kept the M3 one-hour performance workflow untouched; M4 changes are isolated from its path filters so they do not cancel or restart the soak.
- Added `src/m4_agent.py` with a model-call token lifecycle: reserve global daily tokens before inference, settle provider-reported usage on success, and conservatively settle the full reservation on provider failure, timeout, or usage-accounting overrun. Verified caller and organization IDs are passed only from the server-side API boundary.
- Added bounded model output and timeout configuration in `src/model_provider.py`: 800 output tokens and 60 seconds by default, with hard configuration ceilings of 2,000 tokens and 120 seconds.
- Added `tests/test_m4_agent.py` for reservation ordering, successful settlement, provider error, timeout, provider usage metadata, over-reservation and invalid configuration. CI evidence is pending.
- Added `docs/M4_AGENT.md` to track M4 acceptance and the remaining work.
- **M4 remains in progress and is not wired into the versioned conversation route yet.** In-process tools, durable assistant messages, pending-action draft/confirm, and PostgreSQL race/tenant tests are still required. No claim of multi-turn end-to-end completion is made.
- Black-box and white-box testing remain deliberately deferred until the M3 one-hour soak and M4 implementation are both complete, per user direction.
- All changes remain on `product/v1`; no hosted database, deployment, or `main` branch changes.


### 2027-01-01 — M4 conversational orchestration and API slice

- Added bounded conversation-history construction (last 10 turns / 12,000-character hard ceiling), a maximum-three-round allowlisted tool loop, prompt-injection-safe system prompt, and citation collection limited to passages actually returned by the organization-scoped retriever.
- Added an interim Postgres full-text retriever that executes inside the verified tenant transaction and filters to the active organization, published documents, and current document version. M5 can replace ranking with hybrid pgvector/full-text without changing the M4 agent boundary. The legacy global Chroma adapter is deliberately not used by this route.
- Added `M4ConversationStore` to persist assistant responses and citations with the M3 conversation/message schema and user-scoped idempotency.
- Added `PendingTicketActionService` and a `draft_ticket` model tool. The tool is enabled only with server-injected pending-action service and conversation ID; it stores a draft only and returns a confirmation-required pending action. It does not insert a ticket.
- Added `src/m4_api.py` handlers for the versioned conversation turn and explicit action confirmation. They are intentionally not mounted in `src/web_app.py` until the M4 migration and local PostgreSQL acceptance are in place.
- Added `tests/test_m4_agent.py` coverage for token lifecycle, tool identity binding, history bounds, tool-round ceiling, tenant-scoped retrieval, assistant persistence orchestration, and draft-only action behavior.
- Added isolated `.github/workflows/m4-agent.yml` for the M4 unit and non-live-model regression suite. The current unit run was triggered on an earlier M4 foundation commit; the later orchestration additions still require a fresh run and must not be called green until the latest branch head is tested.
- **Remaining:** add the forward-only pending-action SQL functions with 15-minute expiry and atomic same-user/same-org one-time confirmation; run clean local Supabase migration and race/replay/tenant tests; mount the new routes; add explicit route-level tests; verify model/provider settings; run latest-head M4 CI. M4 remains open.
- The M3 one-hour soak continues independently; no M4 files are included in its path filter. No hosted database migration, deployment, or main merge was performed.


### 2027-01-01 — M0–M5 consolidated acceptance confirmed; M6 started

- Verified full white-box run [#53148664127](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53148664127) completed successfully on `43beca47b830e779dfd57eb8c477a0d45dcc27f9`.
- All 16 substantive workflow steps passed: full-history Gitleaks, hash-locked Python dependencies, frontend dependency install/lint/build, local Supabase startup, complete M0–M5 migration replay, schema/RLS/grants/index/migration-ledger assertions, backend suite, M5 ONNX embedding smoke test and cleanup.
- Backend result: **166 passed, 1 skipped, 6 deselected**. The legacy M1 repository integration file is excluded from the final M2–M5 schema job because M2 replaces its prototype schema; it remains covered by the isolated M1 regression workflow. No live-LLM claim is made.
- M6 scope and acceptance gates recorded in `docs/M6_WEB.md`: complete responsive requester/agent/admin/owner web experience, M5 knowledge UI and citations, authenticated API client, and W1–W8 end-to-end acceptance.
- M6 is **IN PROGRESS**. The current frontend is still a single-screen chat prototype; no screen or end-to-end acceptance is being marked complete yet.
- No hosted database, production deployment, or merge to `main` was performed.


### 2027-01-01 — M6.1 foundation implementation pushed; validation pending

- Added `frontend/lib/api.ts`: centralized bearer-token API client, typed safe error categories, request-ID propagation and idempotency-key helper. Organization scope remains in explicit API paths; no client-selected organization header is trusted.
- Updated the Next.js entry screen with a session-restoration state, authenticated `GET /v1/me` membership discovery, active-workspace selection and first-workspace creation through `POST /v1/orgs` using an idempotency key.
- Added responsive workspace onboarding/shell styles, visible focus treatment and reduced-motion handling.
- M6.1 implementation commits: `39da1a3`, `af15dac`, `c9366b5`, `197276a`. M6 scope and gates: `docs/M6_WEB.md`.
- Frontend, baseline, backend, Firestore and consolidated M0–M5 workflows were triggered on the latest M6.1 commit `197276a0a6140affc4aa48891fa2e7327c678391`; results are pending. Do not call M6.1 complete until the latest-head checks pass.
- The legacy `/api/chat` call remains in the current assistant screen as a temporary M6.1 compatibility path; M6.2 must replace it with persistent organization-scoped M4 conversation endpoints before requester chat is accepted.


### 2027-01-01 — M6.2 persistent requester conversation implementation pushed; validation pending

- Replaced the temporary legacy `/api/chat` browser call with organization-scoped M3/M4 conversation APIs: list/create/read conversations and post messages with idempotency keys.
- Added persistent recent-conversation navigation, history restoration on workspace selection, and tenant/session-change cache clearing.
- Added citation rendering and exact-passage retrieval through the tenant-scoped M5 citation endpoint; citations are displayed only when returned by the assistant API.
- Added pending-action cards with an explicit user confirmation button. Confirmation is never automatic; the API remains authoritative and rejects expired/consumed actions.
- Added loading, empty, error and retry-preserving message states plus responsive styles for conversation history, citations and confirmation cards.
- Implementation commits: `bd79c1c` (conversation API/UI) and `93ceda8` (responsive UI styles).
- Validation is pending on the latest head. Frontend run [#23](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53150280421) was superseded by the latest frontend run [#24](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53150292795). Do not mark M6.2 accepted until the latest frontend type-check/build and backend/M0–M5 regression results are reviewed.
- No hosted database, production deployment, or merge to `main` was performed.


### 2027-01-01 — M7 operations and data-lifecycle first slice

- Added forward-only migration `20270101001200_m7_data_lifecycle.sql` with an RLS-protected lifecycle request table and a separate non-superuser, non-BYPASSRLS `app_worker` role.
- Added an admin/owner-authorized organization export endpoint. Invitation token hashes and vector embeddings are excluded; the synchronous export is capped at 100,000 rows and returns an explicit 413 rather than silently truncating.
- Added user account-deletion requests with a seven-day cancellation window; the forward-only migration makes historical ticket requester IDs nullable so deleting a user preserves ticket records while anonymizing the requester. Active organization owners must transfer ownership or schedule organization deletion first.
- Added owner-only organization deletion with exact-name confirmation, a seven-day grace period, immediate soft deletion to stop workspace access, and cancellation before processing.
- Added worker functions for 90-day inactive-conversation and one-year audit retention, plus due organization hard deletion. Added a separate worker entry point for Supabase Auth Admin account deletion; credentials and scheduler are not configured by code.
- Added `tests/test_m7_lifecycle.py`, `.github/workflows/m7-lifecycle.yml`, `docs/M7_OPERATIONS.md`, and M7 environment placeholders.
- **Validation pending:** local migration replay and M7 PostgreSQL tests must pass before M7 acceptance. Account-deletion worker still requires human-configured `app_worker` credentials and Supabase Auth Admin key; backup-retention policy and independent restore drill remain human tasks. Large asynchronous exports remain a follow-up.
- M3 one-hour soak remains a separate in-progress workflow. M7 work is on `product/v1` only; no hosted database, deployment, production scheduler, or `main` branch was changed.

### 2027-01-01 — M7 operations follow-through

- Added a Resend-compatible email outbox worker for invitation and ticket notification templates, with bounded retries and dead-letter marking after ten failures. Raw outbox payloads remain excluded from organization exports.
- Added restrictive HTTP security headers, token-protected low-cardinality Prometheus request metrics, and a 60-second cached readiness probe against the versioned tenant database pool and model provider.
- Added unit tests for email template escaping and metrics authentication/security headers. External monitoring/alert routing, production scheduler secrets, provider credentials, and backup-retention/restore policy remain operator tasks.

- Hardened account deletion to remove the user's queued/sent notification outbox rows before deleting the Auth identity, and added a 30-day purge for sent/dead-lettered outbox records.
