# Deployment

Provider-neutral container packaging for a private OIDC-protected prototype.

## Build
```sh
docker build -t agentic-workflow-desk:local .
```

## Configure
Copy `.env.production.example` to a deployment-only env file. Set issuer,
audience, JWKS URL, allowed groups and explicit allowed hosts from the identity
provider and ingress. Configure `OLLAMA_BASE_URL` for an Ollama endpoint reachable
from the container, and mount persistent storage at `/app/data`. Do not commit
credentials or bearer tokens. Terminate TLS at a trusted ingress and restrict
network access; do not expose Ollama to untrusted networks.

## Run
```sh
docker run --rm --env-file .env.production -p 8000:8000 \
  -v helpdesk-data:/app/data agentic-workflow-desk:local
```

Run one worker only. Graph cache is process-local and SQLite is local single-writer
storage; do not horizontally scale this example. Configure per-subject and per-IP
rate limits at a trusted API gateway. Request bodies are capped at 8 KiB.

Endpoints: `/healthz` is liveness, `/readyz` checks configuration only, and
`POST /api/chat` accepts a JSON message with an OIDC bearer token. No hosting
provider is assumed and no deployment has been validated.
