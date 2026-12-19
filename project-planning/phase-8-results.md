# Phase 8 — Memberships & Packages delivery

Finalized 8 December 2026; verification completed 7 December. **Engineering acceptance complete for the approved membership/package workflow.** Live deployment and salon operator acceptance remain separate. Phase 9 has not started.

## What improved
Customers can purchase or manually renew a published plan through the existing payment screen. The original invoice retains the reviewed version, price, tax, eligibility, activation and policy terms. Full-payment membership activation is the default; organization policy controls the permitted alternatives. Collection on the original invoice activates the account once. Payment correction reopens debt and can place the benefit on payment hold without restarting its term.

POS can apply an eligible all-service membership percentage or a selected quantity from a prepaid package. The server previews current availability and totals; stale or rejected previews block payment. Package coverage is separate from discounts and new tender. Actual consumption retains exact original purchased net/tax allocation, including final-use rounding. Existing appointment checkout remains the service source.

Reasoned pauses, early resumes, eligible-branch exceptions, cancellation and original-payment corrections retain history. Full service correction can restore its original benefits once. Zero-charge service corrections do not invent a cash refund. New sales can be disabled while existing paid obligations remain serviceable.

Reports distinguish selling-branch collections and unused package allocation from serving-branch delivered value. Currency boundaries remain intact. These are operational projections, not statutory revenue-recognition or tax certification.

## Debt removed and security
One payment/credit/return/command mechanism serves ordinary billing and benefit workflows. Shared plan validation and Decimal calculations replace a second pricing implementation. Legacy ordinary bill and credit request fingerprints remain compatible by omitting absent new fields.

Tenant/customer/branch/currency checks, reviewed revisions, canonical account locking and idempotent commands protect sales and corrections. Purchased terms and linked invoice originals are immutable; quantity/value evidence is append-only and source-linked. The database requires benefit-linked lines to reconcile with retained contracts/events. Customer merge cannot move the original financial history.

Four new permissions are initially assigned only to the designated owner through PLATFORM_OWNER_BENEFIT_WORKFLOWS. Shared roles receive no new authority. Existing branch access and financial permissions remain required. Current authority is rechecked before recovery of a retained result.

## UX
- Customers & CRM → Customers → Open customer → Memberships & packages: scoped accounts, terms, remaining visits, history, purchase/renew and authorized lifecycle actions.
- Sales & Billing → New Bill / POS: explicit membership/package selection, current server totals, inline covered quantity and the existing payment flow.
- Invoices & sales history: ordinary service credit/restoration; purchase corrections direct operators to the customer benefit workflow.
- Reports & Analytics → Sales & Revenue: delivered package allocation, current unused allocation and unspent funding.
- Organization and branch policy pages retain categorized settings and explicit override authority.

## Evidence

| Gate | Result |
|---|---|
| Safe backend suite | 301 passed; 2 existing dependency deprecation warnings |
| Production frontend build | Passed, includes TypeScript checking |
| Benefit browser journeys | 9 passed, synthetic HTTP against the production bundle; desktop/mobile captures inspected |
| Administration browser regression | 13 plan and 11 policy journeys passed |
| Existing workflow browser regression | 10 billing and 10 customer journeys passed |
| Purchase/redemption PostgreSQL | 41 scenarios passed on the workstation, disposable data only |
| Empty migration and restore | c2f91d3087a4, 91 tables, zero schema differences |
| Existing-data upgrade | Invoices, tenders, published plans and two shared assignments preserved; owner receives 4 permissions, delegate receives 0; no invented customer benefits; rerun passes |
| Backup/restore and cleanup | Passed; owned container stopped |

Actual database evidence: [benefit rehearsal](evidence/phase8-benefits.json). This covers payment activation/hold/recovery, stale quotes, identity/scope boundaries, duplicate purchases, concurrent final-unit use, cancellation versus service use, exact correction/restoration, branch report reconciliation and evidence protection. Policy alternatives, expiry/date boundaries, stacking and cent allocation also have pure tests; not every policy combination was exercised in PostgreSQL. Earlier policy and plan rehearsals passed 21 and 23 scenarios respectively and remain separately dated evidence.

The final test run used a project-local temporary directory because Windows denied cleanup under the sandbox's default temporary directory. No test assertions were disabled. Browser results are synthetic and do not substitute for live operator acceptance.

## Database and compatibility
New revision c2f91d3087a4 follows b1e80c2f7693. It adds benefit_accounts and benefit_events, invoice prepaid coverage, plan/account references and benefit discount amounts on invoice lines, tenant constraints, evidence guards and the isolated owner grant. There are 91 registered tables. No salon database migration was run by the agent.

Deploy schema, backend and frontend together using [the rollout guide](../docs/phase-8-rollout.md). Earlier ordinary requests remain accepted; new benefit requests need the new backend. Historical invoices/tenders are not backfilled into invented benefits. Destructive downgrade is refused; use a forward correction or an isolated pre-upgrade restore.

## Files and documentation
The [release manifest](evidence/phase8-release.json) records the source inventory and SHA-256 fingerprints for this increment. Main areas: membership models/schemas/APIs/services; billing invoice/calculation/correction integration; report projections; authorization/onboarding; customer workspace and POS; migration; unit, browser and disposable PostgreSQL checks.

Updated execution/progress/workflow plans, API/schema/RBAC/UX/report/testing/architecture notes, commerce contract, onboarding guidance and rollout instructions describe the implemented behavior and limits.

## Remaining risks and readiness
- Apply the migration and confirm the live schema before enabling new sales.
- Run receptionist/cashier/manager UAT with actual branch policies, appointment checkout, refunds and day close.
- Review local tax/invoice presentation and accounting treatment; no statutory certification is claimed.
- Realistic multi-branch load/lock testing and production monitoring remain deployment gates. Account reads are bounded/paginated but not enterprise-load certified.
- Manual renewal only. Loyalty, gift cards, family sharing, automated expiry forfeiture and automatic recurring payments are outside this phase.

Product readiness: **73 → 76 / 100**, provisional expert estimate with approximately ±10 uncertainty. The improvement reflects demonstrated entitlement integrity, financial recovery, tenant isolation and usable operator flows, not test counts alone. Live readiness is not implied.

Recommended next step: deploy and validate Phase 8 with salon staff, then perform the Phase 9 Customer Self Service entry review. Reuse these domain rules; do not create a separate booking or payment engine.
