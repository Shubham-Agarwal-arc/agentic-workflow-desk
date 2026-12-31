# M1 — Missing-ticket audit foreign-key hotfix

**Status:** COMPLETE — implementation and local PostgreSQL/SQLite acceptance checks passed.  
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

The iterative CI fixes and their failure causes are recorded in `docs/PROGRESS.md`. The final M1 acceptance workflow completed successfully:

- [M1 PostgreSQL audit regression — run 53022194697](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53022194697)
- Legacy FK reproduction and pre-migration audit-row seed: **PASS**.
- Pending forward-only migration applied without resetting the seeded row: **PASS**.
- New target schema, FK removal, index, RLS, migration ledger and historical backfill assertions: **PASS**.
- SQLite, PostgreSQL integration, and all non-live-LLM/non-Firestore-emulator tests: **74 passed, 1 skipped, 6 deselected in 8.85 seconds**.
- Local Supabase stack shutdown: **PASS**.

The PostgreSQL tests exercised owned, unowned and nonexistent ticket IDs; audit target recording; the absence of a ticket FK; and transactional rollback when an audit insert fails. SQLite tests reproduced the old FK failure with enforcement enabled, verified legacy data migration, verified a failed migration copy rolls back its schema changes, and verified ticket creation rolls back when its audit insert fails.

The one skipped test and six deselected tests remain accurately represented by the CI test output; no claim is made that live-LLM or Firestore-emulator coverage ran in this M1 job. The existing Firestore emulator and fast test workflows passed independently on the product branch.

**M1 acceptance is complete.** The forward migration remains local-test validated only; it has not been run against hosted Supabase.

## Release boundary

No hosted Supabase project was changed. No production or preview deployment was performed. No original migration was edited. This hotfix does not address the broader tenancy, RLS role model, authorization, idempotency, or ticket lifecycle work scheduled for later milestones.
