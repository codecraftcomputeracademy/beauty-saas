> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Release Plan

**Owner:** Release Manager / Delivery Manager. **Cadence:** release train at phase exits; deploy through development → integration → staging → pilot → general availability.

## Version history

| Version | Date | Status | Scope | Notes |
|---|---|---|---|---|
| R0.1 | TBD | Planned | Foundation pilot | First gated release; no production date committed |
| R1.0+ | TBD | Planned | Follow the release train below | Assign version/date after capacity and provider discovery |

Add a row for every deployment, including hotfixes. Do not backfill a planned release as shipped until its go/no-go evidence and deployment identifier are recorded.

## Release train

| Release | Scope | Target audience | Gate |
|---|---|---|---|
| R0 Platform Foundation | Phase 1 | Internal engineering / pilot tenant | Tenant isolation, secret handling, migration restore, observability and runbook |
| R1 Business Setup | Phases 2–4 | Pilot org admins, HR and reception | Catalog import, RBAC matrix, lead conversion, employee lifecycle UAT |
| R2 Core Operations | Phases 5–6 | Branch managers, reception, providers | Booking concurrency, schedule/resource correctness, notifications and accessibility |
| R3 Service-to-Cash | Phase 7 | Cashiers, owners, accountants | Payment provider certification, tax sign-off, refunds, reconciliation and PCI scope review |
| R4 Repeat Revenue | Phase 8 | Owners, reception and customers | Membership liability/accounting, redemption/refund and renewal retry controls |
| R5 Inventory Control | Phase 9 | Inventory managers and branches | Stock ledger, count/transfer, valuation and product checkout reconciliation |
| R6 Workforce & Finance | Phases 10–11 | HR, accountant, owners | Payroll/commission reconciliation, close and report definitions |
| R7 Customer Growth | Phase 12 | Marketing and customers | Consent, suppression, templates, deliverability and campaign outcome tracking |
| R8 Analytics | Phase 13 | Owner and managers | KPI reconciliation, scope, freshness and export audit |
| R9 Mobile | Phase 14 | Staff and customers | App security, supported devices, store policy, performance and crash gates |
| R10 Enterprise & Intelligence | Phase 15 | Enterprise/franchise customers | SSO/SCIM, tenant controls, model governance, independent security review |

## Release checklist

- Approved scope, user stories, owners and release notes.
- All phase acceptance criteria and regression suites pass; no unresolved P0/P1 security or data integrity issue.
- OpenAPI/schema/migration compatibility and backup/restore checked; forward and compensation procedures ready.
- Monitoring, alerts, SLOs, feature flags/entitlements, support escalation and rollback documented.
- Data migration/import rehearsed with counts, reconciliation, error report and customer sign-off.
- Provider sandbox/certification and production keys handled in secret manager.
- Privacy, access, retention, consent and accessibility review complete.
- Pilot success metrics and rollback thresholds agreed before deployment.

## Versioning and deployment

Use semantic versioning for public API contracts and calendar release identifiers for product releases (e.g., `R3.0`). Separate database migration versions. Deploy progressively by internal tenant, design partners, then eligible customer cohort. Stop rollout on error-rate, payment reconciliation, cross-tenant, booking conflict or data-loss threshold breach. Rollback can be code rollback plus forward-compatible DB migration or compensating action; never assume schema downgrade is safe.

## Release notes template

```text
Release ID / date / status:
Customer-visible changes:
Admin actions / migration guidance:
API and integration changes:
Known limits:
Security/privacy changes:
Operational metrics / support links:
Rollback/mitigation:
Approvers:
```
