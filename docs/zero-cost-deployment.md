# Zero-cost deployment plan: Vercel + Firebase Auth + Cloud Run

## Goal and honest cost boundary

The target is **$0 usage charges**, not a promise that a Google Cloud billing account can never incur charges. Cloud Run's free tier is quota-limited, billing is required to use Google Cloud Free Tier products, and usage above free limits is billed. Google explicitly warns that ordinary budget alerts do not stop spend. Do not deploy until a spend-cap mechanism that covers the resources in this design is available and verified for the project.

Official references:
- [Cloud Run pricing and free tier](https://cloud.google.com/run/pricing)
- [Google Cloud Free Tier limits](https://docs.cloud.google.com/free/docs/free-cloud-features)
- [Cloud Billing spend-cap budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps)
- [Cloud Billing budgets and alert limitations](https://docs.cloud.google.com/billing/docs/how-to/budgets)
- [Firebase Authentication pricing/limits](https://firebase.google.com/docs/auth)

## Selected low-cost stack

| Layer | Selected option | Free-tier caveat |
|---|---|---|
| Web UI | Vercel Hobby | The repo does not yet contain a frontend app or connected Vercel project. |
| Authentication | Firebase Authentication, Google sign-in, Spark plan | Google/social sign-in is within the Spark free usage tier (currently 3,000 DAUs for most providers). Generic SAML/OIDC providers have a much smaller Spark limit (2 DAUs); do not select generic OIDC if the goal is a free pilot. |
| Python API | Cloud Run, request-based billing | Scales to zero; CPU, memory, requests and egress are quota-limited. Billing account is required. |
| Tickets | Firestore optional repository (`TICKET_STORAGE_BACKEND=firestore`) | Adapter and emulator tests exist; staging IAM, indexes, backups and quota behavior still need validation. |
| Knowledge retrieval | Rebuild Chroma from versioned `kb/*.md` files on cold start | The local index is ephemeral by design; measure rebuild time/memory and keep the KB small. |
| Model inference | Keep Ollama local during development, or use a separately reviewed no-cost inference option | Cloud Run cannot reach the developer's localhost. Do not expose Ollama directly to the public internet. A secure tunnel still depends on the developer machine being online and adds operational risk. |

Firebase Authentication with Google sign-in is the proposed managed identity option because the Spark no-cost limit for most sign-in providers is substantially more generous than the generic OIDC/SAML provider limit. Firebase ID tokens are JWTs; the API must independently validate signature, issuer, audience (Firebase project ID), expiry, subject, and authorization claims. See the Firebase documentation for the current limits and token verification contract.

For the existing API's required `groups` claim, a trusted server-side Firebase Admin SDK process must assign a custom claim such as `groups: ["helpdesk-users"]`. Never let the browser assign its own group. The API allowlist must match that claim exactly.

## Cloud Run cost guardrails

Use these initial constraints for a small, non-production pilot only:

- Request-based billing; minimum instances = 0.
- Maximum instances = 1; note this is a scaling guardrail, not a mathematically absolute spend cap.
- 1 vCPU, 1 GiB memory, concurrency = 1, request timeout = 120 seconds.
- No GPU, no always-on CPU, no minimum instances, no VPC connector, no static IP, no load balancer, no Cloud SQL, no paid logging sink, and no managed cache.
- Keep logs small and redact request content, tokens, cookies and authorization headers.
- Add application-level request limits and abuse controls before opening the service publicly.
- Use a dedicated Google Cloud project only for this pilot so costs and quotas are isolated.

The Cloud Run free tier includes request, CPU and memory allowances. The free outbound internet transfer allowance is limited to 1 GiB per month within North America; it is not a general worldwide egress allowance. A US region such as `us-central1` is the budget-first choice for that quota, but it increases latency for users in India. An India region improves latency but outbound transfer may be chargeable. Confirm the current regional price before choosing.

### Billing protection — mandatory before deployment

1. Create a dedicated project for this prototype. Do not reuse a project containing unrelated resources.
2. Attach billing only after reviewing the project and confirming there are no existing billable resources.
3. Create a small monthly **spend-cap budget**, not only an alert-only budget. Verify that spend-cap enforcement is supported for the services in this project. If it is not available, do not deploy with a payment method attached.
4. Configure notifications at 50%, 80%, and 100%, and route notifications to an inbox you monitor.
5. Review the Billing reports and service-level quotas after every test session.
6. Keep Cloud Run max instances at 1 and minimum instances at 0. Delete the service and disable billing for the project when the pilot is not in use.
7. Do not create paid supporting resources while following this guide. In particular, Artifact Registry storage, Cloud Build, internet egress, Secret Manager operations, VPC connectors, load balancers, Cloud SQL, GPUs, and external model APIs can add charges.

**Important:** ordinary budget alerts are notifications, not hard spending limits. Spend-cap budgets are available only for eligible services/configurations; verify eligibility in the billing console. Cloud Run's maximum-instance setting can also be exceeded briefly in some circumstances. These controls reduce risk but do not constitute a universal guaranteed $0 cap. If you require a strict hard ceiling and cannot verify a spend cap for all billable components, leave billing disabled and do not deploy.

## Why the current repository cannot be deployed safely yet

The current Python service is not a stateless Cloud Run application:

- SQLite remains the default for local development. An optional Firestore backend is implemented, but it must be configured with the dedicated project, runtime service identity, IAM and index before Cloud Run use.
- ChromaDB uses a local ephemeral index. The application now fingerprints and rebuilds it from versioned KB Markdown on cold start; image size, embedding download, cold-start duration and memory still need measurement.
- Ollama remains the local default. A provider abstraction supports OpenAI-compatible HTTPS inference, but the hosted endpoint, model, key, pricing and data-use terms are not configured.
- The container installs the full retrieval/embedding stack. Its image size and startup memory have not been measured against the proposed 1 GiB pilot setting.
- MCP stdio subprocess creation and cleanup have not been load-tested in Cloud Run's request lifecycle.
- `/readyz` now checks the selected inference provider and selected Firestore/SQLite storage backend.

Do not deploy the current container and call it production-ready. The next engineering tasks are:
1. Run the Firestore Emulator integration workflow, then validate the adapter, indexes, IAM, backups and restore against a dedicated staging project.
2. Measure the implemented versioned-KB Chroma cold-start rebuild, embedding model download, image size and peak memory; only replace Chroma if these measurements exceed the pilot limits.
3. Select a tool-calling OpenAI-compatible provider only after reviewing its no-cost quota, data-use policy, latency and network costs; keep its key in a server-side secret store.
4. Measure image size, cold-start time, peak memory, and MCP subprocess cleanup in a Cloud Run staging project.
5. Add Firebase token verification tests using representative Firebase claims and real staging keys; test custom group claims and revocation/expiry behavior.
6. Add an authenticated end-to-end smoke test from a Vercel preview to the Cloud Run API.

## Vercel boundary

Vercel hosts only the frontend. The frontend must use a secure server-side session/BFF pattern where possible and must never expose Firebase Admin credentials, service-account keys, or backend secrets in browser-exposed variables. Vercel Deployment Protection is not user authentication.

## Status

- Hosting direction: Vercel frontend + Cloud Run API.
- Managed authentication recommendation: Firebase Authentication with Google sign-in on Spark.
- Cloud Run region recommendation for a budget-first pilot: `us-central1`, subject to latency testing.
- Deployment: **not performed**.
- Billing project, spend cap, Firebase project, Firestore migration, remote inference and frontend: **not configured**.
- Production readiness: **not achieved**.

This document is a guarded rollout plan. It intentionally does not provide an automatic deploy command because the current app would lose local state and cannot reach its local Ollama dependency when deployed.


## Firestore ticket repository implementation

The application now has an optional Firestore ticket/audit repository behind
`TICKET_STORAGE_BACKEND=firestore`. SQLite remains the default when the
variable is unset or set to `sqlite`. Install the optional client dependency
in a deployment image with:

```bash
pip install "google-cloud-firestore>=2.16,<3"
```

Configure Application Default Credentials and `GOOGLE_CLOUD_PROJECT`; do not
place service-account JSON keys in the repository or frontend. The adapter
preserves the existing numeric ticket ID contract and writes ticket creation
and its audit event in one Firestore transaction. It also scopes lookups and
lists to the exact authenticated subject passed by the existing MCP boundary.

**Pilot limitation:** numeric IDs use one transactional counter document. This
is intentionally simple for a low-volume pilot but serializes ticket creation;
replace it with opaque IDs or sharded allocation before meaningful scale.
Firestore audit documents are append-oriented at the application layer, not a
tamper-proof audit archive. Configure restrictive IAM, retention/export, and
backups separately. The Firestore adapter has not been connected to a live
project or validated against deployed IAM/index settings. Do not switch the
production service until integration tests against a dedicated staging
project pass.


## Staging validation added to the repository

The repository now includes a Firestore Emulator integration suite and a separate GitHub Actions workflow. It exercises transactional ID allocation, ticket create/read/list behavior, cross-user access denial, and audit writes without using a billable Google Cloud project. Run it locally with:

```bash
npm install --global firebase-tools
pip install -r requirements.firestore.txt
firebase emulators:exec --project demo-agentic-workflow-desk --only firestore "pytest -q -m firestore_integration"
```

The container installs the optional Firestore SDK so the same image can run with either SQLite or Firestore selected by environment. `/readyz` now checks Firestore rather than creating/depending on a local SQLite database when `TICKET_STORAGE_BACKEND=firestore`; it still checks the configured Ollama-compatible inference endpoint.

For the Cloud Run runtime service account, grant only the Firestore data permissions it needs (typically the predefined **Cloud Datastore User** role, `roles/datastore.user`, scoped to the dedicated project). Do not use Owner or Editor. Keep Firebase Authentication administration in a separate trusted operator identity; the runtime service should not receive Firebase Admin user-management permissions.

For Firebase Google sign-in, set the API verifier configuration to:
- issuer: `https://securetoken.google.com/PROJECT_ID`
- audience: `PROJECT_ID`
- JWKS: `https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com`
- group claim: `groups`

A trusted administrator must assign the `groups: ["helpdesk-users"]` custom claim using the Firebase Admin SDK. Do not let the client set it. The existing API's generic RS256 OIDC verifier uses these values without weakening issuer, audience, expiry, subject, or group validation.

The emulator workflow is not a substitute for a staging-project smoke test: it cannot prove IAM bindings, production indexes, billing safeguards, Firebase custom-claim issuance, Cloud Run networking, or the selected inference endpoint. Those still require access to the user's dedicated Google Cloud/Firebase projects and an explicit billing approval.


## Cold-start retrieval and model provider

The Chroma collection now carries a SHA-256 fingerprint of the versioned Markdown KB. On first retrieval in a process, the service compares the packaged KB snapshot with collection metadata and rebuilds the index when it is missing or stale. For Cloud Run, set CHROMA_DIR=/tmp/chroma; this is intentionally ephemeral and rebuilt from kb/*.md after each cold start. The embedding model is still downloaded/loaded at runtime unless baked into the image, so measure cold-start duration, memory, image size, and egress before deploying. Keep the KB small for the pilot.

The graph now selects inference through MODEL_PROVIDER. ollama remains the default for local development. openai-compatible uses an HTTPS endpoint, a model that supports tool calling, MODEL_NAME, and a secret-injected MODEL_API_KEY; install the optional dependency with pip install -r requirements.inference.txt. This interface does not make inference free: verify provider quota, pricing, data retention, and regional network costs before choosing a service. Never put the key in a frontend variable or commit it. /readyz probes the selected provider's models endpoint without sending user content.
