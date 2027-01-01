# M4 — Agent execution and confirmation boundary

**Status: IN PROGRESS.** This document tracks the implementation slice; it is not an acceptance certificate.

## Required behavior

1. Load a bounded history from the authenticated user's organization-scoped conversation.
2. Retrieve knowledge only within the active organization (the current Chroma adapter remains a temporary M4 dependency; tenant-scoped Postgres retrieval is M5).
3. Expose only in-process, tenant-bound read tools and a ticket-draft tool to the model.
4. Persist assistant responses and citations with the conversation.
5. Treat a draft as a pending action only. Ticket creation requires a separate authenticated confirmation request by the same user before the 15-minute expiry; consume once and atomically.
6. Reserve global daily tokens before inference and settle actual usage after success. Failed, timed-out, or unaccountable calls settle the full reservation conservatively.
7. Enforce model output, input/history, tool-round, and request-time limits. The model cannot choose user or organization identity.

## Implemented first slice (product/v1)

- `src/m4_agent.py` provides bounded model-call reservation/settlement, provider usage parsing, conservative fallback estimation, and timeout/error accounting.
- `src/model_provider.py` now validates and applies `MODEL_MAX_OUTPUT_TOKENS` (default 800, hard ceiling 2,000) and `MODEL_TIMEOUT_SECONDS` (default 60, hard ceiling 120) for both configured providers.
- `src/m4_agent.py` now also contains bounded 10-turn/12,000-character history, a three-round allowlisted in-process tool loop, a tenant-bound read-only ticket tool factory, an organization-filtered Postgres full-text retrieval adapter, and a conversation-turn orchestrator that persists assistant messages.
- Added a pending-ticket action service adapter and a model-visible draft tool. The draft tool creates a pending action only; it does not create a ticket. Added `src/m4_api.py` with versioned conversation-turn and authenticated confirmation handlers; it is not mounted until the M4 forward migration and local PostgreSQL tests are ready.
- `tests/test_m4_agent.py` covers success settlement, provider failure, timeout, usage overrun, usage metadata shapes, invalid reservation configuration, server-bound tool identity, history bounds, tool-round limits, tenant-filtered retrieval, persisted turn orchestration, and pending-draft behavior. CI evidence is pending.

## Remaining M4 implementation

- Replace the legacy per-user MCP subprocess path with in-process, server-bound tools.
- Add durable assistant-message persistence and bounded multi-turn orchestration on the M3 conversation API.
- Add the M4 forward migration implementing pending-action creation, 15-minute expiry, same-user/org confirmation, atomic single-use consumption, and transactional ticket creation/outbox/audit.
- Wire `CHAT_ENABLED` into the versioned conversation message route.
- Enforce input/history and tool-round limits, validate citations against retrieved passage IDs, and return a structured draft card.
- Add PostgreSQL integration tests for tenant isolation, prompt-injection attempts, confirmation replay/races, model failures/timeouts, and quota settlement.
- Complete M4 CI, then run black-box and white-box testing after M4 and the M3 one-hour soak have both finished, as requested.

## Safety boundaries

- All database work must use disposable local Supabase in CI.
- No hosted migration, production deployment, or merge to `main`.
- Never permit the model to execute a ticket mutation. The confirmation endpoint, not model output or prompt wording, is the authorization boundary.
