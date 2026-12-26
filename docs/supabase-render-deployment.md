# Supabase + Render deployment configuration

## Target architecture
- Supabase Auth issues user access tokens and owns identity.
- Supabase PostgreSQL stores ticket and audit rows.
- Render runs the Python ASGI API and LangGraph/MCP agent.
- Vercel will host the browser frontend after one is added to this repository.

## Supabase configuration
The schema is tracked under supabase/migrations/. It creates public.tickets and public.ticket_audit_events. RLS is enabled and browser roles have no table grants or policies. The API uses a private PostgreSQL connection string, so the browser must call the Python API rather than accessing ticket tables directly.

In Supabase Dashboard, obtain the project URL, publishable API key (sb_publishable_...), and PostgreSQL connection string. Prefer the session pooler for hosted services if direct IPv6 connectivity is unavailable. Require SSL. Do not put the database password or connection string in GitHub, frontend variables, chat messages, or browser code. Add it directly as a secret in Render.

## Render environment
Set these server-side variables:
- SUPABASE_URL: project URL
- SUPABASE_PUBLISHABLE_KEY: project publishable key
- SUPABASE_DB_URL: PostgreSQL connection string with SSL
- TICKET_STORAGE_BACKEND: supabase
- MODEL_PROVIDER: openai-compatible
- MODEL_BASE_URL: private HTTPS inference endpoint
- MODEL_NAME: tool-calling model identifier
- MODEL_API_KEY: inference provider secret
- ALLOWED_HOSTS: exact Render hostname and approved custom domains
- ENVIRONMENT: production
- CHROMA_DIR: /tmp/chroma

The inference provider must support tool calling. Check pricing, quota, retention policy, latency and data-region terms before using it. Never assume a free tier is unlimited.

## Service commands
Build: pip install --require-hashes -r requirements.txt && pip install -r requirements.supabase.txt -r requirements.inference.txt
Start: uvicorn src.web_app:app --host 0.0.0.0 --port $PORT --workers 1
Health check: /healthz
Readiness check: /readyz

The repository Dockerfile installs optional Supabase and inference dependencies. Render's free service plan sleeps when idle and has resource limits; it is suitable for a demo, not an availability guarantee. Confirm current plan limits before exposing the service.

## Security
- Supabase Auth's /auth/v1/user endpoint validates each bearer access token before the API accepts the returned UUID.
- The API uses that UUID as ticket owner; it does not trust a user field from the model or browser.
- Database credentials remain server-side.
- The API's private DB connection role can bypass RLS; authorization is therefore enforced in the application repository by owner-scoped SQL. Keep this service isolated, restrict Render dashboard access, and do not expose the DB URL.
- Browser access to ticket tables remains revoked. Do not add broad anon or authenticated grants/policies without redesigning the access model.
- Configure exact allowed hosts and rate limiting before public launch.

## Frontend
A Next.js client application lives in frontend/. It uses Supabase Auth email magic links, the publishable key in browser code, and sends the user's access token to the Python API. Configure these Vercel variables: NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, and NEXT_PUBLIC_API_URL. Set FRONTEND_ORIGINS on Render to the exact Vercel origin. The API CORS allowlist intentionally rejects wildcard origins.

## Deployment status
The application adapter and configuration are committed, but a live Render deploy is not marked complete until the private database URL and inference credentials have been entered into Render's secret store and a real authenticated smoke test passes. The frontend is scaffolded under frontend/. The Vercel project and deployment are still pending because the source branch is not yet the repository's production branch and API secrets have not been configured.
