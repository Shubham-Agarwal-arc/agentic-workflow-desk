# Production readiness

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

## Selected hosting direction
- Supabase Auth + PostgreSQL for identity and ticket persistence.
- Render for the Python API container.
- Vercel for a future frontend; this repository does not yet contain a frontend application.
- Local Ollama remains the development default. Hosted inference requires a private HTTPS tool-calling provider and a server-side API key.

## Remaining launch blockers
1. Add the Supabase PostgreSQL connection string to Render as a secret. Prefer the session pooler if the chosen Render network cannot reach the direct database endpoint. Require TLS.
2. Select and configure the remote inference provider. Verify tool-calling support, quotas, pricing, data retention, latency, and region.
3. Create the Render API service only after the database and inference secrets are ready; verify /healthz and /readyz and run authenticated create/list/get ticket smoke tests.
4. Build the browser frontend and deploy it to Vercel. Use Supabase Auth client-side with the publishable key only; never ship the database URL or any secret key.
5. Add distributed per-subject/per-IP rate limits, structured redacted logs, metrics, tracing, dashboards, alerts, incident response and dependency scanning.
6. Load-test MCP process/session creation, cancellation and shutdown; prove there are no orphaned subprocesses or leaked pipes.
7. Validate PostgreSQL connection pooling and limits, migrations, encrypted backups, restore drills, retention, and access controls.
8. Measure container image size, Chroma cold-start rebuild time, embedding download, memory, and model latency.
9. Run a real staging end-to-end test, including sign-up/sign-in, invalid/expired token rejection, cross-user ticket access denial, service restart, backup/restore and rollback.

Do not call the project production-ready or expose it as a shared service until these blockers have validation evidence.
