# Production readiness

## Implemented code paths
- OIDC bearer JWTs are verified against configured JWKS with an RS256/ES256
  algorithm allowlist and issuer, audience, expiry, issued-at, and subject checks.
- Group authorization requires an intersection with configured allowed groups.
- The graph overwrites model-supplied ticket-owner arguments with the authenticated
  subject bound to that graph instance.
- HTTP bodies are streamed and capped at 8 KiB before parsing; messages are
  limited to 4,000 characters.
- Host/group configuration is validated at startup; authentication errors are generic.
- Graph objects are cached by authenticated subject and cleared during shutdown.

## Unverified boundaries and remaining requirements
- Auth tests use generated local keys and mocked JWKS lookup. Provider discovery,
  key rotation, revocation, TLS, clock skew, and outages remain untested.
- The process cache is unbounded by subject count. MCP session/subprocess reuse and
  cleanup require repeated-call and shutdown verification.
- Configure per-subject and per-IP throttling at a trusted gateway; no distributed
  application rate limiter is included.
- SQLite is local single-writer storage. Backups, restore drills, migrations,
  encryption, retention, and tamper-resistant audit storage remain outstanding.
- `/readyz` checks configuration only; it does not probe Ollama, Chroma, or DB health.
- Docker packaging is unvalidated until built and smoke-tested in the target environment.
- Monitoring, alerting, incident response, scanning, and service objectives remain.

Do not call this project production-ready or expose it as a shared service until
the remaining controls are implemented and validated.
