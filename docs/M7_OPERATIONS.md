# M7 — Operations and data lifecycle

## Implemented first slice

- Forward-only migration `20270101001200_m7_data_lifecycle.sql` adds lifecycle requests and a separate `app_worker` login role. The role is non-superuser and does not bypass RLS.
- Organization export is available to active admins and owners at `POST /v1/orgs/{org_id}/export`. Invitation token hashes, pending outbox payloads (which can contain raw invitation tokens), and embedding vectors are excluded.
- Account deletion can be requested by a signed-in user at `POST /v1/account/deletion-request` and cancelled before processing with `DELETE /v1/account/deletion-request`.
- Organization deletion is owner-only, requires an exact organization-name confirmation, is scheduled seven days ahead, and can be cancelled before processing:
  - `DELETE /v1/orgs/{org_id}` with JSON `{"confirmation_name":"exact name"}`
  - `POST /v1/orgs/{org_id}/deletion-request/cancel`
- The worker entry point is `python -m src.m7_worker`. It purges conversations inactive for 90 days, audit events older than one year, deletes due organizations, and processes due account deletion requests through the Supabase Auth Admin API.
- Worker environment variables are `M7_WORKER_DATABASE_URL` (the app_worker role), `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. Secrets must be configured in the deployment/scheduler secret store; never commit them.

## Safety and operational assumptions

- Account deletion uses a seven-day cancellation window as a conservative product default; the specification explicitly defines seven days for organization deletion but does not set an account-deletion grace period. Confirm this policy during legal/privacy review.
- Account deletion anonymizes historical ticket requester references to NULL (tickets remain available to agents) and cascades the user's memberships, conversations and profile. Account deletion is refused while the user is an active owner of any organization. The user must transfer ownership or schedule organization deletion first. The worker repeats the owner check immediately before calling Auth Admin.
- Organization deletion first sets `organizations.deleted_at`, stopping normal workspace access, then the worker hard-deletes the organization after the grace period. Cascades remove tenant records. The lifecycle request itself intentionally has no foreign key to the organization so completion evidence survives.
- The export endpoint is synchronous and bounded to 100,000 rows. Larger organizations receive HTTP 413 and require a managed export; asynchronous object-storage exports remain a follow-up before claiming unrestricted export support.
- Retention purge uses `conversations.updated_at` (90 days) and `audit_events.created_at` (one year). Closed tickets are retained until organization deletion, per the product specification.
- The worker must be scheduled at least daily. No live scheduler, hosted secret, database role password, or Supabase Auth Admin credential is configured by this commit.
- Database backups are outside this worker's scope. The post-deletion backup-retention and restore policy requires human/legal confirmation.

## Run locally

1. Apply the full migration chain to disposable local Supabase.
2. Set `AWD_TEST_DATABASE_URL` to the local postgres URL and run `pytest -q tests/test_m7_lifecycle.py`.
3. Set `M7_WORKER_DATABASE_URL` to a local app_worker connection and provide a local test Auth Admin credential before invoking the worker.
4. Never point this worker at hosted or production systems during development or CI.
