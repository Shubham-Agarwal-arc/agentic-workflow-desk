# Phase 0 — Governance and inventory

**Status:** IN PROGRESS — solo project ownership confirmed; independent review and policy decisions remain open.  
**Branch:** `product/m8-release-hardening`  
**Production decision:** NO-GO. This record does not approve production traffic, provisioning, spending, hosted migrations or processing real customer data.

## 1. Operating model

The project owner has confirmed they are currently operating AWD solo. The owner may coordinate implementation, repository changes, technical testing and documentation. Solo ownership does not constitute independent security, privacy/legal or production approval.

| Responsibility | Current assignment | Boundary / required evidence |
|---|---|---|
| Legal/project owner | Individual project owner (confirmed 2027-01-02) | No registered company/entity supplied. Project contact: NOT SUPPLIED. Owns scope, priorities, risk register and go/no-go proposal. |
| Technical/repository owner | Project owner (solo operator) | May implement and test changes; changes to protected branches should still require independent review when available. |
| Database/operations owner | Project owner (solo operator), provisional | Must document migration, backup and restore procedures; independent review required before production. |
| Security reviewer | UNASSIGNED — independent reviewer required | Must review threat model, access controls, tenant isolation, secrets, vulnerability findings and incident plan. |
| Privacy/legal reviewer | UNASSIGNED — qualified review required | Must approve data purposes, retention/deletion, account-deletion grace period, privacy notice, terms and pilot/data-processing terms. |
| Incident/on-call contact | Project owner (solo operator), provisional | Must define escalation and realistic availability; a solo operator is not 24/7 coverage. |
| Pilot organizations | NOT SELECTED | No customer or organization is approved for onboarding. |

## 2. Phase 0 decisions and inventory

| Decision / inventory item | Current state | Required next evidence |
|---|---|---|
| Project ownership model | Individual project owner confirmed (2027-01-02); no company/entity supplied | Project contact not supplied; establish a monitored public contact route before external pilot or production. |
| Product domain | Not confirmed in this phase | Confirm domain and who controls DNS/renewal. |
| Support and security contacts | Not confirmed | Publish monitored support and security-reporting addresses before pilot. |
| Data classes and data flow | Not yet inventoried | Map account identifiers, tickets/messages, attachments, audit events, knowledge documents, model prompts/outputs, logs, backups and email links; identify where each is stored or sent. |
| Intended pilot data | Not approved; live demo confirmed synthetic-only on 2027-01-02 | Keep demo/pilot synthetic-only until privacy, security and project-owner gates are closed. A public, masked research corpus may be considered separately for offline evaluation after content review. |
| Account deletion grace period | Existing implementation documents a seven-day cancellation window | Privacy/legal reviewer must approve or require a change; no approval inferred. |
| Retention, legal hold and deletion | Unresolved | Define per-data-class retention, backup expiry, legal hold, deletion propagation and evidence. |
| Pilot scope | Not selected | Identify 2–3 candidate organizations, use cases, data access, support expectations and exit procedure. |
| Model/provider data handling | No external provider approved for tenant data | Record provider, region, retention, training use, subprocessors and spend/disable controls before any real data. |
| Incident response | Provisional solo owner only | Define severity, response window, escalation, credential revocation, customer notice and recovery steps. |

## 3. Solo-operator controls

Until independent reviewers are assigned:

- Keep all work on the candidate branch; do not merge to `product/v1` or deploy.
- Use synthetic or non-sensitive test data only.
- Keep email delivery and real tenant onboarding disabled.
- Do not place real customer content in external model APIs or unreviewed services.
- Require a second-person review for security-sensitive or destructive production changes before any production approval.
- Treat security/privacy/legal decisions as blocked, not self-approved.
- Do not claim 24/7 incident coverage or high availability.

## 4. Phase 0 exit criteria

Phase 0 cannot be marked complete until:

- [x] Solo project operating model confirmed by project owner.
- [x] Provisional responsibility map recorded.
- [x] Legal/project owner category confirmed: individual project owner (2027-01-02).
- [ ] Project contact route supplied and verified (not supplied as of 2027-01-02).
- [ ] Domain and support/security contacts confirmed.
- [ ] Data-flow and data-class inventory completed.
- [ ] Pilot data policy and scope approved.
- [ ] Seven-day account-deletion grace period reviewed and approved or changed.
- [ ] Retention, backup deletion and legal-hold policy approved.
- [ ] Independent security reviewer identified.
- [ ] Qualified privacy/legal reviewer identified.
- [ ] Incident response and escalation coverage documented.

**Current outcome:** Phase 0 has started, but remains IN PROGRESS. The project is not approved for production or real customer data.


## 5. Preliminary technical data-flow inventory — 2027-01-02

**Status:** CODE-BASED PRELIMINARY INVENTORY — owner/provider verification and policy approval remain outstanding. This section records what the repository indicates; it does not certify live provider configuration or actual data residency.

| Data class | Collection / processing indicated by code | Destinations / processors | Phase 0 questions still open |
|---|---|---|---|
| Account identity and authentication | Supabase Auth user UUID, email claims and bearer tokens; API validates through Supabase Auth or optional JWKS | Supabase Auth; Python API; browser Supabase client | Project region, Auth settings, signing-key mode, log exposure, retention and support access |
| Organization and membership data | Organizations, memberships, roles, invitations and lifecycle requests | Supabase PostgreSQL; Python API | Legal controller/processor roles, access review and retention |
| Helpdesk tickets and comments | Ticket title, description, priority, status, assignee, comments and requester identity | Supabase PostgreSQL via M3 API; legacy SQLite/Firestore adapters remain in repository | Whether pilot data may include personal, employee or confidential company information |
| Audit and security events | Ticket, membership, invitation and lifecycle audit events; request IDs and low-cardinality metrics | Supabase PostgreSQL; application logs/metrics endpoint | Log provider, retention, access, redaction and incident evidence policy |
| Conversations and AI content | User messages, conversation records, retrieved context, model prompts and generated answers | Supabase PostgreSQL services; configured model provider; legacy Chroma retrieval path remains in current graph | Model provider, region, retention, training use, subprocessors and whether any real tenant data may be sent |
| Knowledge-base content | Markdown/sample documents; versioned knowledge records and embeddings; legacy Chroma index | Repository/package, Supabase PostgreSQL/pgvector hybrid retrieval, local Chroma path | Document ownership, copyright, confidentiality, tenant separation and deletion/retention |
| Invitation and transactional email | Recipient email, template, notification metadata and invitation token in pending outbox payload | PostgreSQL email_outbox; separately configured Resend-compatible provider from M7 worker | Provider selection, region, sender domain, SPF/DKIM/DMARC, retention and token handling |
| Account and organization lifecycle | Exported organization data; deletion requests, scheduled purge and Auth Admin deletion | API response, PostgreSQL, Supabase Auth Admin API; worker must run separately | Seven-day account grace-period approval, legal hold, backup deletion propagation and evidence |
| Operational secrets | Database URLs, Supabase service-role credential, model key, email key, metrics token | Deployment/scheduler secret store (intended); no values should enter Git or browser bundles | Actual owner, MFA, access list, rotation, recovery and emergency revocation |
| Frontend/browser data | Supabase publishable key, API URL, Auth session/access token and user-visible workspace data | Browser, Vercel preview/hosting and API over HTTPS | Production domain, browser storage/session controls, CSP/CORS and provider terms |

### Data-flow boundaries and known technical caveats

- Browser variables must be limited to `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` and `NEXT_PUBLIC_API_URL`. Database URLs, service-role keys, model keys, worker credentials and metrics tokens are server-only.
- The M3 API uses a server-side PostgreSQL URL intended for the least-privileged `app_api` role. The live deployment's actual role and credential have not been verified; do not infer them from repository examples.
- The M7 lifecycle/email worker is a separate process. No scheduler or live worker credentials are evidenced. Email remains disabled until provider and sender setup are approved.
- The current agent graph still uses the legacy Chroma retrieval path; the M5 PostgreSQL hybrid retrieval acceptance does not prove that all production model traffic has switched to it.
- The repository retains a Firestore adapter. A successful emulator test proves compatibility only, not that a live Firestore project is configured or used.
- No live customer dataset or provider-side data-processing configuration has been inspected in this inventory.

### Evidence needed to close the inventory

- [ ] Owner confirms actual Supabase, Render, Vercel and any model/email provider accounts, regions and data-processing terms.
- [x] Owner confirmed on 2027-01-02 that the live demo has contained synthetic data only; no real customer/helpdesk data has been entered.
- [ ] Inspect deployed environment variable *names* and access controls without exposing secret values; reconcile them with this inventory.
- [ ] Confirm application, Auth, database, model, email and hosting log retention and deletion behavior.
- [ ] Approve data minimization, retention, deletion, legal-hold and backup-expiry policy.
- [ ] Approve synthetic-only or real-data pilot scope and document permitted data classes.


## 6. Public real-data candidate — offline evaluation only (2027-01-02)

**Live-demo data status:** The project owner confirmed that the live AWD demo has used synthetic data only. This confirmation is limited to the owner's statement; it is not an independent database audit.

**Candidate identified:** Mohammad Abdellatif, *Help Desk Tickets*, Mendeley Data, Version 3, published 2026-08-03, DOI: https://doi.org/10.17632/btm76zndnt.3. The source describes records extracted from a real international software company's helpdesk PostgreSQL database (2007–2023). The publisher states that certain fields were anonymized/masked and that the original database cannot be shared. The source licence is CC BY 4.0; attribution is required.

**Accessible derived view:** The `tasksource/help-desk-tickets` Hugging Face mirror identifies itself as derived from Mendeley v3 and describes a reporter-message view with 357 text-bearing issues. It exposes issue ID, text, type, priority, resolution/status and timestamps. The mirror says identifiers and message content were masked by the source authors; it also notes that source text is otherwise unchanged, language is mixed, and there is no seven-class ticket-category label. Do not misrepresent `issue_type` as a support category.

**Intended use and restrictions:**
- Candidate use is limited to a separate, offline development/evaluation corpus for workflow mapping, triage UX and retrieval experiments.
- Do not insert these records into the hosted Supabase project, production/pilot tenants, live demo, or any customer-facing environment.
- Do not send the corpus to external model APIs or email providers.
- Before ingestion, inspect the actual files and sample rows for residual names, emails, phone numbers, URLs, secrets, customer/company identifiers and sensitive content. Mask or drop fields/rows as needed; record the review and retain only the minimum subset required.
- Keep downloaded source data outside Git by default. If a tiny sanitized test fixture is later committed, include source attribution, licence, provenance, transformation steps and checksum.
- Preserve the source citation and CC BY 4.0 attribution in any derived artifact.
- This dataset is not approved as real-user pilot data and is not evidence of a live customer data-processing agreement.

**Current execution status:** Dataset located and metadata/licence reviewed; the raw files have not yet been downloaded, content-audited or imported. Therefore no real-data test run is claimed. The pilot/demo remains synthetic-only. 
