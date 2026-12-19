> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Module Dependency Matrix & Critical Path

## Domain dependencies

| Capability | Depends on | Enables |
|---|---|---|
| Tenant, branch, identity, audit, notification, file, validation | None | Every module |
| Service/product/tax/UOM/skill/designation master data | Foundation | Service setup, checkout, stock, HR |
| Users/RBAC/Employees/branch assignments | Foundation + master data | Customer ops, service eligibility, schedules, audit actors |
| Customer/lead/contact/consent | Foundation + basic services | Appointment booking, billing, marketing |
| Service/branch pricing/resource/staff rules | Master data + employees + branches | Availability and appointment booking |
| Shifts/availability/booking rules | Employee + branch + service/resources | Walk-in and scheduled/public booking |
| Appointment lifecycle | Customer + service + staff/resource availability | Checkout, service performance, rebooking |
| Invoice/payment/tax/refund | Appointment + service price + customer + provider | Membership/package, financial reports, marketing attribution |
| Membership/package/gift liability | Customer + invoice/payment/refund | Redemption, loyalty, retention, revenue recognition |
| Inventory/procurement/consumption | Product/UOM/vendor + branch + service recipes + checkout | Retail POS, COGS, reorder analytics |
| Attendance/commission/payroll | Employee + shifts + appointment/service completion + POS + policy | Labor reports, finance close |
| Finance/close/profitability | Payment/tax/refund + inventory valuation + payroll + expenses | Executive dashboards, franchise reporting |
| Campaigns/loyalty/referrals | Consent + customer + appointment/invoice/membership events + notifications | Retention and attribution reporting |
| Analytics | Governed event semantics across domains + RBAC | Owner/branch/role dashboards and exports |
| Mobile apps | Stable authenticated APIs, booking/attendance/membership flows | Customer/staff adoption |
| AI/enterprise | Mature domains/data + privacy/SSO/security/observability | Forecasting, enterprise and franchise controls |

## Critical path

`Foundation → Master Data → Workforce/RBAC + Customer → Service Operations → Booking → Service Checkout/Payments → Membership + Inventory → Payroll/Finance → Marketing/Analytics → Mobile → AI/Enterprise`.

## Parallel development and integration gates

The delivery-group plan in [`delivery-groups.md`](delivery-groups.md) assigns domain ownership. Once Phase 1 tenant/auth/API conventions and the integration environment are established, setup/workforce, customer/consent, service operations, commerce ledgers, and analytics/mobile prototypes can progress against reviewed contracts and mocks. This permits parallel implementation; it does not remove the dependency edges above. A consuming module may merge mock-backed work early, but production activation requires the relevant hard gates and integrated contract/UAT evidence. Contract changes require consumer review, compatibility handling and updated fixtures.

### Hard gates

- No booking go-live before transaction-safe staff/resource conflict protection and timezone validation.
- No payment go-live before provider idempotency, refund, reconciliation, tax and audit policy.
- No retail product checkout before inventory ledger and stock posting are atomic with invoice posting (or a reliable outbox/reconciliation design exists).
- No membership redemption before payment liability and reversal policy is approved.
- No payroll go-live before time/commission source and jurisdiction policy are reconciled by finance/HR.
- No bulk campaign before consent, suppression, unsubscribe and delivery logs are enforceable.
- No report/AI/enterprise claims before tenant scope and metric definitions are tested.

## Technical dependencies

| Technical capability | Required by | Blocking condition |
|---|---|---|
| Tenant context + composite tenant FKs | Every data domain | Any cross-tenant write/read test fails |
| Authorization policy engine + scope tests | All staff and reports | UI-only restriction or broad action permission |
| Outbox/idempotency/retry | Payments, messages, stock, membership | Duplicate side effect or lost callback |
| Effective-dated policy and immutable event ledger | Pricing, payroll, tax, inventory, membership | Historical transaction changes when config changes |
| Migration/backup/restore process | Every release | Cannot restore or reconcile staging migration |
| Reporting read model | Analytics/mobile dashboards at scale | OLTP query latency or scope leakage |

## Change control

Owner: Principal Architect + Delivery Manager. Update when a new dependency, provider, policy or data flow is found. Review at each phase gate. If a dependency slips, re-sequence only independent design, data import, test automation or documentation; do not bypass business correctness gates.
