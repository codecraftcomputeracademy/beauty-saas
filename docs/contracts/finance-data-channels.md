# Group F — Finance, Data & Channels Contract

**Status:** Proposed baseline; reconcile with finance-approved metric definitions and generated OpenAPI before freezing.  
**Owner:** Finance/Data Product Lead. **Approvers:** Finance/Accounting SME, Product Owner, Privacy, Principal Architect.  
**Scope:** finance reporting, governed analytics, read models and later mobile/enterprise channels. This initial implementation is a read-only sales summary based on the current billing ledger.

## Current report: Sales & Revenue

**Route:** `GET /reports/sales-revenue`  
**Permission:** `BILLING_VIEW` at organization or requested branch scope. Reports expose aggregates only; branch access is checked server-side.  
**Filters:** required `from_date` and `to_date`, optional `branch_id`; maximum 366 calendar days.  
**Date basis:** invoice issue date and payment received date are interpreted in each branch's configured timezone. Returned day labels are branch-local business dates.  
**Currency:** report each branch separately in its configured currency. Do not sum different currencies without an approved FX policy.

### Metric definitions

- **Invoiced sales:** sum of `Invoice.total_amount` for invoices created within the selected branch-local date range. Current implementation contains service invoices and excludes taxes/discounts, so do not call this tax-inclusive gross revenue.
- **Payments received:** sum of recorded `InvoicePayment.amount` for payments received within the selected branch-local date range, regardless of invoice issue date. This is recorded tender, not provider settlement or bank deposit.
- **Current balance on period invoices:** current total minus current paid amount for invoices issued in the selected period; this is a current-state balance, not balance as of the period end.
- **Outstanding balance as of now:** current balance on all open branch invoices, regardless of selected date range.
- **Daily sales:** invoice count and invoiced total grouped by invoice issue business date.
- **Payments by method:** recorded payment amount/count by method and received business-date range.

## Current report: Appointments & Cancellations

**Route:** `GET /reports/appointment-operations`  
**Permission:** `APPOINTMENT_VIEW` at organization or requested branch scope.  
**Filters:** required `from_date` and `to_date`, optional `branch_id`; maximum 366 calendar days.  
**Date basis:** scheduled appointment start date in the branch timezone.

The report counts appointments by current status and scheduled business date. It reports cancellation and no-show counts but does not calculate rates: denominator eligibility and late-cancellation policy have not been approved. Status transition dates are not available in this summary, so current status is attributed to the scheduled date, not the date the status changed.

## Domain ownership and dependencies

- Group E owns immutable invoices, invoice lines and payment entries. The report is a read-only consumer and must not update those records.
- Group D owns appointment/service lifecycle. Appointment completion and invoice creation are not assumed to be equivalent until the approved handoff is implemented.
- Group C owns customer/lead identities. Report aggregates avoid customer-level PII.
- Refund, tax, discounts, tips, chargebacks, settlement and general-ledger accounting are not represented in the current report. Add those metrics only after their source ledgers and finance policies are implemented.
- Mobile/enterprise clients consume the same permission-scoped report/API contracts; they must not receive broader branch data than the user's server-validated access.

## Release acceptance

- Organization/branch scope is enforced from the authenticated user and billing-view grants.
- Date filters use each branch's timezone, including DST transitions; invalid timezone configuration returns a visible error rather than silently mislabeling dates.
- Multi-branch results remain separated by currency.
- Invoiced totals reconcile to invoice rows; recorded payments reconcile to payment rows; open balance reconciles to current invoice totals less payments.
- UI labels and exports preserve the metric limitations and do not claim taxes, refunds or settlement are included.
