# M0 baseline audit — 31 December 2026

**Repository:** `Shubham-Agarwal-arc/agentic-workflow-desk`  
**Branch:** `product/v1`  
**Audited baseline:** `project/bootstrap` at `25c624d10cf5c64a7b04882882fae62ec19f6bd6`  
**Scope:** repository/source inspection, source-document preservation, clean local Supabase migration replay, existing automated tests, CI, and secret scan. No hosted service or database was modified.

## Executive result

M0 baseline evidence is collected. The existing application is a single-user-scoped helpdesk prototype, not the multi-organization v1 product described in `docs/PRODUCT_SPEC.md`. The current two migrations replay successfully into an empty local Supabase/PostgreSQL stack. Current baseline automated checks pass, but the test commands intentionally exclude live-LLM tests and most Firestore integration tests; these are not claims that every test in the repository passed.

## Source documents preserved

- `docs/PRODUCT_SPEC.md`: complete approved 522-line Product Build Specification.
- `docs/DOSSIER.md`: complete 1,303-line engineering dossier (81,357 characters).

The dossier describes the state inspected on `project/bootstrap` at the audited baseline commit. Its historical hosting and deployment facts are not treated as current runtime verification.

## Baseline evidence

| Check | Result | Evidence |
|---|---|---|
| Python fast suite | PASS — 63 passed, 1 skipped, 6 deselected | GitHub Actions run [53017395951](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395951), job `fast-tests` |
| Python broader non-live-LLM suite | PASS — 63 passed, 1 skipped, 6 deselected | Run [53017395943](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395943), job `Python baseline` |
| Firestore emulator | PASS — 2 passed, 69 deselected | Run [53017395966](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395966`) |
| Frontend lint/type-check and production build | PASS | Run [53017395943](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395943), job `Frontend type-check and production build` |
| Full-history Gitleaks scan | PASS | Run [53017395943](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395943), job `Full-history secret scan` |
| Local Supabase CLI setup | PASS — CLI 3.8.0 installed | Run [53017395943](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53017395943) |
| Clean local migration replay | PASS — both migrations applied | Same run, job `Rebuild and inspect local Supabase migrations` |
| Local schema assertions | PASS — tables, RLS flags, indexes, migration ledger, empty data | Same job |
| Local Supabase shutdown | PASS | Same job |

The Python fast suite is the repository's existing command, `pytest -q -m "not llm and not integration and not firestore_integration"`. The broader M0 command is `pytest -q -m "not llm and not firestore_integration"`. Live-model tests remain excluded because they depend on external model availability/credentials. Firestore emulator tests report 69 deselected, so only the two marked emulator tests were run.

## Code/spec/dossier discrepancy register

| Area | Observed baseline | Product v1 requirement / risk | Planned milestone |
|---|---|---|---|
| Product tenancy | Ticket ownership is per Supabase Auth user; no organization/membership/role schema | Organization isolation and requester/agent/admin/owner roles are foundational | M2 |
| Authorization | Existing owner-scoped application SQL; privileged DB access may bypass RLS | Dedicated non-bypass app role and explicit RLS/grants, tested as that role | M2 |
| Auth | API validates tokens through Supabase Auth user endpoint | Local JWKS verification with issuer/audience/expiry checks and membership lookup | M3 |
| Ticket lookup audit | Missing ticket ID is written to a nullable FK field; a nonexistent target can violate the FK during audit insert | Audit target reference must not depend on target row existence | M1 |
| Ticket lifecycle | Ticket create/list/get exist; no full human agent queue, assignment, comments or status tools | Versioned state machine and role-gated agent workflows | M3 |
| Idempotency | Ticket creation has no idempotency key | Atomic request-hash/response persistence to prevent duplicate creates | M3 |
| Agent write safety | Current model tool path includes regex-based authorization and can call create tool | Model read/draft only; explicit user confirmation is the sole write authorization | M4 |
| Conversation state | Frontend sends only the current message; no durable conversation history in the API path | Persist tenant-scoped conversations/messages and support multi-turn history | M4 |
| MCP lifecycle | Per-user graph/MCP subprocess path | In-process service calls; optional shared supervised MCP adapter | M4 |
| Retrieval | ChromaDB + sentence-transformer over repository Markdown KB | Tenant-scoped PostgreSQL/pgvector + full-text hybrid retrieval and citations | M5 |
| KB lifecycle | Shared repository KB; no tenant-specific publishing/version management | Organization-scoped draft/preview/publish/rollback | M5 |
| Citations | API returns sources but frontend does not render them as structured citations | Permission-checked citation IDs and exact passage UI | M5/M6 |
| Frontend | Basic sign-in/chat prototype | Complete requester, agent, admin and owner workflows; responsive/accessibility and E2E coverage | M6 |
| Operations | Readiness does not prove inference; limited observability and worker lifecycle | Inference smoke check, outbox worker, alerts, retention, restore and load tests | M7 |
| Deployment/docs | Hosting docs and connected hosting facts have historically differed; bootstrap PR remains open | Clean-clone docs, staging/prod separation, release gates, human launch prerequisites | M8 / human gates |

## Database baseline

The isolated CI job started a local Supabase stack and applied, in order:

1. `20261226144207_initial_ticket_and_audit_schema.sql`
2. `20261226144223_index_ticket_audit_foreign_key.sql`

Assertions passed for `public.tickets`, `public.ticket_audit_events`, RLS enabled on both tables, indexes `tickets_user_id_desc_idx` and `ticket_audit_events_ticket_id_idx`, both migration versions recorded, and both tables empty in the clean baseline. The stack was stopped after the test. This did not connect to or mutate the hosted Supabase project.

## CI observations

- CI branch filters were extended to include `product/**`; backend, Firestore and frontend checks now trigger on the working branch.
- The M0 workflow is scoped to `product/**`, with documentation-only ledger updates ignored.
- The first M0 run exposed a bad CLI pin (`3.0.1`, unavailable); corrected to `3.8.0`. The subsequent clean migration job passed.
- Firestore workflow emits a deprecation warning for `actions/setup-java@v4` and Firebase tooling warns about Java versions below 25 for a future major release. This is cleanup, not a failing test.
- Existing Firestore test selection still leaves 69 tests deselected. Do not interpret this as broad Firestore coverage.

## Safety and change boundary

- Full-history Gitleaks scan passed; no secret findings were reported by the job.
- No secrets were printed or added to the repository.
- No production deployment, hosted database migration, hosted service configuration change, or merge to `main` was performed.
- M0 added source documents, local Supabase configuration, CI validation, and this audit record only. Application runtime behavior has not been changed.

## M0 acceptance status

**Evidence collection: complete.**  
**M0 can be closed as a baseline/audit milestone**, with the explicit exclusions above retained as follow-up validation items. Live-LLM testing, broader Firestore integration coverage, and the full product acceptance suite remain future work; they are not represented as passed.
