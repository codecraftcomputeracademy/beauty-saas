# Phase 8B — Benefit workflow implementation contract

Status: engineering acceptance complete, finalized 8 December 2026. Depends on accepted 8A policy governance (a0d7fb1e6582, 87 tables; 207 safe tests, 11 browser journeys, 21 PostgreSQL scenarios, populated upgrade and restore passed). The purchased-benefit implementation now passes its separate acceptance; see phase-8-results.md.

## Domain and immutable terms
Use plan identity + immutable published versions, customer benefit accounts and an append-only quantity/value event journal. Reuse Invoice/InvoicePayment/InvoiceCredit/PaymentReturn/FinancialCommand, not a new tender or wallet implementation. Model files remain under the existing models/api/services layout.

Plan versions hold type, name/description, validity days, currency, selling/eligible branches, fee or package service allocations, and membership percentage. Membership scope is all services. Package service identifiers are organization Service identifiers, mapped to the serving branch's active BranchService at redemption. Plan changes and archive never rewrite sold terms.

Purchase snapshots include exact plan version, organization/branch policy revisions and resolved values, customer, selling branch/currency, eligible branches, original invoice/payment evidence, allocation/tax snapshots and branch-local term semantics. An unsaved default policy (revision zero) is not sufficient commissioning for a sale.

Manual renewal creates a separate purchase with current reviewed terms. Customer-specific branch exceptions are explicit authorized reasoned events, preserving the original terms and exception history. They cannot cross tenant/currency boundaries.

## Financial integration
- New plan purchases use an explicitly typed invoice line and existing manual tender, balance collection and durable command recovery.
- Activation follows the frozen policy: full settlement by default; allowed partial-payment membership/package activation needs positive funding. Paid-value packages cap use by funds received less previously consumed/refunded allocation.
- Package entitlement is quantity-based. Every redeemed quantity carries an exact original purchased net/tax allocation. Final consumption takes the exact remaining rounding value.
- Existing service/appointment source quantities, prices and staff remain intact. Prepaid coverage is separate from discretionary discounts and new tender; a second bill does not collect the prepaid amount again.
- Package coverage does not earn loyalty or create general wallet credit. Redemption must be tied to an invoiced service source.
- Discounts affect eligible service charges only. When stacking is enabled, the membership percentage applies after other approved discounts. Retail and carried debt are excluded.
- Collection stays at the selling branch. Delivered package value is reported at the serving branch. Distinguish net invoiced sales, prepaid collections, unused obligations and delivered value; never sum currencies or count the purchase and redemption twice as new collections.
- Tax configuration/snapshots and existing linked credit tax allocation remain authoritative. Operational value reports do not claim statutory revenue recognition or tax-compliance certification.

## Cancellation and correction
Calculate the eligible credit from original unused purchased value (packages), or original membership fee under no-refund/before-first-use/remaining-day terms. Apply the configured fee to the eligible credit. Existing invoice-credit logic reduces debt first and returns only excess net payment to original tender; a refund is not a fresh deposit.

Partial-use packages preserve delivered quantities/value. Authorized cancellation ends remaining entitlements and retains every original source. Service correction restores only its original unused redemption quantities/values, once. Purchase payment reversal must re-evaluate funding and cannot silently leave benefits usable contrary to the contract. Eligible corrections require original selling-branch financial authority.

## Expiry and pause
Use selling-branch-local dates with an exclusive term end. Pause consumes a cumulative allowance. Store the planned pause interval, optional reviewed early resume, actor and reason. Expiry extension follows the purchased pause policy and actual eligible paused days, capped by its allowance. Automatic end of a scheduled pause can be derived from its retained interval; no fragile periodic job is required for eligibility. Expiry blocks use without deleting units or manufacturing forfeiture/refund.

## Transaction boundaries
Current action/scope checks precede command replay. Command key binds the full original intent. Lock affected day scopes in canonical order, customer identity before account/invoice mutation, accounts in stable order, then relevant invoice/stock rows consistently with existing finance. Revisit correction helpers' lock order before attaching benefit hooks. All effects and audit/result journal entries share one transaction.

Customer merge cannot move a funded/used account. Cross-branch redemption can expose minimal eligibility at an allowed serving branch without exposing the selling branch's unrelated finance history. Cancellation/collection remain tied to the original financial branch.

## Verification
Pure arithmetic tests first: cent allocation, paid-value limits, zero-value plans, fee bounds, prorated remaining days, discount stacking, pause/date limits and currency identity. Then actual PostgreSQL cases for sale/payment retry, final-unit use races, cancellation/use races, reversal/restoration, cross-branch permissions, archived/changed terms, expiry/pause, day closing and report reconciliation. Complete POS/customer/admin browser workflows and migration/restore before claiming Phase 8 completion.

Arithmetic baseline: 28 benefit tests and a combined 235 safe tests pass. Plan administration implementation has started; purchase/redemption is not released.

## Verified prerequisite
The plan administration prerequisite is implemented. The 30 November host rehearsal passes 23 real database scenarios, populated upgrade and restore, with no schema drift at b1e80c2f7693 (89 tables). Published versions retain service-row allocated values, not equal per-visit rounded prices. Allocation consumption remains in the shared exact-cent helper.

Historical next boundary at the plan prerequisite (now delivered): quote/contract creation and payment activation using the existing invoice command transaction, followed by account-locked redemption, original-source corrections, pauses and cancellation. Do not commission sales or claim the complete Phase 8B workflow based on the plan prerequisite alone.

Plan foundation schema: benefit_plans retains organization/code/kind identity, ACTIVE/ARCHIVED status and reviewed revision. benefit_plan_versions retains append-only JSON definitions, actor, reason and publication time. Composite foreign keys enforce tenant ownership for plan and author; unique organization/code and plan/revision prevent duplicates. Database triggers reject version rewriting and plan deletion/identity changes.

## Accepted workflow evidence — 8 December 2026
The quoted purchase/original-payment activation, locked redemption, original-source corrections, lifecycle and POS/customer/reporting integration described above are implemented. Final checks pass: 301 safe tests, 53 synthetic browser journeys, production build and 41 actual PostgreSQL cases, with preserved populated upgrade and restore at c2f91d3087a4 (91 tables, zero drift). Pure tests cover policy/expiry/stacking permutations beyond the actual database scenario set. See phase-8-results.md and evidence/phase8-release.json. Live deployment/UAT and operational financial review remain separate; no salon database changes were executed by the agent.
