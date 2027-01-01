# Agentic Workflow Desk

An IT-helpdesk agent prototype combining LangGraph, MCP, RAG with ChromaDB, and a configurable tool-calling model.

> Status: Supabase Auth and PostgreSQL adapters are implemented on the project branch. A live hosted API still requires the private Supabase database connection string and a configured remote inference provider. Do not expose it as production-ready until the deployment gates in docs/production-readiness.md pass.

## Architecture

```mermaid
flowchart TD
    U[Web client] -->|Supabase Auth access token| A[Python ASGI API]
    A -->|validate token with Auth API| S[Supabase Auth]
    A --> G[LangGraph agent]
    G --> R[Chroma retrieval]
    G --> M[MCP ticket tools]
    M --> P[(Supabase PostgreSQL)]
    P --> T[tickets + audit events]
    G --> L[Tool-calling model provider]
    A --> O[JSON response]
```

## Implemented

- Supabase Auth access tokens are validated against the Supabase Auth /auth/v1/user endpoint before a caller identity is accepted.
- The verified Supabase Auth user UUID is bound to ticket operations; model-supplied owners are overwritten at the graph boundary.
- Ticket persistence supports SQLite for local development, optional Firestore, and Supabase PostgreSQL.
- Supabase PostgreSQL operations use parameterized SQL and write ticket creation/audit records in one transaction.
- Database access is server-side only. The browser must never receive SUPABASE_DB_URL.
- Ticket tables have RLS enabled with no browser-facing policies or grants. The server connects using the private PostgreSQL connection string.
- Request bodies, message length, concurrency, and execution time are bounded.
- The model provider remains configurable: local Ollama for development or a private OpenAI-compatible HTTPS tool-calling endpoint for hosting.
- Chroma rebuilds its index from the versioned Markdown knowledge base when the local index is missing or stale.

## Hosting split

- Supabase: Auth + PostgreSQL.
- Render: Python API container.
- Vercel: Next.js frontend in frontend/; deployment is pending branch/secret configuration.

See docs/supabase-render-deployment.md and .env.production.example. Keep the database URL and inference key in Render's secret environment variables. Use only the Supabase publishable key in frontend code.

## Local development

Python 3.11+ and Ollama are required for the default local model.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements.txt
ollama pull llama3.1:8b
ollama serve
python -m src.main
```

SQLite remains the default local persistence backend. To use Supabase Postgres, install requirements.supabase.txt and set TICKET_STORAGE_BACKEND=supabase plus a private SUPABASE_DB_URL. To use M5 knowledge ingestion and hybrid retrieval, also install requirements.m5-onnx.txt after requirements.txt.

## Tests

```bash
pytest -q
```

The fast suite does not require live Supabase credentials, Ollama, or an embedding-model download. Hosted integration tests must be run against a dedicated staging project before production exposure.

## Important limitations

- Supabase Auth user validation currently calls the Auth user endpoint for each request; this is intentionally conservative and adds a network round trip. A future optimization can validate asymmetric JWTs locally against Supabase JWKS with key-rotation tests.
- PostgreSQL connection-per-operation is suitable for a small pilot; use Supabase's session pooler and tune connection limits for hosted workloads.
- The MCP subprocess lifecycle, model-provider quotas, Chroma cold-start memory, load, backups/restore, and deployment-specific rate limiting still need validation.
- The Next.js frontend is scaffolded under frontend/; the Vercel project and hosted API deployment are not yet configured.
- No secrets are stored in this repository.
