# M6 — Complete Web Product

**Status: IN PROGRESS — scope baselined; implementation and end-to-end acceptance pending.**
**Branch:** `product/v1`
**Predecessor evidence:** M0–M5 consolidated acceptance run [#53148664127](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53148664127) passed on commit `43beca47b830e779dfd57eb8c477a0d45dcc27f9`.

## Objective

Turn the current single-screen Next.js chat prototype into the complete multi-tenant requester, agent, administrator and owner web application. Keep authorization in the API/database; the browser must never infer authority from hidden controls or trust client-supplied user/organization identity.

## Required product screens

1. **Public:** responsive landing page, privacy, terms and support contact.
2. **Authentication:** Supabase email OTP/magic-link flow, resend cooldown, clear errors, session-restoration loading state and sign-out.
3. **Onboarding:** create a workspace, choose an organization, invite teammates and reach an explicit empty state when the user has no membership.
4. **Requester workspace:** persistent conversation history, chat, M5 citations opening exact passages, draft-ticket confirmation card, feedback controls, and My Tickets list/detail/comments/reopen.
5. **Agent queue:** assigned/unassigned queue, filters, ticket detail, assignment, status/priority updates, and internal notes.
6. **Knowledge management:** list/create/edit/preview/publish/archive/rollback versioned KB documents; show indexing and publication state; citation passage view.
7. **Administration:** members and roles/status, invitation lifecycle, usage, audit events and organization settings available through existing authorized APIs.
8. **Account:** profile/session details, sign out, and clearly marked export/deletion request entry points only when supported by M7 APIs (do not fake destructive or unavailable operations).

## Engineering requirements

- Use the existing Next.js App Router, React 19 and Supabase JS client; avoid introducing a second auth system.
- Centralize authenticated API calls. Attach the current Supabase access token in the Authorization header; use the selected organization only as a route scope, never as proof of membership.
- Treat 401/403/404/409/422/429/5xx distinctly; show safe, actionable messages and request IDs where returned. Never render raw backend errors as trusted HTML.
- Add request idempotency keys for retryable create/send actions. Do not blindly retry non-idempotent writes.
- Support session restoration, loading/empty/error/success states on every screen, keyboard navigation, visible focus, semantic labels, reduced motion and 360px layouts.
- Render user/model text safely. No raw HTML and no remote images. External links only HTTPS or mailto.
- Display the AI accuracy notice in the chat.
- Preserve tenant isolation: all data loads are organization-scoped and server-authorized; clear cached tenant data on organization/session changes.
- Do not add fake data to production views or claim an operation succeeded until the API confirms it.

## API surface already present

- `GET /v1/me`, `POST /v1/orgs`
- Organization members, invitations, owner transfer, audit and usage routes
- Organization tickets, ticket detail/update/comments routes
- Organization conversations and M4 message/confirmation routes
- M5 KB documents, version preview/publish/rollback/archive and exact citation routes

Before building a screen, verify the exact request/response shape from the implementation and tests. If a required screen action has no backend contract, record it as blocked/deferred rather than inventing a route.

## Delivery slices

- **M6.1 Foundation:** API client, session restoration, workspace discovery/creation, organization context, responsive application shell and role-aware navigation.
- **M6.2 Requester:** persistent conversations, chat, citation drawer/passage view, confirmation card, ticket list/detail/comments.
- **M6.3 Agent:** queue filters, assignment, status/priority controls, internal notes and conflict handling.
- **M6.4 Knowledge:** document lifecycle UI, version preview, publish/rollback/archive and passage citations.
- **M6.5 Admin/account/public:** member governance, invitations, usage, audit, public/legal and supported account actions.
- **M6.6 Quality:** Playwright end-to-end W1–W8, accessibility/keyboard/mobile checks, role × route behavior, dependency audit and full regression gates.

## Acceptance gates

- [ ] Every Section 7 screen is implemented against a real API contract.
- [ ] W1–W8 user journeys pass in CI with a fake model and isolated test data.
- [ ] Requester, agent, admin and owner UI behavior matches server-side role policy; direct API authorization remains authoritative.
- [ ] Citation links resolve to the exact retrieved tenant-scoped passage; no fabricated citations.
- [ ] Pending ticket action requires explicit user confirmation and cannot be confirmed twice.
- [ ] No raw HTML or remote images can be injected through user/model/KB content.
- [ ] All screens have loading, empty, error and success states.
- [ ] Keyboard and 360px mobile acceptance pass; automated accessibility checks have no critical violations.
- [ ] Frontend lint, type-check, production build, end-to-end suite, M0–M5 regressions and secret/dependency scans pass on the same branch head.
- [ ] Update `docs/PROGRESS.md` with test counts and commit evidence; only then close M6.

## Known M6/M7 boundary

Account/organization export, deletion, retention and purge workflows belong to M7. M6 may expose a truthful status/help entry point, but must not simulate or prematurely implement destructive data lifecycle operations.
