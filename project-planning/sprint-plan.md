> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Sprint Plan

**Planning unit:** two weeks. Sprint estimates are placeholders until refinement and capacity planning. Roadmap phase estimates are ranges; one phase may use multiple sprints. Avoid packing all phase scope into fixed sprint promises before discovery.

## Multi-group delivery

All groups follow the canonical docs and shared Definitions of Ready/Done below. Group ownership and interface rules are in [`delivery-groups.md`](delivery-groups.md). Keep one prioritized product backlog, one integrated release train and shared requirement/decision records. Groups can implement against versioned contracts and mocks while dependencies mature; every sprint must still contribute an integrated increment. Hold weekly interface review and integration demo, run contract checks on merges, and use phase gates for real end-to-end journeys. A final release may assemble already-integrated increments, but should not discover cross-module wiring for the first time.

## Sprint operating cadence

- Planning: select a sprint goal, confirm dependencies/capacity, size stories, name acceptance/test owner.
- Daily: surface blockers and cross-domain integration risks.
- Review: demonstrate completed business outcomes with realistic roles/data.
- Retro: choose an improvement action with owner/date.
- Refinement: keep next two sprints ready; update dependency matrix and estimates.

## Initial sprint train (R0–R3)

| Sprint | Goal | Candidate deliverables | Exit evidence |
|---:|---|---|---|
| 1 | Production-safe foundation decisions | Tenant threat model, environments/secrets, logging policy, SLO draft, ADRs | Approved architecture/security backlog |
| 2 | Tenant and branch invariants | Composite FK audit, auth context, tenant test fixtures, backup/restore runbook | Cross-tenant negative suite and restore drill |
| 3 | Platform lifecycle | Tenant provisioning, subscription/entitlement skeleton, audit and feature policy | Server-side entitlement tests |
| 4 | Shared service patterns | Notification outbox, file policy, validation/error design system | Retry/privacy/error-state evidence |
| 5 | Master catalog baseline | Service categories/services, skills/designations, import preview | Tenant-safe catalog UAT |
| 6 | Product and finance master foundations | Products/brands/UOM/tax/payment/expense/membership type definitions | No unsupported operational activation; validation matrix |
| 7 | Employee and user access | Onboarding, employee account linking, custom roles and scoped assignments | Joiner/access review UAT |
| 8 | Employee lifecycle | Employment history, offboarding, rehire, shifts and branch assignments | Disabled login and rehire negative/positive tests |
| 9 | Customer/lead journey | Customer contacts/consent, lead follow-up and conversion | Conversion retains source/contact; dedup UAT |
| 10 | Service readiness | Branch pricing, eligibility, resources, availability policy | Publish/preview per branch |
| 11 | Booking safety | Availability API and DB concurrency enforcement | Parallel collision tests pass |
| 12 | Front-desk appointment flow | Calendar, walk-ins, waitlist and lifecycle states | Receptionist task test and audit events |
| 13 | Customer online booking | Public booking, confirmation and customer self-service | Mobile booking conversion test |
| 14 | Service delivery completion | Check-in, provider workflow, service completion | Appointment-to-service lifecycle UAT |
| 15 | Checkout foundation | Invoice quote, service lines, tax/discount/tip rules | Monetary invariant/property tests |
| 16 | Payment processing | Provider integration, idempotency, tender and refund | Sandbox reconciliation and replay tests |
| 17 | Daily close | Cash sessions, settlement reconciliation, receipts | Accountant/cashier close sign-off |
| 18 | Stabilization / pilot | Migration rehearsal, performance baseline, support playbook | R3 pilot go/no-go |

## Follow-on sprint themes

R4: membership/package ledger, renewals and redemption. R5: vendor, purchase order, receipt, stock movements, counts and product checkout. R6: attendance/leave, commission, payroll provider and expense/finance close. R7: consent-safe campaigns, loyalty/referral and attribution. R8: reporting read model and KPI dashboards. R9: staff/customer mobile. R10: SSO/SCIM, franchise controls, white-label and governed AI.

## Definition of Ready

User story has persona/problem/outcome; acceptance criteria; dependencies and tenant/branch scope; data/privacy classification; API/UI states; test plan; estimate; owner; telemetry/audit needs; no unresolved blocking policy.

## Definition of Done

Use `docs/09-testing-strategy.md`. Additionally, code is reviewed; OpenAPI/schema/navigation/RBAC/docs synchronized; migrations rehearsed; support/telemetry ready; feature flag/rollback plan defined; demonstration proves the sprint goal; no critical/high defects or explicit signed exception.

## Sprint health

Track planned vs accepted outcome (not activity), carryover, escaped defects, change failure, cycle time, blocked time, tenant/security defects, payment/booking reconciliation exceptions and customer task completion. Reforecast after three sprints; do not hide scope change in velocity.
