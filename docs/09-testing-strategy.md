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

## Implemented safe baseline — 12 November 2026

Run `backend/.venv/Scripts/python.exe scripts/verify_baseline.py` from the project root (use `.venv/bin/python` on Linux/macOS). The backend pytest configuration selects a documented safe suite, uses synthetic settings, redirects files to temporary storage and blocks SQLAlchemy connections before driver access. It includes existing invoice/shared-customer/capability/API security scenarios and new metadata/configuration/health/diagnostic/storage checks. The frontend build includes TypeScript validation.

The 13 November Phase 0 retry passed 53 tests in a fresh Python environment. A clean npm install passed TypeScript/build checks with all 23 output files identical to the existing installation. Host-side verification replayed migrations and restored a synthetic dump, exposing model drift addressed by source corrections. Final installed/disposable schema comparison is tracked separately. Legacy seeded/manual DB scripts are retained but excluded from default discovery; they are not covered by this passing result. Convert them to disposable synthetic fixtures in the relevant maturity phase. Hosted CI, real backup restoration, concurrency and role-aware browser journeys remain separate gates. See [the evidence and limits](../project-planning/phase-0-results.md).

## Front desk workflow acceptance

From the repository root, run `python scripts/verify_phase2_front_desk.py` using the backend environment and Docker. The runner owns a disposable PostgreSQL container, checks its marker before writing fixtures and exercises the actual HTTP endpoints. The report includes migration, service/queue concurrency, checkout and restore results. Run the safe pytest suite from `backend`. After building `frontend`, run `node scripts/verify_phase2_browser.cjs` with Chrome and playwright-core installed; `PLAYWRIGHT_CORE_PATH` can point to an existing playwright-core installation. Browser network responses are fixtures. [Case coverage and evidence](../project-planning/phase-2-results.md)

## Phase 3 financial acceptance

Use scripts/verify_phase3_financial_integrity.py for owned-container migration, actual HTTP financial command concurrency, existing-data upgrade and restore. scripts/verify_phase3_browser.cjs exercises the built frontend against intercepted synthetic responses, including dropped success responses and reload. The safe suite adds fingerprint, replay, input and numeric-boundary coverage. Inspect the phase3 evidence and [progress record](../project-planning/phase-3-progress.md); a successful build is not a passing financial rehearsal.

### Phase 3 correction/close verification
The safe suite tests cumulative credit-tax rounding, refund/debt arithmetic, invalid/duplicate allocations, tender-count validation, stale-balance request requirements and DST day boundaries. The host-only disposable financial verifier runs actual API corrections, competing refunds, retail return replay, policy enforcement, stale close previews and close-versus-sale concurrency, then reconciles projections against immutable entries. This is separate from synthetic browser recovery and must pass before declaring Phase 3 accepted. Latest 3A evidence is preserved in project-planning/evidence/phase3A-financial.json.

## Phase 4 dashboard acceptance
Run the safe backend suite and frontend production build. Run scripts/verify_phase4_browser.cjs with PLAYWRIGHT_CORE_PATH pointing to the installed playwright-core package; it serves the production bundle through synthetic routes and never signs into the salon. Covers separate roles, scoped actions, partial/initial failures, delayed responses across branch switches, check-in, appointment/date and older-invoice handoffs, mobile navigation/scrolling and permission revocation. Re-run Phase 3 browser journeys after shared shell/billing changes.

Run backend/.venv/Scripts/python.exe scripts/verify_phase4_dashboard.py with a working Docker engine. It reuses the owned disposable PostgreSQL migration/schema/restore runner and refuses unmarked fixture targets. It exercises actual HTTP authorization, more than 500 visits, unique linked walk-ins, old queue entries, DST boundaries, currencies, old receivables and posted credits. A Docker readiness failure is unverified, never a passing application result. Evidence lives in project-planning/evidence/phase4-dashboard.json.

## Phase 5 acceptance

Run tests/unit/test_customer_lifecycle.py with the safe suite, the frontend production build, scripts/verify_phase5_browser.cjs using the existing local Playwright/Chrome harness, and dashboard/billing browser regressions. scripts/verify_phase5_customer_lifecycle.py uses the owned disposable PostgreSQL runner and guards synthetic fixtures. It covers search beyond 500, normalized/shared contacts, stale edits, conversion permission/races, consent history and contact replacement, duplicate merge/reference races, independently scoped history and populated upgrade preserving owner/delegate separation. Require schema/restore PASS before engineering closure; mocks and compile checks do not replace PostgreSQL evidence.


## Phase 6 — 27 November 2026

Phase 6: scripts/verify_phase6_inventory.py uses owned disposable PostgreSQL; scripts/verify_phase6_browser.cjs uses synthetic HTTP with the production bundle; tests/unit/test_inventory_integrity.py checks contracts and intent. Cover stale counts, transfer locks, receipt/return limits, closure races, POS revisions, legacy drift refusal and restore. Evidence: project-planning/evidence.


## Phase 7 — 27 November 2026

Phase 7 adds date/manager/shift/DST/precondition/private-document tests, scripts/verify_phase7_browser.cjs and scripts/verify_phase7_workforce.py. Only owned disposable PostgreSQL is used for actual API concurrency/lifecycle and populated upgrade. Engine, schema, business checks and restored schema are separate gates.


## Phase 8A — 29 November 2026

Phase 8A: 207 safe backend tests (29 policy scenarios), production frontend build and 11 synthetic browser journeys pass. scripts/verify_phase8_policies.py checks real scoped APIs, override revocation/regrant, concurrent saves, detached snapshots, immutable history, owner-only populated upgrade and backup/restore in owned disposable PostgreSQL only. The saved host report passes 21 PostgreSQL scenarios, clean schema, populated upgrade and restore (87 tables, zero drift). Policy checks cannot establish the remaining financial workflow readiness.

## Phase 8B plan prerequisite — 30 November 2026

Safe backend regression: 263 pass, two warnings. Benefit arithmetic and plan validation add 56 cases to the 207 policy baseline. The production frontend build and 13 synthetic plan browser journeys pass; all 11 policy browser regressions pass. Captures cover desktop and mobile, with table overflow contained.

Run scripts/verify_phase8_plans.py for disposable PostgreSQL checks. The saved host report passes 23 scenarios plus populated owner/delegate upgrade, empty migration and restore: b1e80c2f7693, 89 tables, no schema differences. It checks branch/tenant/currency scope, literal search, publication races, archive/reactivation, immutable history and audit correlation. These results do not prove purchase/redemption correctness; those separate gates remain open.

## Phase 8 final engineering evidence — 7 December 2026

301 safe backend tests pass, plus production build and 53 synthetic browser journeys (benefit 9, plans 13, policies 11, existing billing 10 and customers 10). Safe tests block real database connections. On restricted Windows hosts, point TEMP/TMP to a writable project-local test directory if sandbox cleanup fails; do not skip storage assertions.

scripts/verify_phase8_benefits.py runs the owned disposable PostgreSQL rehearsal and populated upgrade/restore. It passed 41 scenarios at c2f91d3087a4 with 91 tables and zero drift. Cases cover funding/correction, scope/identity, stale terms, duplicate commands, concurrent redemption/cancellation, restoration, branch reconciliation and evidence protection. Policies/expiry/stacking/rounding have additional pure tests; not every policy permutation has real-DB coverage. Live UAT/load and statutory acceptance remain distinct gates. See project-planning/phase-8-results.md and its source manifest.


## Phase 9A customer access — 9 December 2026

Phase 9A verification: scripts/verify_phase9_customer_access.py runs owned disposable PostgreSQL API/concurrency, preserved populated upgrade and backup/restore. scripts/verify_phase9_customer_browser.cjs exercises the production frontend using synthetic HTTP. Do not confuse synthetic mail or browser fixtures with real delivery/operator UAT. The accepted 9A run passed 30 database and 12 browser cases; existing customer and billing browser suites also passed.

## Phase 9 completion evidence — 11 December 2026

The safe suite contains 345 passing tests with database connections blocked. New cases cover branch-local DST gaps/overlaps, interval/cutoff boundaries, progressed visit rejection, stale allocation/price reviews, request-field rejection and receipt privacy. scripts/verify_phase9_self_service.py runs customer access (30), staff scheduling (13), benefits (41) and portal workflow (29) scenarios in owned disposable PostgreSQL: 113 passed. Populated upgrade, empty migration and backup/restore passed at e41b3f52a9c6, 95 tables, zero drift.

Production-bundle browser scripts cover access/recovery, full customer journeys and policy administration, plus existing customer/billing/front-desk regressions. Record the final counts and fingerprints in project-planning/evidence/phase9-release.json. Browser HTTP and email are synthetic; do not equate these with SMTP acceptance, live migration, load certification or operator UAT. See phase-9-rollout.md for deployment checks.

## Phase 10 enterprise acceptance — 12 December 2026

The safe suite covers host-bound login, production configuration, no-store/log privacy, exact-head readiness, safe timeout responses, nonmutating deployment preflight, distinct rehearsal identities and recovery-file rejection. `scripts/verify_phase10_enterprise.py` passed 130 actual PostgreSQL cases, clean migration and restore at e41b3f52a9c6 (95 tables). It records a bounded mixed-tenant measurement, not a production SLO.

`python scripts/build_frontend.py` selects the portable same-origin production API explicitly. `scripts/verify_phase10_browser.cjs` tests two synthetic HTTPS tenant hosts and principal/session isolation. Existing production-bundle browser regressions exercise the same API-origin change.

`scripts/verify_phase10_recovery.py` checks actual commissioning reruns plus restoration of API-created financial/booking records and generated tenant files. It requires host Docker access and uses only an owned disposable database and new .test-tmp directory. Require its actual passing result, not just safe tests, before recovery engineering acceptance. Final counts/fingerprints and open deployment gates are tracked in [progress](../project-planning/phase-10-progress.md).

Final Phase 10 engineering acceptance: 391 safe tests, 140 browser journeys, 130 runtime/authorization/reporting PostgreSQL checks and 93 financial/commissioning/recovery checks passed. The two database runs repeat 13 booking checks. Route inventory covers 295 operations without declaration/reference issues. Restored schema remains 95 application tables at e41b3f52a9c6; coordinated recovery additionally verifies Alembic metadata and two generated tenant files. [Final report and production limits](../project-planning/phase-10-results.md).
