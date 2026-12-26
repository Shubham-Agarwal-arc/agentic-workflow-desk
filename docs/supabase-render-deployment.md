# Supabase + Render deployment configuration

## Target architecture
- Supabase Auth issues user access tokens and owns identity.
- Supabase PostgreSQL stores ticket and audit rows.
- Render runs the Python ASGI API and LangGraph/MCP agent.
- Vercel hosts the Next.js browser frontend.

## Supabase configuration
The schema is tracked under supabase/migrations/. It creates public.tickets and public.ticket_audit_events. RLS is enabled and browser roles have no table grants or policies. The API uses a private PostgreSQL connection string, so the browser must call the Python API rather than accessing ticket tables directly.

Project URL: https://boeajysgnwkywovnjyql.supabase.co

In Supabase Dashboard, open Authentication -> URL Configuration and set:
- Site URL: https://agentic-workflow-desk.vercel.app
- Redirect URLs: https://agentic-workflow-desk.vercel.app/** and http://localhost:3000/**

Obtain the PostgreSQL connection string from Project Settings -> Database. Prefer the session pooler for hosted services if direct IPv6 connectivity is unavailable. Require SSL. Do not put the database password or connection string in GitHub, frontend variables, chat messages, or browser code. Add it directly as a secret in Render.

## Render environment
Set these server-side variables:
- SUPABASE_URL: https://boeajysgnwkywovnjyql.supabase.co
- SUPABASE_PUBLISHABLE_KEY: project publishable key
- SUPABASE_DB_URL: PostgreSQL connection string with SSL (secret)
- TICKET_STORAGE_BACKEND: supabase
- MODEL_PROVIDER: openai-compatible
- MODEL_BASE_URL: private HTTPS inference endpoint
- MODEL_NAME: tool-calling model identifier
- MODEL_API_KEY: inference provider secret
- ALLOWED_HOSTS: exact Render hostname and approved custom domains
- FRONTEND_ORIGINS: https://agentic-workflow-desk.vercel.app
- ENVIRONMENT: production
- CHROMA_DIR: /tmp/chroma

The inference provider must support tool calling. Check pricing, quota, retention policy, latency and data-region terms before using it. Never assume a free tier is unlimited. Do not deploy the API as production-ready until both the database URL and inference credentials are present and readiness succeeds.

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
The Next.js app lives in frontend/ and is deployed on Vercel:
- Project: agentic-workflow-desk
- Production alias: https://agentic-workflow-desk.vercel.app
- Deployment source: project/bootstrap at commit 6666648f6f0bbb63c3a4400e5b15ef5ca430ff62
- Build: successful (Next.js 16.5.3)

Vercel environment variables already configured:
- NEXT_PUBLIC_SUPABASE_URL
- NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY

NEXT_PUBLIC_API_URL must be added after the Render API URL exists. The API must allow the exact Vercel origin in FRONTEND_ORIGINS.

## Deployment status and remaining gates
- Frontend: Vercel deployment is READY. This deployment was built from project/bootstrap; PR #1 remains open and unmerged.
- CI: frontend, backend tests, and Firestore emulator workflows all passed on commit 6666648f6f0bbb63c3a4400e5b15ef5ca430ff62.
- Database: Supabase schema and migrations are applied. RLS is enabled with no browser policies by design.
- API: not deployed. The private SUPABASE_DB_URL and model inference endpoint/key are not available to the deployment tools. Do not paste secrets into chat; add them directly in Render's secret environment settings.
- Authentication: allowlist the Vercel URL in Supabase Authentication -> URL Configuration before testing email magic links.
- End-to-end: still requires a real authenticated user and a real, authorized data smoke test. Do not create synthetic tickets in the production database.
