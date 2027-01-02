# M4 — Agent execution and confirmation boundary

**Status: IMPLEMENTED; CI ACCEPTANCE RUNNING.** This is not an acceptance certificate until the latest M4 workflow and affected regressions are green.

## Required behavior

1. Load bounded history from the authenticated user's organization-scoped conversation.
2. Retrieve only published knowledge in the active organization using the M5 hybrid retrieval adapter.
3. Expose only in-process, server-bound ticket read tools and a confirmation-gated ticket-draft tool.
4. Persist assistant responses and citations with the conversation, using idempotency to prevent duplicate assistant messages.
5. A draft remains a pending action. Ticket creation requires a separate authenticated confirmation by the same user, in the same organization, before its 15-minute expiry.
6. Confirmation is single-use and transactional: ticket creation, pending-action consumption, audit event, and email outbox insert commit or roll back together.
7. Reserve global daily tokens before inference and settle actual usage after success. Failed, timed-out, or unaccountable calls settle the full reservation conservatively.
8. Enforce bounded model output, history, tool rounds, request concurrency, and provider timeouts. The model cannot choose user or organization identity.

## Implemented on product/v1

- `src/m4_agent.py`: token reservation/settlement, provider usage parsing, conservative fallback estimation, bounded history, three-round allowlisted tool execution, tenant-bound read tools, draft tool, organization-scoped retrieval adapter, conversation orchestration, assistant persistence, and pending-action service.
- `src/model_provider.py`: validates and applies `MODEL_MAX_OUTPUT_TOKENS` (default 800, hard ceiling 2,000) and `MODEL_TIMEOUT_SECONDS` (default 60, hard ceiling 120).
- `src/m4_api.py`: versioned message and confirmation handlers.
- `src/web_app.py`: mounts the M4 conversation message handler at `POST /v1/orgs/{org_id}/conversations/{conversation_id}/messages` and confirmation at `POST /v1/orgs/{org_id}/pending-actions/{action_id}/confirm`.
- `supabase/migrations/20270101001100_m4_pending_actions.sql`: adds narrowly scoped SECURITY DEFINER functions for draft creation, listing, and confirmation. The `app_api` role cannot directly insert, update, or delete pending actions; browser roles cannot execute the functions.
- `tests/test_m4_agent.py`: unit coverage for token accounting, provider failure/timeout/overrun, identity-bound tools, history bounds, prompt-injection boundary, tool-round limits, tenant retrieval, conversation persistence/idempotency, pending drafts, and kill switch.
- `tests/test_m4_postgres_integration.py`: disposable-local-Postgres coverage for no ticket before confirmation, cross-tenant denial, concurrent single-use confirmation, expiry, audit/outbox atomic effects, and least-privilege grants.
- `.github/workflows/m4-agent.yml`: runs M4 unit and non-live-model regressions using the shared cached Python environment, plus a clean local Supabase migration replay and M4 PostgreSQL acceptance.

## Acceptance gates

- [ ] Latest M4 unit tests pass.
- [ ] Latest M4 PostgreSQL clean migration and transactional acceptance pass.
- [ ] Latest M0 and general regression workflows pass on the same head commit.
- [ ] M3 one-hour soak passes on the current compatible branch state.
- [ ] Only after M4 and the soak are complete: dedicated black-box and white-box testing.

## Safety boundaries

- Database acceptance uses disposable local Supabase in CI only.
- No hosted migration, production deployment, or merge to `main`.
- The model cannot execute ticket mutations. The authenticated confirmation endpoint is the authorization boundary.


## 2 January 2027 release audit

The latest product/v1 commit has no dedicated M4 workflow run in its push-run evidence. The implementation and tests are present, but this is not an acceptance certificate. The isolated M8 branch will execute the M4 unit and clean PostgreSQL acceptance workflow; record the resulting run here only after both jobs pass.


## Isolated release-branch verification (2 January 2027)

Run [53255271400](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53255271400) executed all M4-specific checks successfully: 25 M4 unit tests passed and the clean PostgreSQL migration/transactional acceptance job passed. The workflow was marked failed only because its broad regression suite includes tests/test_ci_commit_provenance.py, which intentionally asserts that the checkout is refs/heads/product/v1; this run was deliberately isolated on product/m8-release-hardening to avoid disturbing the active M3 soak. The provenance test is valid and is not weakened. The M4 workflow is adjusted so the full canonical-branch regression runs only on product/v1; M4 unit and PostgreSQL acceptance remain required on release branches. A successful rerun is still required to close the M4 workflow gate.
