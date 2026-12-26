# Vercel deployment architecture

## Decision

Vercel is the selected hosting platform for the **web experience**, not for the current Python agent runtime. The repository currently has a Python Starlette API, LangGraph orchestration, MCP stdio subprocesses, ChromaDB, Ollama connectivity, and SQLite. Moving that entire process into Vercel Functions would create lifecycle, filesystem durability, subprocess, timeout, and persistence problems.

Recommended production split:

```mermaid
flowchart LR
  B[Browser] --> V[Vercel web app]
  V -->|OIDC session / short-lived API token| I[Managed OIDC provider]
  V -->|HTTPS + bearer access token| A[Private Python API container]
  A --> G[LangGraph agent]
  G --> M[MCP tool server]
  M --> P[(Managed PostgreSQL)]
  G --> R[(Managed vector store)]
  G --> L[Private inference endpoint]
  A --> O[Audit / logs / metrics]
```

## Responsibility boundaries

| Component | Responsibility | Deployment target |
|---|---|---|
| Web UI | User experience, session-aware UI, streaming chat presentation | Vercel |
| Identity | Sign-in, MFA, user lifecycle, OIDC discovery/JWKS, group/role claims | Managed OIDC provider |
| Agent API | JWT validation, authorization, request limits, graph execution | Long-running container service |
| MCP tools | Ticket operations with identity supplied only by trusted API context | Private service/process boundary |
| Transactional data | Tickets, migrations, idempotency, audit references | Managed PostgreSQL |
| Retrieval | Durable embeddings and metadata | Managed vector DB or PostgreSQL + pgvector |
| Model | Tool-calling inference | Private managed inference endpoint / GPU service |
| Observability | Redacted logs, metrics, traces, immutable audit export | Managed observability + audit sink |

Vercel Deployment Protection protects deployment URLs; it is not the user identity provider. A managed OIDC provider must issue tokens intended for this API.

## Authentication and request contract

1. Register the web application with the chosen managed OIDC provider. Use Authorization Code with PKCE, exact redirect/logout URLs, and least-privilege scopes.
2. Register a distinct API audience/resource. The web app obtains a short-lived access token for that audience. Do not send an ID token as an API access token.
3. Keep tokens in the provider's supported secure session mechanism; avoid browser localStorage. Prefer secure, HttpOnly, SameSite cookies for the web session and a server-side/BFF token exchange where the chosen framework supports it.
4. Send the API access token only over HTTPS in `Authorization: Bearer`.
5. The Python API independently verifies signature, algorithm allowlist, issuer, API audience, expiry, subject, and approved group/role claim. The API derives the ticket owner from the verified `sub`; never trust a browser-supplied `user`, `owner`, or tenant field.
6. Authorize each ticket read/write against the verified subject and tenant. Group membership is an entry gate, not a substitute for per-record authorization.
7. Return generic authentication failures; never log bearer tokens, cookies, authorization headers, or full sensitive prompts.

The current API has a configurable issuer/audience/JWKS/group contract and tests against generated local keys. A real provider and its claim mapping have **not** been selected or tested. Do not invent provider-specific environment variables until the provider is chosen.

## Network and runtime topology

- Vercel calls a public HTTPS API hostname protected by gateway/WAF controls, or a private connectivity option supported by the selected backend platform. Do not assume Vercel Functions can reach a private VPC without explicit networking.
- The API container runs outside Vercel with one process initially. Scale only after moving state out of SQLite and validating MCP session lifecycle.
- The API must reach the inference endpoint and vector store over private networking where possible. Never expose Ollama's unauthenticated port to the public internet.
- MCP tool execution must be isolated from untrusted request data, have explicit tool allowlists, deadlines, cancellation, and resource limits.
- Use a managed queue for long-running/background workflows rather than relying on a single HTTP request lifetime.
- Add idempotency keys for mutating ticket operations before enabling retries.

## Data and durability migration

The current SQLite database and local Chroma index are prototype storage, not multi-instance production storage.

Before scaling:
- Migrate tickets and audit references to managed PostgreSQL with schema migrations and connection pooling.
- Define tenant and subject ownership constraints in the database, not only in application code.
- Move vectors to a durable managed vector service or pgvector; define index rebuild and backup procedures.
- Store attachments and exports in private object storage with encryption and retention.
- Export audit events to an append-only/tamper-evident sink. Define retention, access reviews, and restore evidence.
- Test backup restore, migration rollback, data deletion, and disaster recovery.

## Vercel project setup

No Vercel project is currently connected for this repository, and the repository does not yet contain a dedicated frontend app. Do not create a misleading Vercel project that deploys the Python service as if it were a suitable serverless backend.

When the frontend exists:
- Create/connect a Vercel project with its Root Directory set to the frontend app directory.
- Connect the Git repository and use branch previews for review; keep production deployment restricted to the protected release branch.
- Set only public, non-secret API origin/configuration in browser-exposed variables. OIDC client secrets and API credentials must remain server-side.
- Configure Preview and Production redirect URLs separately in the OIDC provider.
- Add deployment checks so tests and protected preview smoke tests pass before production promotion.
- Pin the Vercel CLI version in any custom CI deployment workflow; scope `VERCEL_TOKEN` only to reviewed protected deployment jobs. Prefer Git integration if it meets the release process.

## Environment contract for the Python API

Set these in the backend platform's secret manager, not in Vercel's public frontend environment:

| Variable | Purpose |
|---|---|
| `OIDC_ISSUER` | Exact issuer URL from provider discovery metadata |
| `OIDC_AUDIENCE` | API resource/audience identifier |
| `OIDC_JWKS_URL` | HTTPS JWKS URI |
| `OIDC_GROUPS_CLAIM` | Exact claim name mapped by the provider |
| `ALLOWED_GROUPS` | Explicit group IDs permitted to use the helpdesk |
| `ALLOWED_HOSTS` | Exact API hostnames accepted by the app |
| `OLLAMA_BASE_URL` | Private inference endpoint; retain name until inference adapter is generalized |
| `OLLAMA_MODEL` | Pinned model identifier |
| `DATABASE_URL` | Add when PostgreSQL adapter/migrations are implemented |
| `VECTOR_STORE_URL` | Add when managed vector adapter is implemented |

Never put signing keys, client secrets, database passwords, provider admin tokens, or Vercel deployment tokens in source control or `NEXT_PUBLIC_*` variables.

## Rollout gates

1. Add a frontend app and connect its Vercel Preview project.
2. Choose the managed OIDC provider and validate a real staging tenant, including key rotation, audience, groups, logout, and outages.
3. Extract the API from local-only assumptions and deploy it as a long-running container with gateway protections.
4. Replace SQLite and local vector persistence; add migrations, backups, restore drills, and tenant-aware authorization.
5. Validate MCP subprocess/session lifecycle, prompt-injection defenses, tool idempotency, and load/cancellation behavior.
6. Add monitoring, immutable audit export, security scanning, SBOM, incident runbooks, and service objectives.
7. Run staging end-to-end tests through Vercel Preview and the real API; only then approve a production rollout.

## Current status

- Vercel hosting direction: selected for the frontend.
- Managed OIDC direction: selected; provider/tenant still unspecified.
- Vercel project/deployment: none found in the connected Vercel account for this repository.
- Backend hosting platform: not selected.
- Real OIDC integration, container build/deploy, and end-to-end staging smoke test: not yet validated.

This architecture is a deployment plan, not evidence that the application is production-ready.
