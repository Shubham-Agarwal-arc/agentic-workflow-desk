# M2 — Multi-organization tenancy and database security

## Scope

M2 replaces the empty single-user prototype tables with an organization-scoped helpdesk schema. It is a forward-only migration; the bootstrap and M1 migration history remain unchanged.

The migration refuses to proceed when either legacy `public.tickets` or `public.ticket_audit_events` contains rows. A non-empty database requires an explicit export and data migration plan; it must not be silently reset.

## Tenant model

The schema includes organizations, global user profiles, memberships, invitations, conversations, messages, pending actions, tickets, ticket comments, knowledge-base documents/chunks, idempotency keys, audit events, daily usage and an email outbox.

Tenant-owned relationships carry `org_id` and use composite foreign keys against the corresponding organization-scoped parent key. Message/conversation, ticket/requester/assignee, comment/ticket, KB chunk/document, invitation creator, audit actor, usage user and outbox recipient references cannot point across organizations. Audit event `target_id` remains nullable plain text and never references a live resource.

## Database roles and row security

- `app_api` is a backend-only login role with `NOSUPERUSER`, `NOBYPASSRLS`, and `NOINHERIT`. It does not own application tables.
- `anon` and `authenticated` have no direct table grants. App table access is through the server-side `app_api` role.
- Every app table, including global profiles, has RLS enabled and forced.
- Separate policies scope reads and writes using the active transaction's organization and user identity, with role-aware restrictions for requester, agent, admin and owner operations.
- Audit events are append-only for `app_api`; the role receives no UPDATE or DELETE grant.
- Organization bootstrap and invitation acceptance are narrow SECURITY DEFINER functions with public/browser execution revoked.
- The last-active-owner invariant is enforced by a trigger that serializes owner removal on the organization row.
- Requesters can change their own ticket status but cannot rewrite ticket content, priority, requester identity or assignment.

## Identity trust boundary

The custom transaction settings `app.user_id` and `app.org_id` are **not authentication credentials**. The trusted backend must validate the Supabase Auth access token, derive the user identity and organization membership from trusted server-side state, and set both settings with transaction-local scope on every request. The `app_api` database credential must never be shipped to a browser or exposed to end users. RLS protects against accidental query scope mistakes; it does not protect against an attacker who has stolen the backend database credential and can issue arbitrary SQL under that role.

The migration intentionally does not set a persistent `app_api` password. CI assigns a one-run random password. Production provisioning must inject a managed secret into the backend connection string before the application is switched to this role.

## Connection handling

`src/tenant_db.py` provides a bounded psycopg pool. Each checkout runs inside a transaction and sets the verified user/organization context with `set_config(..., true)`, so PostgreSQL clears it at commit or rollback. Prepared statements are disabled for compatibility with transaction pooling. SSL is required by default; disabling SSL is permitted only for loopback test databases.

## Local acceptance

The M2 workflow uses a disposable local Supabase/PostgreSQL stack only. It checks the legacy empty-table precondition, applies M2, verifies all 15 application tables have RLS and FORCE RLS, verifies role/grant constraints, and runs PostgreSQL tests through the actual `app_api` login.

Acceptance is not complete until the M2, M1 and M0 workflows all pass. No hosted database migration, production/preview deployment, or merge to `main` is part of M2 implementation.
