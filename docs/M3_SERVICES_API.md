# M3 — Transactional services and versioned API (implementation in progress)

**Branch:** product/v1  
**Scope of this slice:** tenant-scoped ticket services and the first versioned HTTP routes.  
**Status:** implementation exists; acceptance remains pending until the clean PostgreSQL workflow and the preserved M0/M1/M2 workflows pass.

## Implemented

- Added src/m3_services.py on top of the M2 TenantConnectionPool. Every service transaction receives verified user and organization IDs and rechecks active membership under RLS.
- Added workspace creation, invitation creation and email-bound invitation acceptance, plus ticket create/list/detail/update/comment service operations.
- Added optimistic ticket version checks and the specified transitions:
  - Agent/admin/owner: open → in_progress/closed; in_progress → open/resolved; resolved → in_progress/closed.
  - Requester: close own open ticket; reopen own resolved ticket within 14 days.
- Added role checks for agent queue access, internal notes, assignment and priority changes.
- Added transaction-scoped idempotency for workspace, invitation, ticket and comment creates/acceptance. Canonical request hashes are stored with results; a key reused for another body returns 409; expired keys can be reused.
- Added M3 migrations 20270101000300 through 20270101000800 for service primitives, user idempotency, browser-grant revocation, global token budget, invitation email cancellation and membership audit:
  - race-safe organization ticket-number allocation through a narrow SECURITY DEFINER function;
  - organization-scoped email lookup that does not grant app_api direct access to auth.users;
  - current-user membership listing for GET /v1/me;
  - atomic persistent quota counters for per-user minute/day, organization day, per-user ticket/day and per-organization invitation/day buckets;
  - global daily token-budget reservation/settlement with no direct app_api table access;
  - RLS on the quota table and no direct table grants to app_api;
  - requester RLS allowance for resolved-ticket reopen, with the 14-day check kept in the service;
  - user-scoped idempotency storage for pre-membership workspace and invitation acceptance flows;
  - serialized three-workspace owner quota;
  - explicit browser-role privilege revocation on the new idempotency table.
- Added transactional audit events for workspace creation, invitation-driven membership joins, ticket create/update/comment, member governance and not-found ticket lookups.
- Added transactional outbox entries for ticket creation, status changes, public agent comments and invitations. Accepted or revoked invitations cancel any unsent invitation outbox entry. Email delivery itself remains a later worker milestone.
- Added strict Pydantic request models and generic request-ID error envelopes for the routes currently mounted.
- Added optional asymmetric Supabase JWKS verification. Remote Auth /auth/v1/user validation remains the default until the project's signing-key type is confirmed; do not switch to JWKS mode based on assumption.
- Mounted GET /v1/me; POST /v1/orgs; invitation create/list/revoke/accept; member list/update/suspend and owner transfer; audit and usage reads; conversation create/list/read/delete and user-message persistence; ticket create/list/read/update and comments.
- Added bounded database-pool configuration and application shutdown cleanup.
- Added an environment-controlled CHAT_ENABLED kill switch and a global daily token-budget reservation service; model-path reservation/settlement integration remains part of the M4 agent request flow.
- Added unit and local PostgreSQL acceptance tests for strict request validation, role hierarchy, idempotency, concurrent duplicate creates, ticket state transitions, stale versions, requester restrictions, tenant not-found behavior, audit/outbox atomicity and persistent quota counters.

## Deliberately not claimed complete

The M3 checklist remains open. The following API/workflow items are not yet implemented or fully accepted:

- Workspace creation endpoint with idempotency and the three-workspace quota.
- Invitation creation/revocation endpoint, email-bound accept route and invitation quota.
- Full conversation CRUD and message routes.
- Organization export/deletion, account deletion request and any remaining administration endpoints.
- Full API role × route matrix and all route-level unknown-field/error/pagination tests.
- Complete enforcement of all chat quotas at the chat entry point; the persistent quota primitive and service reservation method exist, but the legacy /api/chat path remains unchanged until M4 moves chat into the tenant-aware service path.
- Model-path integration and guaranteed settlement/release of global token reservations when inference succeeds, times out or fails. CHAT_ENABLED is currently an environment-level switch and must be set consistently across API instances.
- Edge/IP and Supabase Auth rate limits; these require hosting/provider configuration and are not simulated as cross-instance controls.
- Confirmed asymmetric signing-key configuration and production JWKS mode.
- Full M3 acceptance and milestone commit.

## Safety boundary

All migration and service tests use disposable local Supabase/PostgreSQL only. Do not run this migration against hosted Supabase, deploy the API, alter Render/Vercel settings, or merge to main as part of M3. The app_api password and production DATABASE_URL remain human-managed secrets.
