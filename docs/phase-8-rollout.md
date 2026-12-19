# Phase 8 rollout — Memberships & Packages

Finalized 8 December 2026. Engineering acceptance covers policies, published plans, purchases, activation, redemption, corrections and reporting. The workstation's 7 December rehearsal passed. **The agent has not migrated the salon database or enabled new sales.**

## Evidence and deployment boundary

See [delivery and remaining risks](../project-planning/phase-8-results.md) and [source/evidence manifest](../project-planning/evidence/phase8-release.json). Accepted checks: 301 safe backend tests, production frontend build, 53 synthetic browser journeys and 41 purchase-workflow PostgreSQL scenarios. Earlier policy/plan rehearsals passed 21/23 scenarios.

The final disposable run migrated and restored c2f91d3087a4 with 91 tables and zero drift. Existing invoices, payments, published plans and shared role assignments were preserved. No customer entitlements were fabricated. Synthetic browser tests do not substitute for salon operator UAT.

Migration sequence:
1. a0d7fb1e6582 — categorized policy revisions and owner policy grants.
2. b1e80c2f7693 — plan identities, immutable versions and owner plan grants.
3. c2f91d3087a4 — purchased contracts/events, billing linkage and owner workflow grants.

Before rollout, confirm the live revision, retain the usual pre-upgrade backup/restore evidence and coordinate schema/backend/frontend deployment. New benefit requests require the new backend. Legacy ordinary billing request fingerprints remain compatible. Review the source manifest if code changes after this acceptance; rerun affected checks.

## Apply the reviewed release

From the repository root, the isolated verification command is:

~~~powershell
& '.\backend\.venv\Scripts\python.exe' '.\scripts\verify_phase8_benefits.py'
~~~

Docker Desktop must be running. The verifier creates synthetic data only in owned disposable databases, writes project-planning/evidence/phase8-benefits.json and stops its container. A Docker access failure is an unverified infrastructure result, not an application pass.

After the deployment backup and release review, the operator applies the target migration from backend:

~~~powershell
Set-Location -LiteralPath 'C:\SK\Projects\beauty-saas\beauty-saas\backend'
& '.\.venv\Scripts\python.exe' -m alembic current
& '.\.venv\Scripts\python.exe' -m alembic upgrade c2f91d3087a4
~~~

Confirm the live schema against the source with the existing read-only schema inspection procedure, then restart backend and frontend together. Do not infer a successful live migration from the disposable report.

## Commission policies, plans and access

1. Organization Settings → Membership & Package Policies: explicitly save defaults and per-setting branch override authority. Displayed defaults at revision zero do not authorize a purchase.
2. Branch Settings → Branch Membership Policies: review inherited values and only the permitted exceptions. Revocation suppresses an override; regrant requires a new branch review.
3. Memberships & Loyalty → Membership Plans / Service Packages: publish price, duration and active same-currency eligible branches. Membership percentage covers all services. Package row allocations cover the full row quantity and must sum to price.
4. Assign operator permissions. New actions initially belong only to the designated owner through PLATFORM_OWNER_BENEFIT_WORKFLOWS; shared roles are not expanded. Refresh access after changes.
5. Enable the existing Memberships & Packages capability for intended new sales after operator validation. Policy/plan preparation can occur before commissioning. Disabling new sales later must not hide existing paid obligations.

| Operator action | Required authority |
|---|---|
| Read scoped customer benefits | MEMBERSHIP_VIEW or an appropriate benefit action; customer workspace separately requires customer visibility |
| Sell or manually renew | MEMBERSHIP_SELL + BILLING_CREATE at selling branch |
| Apply benefit in POS | MEMBERSHIP_REDEEM + BILLING_CREATE at serving branch |
| Pause/resume | MEMBERSHIP_MANAGE at selling branch and allowed purchased policy |
| Override eligible branches | Organization-wide MEMBERSHIP_MANAGE and permitted purchased policy |
| Cancel/correct purchase payment | MEMBERSHIP_CANCEL + BILLING_REFUND at original selling branch |
| Restore corrected service benefit | MEMBERSHIP_CANCEL + BILLING_REFUND at original service branch |
| See original purchase finance | BILLING_VIEW at selling branch |

Provisioning preserves existing owner-role assignments, including revocations; it invents no policy approval, plan, customer benefit or payment. See [onboarding](../organization-onboarding/README.md).

## Operator workflow and UAT

- Customers & CRM → Customers → Open customer → Memberships & packages. Select branch, choose Purchase or renew a plan, review current frozen terms, then use the existing payment page.
- A membership remains pending until its purchased funding requirement is met. Collect remaining money against the original invoice; do not create another plan purchase to settle debt.
- POS: choose customer and services, explicitly select an eligible membership or package quantities. Wait for server preview. Prepaid coverage reduces the amount due and is displayed separately from new payments.
- Appointment checkout retains delivered service quantities and agreed prices. Confirm a real appointment-to-POS journey with the salon's services/staff before live use.
- Customer benefits: reasoned pause/resume, branch exception, cancellation/refund or original payment correction. Cancellation shows policy credit and original tenders. A payment reversal can place benefits on hold until funding is restored.
- Invoices & sales history: correct an entire service bill before restoring its original benefits. For a zero-charge package bill, Restore benefits retains the original evidence without fabricating a refund. Cancelled contracts cannot be revived through restoration.
- Sales & Revenue: compare selling-branch collections/unused obligations and serving-branch delivered allocation. Verify refunds and day-close totals with branch staff.

UAT must include cashier, manager and read-only roles, branch switching, stale review, split tender/reference, a lost-response retry, partial funding where approved, service correction, cancellation and end-of-day close.

## Recovery and troubleshooting

- Uncertain response: use Retry pending transaction with the retained original command. Do not generate a new key to repeat the same sale/refund.
- 409 stale quote/revision: reload and review current terms, funding or remaining visits. The server does not silently replace approved terms.
- Permission denied: verify action grant and branch scope, including original selling-branch authority for purchase corrections. A serving-branch grant does not expose another branch's finance.
- Sale unavailable: confirm saved organization policy, commissioned capability, active plan/version, active customer and compatible eligible branch/currency.
- Underfunded, paused, expired or cancelled benefit: use the retained account history and approved lifecycle path. Do not edit ledger rows.
- No general credit/reversal on a purchase: use the customer benefit correction flow so policy, remaining value and original tender are enforced.

Published/purchased history cannot be destructively downgraded. Prefer a forward correction. A pre-upgrade restore is an isolated operational recovery requiring reconciliation of any later sales; never erase intervening transactions silently.

## Remaining production limits

Membership renewal is manual. Loyalty, gift cards, family sharing, recurring charges and automatic expiry forfeiture are excluded. Current unused allocation/funding projections include expired open packages and are not historical period-end balances. They do not certify statutory tax treatment or revenue recognition. Realistic production load/lock testing, live UAT, monitoring and local financial review remain required.
