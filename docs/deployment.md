# Deployment

Provider-neutral container packaging; this is not a validated production deployment.

Build and run:
```sh
docker build -t agentic-workflow-desk:local .
docker run --rm --env-file .env.production -p 8000:8000 -v helpdesk-data:/app/data agentic-workflow-desk:local
```

Configure OIDC issuer, audience, JWKS URL, group claim, allowed groups, and explicit allowed hosts from the identity provider and ingress. Production issuer and JWKS URLs must use HTTPS. Keep secrets outside the image and repository. Mount persistent storage at `/app/data`.

Run one worker with the current SQLite backend; do not horizontally scale this version. Put it behind a trusted TLS gateway with distributed per-user and per-IP rate limiting, request timeouts, and network restrictions.

`/healthz` is liveness. `/readyz` checks Ollama `/api/tags` and SQLite connectivity. `POST /api/chat` requires an OIDC bearer token and a JSON body with `message`.

Before production, replace SQLite for multi-instance use, establish backup/restore and audit retention, validate the OIDC provider, and load-test MCP process cleanup. No hosting provider, identity tenant, or deployment target is assumed or validated.
