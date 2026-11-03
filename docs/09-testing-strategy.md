# QA Strategy, UAT, Regression & Release Validation

## Purpose and ownership

Define how each phase demonstrates correctness, security, usability and operability. **Accountable:** QA Lead; engineering owns unit/integration quality, Security owns threat validation, business owners own UAT. Update when architecture, risk profile or release policy changes. Dependencies: requirements acceptance criteria, APIs, schema, RBAC and NFRs.

## Test layers

1. Unit: pricing, tax, status transitions, commission, availability, ledger invariants.
2. Service/domain: transaction boundaries, idempotency, outbox retries, authorization decisions.
3. API integration: tenant and branch negative cases, validation, pagination, error contracts and migration behavior.
4. DB: composite-FK/check/exclusion constraints, concurrent booking/payment/stock tests, isolation and query plans.
5. Contract: OpenAPI and provider/webhook schemas; backward compatibility.
6. UI: critical role journeys, responsive devices, keyboard/screen reader, slow/error/retry states.
7. UAT: real salon role tasks with representative data and explicit sign-off.
8. Non-functional: load, soak, restore, security, accessibility, privacy export/delete and failover.

## Release test matrix

| Risk | Required evidence |
|---|---|
| Tenant isolation | Cross-tenant read/write/file/export/background-job denial for every tenant-owned domain |
| Branch isolation | Unassigned branch cannot be enumerated or accessed via IDs, filters, reports or exports |
| Booking race | Concurrent overlapping staff/resource bookings produce one valid allocation only |
| Payment | Retry/webhook replay cannot duplicate capture/refund; totals reconcile |
| Stock | Concurrent movements and retries preserve ledger/on-hand invariants |
| RBAC | Positive and negative role × route × scope matrix, including disabled users |
| Migration | Restore staging backup; run forward; verify counts/constraints/data; rehearse recovery |
| PII | Logs, exports, files, error messages and analytics reviewed for minimization |
| Mobile/accessibility | Supported device/browser matrix and WCAG 2.2 AA critical task checks |
| Scale | Workload profile and p95/p99, queue lag, DB pool, error rate, recovery evidence |

## Test data and environments

Use isolated disposable databases, deterministic synthetic tenants and anonymized fixtures. Tests must never depend on a named developer organization or delete shared customer data. Production data copies require privacy/security approval and de-identification. Keep secrets out of fixtures/logs.

## Definition of Done

Acceptance criteria pass; tenant/branch authorization tests pass; schema/API/UI/documentation updated; observability and audit events present; migration and rollback/compensation reviewed; accessibility checks completed; performance budget met; no unresolved critical/high security finding; support and release notes ready; business owner signs UAT.

## Update process

QA Lead updates phase gates after incidents, new providers, new data classes or architecture changes. Link each test to requirement, permission, migration and release ID. Failed release gates require a documented exception owner and expiry; critical tenant/payment/security failures are never waived for GA.
