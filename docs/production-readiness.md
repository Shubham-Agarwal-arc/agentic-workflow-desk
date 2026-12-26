# Production readiness

## Implemented application controls

- OIDC bearer JWT verification uses configured JWKS, an explicit RS256/ES256 allowlist, issuer, audience, expiry, issued-at, subject, and group checks.
- Invalid tokens return 401; JWKS/identity-provider failures return a generic 503. JWKS lookup runs off the ASGI event loop.
- Production startup requires HTTPS for issuer and JWKS endpoints.
- The graph overwrites model-supplied ticket-owner arguments with the authenticated subject before MCP execution.
- Request bodies are streamed and capped at 8 KiB; messages are capped at 4,000 characters.
- Graph construction is bounded to a 64-subject process-local LRU. HTTP graphs disable in-memory conversation checkpointing; CLI graphs retain local conversational memory.
- Concurrent model requests are capped per process, request execution has a timeout, and readiness probes Ollama and SQLite.

## Remaining launch blockers

1. Put the app behind a managed TLS gateway with distributed per-subject and per-IP rate limits, connection limits, request timeouts, and network ACLs. In-process concurrency limits are not distributed rate limiting.
2. Replace SQLite with managed transactional storage before multi-instance deployment; implement migrations, encrypted backups, restore drills, retention, and access controls.
3. Validate a real OIDC tenant in staging, including discovery, key rotation, group mapping, outage behavior, and revocation/logout policy.
4. Send audit events to a durable tamper-evident sink with retention, access review, and alerting. SQLite audit rows are mutable.
5. Load-test MCP process/session creation, cancellation, and shutdown; prove no orphaned subprocesses or leaked pipes remain.
6. Pin and evaluate the model, secure Chroma persistence, run prompt-injection and answer-grounding evaluations, and establish capacity limits.
7. Add structured redacted logs, metrics, tracing, dashboards, alerts, incident response, vulnerability scanning, SBOMs, and dependency update policy.
8. Build, scan, deploy, and smoke-test in the selected environment, including failover, backup/restore, restart, load, and rollback.

Do not call the project production-ready or expose it as a shared service until these deployment-specific blockers have owners and validation evidence.
