# AWD — Human handoff and blocked external prerequisites

This file records tasks that require credentials, provider configuration or human approval. No secret values belong here.

## M3 — API/database setup

| Item | Status | Required human action | Safe current behavior |
|---|---|---|---|
| Supabase JWT signing-key mode | BLOCKED | Confirm in Supabase Auth whether the project uses asymmetric signing keys. If yes, configure the JWKS URL as a server secret/config value and validate it in staging before setting SUPABASE_JWT_MODE=jwks. If it still uses a legacy shared secret, keep remote Auth validation until a controlled key migration. | SUPABASE_JWT_MODE defaults to remote; API continues validating with Supabase Auth /auth/v1/user. |
| app_api database credential | BLOCKED | Set a strong password for the dedicated app_api login and configure DATABASE_URL in the API host's secret store, using TLS and the app_api role. Never paste the password into GitHub, chat, or .env.example. | Local CI assigns a one-run random password. No hosted database password or connection string is changed by this build. |
| Production quota controls | BLOCKED | Configure provider/edge IP limits and Supabase Auth limits after staging origins and expected traffic are known. | Persistent database quota primitives cover user and organization counters; edge/Auth limits are not claimed. |
| Email delivery | BLOCKED — M7 | Select an email provider, configure sender domain SPF/DKIM/DMARC and add credentials to the worker host's secret store. | M3 writes transactional email_outbox rows; no mail is sent directly from a ticket transaction. |

## Release safety

- No hosted Supabase migration has been run.
- No Render or Vercel settings have been changed.
- No production or preview deployment has been triggered by this work.
- No branch has been merged to main.
- M3 is not complete until its full route/role matrix, migration, idempotency, concurrency, quota, audit, outbox and API contract acceptance tests pass.
- Human launch tasks in the Product Build Specification remain mandatory before any production release.
