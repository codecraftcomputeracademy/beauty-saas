# Phase 3 — Billing & Financial Integrity

## 20 November 2026 — Financial command increment (3A)
Status: 3A engineering acceptance passed. The host rehearsal passed all 27 scenarios, the existing-data upgrade and restore at 5b82e6cf103d with 80 tables and zero differences. Phase 3 is not complete. Refund/void processing, governed branch billing policy and daily close remain the next increment.

### Implemented
- Mandatory operation keys for service-only invoices, appointment checkout, retail invoices, balance payments, deposit receipts and deposit corrections. A transaction owns its ledger writes, audit event and original replayable response. Key reuse against another target/body is rejected.
- Browser retention of the submitted request across reload/sign-in, scoped to organization and user. Uncertain responses freeze the financial form. Recovery checks the recorded outcome and otherwise resends the original payload and key.
- Tender-backed branch deposits with currency, method and reference. Explicit noncash references. Deposit correction requires separate branch authority and a meaningful reason. Applying a deposit remains ordinary billing authority; it produces no new tender receipt.
- Separate price, discount, tax-override and deposit-correction permissions. Migration assigns these only through the designated owner's isolated system role. New organization provisioning excludes them from shared ALL_ACTIVE templates and does not revive a revoked finance assignment.
- Completed appointment quantity and agreed price must match the source visit. New invoices retain the customer display name as issued. Financial values are bounded before storage.
- View-only invoice users can load context and inspect history without create authority. The UI removes their collection action.
- Sales reporting separates invoice collections, deposit receipts, non-tender corrections and current deposit liability. Invoice receipts show discounts, tax and payment methods.
- Branch currency changes are blocked after financial activity, with API validation and a database trigger. Invoice/deposit creation holds a shared branch lock to serialize against the first currency change.

### Rehearsal failure and correction
The first host rehearsal migrated successfully to 5b82e6cf103d with 80 tables and no schema differences, then failed the concurrent-deposit check. The preceding permission-denied log entries are deliberate negative tests.

A local reproduction using the actual Invoice and CustomerDepositTransaction mappings showed the child deposit entry inserted first, causing a foreign-key error. The invoice is now flushed before dependent deposits, transfers, lines and payments, inside the same uncommitted transaction. The reproduction passes with invoice first. The PostgreSQL verifier now tests a single deposit application and its replay before concurrent spending and reports both contender responses on failure.

### Evidence
- Safe backend suite: 107 passed, two existing warnings, 27.60 seconds on 20 November.
- Production frontend: TypeScript and Vite passed, 46 modules.
- Chrome 158: six synthetic-HTTP journeys passed (permission controls, committed-response recovery after reload, payment recovery, uncommitted request retry, validation correction and view-only history).
- PostgreSQL: corrected 27-scenario rehearsal, existing-data upgrade, empty migration and restore passed. The owner received four finance permissions; two shared assignments and historic balances were preserved with no fabricated receipts.
- No live salon database changes.

### Principal files
- Backend: billing API, invoice and financial-command models, financial-command/calculation services, sales report, branch currency update guard, permission catalog and model registry.
- Frontend: BillingPage, useFinancialCommand, SalesRevenuePage and App wiring.
- Migration: backend/app/migrations/versions/5b82e6cf103d_financial_command_integrity.py.
- Commissioning: organization-onboarding/initial-scripts/provision_organization_defaults.py.
- Tests: backend/tests/unit/test_financial_commands.py; backend/scripts/diagnostics/check_financial_integrity.py; scripts/verify_phase3_financial_integrity.py; scripts/verify_phase3_browser.cjs.
- The Phase 1 existing-owner replay is pinned to its own 3a71d4be920c release; the Phase 3 verifier owns the subsequent finance upgrade scenario.

### Remaining work and readiness
The next increment must complete append-only refunds/corrections, explicit treatment of carried balances, branch billing defaults and business-day reconciliation/close, with negative-scope and concurrency tests. Manual tender is not verified provider settlement. Legacy deposits retain their original amount with unknown tender/currency evidence; historic customer names remain a current-profile fallback when no snapshot exists. Session storage survives reload in the same browser tab; closing the tab is not durable draft storage.

Overall readiness stays at the Phase 2 estimate of 58/100 until financial workflow acceptance passes. See the [execution plan](phase-3-billing-financial-plan.md) and [rollout preparation](../docs/phase-3-rollout.md).

## 20 November 2026 — Corrections and close increment (3B/3C)
Status: implementation complete; expanded PostgreSQL acceptance pending. The passing 3A evidence is preserved separately in evidence/phase3A-financial.json. Do not apply the current source against the 3A-only schema.

### Implemented
- Append-only invoice credits and payment returns with original-payment linkage, actor, reason, reference and idempotent replay. Net paid/credited projections feed all balances.
- Unpaid bill voids retain the original invoice. Credits allocate saved invoice tax cumulatively; original issue amounts, lines and receipts remain intact.
- Deposit-funded returns restore the same branch/customer wallet. Deposit receipt refunds are capped by both original unrefunded receipt and current wallet. Noncash returns require a reference.
- Confirmed full retail returns restore stock once, in the credit transaction, under inventory adjustment authority.
- Carry-forward requires explicit reviewed invoice IDs and expected outstanding amount, rejecting stale debt before transfer.
- Branch Settings holds default tax and credit-sale policy. Cashiers inherit approved tax without receiving override authority.
- Daily close captures expected tender, opening cash, counted amounts, variance, actor and reason. Reopening preserves the earlier close; reclose creates a new revision. Posting and close share a branch lock and explicit database timestamps, preventing late writes into a closed day.
- Currency and time zone cannot change after invoices, deposits or close records exist.
- Reports show credits, tax credits, payment returns and deposit refunds on their own posting dates. Gross issue/receipt totals remain available.
- Existing history, Payments & Balances and Branch Settings contain the new controls. No unrelated module was introduced.

### Validation
The full safe backend suite passes: 120 tests, two existing warnings. TypeScript and the production build pass with 48 modules. Ten synthetic browser journeys pass, including credit recovery, closing and branch policy changes. Desktop and mobile captures were visually reviewed. The expanded host verifier includes the existing 27 financial-command cases plus corrections, tender/wallet caps, retail return replay, policy enforcement, stale carry/close previews, close-vs-sale concurrency, history and ledger reconciliation. It has been requested from the user because Docker's Windows device pipe is inaccessible to this session.

### Database and access
Revision 6c93f7da214e follows 5b82e6cf103d. It adds invoice_credits, payment_returns, branch_billing_settings and billing_day_closes (84 registered tables), two invoice credit projections, deposit source linkage, constraints and the extended branch guard. New actions BILLING_REFUND, BILLING_CLOSE and BILLING_POLICY_MANAGE extend only the designated owner's isolated finance role. Existing shared roles remain unchanged; commissioning excludes all seven finance powers from shared ALL_ACTIVE templates.

### Remaining acceptance and bounded limits
Expanded PostgreSQL migration/restore/concurrency evidence, staging deployment and staff acceptance remain unverified. The live salon database has not been modified. Overall readiness remains 58/100 pending acceptance; this is an assessment estimate, not an SLA.

Transfer-chain corrections are rejected explicitly. Physical returns cover full retail bills only; partial financial credits do not infer stock quantities. Voiding retains appointment linkage to prevent accidental rebilling. Manual tenders are operator records, not provider settlement. Statutory credit-note/e-invoice integration, cross-branch wallets and procurement remain outside this phase.

The first expanded host attempt stopped at docker_access: docker info timed out after 20 seconds. No migration or application check ran in that attempt. The user has been asked to wait for Docker engine readiness and rerun. This is an environment gate, not a passing or failing financial scenario.

The second expanded host attempt passed migration and metadata comparison at 6c93f7da214e (84 tables, zero differences), then reached the retail-return fixture. It correctly denied product selling because the disposable organization had not commissioned RETAIL_PRODUCTS. The fixture now first verifies that denial, then enables RETAIL_PRODUCTS and its inventory companion through OrganizationCapability before testing the return. No application permission/capability guard was weakened.

## Final engineering acceptance — 20 November 2026
The corrected host rehearsal passed all 69 checks, existing-data upgrade, empty migration and backup/restore at 6c93f7da214e (84 tables, zero differences). The live salon database was not used. Final local evidence remains 120 safe tests, 10 synthetic browser journeys and a passing production build. Earlier pending entries above are retained as chronological history and are superseded by this result.

See [Phase 3 results](phase-3-results.md) for improvements, files, database/documentation changes, operational limits and the provisional readiness change from 58 to 61. Phase 3 engineering acceptance is complete; staging/live rollout and staff acceptance remain pending.
