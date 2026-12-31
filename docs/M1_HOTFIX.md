# M1 — Missing-ticket audit foreign-key hotfix

**Status:** Implementation committed; final PostgreSQL CI verification pending.  
**Branch:** `product/v1`  
**Safety boundary:** all database work is confined to a disposable local Supabase/PostgreSQL stack. No hosted database, deployment, or `main` branch was modified.

## Root cause

The former `ticket_audit_events.ticket_id` column referenced `tickets(id)`. Both PostgreSQL and an SQLite database with foreign-key enforcement reject an audit insert referencing a ticket that does not exist. The owner-scoped lookup path nevertheless inserted the requested ticket ID even when its query returned no row. A nonexistent-ticket lookup could therefore fail while writing its audit event instead of returning the intended non-disclosing not-found result.

The old SQLite adapter did not enable foreign-key enforcement, which masked the production defect in local tests.

## Schema correction

Added forward-only migration `20270101000100_fix_ticket_audit_target_id.sql`.

- Adds nullable `target_id text`.
- Backfills existing non-null `ticket_id` values using their decimal text representation.
- Adds a bounded-length constraint for non-empty target IDs (maximum 200 characters).
- Drops the legacy ticket foreign key, ticket-ID index, and `ticket_id` column.
- Adds partial index `ticket_audit_events_target_id_idx`.
- Leaves row-level security enabled and preserves the original migration files and existing audit rows.

The schema now distinguishes the actor from the resource reference: `subject` remains the actor identifier for user-scoped operations, and `target_id` stores the requested ticket identifier without requiring a corresponding ticket row.

## Application changes

- PostgreSQL repository ticket-create, ticket-read, and owner-scoped ticket-read audit inserts write the target as text.
- Audit listing returns `target_id`, not the removed FK column.
- SQLite connections enable foreign keys to mirror PostgreSQL behavior.
- Existing SQLite files are upgraded additively: the legacy audit table is rebuilt transactionally, preserving row IDs, actions, subjects, timestamps and ticket IDs as text.
- SQLite initialization/migration is covered by rollback/close handling. Existing ticket response shapes remain unchanged.
- Production PostgreSQL connections still require TLS by default. The only no-TLS path is an explicit constructor option for loopback integration tests; non-loopback hosts are rejected.

## Regression coverage added

### SQLite
- Verify a missing owner-scoped ticket lookup returns `None` and records the actor and missing target ID.
- Recreate the legacy SQLite schema with FK enforcement and reproduce the prior missing-target audit rejection.
- Verify the repository's automatic SQLite upgrade preserves the existing audit row and removes the old FK.
- Force audit creation to fail and verify the ticket insert is rolled back.

### PostgreSQL
The tests are guarded by `AWD_TEST_DATABASE_URL` and refuse non-loopback hosts. They cover:
- Owned lookup returns the ticket and emits a target audit record.
- Unowned lookup returns `None` without disclosing ticket contents and records the target.
- Missing ID returns `None` and records a target ID despite no matching ticket row.
- The new audit target is text and the audit table has no resource foreign key.
- A failed audit insert rolls back the corresponding ticket creation.

### CI workflow
`.github/workflows/m1-postgres.yml` creates a local Supabase environment, applies the original migrations only, proves that the old schema rejects a nonexistent ticket ID, and seeds a legacy audit row. It then applies only the pending forward migration (without resetting existing rows), verifies the backfill and schema, and runs the SQLite/PostgreSQL regression suite plus all non-live-LLM tests.

## Validation history

The first M1 CI attempt reproduced the old FK rejection and passed the forward migration/schema assertions. Its test stage produced 66 passed, 1 skipped, 6 deselected, and 4 PostgreSQL setup errors because the integration fixture initially used the production TLS default against local Postgres, which does not expose TLS. That test-harness mismatch was corrected by adding explicit loopback-only no-TLS integration configuration. Production configuration remains TLS-required.

A subsequent workflow on the current branch head is the acceptance run. **Do not mark M1 complete until its migration, schema/backfill assertions, SQLite tests, PostgreSQL tests, and regression suite all pass.** Record the exact run URL and test summary here when available.

## Release boundary

No hosted Supabase project was changed. No production or preview deployment was performed. No original migration was edited. This hotfix does not address the broader tenancy, RLS role model, authorization, idempotency, or ticket lifecycle work scheduled for later milestones.
