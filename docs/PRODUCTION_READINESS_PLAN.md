# AWD production-readiness execution plan

**Status:** planning baseline only — production traffic remains NOT APPROVED.  
**Target recurring infrastructure spend:** USD 0.  
**Candidate branch:** `product/m8-release-hardening`.  
**Last technical evidence:** M0–M7 consolidated acceptance run [53262870264](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53262870264) and Firestore compatibility run [53262870304](https://github.com/Shubham-Agarwal-arc/agentic-workflow-desk/actions/runs/53262870304).

This plan converts the existing handoff blockers into ordered, evidence-based gates. It does not authorize account creation, infrastructure provisioning, DNS changes, secret creation, hosted migrations, production data access, paid trials, or deployment.

## Guardrails

- Do not incur recurring charges, use trial credits, or enable paid-overage services. Verify an account/resource is explicitly Always Free before any future creation.
- Keep the current production/live service and database untouched. Never test migrations or destructive operations against them.
- Keep staging and production isolated: separate database projects, Auth settings, secrets, domains/origins and deployment targets.
- Never commit secrets. Server-only credentials must never use `NEXT_PUBLIC_*`.
- No tenant data goes to an unreviewed model provider. Do not add a free inference API merely to meet the cost target.
- No production traffic until every release gate below has evidence and a named human approver.
- If a zero-cost option cannot meet a security or recovery requirement, stop and record the gap; do not silently weaken the requirement.

## Execution order and acceptance criteria

| Phase | Work | Owner | Evidence required | Status |
|---|---|---|---|---|
| 0. Governance and inventory | Name technical, security, privacy/legal and incident owners; confirm domain, support/security contacts, data classes and pilot scope. | Solo project owner; independent reviewers still required | Owner matrix started; data-flow inventory and policy/pilot approvals outstanding | IN PROGRESS |
| 1. Repository and account security | Enable MFA; protect `main` and release branches; require PR review and passing CI; review GitHub, hosting and Supabase access. | Repository/account owner | Settings screenshots/export, access list, branch rules and recovery method | BLOCKED |
| 2. Isolated staging | Select a verified zero-cost staging host only after checking current terms, capacity, data location and resource limits. Separate staging Supabase project or a documented isolated self-hosted stack. No production data. | Infra owner | Architecture record, isolated endpoints, no cross-environment credentials, cost evidence | BLOCKED |
| 3. Database safety | Rehearse all migrations on disposable staging/local DB; verify app_api/app_worker roles, least privilege, RLS/FORCE RLS and cross-tenant denial. Define backup encryption, retention, legal hold and deletion propagation. | Database owner | Migration report, role/RLS tests, written retention policy | BLOCKED |
| 4. Backup and recovery | Create encrypted, checksummed backups to a separate target; test restore into a disposable environment; measure RPO/RTO. Do not count a backup as valid until restore passes schema, RLS and tenant-isolation checks. | Database owner | Restore-drill report, checksum verification, measured RPO/RTO, deletion test | BLOCKED |
| 5. API and ingress | Deploy candidate API to staging only after host verification. Use HTTPS reverse proxy, exact allowed hosts/origins, restrictive CORS, health/readiness checks, rate/size limits and no public database ports. | Infra + API owner | Staging URL, TLS/renewal check, auth rejection, CRUD, tenant isolation, restart/resource tests | BLOCKED |
| 6. M7 worker and email | Run worker as a separate unprivileged scheduled process. Use least-privileged worker DB role and secret store. Verify idempotency, retries, failure handling and account-deletion safeguards. Email remains disabled until provider, sender and domain authentication are approved. | Worker + privacy owner | Scheduler logs, retry/failure tests, verified sender, SPF/DKIM/DMARC, callback-origin tests | BLOCKED |
| 7. Frontend | Build static export; publish only to staging; verify no secrets in bundle, HTTPS, CSP/security headers, CORS and Auth/magic-link redirects. | Frontend owner | Export artifact, browser E2E, header scan, secret scan | BLOCKED |
| 8. Model governance | Benchmark on-host model quality, tool-call correctness, latency and memory. Approve provider retention/region/terms and hard spend cap before real tenant content. | AI/security owner | Benchmark report, provider review, configured budget/disable path | BLOCKED |
| 9. Operations and security | Configure uptime/error monitoring, alert routing, incident playbooks, credential rotation, abuse controls/CAPTCHA and an independent security test. | Security/ops owner | Alert drill, incident/rotation evidence, security report and remediation closure | BLOCKED |
| 10. Pilot approval | Run a limited 2–3 organization pilot only after all preceding gates pass. Agree support hours, data-processing terms, rollback and exit/deletion procedure. | Project owner + pilot orgs | Written go/no-go, pilot consent, rollback and support plan | BLOCKED |

## Zero-cost hosting decision path

1. **Frontend:** Cloudflare Pages static hosting is the current candidate for the static export. Re-check current plan limits and terms before creating or connecting anything.
2. **API + worker:** Oracle Cloud Always Free A1 is only a candidate. Verify eligibility, home-region capacity, reclaim policy, networking, current terms and resource headroom first. A single VM is not highly available.
3. **Database/Auth:** Do not choose between managed Supabase Free and self-hosted Supabase until a disposable benchmark and restore drill establish whether either option meets resource, availability, backup and operational requirements. Free-tier pause/backup limitations are release risks, not details to waive.
4. **Email/model:** Keep disabled or local-only until provider terms, sender verification, data handling and quotas are verified. No unvetted free service is approved for tenant content.
5. **If any required capability is not available at USD 0:** stop at staging and report the gap. Do not substitute a paid plan or trial.

## Required decisions before staging

- Confirm the legal entity/project owner and the people responsible for security, privacy, database operations and incident response.
- Confirm whether the product may process real personal/helpdesk data during pilot; define data minimization and retention.
- Approve or revise the seven-day account-deletion cancellation grace period.
- Define backup retention, legal hold, deletion propagation, RPO and RTO.
- Decide the supported region and whether the free-tier availability/reclamation risks are acceptable for staging only.
- Approve the domain and support/security contact details.
- Confirm the model data policy and whether an on-host model is acceptable for pilot quality.

## Go/no-go checklist

Production remains **NO-GO** until all are true:

- [ ] All phases 0–9 have named owners and accepted evidence.
- [ ] Staging is isolated and all acceptance tests pass there.
- [ ] Restore drill passes and RPO/RTO are explicitly accepted.
- [ ] Security test findings are remediated or formally risk-accepted.
- [ ] Privacy/legal policy, terms, support and security contacts are approved.
- [ ] Monitoring, alert routing, incident response and credential rotation are exercised.
- [ ] Model provider/data terms and hard spend controls are approved.
- [ ] Pilot scope and rollback/exit procedure are signed off.
- [ ] A separate explicit production go/no-go approval is recorded.

## Immediate next actions

1. Project owner fills the governance/owner matrix and resolves policy decisions in Phase 0.
2. Repository owner enables MFA and branch protection without changing production runtime.
3. Infra owner performs a current, no-account-creation review of candidate free hosting terms and publishes a cost/capacity decision.
4. Database owner prepares a disposable restore rehearsal using local CI resources; no hosted DB is touched.
5. Only after these are reviewed should staging provisioning be proposed as a separate explicitly approved action.
