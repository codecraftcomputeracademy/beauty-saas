# Phase 8 — Memberships & Packages execution plan

Status: policy decisions approved; incremental implementation in progress, 29 November 2026. Phase 7 engineering acceptance passed; live rollout remains a separate gate. Readiness baseline: 73/100 (expert estimate, ±10), unchanged until acceptance.

## Evidence and dependencies
The repository contains navigation placeholders and the optional MEMBERSHIPS_PACKAGES capability, but no membership/package models, routes, sale, entitlement, redemption or refund implementation. The POS membership field currently displays a dash. The historical feature roadmap is not an implemented contract.

Reuse Phase 1 branch/tenant authorization and owner-only migration grants; Phase 3 financial commands, invoices, tender records, linked credits/returns and day locks; Phase 5 customer identity, history and merge safeguards; Phase 6 command recovery UX; Phase 7 stable workforce and appointment checkout. Do not add recurring billing, gift cards, loyalty points or a second cash/deposit ledger.

## Approved operating decisions — 29 November 2026
- Memberships provide a plan-specific percentage discount on all services for a defined term. Service/category exclusions are not part of this phase.
- Packages contain prepaid quantities of named services.
- Administrators set eligible branches per plan and may override eligibility for an individual member. Cross-branch use requires the purchase currency.
- Policies live in categorized Organization Settings. The organization permits each individual branch override; locked settings are inherited.
- Membership full-payment activation is the initial default. Package activation is an organization decision, including paid-value-only or full benefits after partial payment.
- Existing purchases retain original terms; policy/plan changes apply to new purchases and manual renewals.
- Collection belongs to the selling branch; redeemed service value to the serving branch.
- Package refund options: none, unused purchased value, or unused value less a configured fee.
- Membership refund options: none, before first benefit use, or remaining-day proration; optional cancellation fee.
- Discount stacking is organization-controlled, off by default. Membership discounts cover all services.
- Organizations may enable membership/package pauses and set duration limits.
- No automatic renewals, gift card, loyalty or family-sharing expansion.

Implementation defaults remain configurable: refunds use original paid allocation; pause expiry extension starts enabled; branch override authority starts disabled. No automatic monetary forfeiture at expiry. Member exceptions require a reason and audit evidence.

## Incremental execution
1. Define immutable published plan versions and explicit customer purchase terms. Retain archived versions and operational history. Validate mandatory duration, positive money/quantities, nonempty service selections, unique service rows and currency/branch ownership. Changes require reviewed revisions; archive removes a plan from new sales without voiding paid benefits.
2. Connect policy-eligible purchases to existing financial evidence and original-result command recovery. Preserve invoice/customer/service/price/tax snapshots. Avoid a separate ungoverned payment store. Existing sales, returns, day closing and receipts must account for these operations exactly once.
3. Add an append-only entitlement/value journal. Serialize redemption/cancellation/reversal on the purchased account; enforce customer, branch, currency, dates, plan terms and remaining quantities. Tie redemption to invoiced service lines and completed appointment handoffs. Never consume at booking or silently erase expired value.
4. Integrate eligible benefits into the existing POS and customer workspace. Show terms, expiry, remaining units, benefit applied and amount still due. Cashiers apply approved benefits without receiving arbitrary discount authority. Disable ineligible actions with useful reasons. Preserve ordinary checkout when the optional capability is uncommissioned.
5. Keep membership/package policies in categorized Organization Settings; Branch Settings exposes only organization-permitted overrides. Separate plan administration, benefit viewing, sale/redemption and cancellation permissions. New authority is granted only to designated owners; shared roles are unchanged. Existing paid obligations remain reviewable when new sales are disabled.
6. Add customer history and branch/currency reconciliation of purchases, use, restorations, cancellations and remaining value. Define prepaid collections separately from delivered service value; do not label statutory accounting/tax readiness without an approved policy.
7. Verify focused safe tests, frontend build, browser journeys, actual PostgreSQL API and concurrency cases, clean schema, populated upgrade and restore. Publish rollout guide, source inventory, honest before/after readiness and remaining deployment gates.

## Architectural constraints and risks
- Money must use Decimal and deterministic allocation; partial consumption/refund must preserve the final rounding remainder.
- Plan changes cannot rewrite customer contracts. Archive and expiry cannot manufacture cash refunds or revenue entries.
- Cross-branch and multi-currency eligibility are explicit and enforced on the backend.
- Replay must return the original result even after expiry/cancellation/day close, while rechecking current authority.
- Lock order must agree with billing, customer merge, inventory and day closing; simultaneous use/cancel/reversal cannot overspend units/value.
- Financial correction paths must not leave an active benefit funded by a reversed purchase; service-credit paths must not restore units twice.
- Tax timing, refund terms and treatment of unused expired value need explicit commissioning review. No automatic forfeiture.
- Migration preserves all existing financial, customer and workforce history. No invented legacy memberships, balances or permissions.
- Avoid fragile positional invoice-line data structures when extending checkout; use named benefit data with bounded integration changes.

## Acceptance gate
A customer can buy approved terms, receive a receipt, see the active benefit, use it through ordinary/appointment checkout, recover a lost response and perform an authorized eligible cancellation/reversal, with consistent ledger, invoice, tender and close totals. Unauthorized and foreign-tenant access, stale terms, double redemption, cancellation/use races and duplicate requests are rejected safely. Read-only and disabled-feature UI journeys make no forbidden requests.

Phase 8 is not complete until database/browser evidence and the policy-dependent workflow pass. Phase 9 remains unstarted.

## Integration contract (implemented; acceptance recorded below)

| Workflow | Existing integration | Required invariant |
|---|---|---|
| Plan publication | Optional capability and branch administration | Published terms immutable; reviewed edit creates a new version; no silent updates to sold contracts |
| Purchase/renewal | FinancialCommand, existing tender/receipt and day-close mechanisms | Policy-validated funding, one original result, fixed customer, selling branch/currency, eligible branches and purchased version |
| Membership use | Existing service invoice calculation | Benefit derived from approved terms, service lines only; no arbitrary discount permission granted; organization-controlled stacking, off by default |
| Package use | Existing invoice creation and appointment checkout | One unit movement per invoiced source; quantity available under lock; no redemption at booking and no second collection for prepaid coverage |
| Cancellation | Existing credit and original-payment return evidence | Maximum unused value, explicit reason, dedicated authority; no deletion or second refund |
| Corrected service | Linked invoice correction | Units/value restored at most once and only to their original contract; original visit and bill remain auditable |
| Expiry | Branch-local business date | Ineligible for new use after the term; retained remaining-value history; no automatic forfeiture or fabricated refund |
| Disabled capability | Existing configuration gate | Stops new sales; paid obligations/history need an explicit servicing path, not disappearance |
| Customer merge | Existing customer lock and historical-activity preflight | A funded or used benefit prevents silent reassignment; retained identity and purchase snapshots remain intact |
| Reporting/close | Branch/currency sales, refunds and tender reconciliation | Purchase cash counted once; prepaid outstanding obligation and delivered value distinguishable; no currency aggregation |

### Storage boundaries
- Plan identity and versioned terms, separated from customer purchases.
- Customer benefit account referencing purchased version and original financial evidence.
- Append-only account events referencing originating command and invoice/correction line; unique source references prevent duplicate consumption/restoration.
- Snapshot service names and allocated values at purchase; service retirement stops new sale/use where appropriate without deleting the obligation.
- Prefer shared FinancialCommand for financial intents, and current ConfigurationAuditEvent for administration. Do not introduce a second generic command framework.
- Tenant/branch composite foreign keys and PostgreSQL evidence protection are required in addition to API checks.
- Quantity/value projections must reconcile to immutable events. Final-use rounding closes the exact remaining allocation.

### Acceptance scenarios to implement
1. Uncommissioned capability, missing action permission, foreign customer/plan and unassigned branch all reject without writes.
2. Published plan change does not alter previously purchased terms; a stale purchase quote requires renewed review.
3. Duplicate purchase and lost response return one original receipt and one benefit account.
4. Funding follows snapshotted activation policy; paid-value limits cannot be exceeded. Reversal cannot preserve benefits contrary to approved funding policy.
5. Concurrent final-unit redemptions allow only one; cancellation versus use resolves to one consistent history.
6. Expired, wrong-service, wrong-customer and wrong-branch redemptions fail with actionable messages.
7. Appointment checkout retains delivered quantity and agreed source references while applying eligible prepaid coverage.
8. Refund/restoration retries do not duplicate money or units; refunds are bounded by original tender and unused allocation.
9. Purchase/refund/benefit changes coordinate with day closing and invalidate stale close previews.
10. Owner migration leaves shared role assignments unchanged; existing financial/customer/workforce history remains unchanged.
11. Cashier, read-only and unavailable-capability browser flows work without forbidden eager requests.
12. Reporting separates collections, redemptions, refunds and remaining obligation per currency.

## Work completed in entry review
- Reviewed roadmap/commerce contract, actual model registry, capability gating, branch authorization, invoice/deposit/credit/close implementation, sales reporting, customer history/merge integration and POS/navigation placeholders.
- Replaced positional invoice item tuples with named fields in backend/app/modules/billing/api/invoices.py. This prepares the existing path for benefit data while preserving pricing, discounts, staff, notes and source references.
- Safe backend regression: 178 passed, 2 warnings; .test-tmp/phase8-entry-tests.xml.
- No new database revision, capability activation, permission grant, membership sale or live-data change.
- Phase 8 remains in progress. Implementation and acceptance evidence are outstanding; readiness remains 73/100.

## Implementation sequence
8A: versioned organization/branch policies, categorized settings UI, per-setting override controls, stale-edit/revocation protection and audit verification.
8B: immutable plan/customer terms, financial integration, cross-branch unit/value ledger, redemption/correction/cancellation/pause workflows and POS/customer integration.
8C: full browser/database concurrency/upgrade/restore acceptance and rollout evidence. A passing 8A foundation is not Phase 8 completion.

## 8A acceptance update
The saved host report passes 21 PostgreSQL scenarios, empty/populated upgrade and restore at a0d7fb1e6582, 87 tables and zero differences. Local evidence: 207 safe tests and 11 browser journeys. 8A is accepted; see phase-8B-benefit-workflow-plan.md for the next integration contract. Phase 8 as a whole remains incomplete.

## Final acceptance — 8 December 2026
The approved 8A/8B implementation and 8C engineering verification are complete. Final evidence: 301 safe tests, production build, 53 synthetic browser journeys and 41 purchase-workflow PostgreSQL scenarios; populated upgrade/restore at c2f91d3087a4, 91 tables, zero differences. Earlier policy and plan database evidence remains separately dated. See phase-8-results.md for scenario boundaries, files, risks and readiness. Live operator acceptance/deployment is separate, and Phase 9 is unstarted.
