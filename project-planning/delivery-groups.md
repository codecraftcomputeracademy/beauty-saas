> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Delivery Groups & Module Integration Model

## Purpose

Define parallel domain ownership while every group follows the same approved product, architecture, security and delivery documentation. Groups own bounded module outcomes and contracts; no group owns a private fork of requirements, API standards, RBAC or data policy.

## Shared source of truth

All groups use `docs/01` through `docs/10` and the canonical planning files. Each module also maintains a short contract page under `docs/contracts/` using the API and database templates; it records API/event schema, data ownership, permissions, dependencies, SLO, tests and release status. A group may propose changes, but accepted policy updates are merged into the canonical docs in the same change set.

## Proposed groups

| Group | Domain ownership | Roadmap phases | Primary accountable roles |
|---|---|---|---|
| A. Platform & Enablement | Tenant/branch foundation, subscriptions/entitlements, auth primitives, audit, notifications, files, CI/CD, observability, shared components | 1; cross-cutting | Architect, Platform/Backend Lead, DevOps/SRE, Security |
| B. Business Setup & Workforce | Organization setup, master data, users/RBAC, employees, schedules, attendance/leave, HR/commission/payroll interfaces | 2, 3, 10 | Product Owner, Workforce Lead, HR SME, Security |
| C. Customer & Growth | Customer/contact/consent, lead lifecycle, CRM, referrals, campaigns, loyalty and retention | 4, 12 | CRM Product Lead, Backend/Frontend, Marketing/Privacy SME |
| D. Service Operations | Service availability, branch pricing, staff/resource mapping, appointments, walk-ins, online booking, service lifecycle | 5, 6 | Operations Product Lead, Scheduling Lead, UX, QA |
| E. Commerce & Supply | Service POS, tax/payment/refund, wallet/gift, membership/package, products, procurement, inventory and consumption | 7, 8, 9 | Commerce Lead, Inventory SME, Finance SME, QA |
| F. Finance, Data & Channels | Expenses, settlement/close, finance reports, KPI read models, mobile clients, enterprise/franchise controls, AI readiness | 11, 13, 14, 15 | Data/Finance Lead, Mobile Lead, Architect, Security |

Groups can adjust staffing or split a domain when throughput justifies it. Keep one product backlog and one release manager. Shared services (QA, design, privacy/security and SRE) are embedded or explicitly allocated across groups, not assumed to be unlimited.

## Parallel work and dependency gates

### Work that can start in parallel after the Phase 1 contract baseline

- Group B can define catalog and workforce schema/API contracts.
- Group C can define customer, lead and consent contracts.
- Group D can prototype calendar/service flows against mocked catalog and workforce APIs.
- Group E can define invoice/payment/inventory ledgers and provider sandbox contracts; production checkout still waits for appointment and tax/payment gates.
- Group F can define KPI semantics and mobile design prototypes against mocks; production reports/mobile actions wait for stable domain events/APIs.

### Work that must respect dependencies

- Booking allocation cannot go live until service, employee/resource availability and conflict enforcement are integrated.
- Checkout cannot finalize appointments until booking/service completion contract is stable.
- Retail checkout cannot decrement stock until inventory posts atomically or through a reliable outbox/reconciliation contract.
- Membership redemption cannot ship before invoice/payment/refund and liability semantics are approved.
- Finance/analytics cannot publish final metrics before sales, refunds, stock and payroll semantics are versioned.
- Campaign automation cannot send without consent and suppression APIs.
- Mobile can build shared navigation and visual shells early; workflow actions must consume the same APIs and authorization model as web.
- AI/enterprise go-live remains gated on mature data, model governance, tenant isolation and SSO/security acceptance.

## Contract-first implementation protocol

1. Domain groups agree on entity owner, APIs/events, permission codes, tenant/branch scope, error and idempotency semantics before parallel implementation.
2. Publish OpenAPI and event schemas with examples and fixtures. Version contracts; use mocks generated from the schema.
3. Groups build independently behind feature flags with contract tests and owned test fixtures. Avoid direct writes into another domain's tables; use its API/event or an approved shared transaction boundary.
4. Merge small increments to the shared integration branch continuously. Run cross-group contract tests on every merge and deploy weekly to an integration environment.
5. Use a release integration pod/rotation (one engineer per contributing group plus QA/SRE) to resolve schema, configuration and end-to-end gaps. Do not defer integration until the end of a phase.
6. Before release, exercise real journeys across modules with realistic tenant/branch/role data, provider sandbox and migration from the previous release.

## Interface ownership and escalation

Each domain has one API/data owner and one product owner. Interface changes require consumer notification, compatibility window, migration note and contract tests. Disputes escalate to Principal Architect for boundaries, Product Council for workflow/policy, Security/Privacy for trust/data, and Finance SME for money/accounting. Delivery Manager updates the dependency matrix and milestone when a contract slips.

## Integration cadence

- Daily: group-level integration and blocker sync.
- Weekly: cross-group interface review and integration build/demo.
- Each sprint: integrated end-to-end increment and dependency refresh.
- Each phase: consumer sign-off, contract freeze window, migration rehearsal, release gate.
- Monthly: portfolio reforecast, capacity and cross-team risk review.

## Success measures

Contract-test pass rate; integration environment uptime; cross-group blocked days; defects found after phase integration; release change-failure rate; complete user journeys passing; domain-owner acceptance; no cross-tenant/branch/payment integrity defect.
