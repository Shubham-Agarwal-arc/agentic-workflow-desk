# Runtime configuration reference

This file reflects the environment variables read by the current API, graph,
model-provider and M7 worker code. Example files contain placeholders only.
Inject credentials through the deployment host's secret manager; never commit
real values or copy server credentials into the frontend.

## API process

| Variable | Required | Purpose |
|---|---|---|
| `ENVIRONMENT` | No; defaults to production | Set to `development` only for local HTTP endpoints. |
| `SUPABASE_URL` | Yes | Supabase project URL used for Auth verification. |
| `SUPABASE_PUBLISHABLE_KEY` | Yes | Supabase publishable key used by server Auth calls. Not a service-role key. |
| `DATABASE_URL` | Yes | PostgreSQL URL for M3+ API; must use `app_api`, not `postgres`. `SUPABASE_DB_URL` is a legacy fallback. |
| `SUPABASE_JWT_MODE` | No; defaults to `remote` | Keep remote Auth user verification unless asymmetric signing/JWKS is confirmed. |
| `SUPABASE_JWKS_URL` | Conditional | Required only when `SUPABASE_JWT_MODE=jwks`. |
| `ALLOWED_HOSTS` | No; explicit host list recommended | Comma-separated hostnames; configure the exact API host. |
| `FRONTEND_ORIGINS` | No; explicit origin list recommended | Comma-separated browser origins; production origins must use HTTPS. |
| `CHAT_ENABLED` | No | Set false to disable chat without removing API health routes. |
| `DB_POOL_MIN_SIZE`, `DB_POOL_MAX_SIZE`, `DB_POOL_TIMEOUT_SECONDS`, `DB_SSLMODE` | No | PostgreSQL pool and TLS settings. |
| `DAILY_TOKEN_BUDGET` | Optional | Daily model-token budget when configured. |

## Model provider

- `MODEL_PROVIDER=ollama`: uses `OLLAMA_BASE_URL`, `OLLAMA_MODEL` and
  `OLLAMA_TIMEOUT_SECONDS`; appropriate for local development.
- `MODEL_PROVIDER=openai-compatible`: requires `MODEL_BASE_URL`,
  `MODEL_NAME`, and `MODEL_API_KEY`. The URL must be HTTPS outside local
  development. Do not use an unreviewed provider for tenant data.
- `MODEL_TIMEOUT_SECONDS` and `MODEL_MAX_OUTPUT_TOKENS` bound hosted calls.

## M7 worker (separate process)

The API web process does not run the lifecycle/email worker automatically.
Configure a separate scheduler/worker process with:
`M7_WORKER_DATABASE_URL` (least-privileged `app_worker` role),
`SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` for the account-deletion
operation. Email delivery additionally needs `EMAIL_API_KEY` and
`EMAIL_FROM`; `EMAIL_API_URL` defaults to the Resend endpoint and
`FRONTEND_BASE_URL` supplies action links. Protect the metrics endpoint with
`M7_METRICS_TOKEN`. These are unresolved operational handoff items, not
configuration that has been provisioned by this audit.

## Browser build variables

Only these values belong in `frontend/.env.*`:
`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, and
`NEXT_PUBLIC_API_URL`. Next.js embeds NEXT_PUBLIC values into browser assets.
Never put a database URL, service-role key, model key, worker credential or
metrics token in a NEXT_PUBLIC variable.

## Backend selector and legacy paths

`TICKET_STORAGE_BACKEND` selects the legacy `src.db` repository
(SQLite/Firestore/Supabase) used by the MCP ticket tool. The M3+ versioned API
uses its own PostgreSQL pool from `DATABASE_URL` (or the legacy
`SUPABASE_DB_URL` fallback); setting the selector alone does not configure
that API. The current agent graph still imports `src.retriever`, which uses
Chroma. M5's versioned knowledge API uses PostgreSQL hybrid retrieval, but the
old graph has not yet been switched over. Therefore Firestore and Chroma are
not safe to delete in this M8 change.

## Deployment findings

- Render service `agentic-workflow-desk` is on `product/v1`, Free plan,
  Singapore region, public ingress and `/healthz` health check. The latest
  inspected live deployment is baseline commit
  `a00cf92d557682c0e7fc090fb386146ae891f146`, not the M8 candidate.
- No candidate deployment, live migration, billing change, paid resource,
  production secret or production data mutation was performed.
- `docs/production-readiness.md` remains authoritative: production traffic
  is NOT APPROVED. See `docs/HANDOFF.md` for human-owned blockers.
