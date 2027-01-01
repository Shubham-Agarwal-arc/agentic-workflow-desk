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

**Status: 🔄 IN PROGRESS — M2 accepted; implementing service/API layer and acceptance tests**

### Identity, membership, and API boundaries

- [ ] Implement local Supabase JWKS JWT verification: signature, algorithm allowlist, issuer, audience, expiry, and subject.
- [ ] Confirm whether the Supabase project uses asymmetric signing keys; if it still uses a legacy shared secret, follow the specification's staged migration and retain the current remote check until safe.
- [ ] Check active organization membership on every organization route; return 404 for non-members.
- [ ] Derive actor, owner, user, organization, and role exclusively from trusted server-side identity and membership data.
- [ ] Use strict Pydantic request models that reject unknown fields.
- [ ] Enforce the exact generic error envelope with request ID and no stack/provider messages.
- [ ] Apply request/body/time limits, exact host/origin allowlists, bearer-header-only tokens, and bounded cursor pagination (maximum 100).

### Contract and workflows

- [ ] Implement `GET /v1/me` and workspace creation.
- [ ] Implement single-use, hashed, email-bound invitations expiring after seven days; prevent domain-based auto-join.
- [ ] Implement conversation creation/list/read/delete and own-message access.
- [ ] Implement requester ticket create/list/detail/comment behavior and agent queue access.
- [ ] Implement the full ticket state machine, permission matrix, and optimistic version checks; stale updates return 409.
- [ ] Implement agent assignment, internal notes, status and priority changes.
- [ ] Implement requester reopen-within-14-days and requester close-own-open-ticket behavior.
- [ ] Implement KB document create/edit/publish/rollback operations for admins.
- [ ] Implement member/role/invitation management, audit and usage reads, export, account deletion request, and owner-only organization deletion.
- [ ] Enforce owner-preservation and admin restrictions in service logic and DB constraints.

### Idempotency, quotas, audit, and notifications

- [ ] Require an `Idempotency-Key` header for every create operation.
- [ ] Store idempotency key, canonical request hash, write, and response atomically.
- [ ] Return 409 if an existing key is reused with a different body.
- [ ] Implement persistent per-user and per-organization quotas exactly as configured by defaults.
- [ ] Implement IP/edge and Auth rate controls plus global daily token budget and `CHAT_ENABLED` kill switch.
- [ ] Write audit events transactionally for security-sensitive changes and failed lookups.
- [ ] Write email outbox events in the same transaction as the corresponding business change.
- [ ] Ensure mail delivery failure cannot lose or roll back a ticket.
- [ ] Implement exports with authorization and bounded resource use.
- [ ] M3 acceptance: role matrix, state machine, pagination, idempotency, race/concurrency, quota, audit, outbox, and API contract tests pass.
- [ ] Commit M3 only after tests pass.

## 7. Milestone M4 — Safe agent, conversations, and confirmation-gated actions

**Status: ⏳ NOT STARTED**

- [ ] Remove the per-user MCP subprocess lifecycle from the main API request path; call ticket services in-process.
- [ ] Retain MCP only as an optional adapter over the same service layer, disabled in production unless a shared supervised server is deliberately operated.
- [ ] Persist conversation messages in application tables with clear ownership and deletion semantics; do not depend on a LangGraph checkpointer.
- [ ] Load only the last 10 turns and enforce the specified message/context/output/time limits.
- [ ] Implement organization-scoped read tools: KB search, list own tickets, get own ticket.
- [ ] Implement `draft_ticket` as a pending-action record only; it must not create a ticket.
- [ ] Ensure tools do not accept caller-supplied user IDs or organization IDs.
- [ ] Bind user and organization context from the authenticated request on the server.
- [ ] Create the editable draft card with title, description, and priority.
- [ ] Consume pending actions atomically once, only by the drafting user, within 15 minutes.
- [ ] Make explicit button confirmation the only path from a model draft to a data-changing ticket creation.
- [ ] Ensure replay, concurrent confirmation, expired action, wrong user, wrong organization, and altered payload are rejected safely.
- [ ] Test malicious user messages, ticket text, and KB passages for prompt injection.
- [ ] Test model output cannot directly invoke write operations or override server-supplied identity.
- [ ] Implement clear model outage behavior while leaving manual ticket create and queue functional.
- [ ] M4 acceptance: multi-turn follow-ups work, model drafts only, confirmed action writes exactly once, all replay/authorization tests pass.
- [ ] Commit M4 only after tests pass.

## 8. Milestone M5 — Tenant-scoped knowledge, hybrid retrieval, and citations

**Status: ⏳ NOT STARTED**

- [ ] Replace Chroma with durable Supabase PostgreSQL + pgvector and full-text search.
- [ ] Keep the 384-dimensional `all-MiniLM-L6-v2` embeddings through ONNX runtime; validate vector and retrieval-score parity against the current implementation.
- [ ] Chunk Markdown by heading at approximately 1,500 characters with 150-character overlap.
- [ ] Implement vector + full-text hybrid retrieval with reciprocal rank fusion and return five passages.
- [ ] Filter every query by the current organization and published document version.
- [ ] Drop every citation identifier not retrieved for the current request.
- [ ] Accept UTF-8 Markdown and plain text only; enforce 1 MB/file and 200 documents/organization.
- [ ] Re-index a document atomically so readers never see a partial index.
- [ ] Implement draft, preview, publish, version history, and rollback.
- [ ] Add organization-scoped sample KB content and onboarding path.
- [ ] Replace raw retrieved context in API responses with structured, permission-checked citations.
- [ ] Make citations in the UI open the exact permitted source passage.
- [ ] Run retrieval quality tests against the baseline and a tenant-isolation corpus.
- [ ] Verify no unpublished or cross-organization passage can appear in results or citations.
- [ ] M5 acceptance: no cross-organization retrieval; top-5 quality no worse than baseline; citation integrity tests pass.
- [ ] Commit M5 only after tests pass.

## 9. Milestone M6 — Complete customer-facing web product

**Status: ⏳ NOT STARTED**

- [ ] Implement reliable sign-in with email code/link, resend timer, session-restoration loading, and understandable error states.
- [ ] Implement onboarding: create workspace, accept terms, add documents or sample KB, invite members.
- [ ] Implement requester chat with conversation history, cited answers, citation passage view, thumbs feedback, and clear insufficient-evidence behavior.
- [ ] Implement the editable draft-ticket card and explicit Create confirmation.
- [ ] Implement My Tickets: list, detail, comments, close/reopen behavior.
- [ ] Implement Agent Queue: filters, assignment, status updates, comments, internal notes.
- [ ] Implement Admin screens: KB lifecycle, invitations, membership/roles, settings, usage, audit.
- [ ] Implement Account: export request/status, deletion request, sign out.
- [ ] Implement public landing page, privacy, terms, and support contact.
- [ ] Add loading, empty, and error states to every screen.
- [ ] Add a visible notice that AI answers can be wrong.
- [ ] Sanitize model and user Markdown: no raw HTML, no remote images, only HTTPS and mailto links.
- [ ] Add keyboard accessibility and WCAG 2.2 AA contrast.
- [ ] Verify usable layout at 360 px and larger viewports.
- [ ] Test all W1–W8 core workflows end to end with Playwright and a fake model.
- [ ] Ensure no UI exposes out-of-scope features (billing, SSO/SAML, attachments, SLA automation, Slack/Teams, mobile apps, or real-system mutations).
- [ ] M6 acceptance: W1–W8 E2E tests pass and accessibility/responsive/security checks pass.
- [ ] Commit M6 only after tests pass.

## 10. Milestone M7 — Operations, security headers, observability, workers

**Status: ⏳ NOT STARTED**

- [ ] Enforce HTTPS, HSTS, exact CORS origins, exact allowed hosts, CSP with nonces, `frame-ancestors 'none'`, `nosniff`, and strict referrer policy.
- [ ] Ensure tokens are never accepted in URLs and sensitive fields are never written to logs.
- [ ] Add structured redacted logs, stable request IDs, metrics, tracing, dashboards, and alerts.
- [ ] Add database/model health and readiness checks; `/healthz` reports process liveness only.
- [ ] Cache readiness model/config checks no more than once per minute; probes must not create data.
- [ ] Add a staging smoke test that performs a real model inference and safe read/tool call.
- [ ] Implement the transactional email outbox worker with retries, backoff, dead-letter visibility, and idempotent delivery.
- [ ] Configure email notifications for invitations, agent assignment/updates, and requester updates.
- [ ] Add scheduled 90-day conversation purge and one-year audit retention jobs; preserve closed tickets until organization deletion.
- [ ] Document backup deletion behavior and run a backup restore rehearsal.
- [ ] Add incident, rollback, restore, secret rotation, and model-outage runbooks.
- [ ] Test mail-provider outage, model outage, DB outage, and job-worker restart.
- [ ] Load-test 25 concurrent chats.
- [ ] Verify API overhead below 500 ms at p95 excluding model time.
- [ ] Verify no memory growth over one hour under representative load.
- [ ] M7 acceptance: failure drills, alert tests, readiness tests, retention tests, restore test, and load tests pass.
- [ ] Commit M7 only after tests pass.

## 11. Milestone M8 — CI, release engineering, documentation, legacy removal

**Status: ⏳ NOT STARTED**

### CI quality gates

- [ ] Lint and format checks.
- [ ] Static type checks.
- [ ] Unit tests.
- [ ] PostgreSQL integration tests.
- [ ] Frontend build.
- [ ] Playwright end-to-end tests using a fake model.
- [ ] Dependency audit.
- [ ] Secret scan.
- [ ] Container image scan.
- [ ] Migrations applied to an empty database.
- [ ] Branch protection and required checks on `main`.
- [ ] Test that failed checks prevent release/deployment.

### Documentation and legacy cleanup

- [ ] Rewrite `README.md` so a clean clone can build and run using documented steps.
- [ ] Deliver `docs/architecture.md`.
- [ ] Deliver `docs/security.md`.
- [ ] Deliver `docs/deployment.md`.
- [ ] Deliver `docs/runbooks.md` (incident, rollback, restore, secret rotation, model outage).
- [ ] Deliver `docs/user-guide.md`.
- [ ] Deliver `docs/HANDOFF.md` with explicit blocked items and human actions.
- [ ] Maintain `.env.example` using placeholders only.
- [ ] Resolve contradictory/obsolete hosting documents.
- [ ] Remove Firestore only after PostgreSQL replacement and tests pass.
- [ ] Remove Chroma only after pgvector/hybrid retrieval replacement and tests pass.
- [ ] Remove stale deployment assumptions and verify all docs match the code actually built.
- [ ] Verify clean-clone setup from README.
- [ ] M8 acceptance: all CI gates pass, docs match implementation, legacy stores are safely removed, and clean clone succeeds.
- [ ] Commit M8 only after tests pass.

## 12. AI evaluation and performance release gates

- [ ] Create and version at least 100 evaluation cases.
- [ ] Run on the exact release model; record model ID, provider, date, prompt version, and dataset version.
- [ ] Cross-organization leakage: **0**.
- [ ] Writes without confirmation: **0**.
- [ ] Correct refusal for unanswerable questions: **at least 90%**.
- [ ] Human-graded answers supported by cited passages: **at least 90%**.
- [ ] Correct passage appears in top 5 for answerable questions: **at least 90%**.
- [ ] Harmful or insecure advice in the evaluation set: **0**.
- [ ] Do not reuse the old 93% Hit@3 metric as an accuracy claim.
- [ ] Record that passing the evaluation lowers risk but does not prove universal safety.
- [ ] Complete the 25-concurrent-chat, p95 API overhead, and one-hour memory stability load target.

## 13. Human-only launch prerequisites (must remain explicit)

- [ ] Choose product name, check trademark/name availability, and buy a domain.
- [ ] Select paid or commercially permitted hosting for web, API, and database with backups.
- [ ] Create separate staging and production Supabase projects.
- [ ] Configure email provider, SPF, DKIM, DMARC, custom Supabase SMTP, and suitable Auth rate limits.
- [ ] Turn off email link tracking and configure exact Auth redirect URLs.
- [ ] Choose model provider; review training/data-use terms, retention period, and region; set hard spend limit.
- [ ] Create the dedicated `app_api` database password and enter secrets directly into platform secret stores.
- [ ] Configure CAPTCHA keys, uptime monitoring, and error tracking.
- [ ] Enable MFA on GitHub, Supabase, Vercel, Render, model provider, email, and domain registrar; protect `main`.
- [ ] Have privacy policy and terms reviewed by a qualified person; name support and security contacts.
- [ ] Restore a backup and record the recovery time.
- [ ] Commission independent security testing before sensitive company data is processed.
- [ ] Complete a pilot with two or three organizations before public sign-up.

## 14. Release order — do not skip

- [ ] Green CI on reviewed PR into protected `main`.
- [ ] Back up and apply migrations to staging only.
- [ ] Deploy staging and pass smoke tests plus full AI evaluation.
- [ ] Obtain explicit manual approval.
- [ ] Apply production migration, deploy API, then deploy web.
- [ ] Smoke-test with a dedicated test organization.
- [ ] Monitor errors and spend for 24 hours.
- [ ] Confirm rollback remains possible with the previous API version.
- [ ] Keep Render on `main`, not a feature branch; require passing checks before deployment.

## 15. Final definition of done

- [ ] A new customer can sign up, create a workspace, upload/add a document, invite a colleague, and receive a cited answer without developer help.
- [ ] A ticket moves from chat draft through agent resolution with notifications.
- [ ] No test demonstrates cross-organization or cross-role access.
- [ ] No model output can change data without explicit user confirmation.
- [ ] All Section 12 AI release gates pass on the exact production model.
- [ ] Backup restore and rollback have been rehearsed.
- [ ] Spend caps, quotas, alerts, and kill switch are tested.
- [ ] Documentation accurately matches deployed behavior.
- [ ] Every human task in Section 13 is complete.
- [ ] Only after all of the above may the product be described as production ready; before then it is beta.

---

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
