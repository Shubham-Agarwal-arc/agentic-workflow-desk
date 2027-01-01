# Production readiness

> **Release status: NOT APPROVED for production traffic.** The target recurring infrastructure budget is USD 0. No paid resources, hosted staging branches, or production database changes are authorised by this plan.

## Implemented application controls

- Supabase Auth bearer tokens are checked against the project's Auth user endpoint; the API accepts the verified Auth UUID as the caller identity.
- Invalid credentials are rejected; Auth service outages return a generic 503.
- The graph overwrites model-supplied ticket-owner arguments with the authenticated subject before MCP execution.
- Request bodies are streamed and capped at 8 KiB; messages are capped at 4,000 characters.
- Graph construction is bounded to a 64-subject process-local LRU. HTTP graphs disable in-memory conversation checkpointing.
- Concurrent model requests are capped per process and request execution has a timeout.
- SQLite, Firestore and Supabase PostgreSQL repositories share the same ticket-tool contract.
- Supabase Postgres uses parameterized SQL and transactionally writes ticket creation plus audit events.
- Ticket tables have RLS enabled; browser roles have no grants or policies. The API connects using a server-side database URL and applies owner-scoped SQL.
- The Next.js client exists under `frontend/`; it uses the Supabase publishable key in the browser and calls the Python API with the user's access token.
- The Next.js build is configured for static export. CI must prove that the `out/` artefact is produced before a Pages release.

## Zero-recurring-cost target architecture (candidate, not provisioned)

1. **Frontend — Cloudflare Pages static export.** Build from `frontend/` with `npx next build` and publish `frontend/out`. This is static asset hosting; no server-side Next.js functions are required by the current route tree. The production environment must set `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, and `NEXT_PUBLIC_API_URL` at build time.
2. **API and M7 worker — one Oracle Cloud Always Free Ampere A1 VM.** Oracle currently documents up to 2 OCPUs and 12 GB RAM for Always Free A1 in the tenancy's home region. Run the API and worker as separate unprivileged services; run the worker through a systemd timer rather than a paid background-worker product. Keep Postgres and internal Supabase ports inaccessible from the public internet.
3. **Database and Auth — decide after a resource benchmark.** The existing managed Supabase Free project has a 500 MB database allowance, no automatic backups, and can pause after a week of low activity. Self-hosted Supabase avoids that pause but loses managed backups/PITR and other platform features. Its published minimum is 2 CPU cores and 4 GB RAM; recommended is 4 cores and 8 GB+. A 2-OCPU free VM is only the minimum CPU allocation, not the recommended production size. Do not migrate until memory, connection, restart, and restore tests pass.
4. **TLS and ingress.** Use a single HTTPS reverse proxy and expose only required public ports. Let's Encrypt supports short-lived IP-address certificates (160 hours); automatic renewal and expiry alerting must be tested before using an IP address as the API origin. Do not use a temporary quick tunnel as the production endpoint.
5. **Email.** Keep the M7 outbox and retries. A no-cost email provider quota may be used only after its current limits, sender verification, data handling, and rate-limit behavior are checked. The worker must remain safe when email delivery is unavailable.
6. **Backups.** Implement encrypted, checksummed PostgreSQL backups to a separate storage target with explicit retention and deletion. Keep an additional offline copy for critical data. A backup is not accepted until a restore drill has rebuilt a disposable database and passed schema, RLS, and tenant-isolation checks.
7. **CI and staging.** Use disposable local Supabase/PostgreSQL containers in GitHub Actions for migration replay, M0-M7 white-box tests, black-box tests, tenant isolation and recovery rehearsals. Do not create a paid Supabase branch. The public repository's standard GitHub-hosted CI is the zero-cost test environment; it is not a production runtime.

## Zero-cost limits that remain material

- Oracle Always Free A1 is a single VM candidate, not a highly available architecture. Oracle documents that eligible free instances may be reclaimed when CPU, network, and (for A1) memory usage remain below specified thresholds over seven days. Capacity in the home region is not guaranteed.
- Self-hosted Supabase does not include managed backups or point-in-time recovery. Those controls have to be designed, operated, and restore-tested by this project.
- No zero-cost inference provider has been approved for confidential helpdesk content. Keep model choice and weights unchanged until an on-host model is benchmarked for answer quality, tool-call correctness, latency, and memory. Do not silently substitute a weaker model or send tenant data to an unvetted free API.
- One VM cannot provide node-level high availability. Zero recurring spend can preserve code-level controls and data-handling practices, but it cannot honestly promise a managed-service SLA, automatic failover, or uninterrupted availability.
- The free hosting accounts have not been connected or provisioned by this repository change. A resource must be visibly marked Always Free before it is created; no trial credits or paid-overage resources may be used.

## Release gates

1. Correct and pass historical M1/M2 migration replays; prove the M0-M7 migration chain from an empty local database.
2. Rehearse database upgrade against a disposable local database, including a backup, forward migration, rollback/forward-recovery decision, and restore validation.
3. Verify app_api/app_worker role flags, least-privilege grants, RLS/FORCE RLS, and cross-tenant denial using real database roles. Do not use the production database for acceptance tests.
4. Deploy the candidate API only after a free host is verified; test /healthz, /readyz, auth rejection, create/list/get, tenant isolation, restart, and resource limits.
5. Run the M7 worker independently; test idempotent retries, failed email delivery, account deletion safeguards, retention windows, and worker restart.
6. Publish the static frontend only after the exported artifact and browser E2E suite pass; verify CSP/security headers, CORS, HTTPS, magic-link redirects, and no server secrets in the bundle.
7. Complete encrypted backup, restore, retention/deletion, incident and credential-rotation drills. Keep the final sign-off blocked until there is evidence for every gate.

## Current live-resource state (last audited 2027-01-01)

- Supabase project is healthy but only the two December 26 bootstrap migrations are recorded in the live database; M1-M7 have not been applied there. The live database has not been changed by this readiness work.
- The existing Render service is on the legacy `project/bootstrap` branch and its Free instance plan is not approved for production use.
- The Vercel project has no production-target deployment. Its Hobby terms are limited to personal/non-commercial use, so it is not the production frontend target for this zero-cost plan.
- No OCI VM, Cloudflare Pages project, new worker, production secret, or external inference provider has been provisioned by this plan.

**Do not call the project production-ready or expose it as a shared service until every release gate has validation evidence.**
