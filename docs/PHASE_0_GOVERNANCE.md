# Phase 0 — Governance and inventory

**Status:** IN PROGRESS — solo project ownership confirmed; independent review and policy decisions remain open.  
**Branch:** `product/m8-release-hardening`  
**Production decision:** NO-GO. This record does not approve production traffic, provisioning, spending, hosted migrations or processing real customer data.

## 1. Operating model

The project owner has confirmed they are currently operating AWD solo. The owner may coordinate implementation, repository changes, technical testing and documentation. Solo ownership does not constitute independent security, privacy/legal or production approval.

| Responsibility | Current assignment | Boundary / required evidence |
|---|---|---|
| Product/project owner | Project owner (solo operator) | Owns scope, priorities, risk register and go/no-go proposal. |
| Technical/repository owner | Project owner (solo operator) | May implement and test changes; changes to protected branches should still require independent review when available. |
| Database/operations owner | Project owner (solo operator), provisional | Must document migration, backup and restore procedures; independent review required before production. |
| Security reviewer | UNASSIGNED — independent reviewer required | Must review threat model, access controls, tenant isolation, secrets, vulnerability findings and incident plan. |
| Privacy/legal reviewer | UNASSIGNED — qualified review required | Must approve data purposes, retention/deletion, account-deletion grace period, privacy notice, terms and pilot/data-processing terms. |
| Incident/on-call contact | Project owner (solo operator), provisional | Must define escalation and realistic availability; a solo operator is not 24/7 coverage. |
| Pilot organizations | NOT SELECTED | No customer or organization is approved for onboarding. |

## 2. Phase 0 decisions and inventory

| Decision / inventory item | Current state | Required next evidence |
|---|---|---|
| Project ownership model | Solo operator confirmed | Record legal entity/individual project owner and contact route if product is shared externally. |
| Product domain | Not confirmed in this phase | Confirm domain and who controls DNS/renewal. |
| Support and security contacts | Not confirmed | Publish monitored support and security-reporting addresses before pilot. |
| Data classes and data flow | Not yet inventoried | Map account identifiers, tickets/messages, attachments, audit events, knowledge documents, model prompts/outputs, logs, backups and email links; identify where each is stored or sent. |
| Intended pilot data | Not approved | Decide whether pilot may use synthetic data only or real personal/helpdesk data. Default remains synthetic data only until review. |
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
- [ ] Legal/project ownership and contact route confirmed.
- [ ] Domain and support/security contacts confirmed.
- [ ] Data-flow and data-class inventory completed.
- [ ] Pilot data policy and scope approved.
- [ ] Seven-day account-deletion grace period reviewed and approved or changed.
- [ ] Retention, backup deletion and legal-hold policy approved.
- [ ] Independent security reviewer identified.
- [ ] Qualified privacy/legal reviewer identified.
- [ ] Incident response and escalation coverage documented.

**Current outcome:** Phase 0 has started, but remains IN PROGRESS. The project is not approved for production or real customer data.
