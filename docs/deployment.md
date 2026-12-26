# Deployment

## Current service boundary

The Python ASGI service is packaged as a provider-neutral container. It is **not** deployed as a Vercel Function. The current implementation depends on MCP stdio subprocesses, Ollama, ChromaDB, and local SQLite; these need persistent/long-lived service semantics and durable storage.

Build and run locally:

```sh
docker build -t agentic-workflow-desk:local .
docker run --rm --env-file .env.production -p 8000:8000 -v helpdesk-data:/app/data agentic-workflow-desk:local
```

Configure OIDC issuer, audience, JWKS URL, group claim, allowed groups, and explicit allowed hosts from the managed identity provider and ingress. Production issuer and JWKS URLs must use HTTPS. Keep secrets outside the image and repository. Mount persistent storage at `/app/data`.

Run one worker with the current SQLite backend; do not horizontally scale this version. Put it behind a trusted TLS gateway with distributed per-user and per-IP rate limiting, request timeouts, and network restrictions.

- `/healthz` is liveness.
- `/readyz` checks the configured inference provider and the selected SQLite or Firestore storage backend.
- `POST /api/chat` requires an OIDC bearer token and a JSON body with `message`.

## Selected target architecture

The budget-first backend direction is Google Cloud Run with request-based billing, zero minimum instances, and a maximum of one instance. Managed authentication is planned with Firebase Authentication using Google sign-in on the Spark plan. See [zero-cost deployment plan](zero-cost-deployment.md) for free-tier constraints, spend-cap requirements, and why the current SQLite/Chroma/Ollama service must not yet be deployed.

## Selected target architecture

Use Vercel for the future web UI and a separate container platform for the Python API/worker. Use a managed OIDC provider for sign-in and issue API-audience access tokens. The backend must continue validating issuer, audience, signature, expiry, and allowed group claims itself; Vercel deployment protection is not end-user authentication. Detailed design and rollout gates are in [Vercel deployment architecture](vercel-deployment.md).

Before production, replace SQLite with managed PostgreSQL, move vector retrieval to a durable managed store (for example pgvector), use a private reachable inference endpoint, establish backup/restore and audit retention, validate the real OIDC tenant, and load-test MCP process cleanup.

No Vercel project is currently connected, no backend container platform has been selected, and no deployment has been validated.


For a Cloud Run pilot, configure Firestore, a private OpenAI-compatible tool-calling inference endpoint (or an approved Ollama-compatible service), and CHROMA_DIR=/tmp/chroma. The KB index is rebuilt from the versioned kb/ Markdown files on first retrieval after a cold start. See the zero-cost deployment plan for remaining cost, cold-start, and staging gates.
