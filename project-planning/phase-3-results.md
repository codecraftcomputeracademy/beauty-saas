# Phase 3 — Billing & Financial Integrity results
**Engineering acceptance complete — 20 November 2026.** Live salon deployment and operator acceptance are pending. No live salon database was changed by the agent.

## Workflow and integrity improvements
- Invoice, payment, deposit, credit/refund, policy and closing commands use a persistent operation key and original result. Duplicate or uncertain responses cannot create a second financial effect. Changed intent under a used key is rejected.
- Deposit receipts have tender, currency and reference. Applications reduce branch wallet liability without counting as new collections. Corrections and refunds require separate scoped authority.
- Credits reduce invoice charges; payment reversals reopen debt. Original invoices, lines and payments stay intact. Credits use the original saved tax and linked original-payment returns; deposit tender restores the same wallet.
- Unpaid voids retain invoice and appointment history. Confirmed full retail returns restore inventory once in the financial transaction.
- Carry-forward uses explicitly reviewed source invoice IDs and an expected balance. Concurrent collection invalidates a stale selection.
- Branch Settings provides default bill tax and the credit-sale policy. Cashiers apply approved defaults without tax-override authority.
- Daily close records branch-local expected tender, opening cash, counted values, variance and actor. An explanation is required for variance or reopening. Close and posting serialize; a late write either precedes the close and changes its fingerprint, or is rejected. Reclose preserves earlier revisions.
- Reports separate issued sales, credits, gross receipts, returns, deposit receipts/refunds and current liability. Credits/returns appear on their own posting dates.
- Issued customer snapshots remain stable. Currency and time zone are protected after financial activity.

## Technical debt, security and UX
One financial-command service owns replay/audit/commit behavior. Separate credit arithmetic, business-day locking and reconciliation services reuse existing invoice/payment/deposit models rather than introducing a parallel billing engine. Net projections reconcile against immutable entries in the database rehearsal.

Seven sensitive finance permissions are supplied only through the designated owner's isolated system role. Shared administrator/delegate roles do not silently inherit these powers. Tenant/branch checks, noncash references, meaningful reasons, amount limits and concurrency locks protect corrections and close. Optional retail/inventory capabilities remain enforced independently of role permissions.

Operators use the existing full-width POS and payment flow. Invoice history exposes correction history and scoped actions. Payments & Balances provides customer deposits and daily closing. Branch policies stay in Branch Settings. Pending financial requests survive reload in the same tab and recover their original result. The mobile branch/header and totals bar were adjusted so expanded tax settings do not cover the billing workspace.

## Evidence
| Check | Result |
|---|---|
| Safe backend suite | 120 passed; two existing warnings; 25.57 seconds. Real DB connections are blocked in this suite. |
| Production frontend | TypeScript/Vite build passed; 48 modules. |
| Browser journeys | 10 passed in Chrome 158 using synthetic HTTP: cashier controls, committed/uncommitted response recovery, validation correction, read-only history, credit recovery, closing, branch policy and mobile rendering. Desktop/mobile captures visually reviewed. |
| PostgreSQL API and concurrency | 69 checks passed against owned disposable fixtures, including ledger/projection checks for each fixture invoice. |
| Migration/schema | Empty upgrade to 6c93f7da214e; 84 registered tables; no metadata differences. |
| Existing-data upgrade | Owner received seven finance permissions; two shared assignments and legacy invoice/deposit values retained; no fabricated receipts; protected currency/time-zone changes rejected. |
| Restore | Backup/restore marker and head passed; restored metadata has zero differences; owned container stopped. |
| Registered routes | Safe suite verifies 221 operations with no reported authentication declaration or permission reference issues. |
| Working-tree whitespace | git diff --check passed. |

[Release evidence](evidence/phase3-release.json) · [PostgreSQL report](evidence/phase3-financial.json) · [Browser report](evidence/phase3-browser.json) · [3A baseline](evidence/phase3A-financial.json)

The first 3A rehearsal exposed parent/child insert ordering, which was corrected within the existing transaction. The expanded rehearsal first met a Docker startup timeout, then correctly rejected an uncommissioned retail fixture. The corrected fixture tests that denial before enabling the two required optional capabilities. The final full rehearsal passed without weakening application gates.

## Files changed
Paths below are relative to the repository root; this working tree also contains earlier phase work.

| Area | Principal files |
|---|---|
| API and reports | backend/app/modules/billing/api/invoices.py; financial_controls.py; backend/app/modules/analytics/api/sales.py; backend/app/modules/employee/api/configuration.py; backend/app/modules/scheduling/api/branch_operations.py; backend/main.py |
| Financial models | backend/app/modules/billing/models/invoice.py; financial_command.py; financial_controls.py; backend/app/model_registry.py |
| Shared services | backend/app/modules/billing/services/financial_commands.py; invoice_calculations.py; credit_calculations.py; business_day.py; reconciliation.py |
| Access and commissioning | backend/app/modules/authorization/permission_catalog.py; organization-onboarding/initial-scripts/provision_organization_defaults.py |
| Frontend | frontend/src/features/billing/BillingPage.tsx; useFinancialCommand.ts; FinancialControls.tsx; frontend/src/features/branchOperations/BillingSettingsSection.tsx; BranchOperationsPage.tsx; frontend/src/features/reports/SalesRevenuePage.tsx; frontend/src/App.tsx; frontend/src/components/layout/navigation.ts |
| Tests | backend/tests/unit/test_financial_commands.py; test_financial_controls.py; backend/scripts/diagnostics/check_financial_integrity.py; check_financial_controls.py; check_route_policies.py; scripts/verify_phase3_financial_integrity.py; verify_phase3_browser.cjs |
| Documentation | Phase 3 execution/increment plans, progress/results/evidence, rollout guide, roadmap, database/API/testing documentation, implementation log and onboarding README |

## Database changes and compatibility
Revision 5b82e6cf103d adds financial_commands, invoice display snapshots and deposit tender metadata. Revision 6c93f7da214e adds invoice_credits, payment_returns, branch_billing_settings and billing_day_closes, invoice credit projections and deposit source linkage. Both are additive to historical money records. Composite foreign keys and amount/status constraints protect the new entries. A partial unique index allows only one active close per branch/day.

Release the API/frontend together at 6c93f7da214e. Old write callers without an operation key or explicit reviewed carry-forward data will be rejected. Branch policy defaults preserve zero tax and credit sales until a manager changes them. New powers are owner-only initially. Migrations are forward-only; never discard later financial history to roll back code. Use the [rollout guide](../docs/phase-3-rollout.md).

## Remaining risks and operational acceptance
- Manual tender is an operator record, not provider capture, chargeback or settlement evidence.
- A source invoice with outgoing balance transfers cannot be credited here. Transfer-chain corrections require a separately reviewed workflow. This guarded exception does not prevent collecting the transferred balance.
- Full retail returns are supported; partial financial credits do not imply physical quantity returns. Partial stock returns require the governed inventory workflow.
- Voids retain appointment linkage, preventing duplicate checkout. Replacement appointment billing is not silently inferred.
- Legacy adjustments retain their unknown tender/currency evidence; historical names without snapshots use the current-profile fallback.
- Daily close covers branch-local calendar dates, not overnight shifts or individual cashier tills. Statutory credit-note/e-invoice integration is not asserted.
- Pending request recovery uses same-tab session storage; closing the tab is not durable draft retention. A revoked actor cannot bypass current authority to recover a privileged result.
- Production backup/restore, matched rollout, staff acceptance and peak-hour latency/load measurements remain deployment gates.

## Readiness and recommendation
The overall engineering readiness estimate moves from **58/100 to 61/100**, with approximately ±10 points uncertainty. This is a provisional expert review estimate, not a measured SLA or a recalculation of the original assessment's weights. The increase reflects demonstrated duplicate-payment prevention, bounded audited corrections and serialized close/reopen behavior. Test counts alone do not establish production readiness; pending live acceptance keeps the estimate conservative.

Complete the staging rollout and the operator scenarios in the release guide. The next development phase is **Phase 4 — Operational Dashboard & UX**: begin with its findings/dependencies review and plan. Do not add new modules or advance to Phase 4 implementation in this delivery.
