
## Additional M8 human blockers (2 January 2027)

| Item | Status | Required human action |
|---|---|---|
| M7 worker schedule | BLOCKED | Configure a daily-or-more-frequent scheduler for the lifecycle and email workers; confirm process split and commands. |
| Worker credentials | BLOCKED | Provision M7_WORKER_DATABASE_URL, SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY only in the scheduler secret store. |
| Email delivery | BLOCKED | Select provider; configure SPF/DKIM/DMARC, EMAIL_API_KEY, EMAIL_FROM and verified frontend callback origin. |
| Account deletion grace period | POLICY DECISION | Privacy/legal owner must approve the implemented seven-day account-deletion cancellation window. |
| Large exports | DEFERRED | Decide and implement managed/asynchronous export above the 100,000-row synchronous limit. |
| Backup deletion/retention | POLICY DECISION | Confirm legal hold, retention, restore and deletion propagation rules. |
| Staging/production separation | BLOCKED | Provision separate Supabase projects and isolated API/web deployments and secrets. |
| Production hosting | BLOCKED | Confirm production domains, environment, branch, access controls and rollback owner. Render is currently live on product/v1, not approved as production. |
| Model terms/spend cap | BLOCKED | Approve provider retention/region/terms and configure a hard spend cap before real user data. |
| Monitoring and incident response | BLOCKED | Configure uptime/error monitoring, alert routing, on-call and security contacts. |
| CAPTCHA and auth abuse controls | BLOCKED | Configure after staging origin is fixed. |
| Legal and support contacts | BLOCKED | Confirm domain, privacy policy, terms, support and security contact with legal review. |
| MFA and protected main | BLOCKED | Enable MFA and required branch protections/reviews. |
| Restore drill and independent security test | BLOCKED | Run both against staging and record evidence. |
| Pilot approval | BLOCKED | Approve 2–3 organization pilot only after preceding gates pass. |

No production secrets, billing, service plans, hosted migrations or production data were changed.

## Execution plan

The ordered zero-recurring-cost production-readiness plan, phase owners,
acceptance evidence and go/no-go checklist are in
[`docs/PRODUCTION_READINESS_PLAN.md`](PRODUCTION_READINESS_PLAN.md). Planning
is not provisioning: no accounts, secrets, domains, paid services, hosted
migrations or deployments are authorized by that document.

## Phase 0 governance record

Solo project ownership is confirmed. The owner map and unresolved independent
security/privacy/legal approvals, data inventory and policy decisions are
tracked in [`docs/PHASE_0_GOVERNANCE.md`](PHASE_0_GOVERNANCE.md). Phase 0 is
IN PROGRESS, not complete; production remains NO-GO.
