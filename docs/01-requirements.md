# Business Requirements & Product Vision

**Status:** Baseline framework; product owner approval required for unresolved policy choices.  
**Product:** Multi-tenant Beauty & Wellness SaaS for salons, beauty parlours, nail studios, spas, wellness clinics, makeup studios and franchise groups.

## Purpose and scope

This document is the source of truth for customer problems, business outcomes, personas, requirements and measurable acceptance. It captures what the product must do and why; technical design belongs in `02-architecture.md`, and sprint scope belongs in `../project-planning/sprint-plan.md`.

### Product vision

Help beauty and wellness businesses run a reliable customer journey—from discovery and booking through service, payment, retention and branch-level business control—using one tenant-safe system. Build for the operating realities of front desk teams, practitioners, owners and finance teams. Grow from a salon MVP into multi-branch and franchise capability without weakening tenant privacy or financial correctness.

### Product principles

1. A client can move from booking to checkout without staff re-entering the same data.
2. Employee profile/employment data is the workforce source of truth; User accounts provide authentication and authorization.
3. Tenant and branch scope is enforced on APIs and data relationships, not only in the UI.
4. Financial, stock, membership and audit histories are append-only or corrected through reversal entries.
5. Local business rules (tax, currency, timezone, consent and retention) are explicit and versioned.
6. Human operators can understand, override and audit automation.

## In scope

Organization/branch setup; tenant subscription and entitlements; catalog; identity/RBAC; employees; customer/CRM; appointment and walk-in operations; service and product checkout; payment recording/integration; memberships/packages; inventory/procurement; HR/performance; financial management; marketing/retention; analytics; mobile experiences; enterprise and AI capabilities.

## Out of scope until separately approved

Automated employment decisions; autonomous clinical advice; custody of card data; full general ledger replacement; tax filing/legal advice; franchise royalty settlement without contract rules; unrestricted customer-data resale.

## Personas and outcomes

| Persona | Primary outcome | Measures |
|---|---|---|
| Owner / investor | Understand profitable growth and branch health | Net revenue, gross margin, utilization, repeat rate, cash reconciliation |
| Organization admin | Configure the tenant safely | Setup completion, permission errors, time to open a branch |
| Branch manager | Run the day and fill capacity | Empty slots, utilization, no-show rate, service delays |
| Receptionist / cashier | Move customers through booking and payment quickly | Booking time, checkout time, queue length, payment exceptions |
| Practitioner | Deliver service with context and manageable schedule | Schedule clarity, client context, service documentation, payout transparency |
| HR / accountant / marketer | Complete specialized work with least privilege | Close/pay-run time, reconciliation accuracy, campaign ROI |
| Customer | Find, book, attend, pay and return easily | Booking conversion, self-service completion, satisfaction, repeat visits |

## Requirement and acceptance format

Use this template for each requirement:

```text
ID / Name:
Persona and problem:
Business outcome / KPI:
Preconditions and scope (tenant, branch, role):
Main flow:
Alternate / failure flows:
Data created or changed:
Permissions and privacy:
Audit / notification effects:
Acceptance criteria (Given / When / Then):
Non-functional requirements:
Dependencies:
Priority / release / owner:
Open decisions:
```

## Requirement quality rules

- Every workflow must state organization and branch scope.
- “Manage” must be decomposed into view/create/update/deactivate/export/approve as applicable.
- Money requirements specify currency, rounding, tax basis, discount order, refunds, tender and reconciliation.
- Time requirements specify tenant/branch timezone, daylight-saving handling and date-boundary behavior.
- Customer communication requires purpose, consent, opt-out, delivery and suppression handling.
- Each requirement has observable acceptance criteria, a business owner and a release target.

## Ownership and update process

**Accountable:** Chief Product Officer / Product Owner. **Contributors:** business analyst, salon operations representative, engineering, UX, security/privacy, finance and customer support. Update during discovery, policy decisions or release changes. Changes to approved business policy require a decision record in `10-implementation-log.md` and impact notes in the dependency matrix.

## Dependencies

Vision and personas inform every document. Requirements depend on customer discovery and jurisdiction-specific tax/privacy decisions; architecture, UI, APIs, database and tests must link back to requirement IDs.
