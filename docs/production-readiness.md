# Production readiness

## Implemented application controls

- OIDC bearer JWT verification uses configured JWKS, an explicit RS256/ES256 allowlist, issuer, audience, expiry, issued-at, subject, and group checks.
- Invalid tokens return 401; JWKS/identity-provider failures return a generic 503. JWKS lookup runs off the ASGI event loop.
- Production startup requires HTTPS for issuer and JWKS endpoints.
- The graph overwrites model-supplied ticket-owner arguments with the authenticated subject before MCP execution.
- Request bodies are streamed and capped at 8 KiB; messages are capped at 4,000 characters.
- Graph construction is bounded to a 64-subject process-local LRU. HTTP graphs disable in-memory conversation checkpointing; CLI graphs retain local conversational memory.
- Concurrent model requests are capped per process, request execution has a timeout, and readiness probes Ollama and SQLite.

## Selected hosting and identity direction

- **Budget-first backend:** Google Cloud Run request-based billing, scale-to-zero, maximum one instance, and small CPU/memory limits. A billing account is required; free-tier overages can be billed. Do not deploy until an applicable spend cap is verified.
- **Managed identity recommendation:** Firebase Authentication with Google sign-in on Spark; do not use generic OIDC/SAML providers on Spark for a larger free pilot because their free daily-active-user allowance is much smaller. The API still needs Firebase JWT verification and trusted custom group claims.
- **State migration:** an optional Firestore ticket/audit adapter and reproducible cold-start Chroma rebuild from versioned KB files are implemented. They still require emulator/staging validation, correct IAM/index configuration, and cold-start/memory measurement before a pilot.
- See [zero-cost deployment plan](zero-cost-deployment.md) for cost controls, quotas, and blockers.

## Selected hosting and identity direction

- **Web UI:** Vercel, when a web frontend is added. The current repository is a Python service and has no connected Vercel project.
- **Authentication:** managed OIDC. The provider/tenant is intentionally not hard-coded; its issuer, API audience, JWKS URI, group claim, and approved groups must be selected and validated in staging.
- **Python API:** separate long-running container service. Do not deploy this current service as a Vercel Function because it relies on MCP stdio subprocesses, persistent local data, and model/vector dependencies.
- **Persistence:** managed PostgreSQL plus durable vector storage before multi-instance operation; object storage or a managed audit service for immutable audit exports.

See [Vercel deployment architecture](vercel-deployment.md) for trust boundaries and environment configuration.

## Remaining launch blockers

1. Select and provision the managed OIDC tenant; test authorization-code flow with PKCE, API audience, issuer/JWKS rotation, group mapping, session expiry, logout/revocation policy, and provider outage behavior.
2. Provision the Vercel frontend project and Cloud Run backend service only after the billing/spend-cap gate is verified. Configure TLS, private inference access, distributed per-subject/per-IP rate limits, connection limits, request timeouts, and network ACLs.
3. Replace SQLite with managed transactional storage before multi-instance deployment; implement migrations, encrypted backups, restore drills, retention, and access controls.
4. Send audit events to a durable tamper-evident sink with retention, access review, and alerting. SQLite audit rows are mutable.
5. Load-test MCP process/session creation, cancellation, and shutdown; prove no orphaned subprocesses or leaked pipes remain.
6. Select and pin a private tool-calling inference provider, measure cold-start embedding downloads and memory, run prompt-injection and answer-grounding evaluations, and establish capacity limits.
7. Add structured redacted logs, metrics, tracing, dashboards, alerts, incident response, vulnerability scanning, SBOMs, and dependency update policy.
8. Build, scan, deploy, and smoke-test in the selected environment, including failover, backup/restore, restart, load, and rollback.

Do not call the project production-ready or expose it as a shared service until these deployment-specific blockers have owners and validation evidence.


## Additional implementation completed

- Optional Firestore repository with transactional numeric ID allocation, user-scoped queries, and application audit events.
- Firestore Emulator integration tests and a CI workflow; production IAM and billing remain unverified.
- Firestore client rules deny all direct browser/mobile reads and writes; server access uses Google Cloud IAM.
- Chroma index fingerprinting and rebuild from the versioned Markdown KB after a cold start.
- Inference provider interface for local Ollama and optional OpenAI-compatible HTTPS endpoints.
- Firebase ID-token claim compatibility test using representative RS256 claims and the Firebase issuer/audience format.
