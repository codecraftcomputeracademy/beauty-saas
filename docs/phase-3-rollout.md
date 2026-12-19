# Phase 3 rollout preparation

Status: Phase 3 engineering acceptance passed (120 safe tests, 10 browser journeys, 69 PostgreSQL checks, existing-data upgrade and restore). Live deployment and salon staff acceptance remain pending. The live salon has not been migrated by the agent.

## Release pairing
The current API and frontend require migration 6c93f7da214e, following 5b82e6cf103d and Phase 1 head 3a71d4be920c. Deploy them together: older callers without a financial operation key receive 422. Existing invoice, payment and deposit records are retained. New financial command responses add one table; new receipt metadata and invoice display snapshots are nullable for history.

## Verify before deployment
Start Docker Desktop and run from the repository root:

~~~powershell
& '.\backend\.venv\Scripts\python.exe' '.\scripts\verify_phase3_financial_integrity.py'
~~~

The script uses only owned disposable databases. Expect empty migration and metadata agreement, HTTP command/retry/concurrency checks, existing owner/delegate upgrade, preserved historic money records and a successful restore. Stop on a failed or unverified result. The safe suite and synthetic browser journeys are additional checks, not substitutes for PostgreSQL.

## Staging application
After the rehearsal passes, back up the target and verify restoration. Stop old API workers and pause financial writes. From backend:

~~~powershell
& '.\.venv\Scripts\python.exe' -m alembic upgrade 6c93f7da214e
if ($LASTEXITCODE -ne 0) { throw 'Phase 3 migration failed' }
& '.\.venv\Scripts\python.exe' '.\scripts\diagnostics\check_schema.py'
if ($LASTEXITCODE -ne 0) { throw 'Schema verification failed' }
~~~

With the current Phase 3 source, expect 84 tables and no reported differences. Restart the matching API and deploy the built frontend. The owner obtains BILLING_PRICE_OVERRIDE, BILLING_DISCOUNT, BILLING_TAX_OVERRIDE, BILLING_DEPOSIT_CORRECT, BILLING_REFUND, BILLING_CLOSE and BILLING_POLICY_MANAGE through PLATFORM_OWNER_FINANCE. Existing shared roles do not inherit those new powers. Review narrow branch grants explicitly.

## Operator checks
Create a service bill, collect a partial balance and replay an uncertain response. Receive a cash and a referenced UPI deposit, apply part of it and confirm liability and new collections are distinct. Confirm a cashier cannot alter prices/discount/tax or correct deposits without the separate grant. Confirm issued customer display names stay fixed after a profile update. Check receipt discounts, tax and tenders against the bill.

## Recovery and troubleshooting
- A pending transaction must be resolved with its original key before starting another. Sign in as the same account in the same tab after session expiry.
- A permission rejection may be an intentional missing finance grant. Review the exact action and branch rather than broadening BILLING_CREATE.
- Do not run the entire provisioning workflow to repair a grant on an existing tenant.
- Legacy deposit adjustments have no tender proof. Preserve them; do not invent deposit receipts during migration.
- A financial integrity conflict rolls back the transaction. Inspect its SQLSTATE/constraint diagnostic and request correlation, then retry only after resolving the cause.
- Downgrade is intentionally blocked to protect financial history. Use a forward fix. An isolated pre-upgrade restore is an option only before new financial writes; never discard subsequent receipts to roll back code.

## Corrections and daily closing acceptance
1. Under Branch Settings > Branch Billing Policies, set the branch default tax and decide whether new bills may carry an unpaid balance. Zero tax and credit sales enabled are the compatibility defaults.
2. In Sales & Billing > Invoices & Sales History, select a bill and open Correct this invoice. Verify a partial credit first reduces the unpaid balance, then returns only the excess paid amount to selected original tenders. Return references are mandatory for noncash tenders.
3. Reverse a recorded payment and confirm the invoice balance reopens. Fully void an unpaid bill and confirm its original number/history remain.
4. Use Payments & Balances > Customer deposits to receive/correct a deposit or refund a tender-backed receipt. Deposit application returns must restore the same wallet; they are not new cash collections.
5. For a fully returned retail bill, explicitly confirm all goods were physically returned and verify stock is restored exactly once. Do not use this action for a partial goods return.
6. In Payments & Balances > Daily reconciliation & close, choose the branch-local date, declare opening cash and enter every counted/recorded tender. Explain any variance. Close the day and verify a new bill is rejected while replay of a committed request still succeeds.
7. Reopen with a reason, make the necessary correction, then recount and reclose. Both close revisions must remain visible.
8. Compare Sales & Revenue with the close: issued sales/credits and received/returned tender are separate measures. Deposit applications/restorations are wallet movements, not new tender.

## Operational bounds
- Close records use calendar business days in the branch time zone, not overnight shifts. Cashier till allocation and provider settlement are not inferred.
- Closing a day is a manager sign-off, not a statutory accounting export. The recorded tax allocation uses the invoice's saved flat tax.
- A source invoice with an outgoing balance transfer cannot be credited in this release. Correcting a transfer chain requires a separately reviewed workflow. Its existing target balance remains collectible.
- Original appointment invoice linkage remains after void/credit. Do not create a second checkout invoice automatically.
- Credit/refund and close/policy requests use the same pending-command recovery as billing. If access was revoked during an uncertain request, an authorized administrator must review the operation; do not invent a second key to bypass recovery.
- The migration is forward-only. Keep the accepted Phase 3A evidence as a baseline; the expanded verifier writes the current evidence/phase3-financial.json.
