# Phase 9 progress

## Current status — 11 December 2026

Phase 9 engineering acceptance is complete. See [final delivery and remaining deployment gates](phase-9-results.md) and the [release manifest](evidence/phase9-release.json). The history below records the earlier increment; its pending-work statements were superseded by the final delivery. Phase 10 has not started.

## 9A — Customer access, 9 December 2026

Approved decisions are recorded in the execution plan: invitation-first, mobile login with a family username exception, optional verified recovery email, remote recovery-code proof plus manager approval, in-person fallback and pay-at-salon.

Implemented and engineering-verified: isolated customer credentials/sessions, permanent customer linkage, private one-use activation, controlled recovery, optional verified email, self password/code changes, customer deactivation revocation, protected audit, staff workspace controls and a mobile customer entry.

Evidence: 329 safe backend tests, production build, 12 customer access browser cases, 20 existing customer/billing browser regressions, 30 actual PostgreSQL cases, zero-drift empty/populated migration and restore at d30a2e4198b5 (94 tables). See [increment delivery](phase-9-customer-access-results.md).

No salon database was changed. CUSTOMER_PORTAL_ENABLED remains false by default. The complete phase is not accepted yet.

## Next delivery boundary

Re-evaluate staff appointment create/edit/availability and branch workflow policy; share mutation rules with customer booking instead of granting staff permissions or using staff serializers. Keep strict customer ownership, typed actors, reviewed state, retry recovery, real availability/capacity and branch cutoff/date behavior. Follow with owned retained invoices/receipts, deposits and membership/package status, with currencies separated and no customer payment writes.

## Complete customer self service — 11 December 2026

Delivered customer-owned appointment search/booking/reschedule/cancellation, branch-local availability with shared staff/resource allocation locks, durable retry receipts, retained customer audit actors, own receipts/balances/deposits and purchased-benefit projections. Payment collection stays at the salon. Organization appointment defaults and delegated branch controls use the existing settings workspace and dedicated policy permission; the direct Appointment Settings menu is now available.

Final validation: 345 safe backend tests, production build, 56 browser journeys (12 access, 11 portal workflows, 4 policy, 9 front desk, 10 customer, 10 billing), and 295 route-policy checks without uncovered issues. The workstation's complete disposable rehearsal passed 113 actual PostgreSQL scenarios, populated upgrade and backup/restore. Final schema: e41b3f52a9c6, 95 tables, zero differences. Browser HTTP and mail delivery are synthetic; the database scenarios exercise actual PostgreSQL transactions.

No live salon migration, public enablement or real email was performed. CUSTOMER_PORTAL_ENABLED remains false and online branch booking defaults closed. Deployment, real optional SMTP, representative peak load and operator UAT remain explicit rollout gates. Judgment-based readiness moves from 76 to 79/100 (±10). See the [rollout guide](../docs/phase-9-rollout.md) before enabling customer access.
