# Product & Engineering Documentation Index

**Current delivery authority:** [Maturity-first Phase 0–10 roadmap](../project-planning/roadmap.md). Earlier feature-first phase numbers are historical. Start with the [Phase 0 execution plan](../project-planning/phase-0-architecture-stabilization.md) and [operational runbook](phase-0-runbook.md).

These documents are the governed source of truth for the Beauty & Wellness SaaS roadmap. Product decisions belong in requirements and decision records; implementation facts belong in architecture/schema/API and release notes. Link changes to phase, sprint, requirement and test evidence.

| File | Purpose / accountable owner | Update trigger | Dependencies |
|---|---|---|---|
| `01-requirements.md` | Vision, personas, business requirements — CPO/Product Owner | Discovery, policy or scope decision | Customer research, business rules |
| `02-architecture.md` | System boundaries, security, NFRs — Principal Architect | Domain, provider, deployment or NFR change | Requirements, threat model |
| `03-database-design.md` | ERD, constraints, migrations — Data Architect | Model/migration change | Requirements, architecture, retention |
| `04-modules-roadmap.md` | Phases, dependencies, release mapping — CPO/Delivery Manager | Reprioritization, sizing or dependency change | All approved findings |
| `05-ui-ux-specification.md` | Navigation, screen and interaction specs — Design Lead | Journey/device/accessibility change | Requirements, RBAC, API states |
| `06-api-specification.md` | API/integration contracts — Backend Lead | Contract/provider change | Architecture, DB, RBAC |
| `07-rbac-permissions.md` | Role catalog and access matrix — Security Owner | Role, route or data classification change | Requirements, API, architecture |
| `08-reports-kpi-catalog.md` | KPI formulas and report scope — Analytics Owner | Metric/source/accounting change | Domain data, finance sign-off |
| `09-testing-strategy.md` | QA, UAT, regression and release gates — QA Lead | Risk, architecture or release-policy change | Acceptance criteria, APIs, DB |
| `10-implementation-log.md` | Decisions, debt, release notes — Delivery Manager | Decision/change/release | All other documents |
| `../project-planning/roadmap.md` | Master timeline and milestones — Delivery Manager | Capacity/release forecast change | Roadmap, estimates |
| `../project-planning/releases.md` | Release scope, gates and deployment — Release Manager | Release planning/deploy | Roadmap, QA, operations |
| `../project-planning/sprint-plan.md` | Sprint goals and delivery — Scrum Lead/Delivery Manager | Sprint planning/review | Prioritized backlog, capacity |
| `../project-planning/dependency-matrix.md` | Critical path — Architect + Delivery Manager | Dependency discovery/change | Domain and technical decisions |
| `../project-planning/delivery-groups.md` | Bounded domain ownership, contracts and integration cadence — Delivery Manager + Principal Architect | Team/domain boundary or interface change | Roadmap, architecture, dependency matrix |
| `contracts/README.md` | Register and change rules for module contracts — Principal Architect | New module contract or interface governance change | Canonical API, architecture and RBAC docs |
| `contracts/platform-foundation.md` | Group A tenant, identity, authorization, capability and event baseline — Platform/Backend Lead | Shared platform interface or invariant change | Architecture, DB, API, RBAC, security review |
| `contracts/workforce-setup.md` | Group B employee, employment, account-link and setup baseline — Workforce/Backend Lead | Employee lifecycle, account linkage, branch scope or workforce contract change | Requirements, architecture, DB, API, RBAC, Group A platform contract |
| `contracts/customer-growth.md` | Group C customer, contact and lead-conversion baseline — CRM Product/Backend Lead | Customer/contact lifecycle, consent or lead conversion contract change | Requirements, architecture, DB, API, RBAC, Group A platform contract |
| `contracts/service-operations.md` | Group D scheduling and service lifecycle baseline — Operations Product/Backend Lead | Availability, allocation, appointment lifecycle or billing handoff change | Requirements, architecture, DB, API, RBAC, Group A–C contracts |
| `contracts/commerce-supply.md` | Group E billing and supply domain baseline — Commerce Product/Backend Lead | Invoice, tender, tax, refund, inventory or membership contract change | Requirements, architecture, DB, API, RBAC, Group A–D contracts; Finance approval |
| `contracts/finance-data-channels.md` | Group F finance reporting and channels baseline — Finance/Data Product Lead | KPI, report scope, accounting semantics or channel contract change | Approved KPI catalog, billing/operations contracts, RBAC, privacy/finance approval |

## Governance

Review the index quarterly. Every document has an accountable owner; a reviewer does not silently overwrite another owner's policy. Proposed changes are marked with status and date, reviewed by affected domain owners, then merged with a decision-log entry when behavior, security, data or release commitments change.

The [Phase 1 deployment and recovery guide](phase-1-rollout.md) covers the security migration, operator sign-off and protected owner recovery.

- [Phase 5 customer lifecycle rollout](phase-5-rollout.md) — migration, operator checks, recovery and limits.


## Phase 6 — 27 November 2026

[Phase 6 inventory/procurement rollout](phase-6-rollout.md) covers reviewed counts, recovery, preflight, legacy-transfer review and operator acceptance.


## Phase 7 — 27 November 2026

[Phase 7 workforce rollout](phase-7-rollout.md) covers versions, lifecycle, private documents, legacy checks and operator acceptance.


## Phase 8A — 29 November 2026

[Phase 8 rollout](phase-8-rollout.md) covers the policy-governance increment and remaining membership workflow gates. [Phase 8 progress](../project-planning/phase-8-progress.md) separates local evidence from pending database and financial integration acceptance.

- [Phase 9 rollout and customer access recovery](phase-9-rollout.md) — complete customer self-service engineering acceptance; public deployment remains gated. [Delivery, evidence and remaining risks](../project-planning/phase-9-results.md).

- [Phase 10 portable operations](phase-10-operations.md) — tenant routing, runtime configuration, preflight, coordinated release, recovery and deployment gates. [Final delivery and evidence](../project-planning/phase-10-results.md).
