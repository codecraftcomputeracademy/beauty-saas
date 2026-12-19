> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Delivery Governance, Phase DoD & Team Responsibilities

## Governance model

### Forums and decision rights

| Forum | Participants | Decision rights / cadence |
|---|---|---|
| Product Council | CPO/Product Owner, Delivery Manager, business/domain representatives | Outcomes, persona, priority, phase scope and customer policy; biweekly and at phase gate |
| Architecture & Security Review | Principal Architect, backend/frontend leads, Security/Privacy, DevOps | Domain boundary, tenant isolation, API, NFR, threat and migration decisions; weekly or on high-risk change |
| Finance & Data Review | Finance/accounting SME, Data Architect, Product Owner, QA | Tax/money/ledger/KPI/retention definitions; before commerce/finance/report release |
| Sprint Team | Product, design, engineering, QA, DevOps as needed | Sprint goal, estimates, implementation and demo; each two-week sprint |
| Release Readiness | Release Manager, QA, Product, Security, DevOps, Support, domain approver | Go/no-go, rollout cohort, rollback and customer communication; each release |
| Operations Review | SRE/DevOps, support, product, security | SLO, incidents, access review, provider performance and reliability; monthly |

### Approval policy

- Product Owner accepts business behavior and prioritization; cannot waive tenant isolation, payment correctness or privacy requirements.
- Principal Architect approves material domain, persistence, integration and scale decisions; records ADRs.
- Security/Privacy approves trust boundaries, sensitive data use, support access and marketing consent.
- Finance/Accounting approves monetary, tax, refund, liability, reconciliation and close semantics for the launch jurisdiction.
- QA owns evidence quality and release recommendation; Delivery Manager owns schedule, dependency and risk visibility.
- CEO/Steering Group resolves strategic scope, budget, target segment and risk appetite; decisions are logged.

## Development workflow

### Cross-group coordination

Use [`delivery-groups.md`](delivery-groups.md) for proposed domain ownership. Each group keeps its module contract current while canonical policy stays in the shared docs; no private copies of requirements, permissions or architecture are authoritative. The Principal Architect resolves boundary and shared-data decisions, the Product Council resolves workflow/policy conflicts, and the Delivery Manager updates ownership, dependencies and forecast. Review interfaces weekly and demonstrate an integrated increment each sprint. Allocate QA, Security/Privacy, Design, Data and SRE explicitly across groups so shared specialists do not become invisible bottlenecks.

1. **Discover:** confirm persona, operating scenario, business policy, market/jurisdiction and KPI.
2. **Specify:** write requirement ID, role/scope, acceptance criteria, failure flow and data classification.
3. **Design:** interaction model, API/schema changes, architecture/security review, dependency updates and ADR if needed.
4. **Refine:** split to testable stories; satisfy Definition of Ready; estimate with engineering and QA.
5. **Build:** implement behind a controlled feature flag where useful; review code and migration; update docs.
6. **Validate:** unit/integration/tenant/branch/concurrency/contract/UI/accessibility and business UAT evidence.
7. **Release:** follow release checklist, staged rollout, observability, support readiness and rollback threshold.
8. **Operate and learn:** measure outcomes, defects, support and adoption; update backlog, debt and documentation.

## Phase Definition of Done

| Phase | Phase exit definition |
|---:|---|
| 1 Foundation | Tenant and branch negative tests pass; production configuration/secrets are safe; audit/outbox/file controls documented; backup restore and migration rehearsal pass; SLO/alerts/runbooks assigned. |
| 2 Master Data | Every required master has tenant scope, validation, archive/history, permission, API/UI, import/export and downstream references; tax/payment definitions are not enabled before jurisdiction/provider sign-off. |
| 3 User/Role/Employee | Approved role matrix covers each API and branch; employee profile is source of workforce PII; offboarding disables login; rehire issues a new account; attendance/leave foundation passes. |
| 4 Customer/CRM | Lead conversion is atomic/idempotent and preserves contact/source; consent and privacy controls work; merge/export/delete paths are audited and tenant-safe. |
| 5 Service Operations | Active service cannot publish without valid branch price/duration and required staff/resources; historical appointments retain source snapshots. |
| 6 Appointments | Full walk-in/scheduled/online lifecycle works; staff/resource conflicts are DB/transaction-safe; timezone, notification, cancellation and branch permissions pass. |
| 7 POS/Billing | Tax and money rules signed off; invoice arithmetic, payment idempotency, split tender, refund and close reconcile; provider failure and retry are tested. |
| 8 Memberships/Packages | Sale, renewal, pause/cancel, expiry, redemption and refund reconcile to immutable liability/entitlement ledger; retry cannot duplicate value. |
| 9 Inventory | Ledger is source of on-hand; PO/GRN/transfer/count/consumption/retail sale trace to actors and documents; stock and financial totals reconcile. |
| 10 HR/Performance | Attendance, leave, commission rules and calculations are effective-dated and explainable; payroll output is approved, correctable by reversal and access-restricted. |
| 11 Finance | Expenses, settlements, receivables, tax and profitability drill to source; reporting reconciles to ledger; close/reopen is permissioned and audited. |
| 12 Marketing/Retention | Consent/opt-out/suppression enforced at send time; provider delivery/retry and attribution are recorded; loyalty/referral balance tests pass. |
| 13 Analytics | KPI definitions approved; each report is scope-safe, fresh, reconciled, accessible and export-audited; OLTP performance budget holds. |
| 14 Mobile | Staff/customer tasks pass supported-device/accessibility/security matrix; revoked access terminates; offline/retry cannot duplicate booking/payment. |
| 15 AI/Enterprise | Enterprise isolation/SSO controls pass; AI evaluation meets agreed thresholds with human override, versioning, drift/disable and no cross-tenant leakage. |

## Team responsibilities matrix (RACI)

Roles: **PO** Product Owner/CPO; **DM** Delivery Manager; **PA** Principal Architect; **BE** Backend; **FE** Frontend/Mobile; **UX** Product Designer; **QA** Quality Lead; **OPS** DevOps/SRE; **SEC** Security/Privacy; **DATA** Data/Analytics; **SME** domain expert (salon, HR or finance).

| Activity | PO | DM | PA | BE | FE | UX | QA | OPS | SEC | DATA | SME |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Product outcomes and priority | A | R | C | I | I | C | I | I | C | C | C |
| Requirements and acceptance | A | R | C | C | C | R | C | I | C | C | C |
| Architecture/domain decisions | C | I | A/R | R | C | I | C | C | C | C | C |
| Schema/migrations | I | I | A | R | I | I | C | C | C | C | C |
| UX and accessibility | A | C | C | C | R | R | C | I | C | I | C |
| API and integrations | I | C | A | R | C | I | C | C | C | C | C |
| RBAC/privacy/security | C | I | C | R | C | I | C | C | A/R | C | C |
| Test strategy and evidence | C | C | C | R | R | C | A/R | C | C | C | C |
| Deployment/observability | I | C | C | C | I | I | C | A/R | C | C | I |
| Finance/tax/payroll policy | A | C | C | C | I | I | C | I | C | C | R |
| KPI catalog/analytics | A | C | C | C | C | C | C | C | C | R | R |
| Release go/no-go | A | R | C | C | C | C | R | R | C | C | C |

**R = Responsible, A = Accountable, C = Consulted, I = Informed.** One accountable owner per activity. For small teams, one person may hold multiple roles, but independent security/finance approval must still be documented for high-risk actions.

## Documentation governance

Each document listed in `docs/README.md` has one accountable owner and named reviewers. Update in the same pull request/decision package as the behavior change; never defer permission, schema, API or runbook documentation for a later sprint. Delivery Manager checks staleness monthly. Superseded decisions are marked, not deleted.

## Risk and escalation

Any suspected cross-tenant exposure, duplicate/incorrect payment, booking double-allocation, data loss or PII/security incident is a release stop and immediate escalation to Security, Product and Operations. Other schedule/scope risks enter the RAID log with impact, probability, mitigation, owner and review date.
