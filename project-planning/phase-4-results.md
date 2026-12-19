# Phase 4 — Operational Dashboard & UX results
**Engineering acceptance complete — 23 November 2026.** Live rollout, staff acceptance and representative load measurements remain deployment gates. No live salon database was changed. Phase 5 has not started.

## Improvements
- Daily metrics use canonical appointment IDs and database aggregates, independently of the 30-row work list. A linked walk-in contributes one visit. Draft/cancelled/no-show exclusions and current status definitions are explicit.
- A branch-local date and one currency replace browser-date and mixed-currency totals. The dashboard reuses the Phase 3 financial report, including credits, refunds and deposit treatment.
- Older outstanding invoices and their current corrected balances are included. Direct links preserve branch/date/visit/invoice context, including records outside recent-list windows.
- Check-in reuses the existing guarded mutation. New appointment/walk-in, billing, queue and invoice actions open existing workflows.
- Independent operational and financial reads allow receptionist-only and cashier-only workspaces. Selected-branch grants control actions. Access revocation clears data.
- Loading, genuine zero/empty results, initial failure, authorization denial and retained stale data are distinct. Requests time out, do not overlap within a section, pause periodic polling while hidden, and discard old scope responses.
- Desktop/tablet/mobile tables scroll within their containers. Mobile navigation is hidden and inert when closed, traps keyboard focus when open, closes with Escape and restores focus. The shell header is compact and no longer displays development-phase labels.

## Technical debt and security
Removed client-side aggregation across capped appointment/invoice lists, duplicate linked-visit counting, manual browser UTC-boundary arithmetic and flat-union branch action checks. Financial calculations remain in the existing report rather than a parallel dashboard formula. A small snapshot hook owns refresh/error/race behavior for all three dashboard reads. Existing API authorization remains authoritative; the dashboard grants no new powers.

## Validation
| Check | Evidence |
|---|---|
| Safe backend suite | 125 tests passed; two existing warnings; 19.03 seconds. Database connections blocked by test configuration. |
| TypeScript/production build | Passed; 49 modules transformed. |
| Phase 4 synthetic browser | 12 journeys passed in Chrome 158: scoped metrics/actions, check-in, partial/initial failures, delayed branch responses, appointment/date handoff, targeted visit and older invoice, mobile keyboard/scroll behavior, receptionist/cashier differences and access revocation. |
| Phase 3 browser regression | All 10 recovery/financial-control journeys still pass against the updated production bundle. |
| Visual inspection | Desktop and 390px mobile captures reviewed; closed mobile sidebar no longer covers content. |
| Working-tree whitespace | git diff --check passed. |
| Actual PostgreSQL dashboard acceptance | 28 checks passed in the user-run owned disposable PostgreSQL rehearsal: tenant/branch denials, separate roles/currencies, more than 500 visits, linked walk-in deduplication, earlier queue arrivals, DST boundaries, old receivables, posted credits and targeted visit lookup. |
| Schema/migration/restore | Empty upgrade and restored schema passed at 6c93f7da214e; 84 tables; zero differences. Backup/restore marker and head passed; owned container stopped. Phase 4 adds no schema changes. |

[Release evidence](evidence/phase4-release.json) · [Browser evidence](evidence/phase4-browser.json) · [PostgreSQL evidence](evidence/phase4-dashboard.json) · [Plan](phase-4-execution-plan.md) · [Rollout/UAT guide](../docs/phase-4-rollout.md)

The first host attempt stopped before application checks because Docker was not running. After Docker reported server version 29.8.0, the full rehearsal passed. The saved report agrees with the user-supplied output; all 14 source hashes match the local test/build/browser acceptance record. No code changed during this closeout and those passing suites did not need to be repeated. The initial infrastructure failure is retained in evidence/phase4-docker-initial.json.

## Files modified in this phase
This working tree also includes preserved earlier-phase changes.
- API: backend/app/modules/analytics/api/dashboard.py; backend/app/modules/scheduling/api/appointments.py; backend/main.py.
- UI: frontend/src/features/dashboard/DailyOperationsPage.tsx; useDashboardSnapshot.ts; frontend/src/features/appointments/AppointmentsPage.tsx; frontend/src/features/billing/BillingPage.tsx; frontend/src/App.tsx; frontend/src/components/layout/AppShell.tsx; frontend/src/assets/css/app-shell.css.
- Verification: backend/tests/unit/test_dashboard.py; backend/scripts/diagnostics/check_dashboard.py; scripts/verify_phase4_dashboard.py; scripts/verify_phase4_browser.cjs.
- Documentation: phase-4-execution-plan.md, this report, evidence, roadmap.md, docs/05-ui-ux-specification.md, 06-api-specification.md, 08-reports-kpi-catalog.md, 09-testing-strategy.md, 10-implementation-log.md and phase-4-rollout.md.

## Database and compatibility
No new tables, migrations, default grants, configuration settings or live data edits. Three authenticated read endpoints are additive. Optional appointment_id filtering is additive and preserves tenant/branch/date checks. Deploy matching API/frontend. Existing menu workflows remain available. No financial history/schema rollback is needed for this phase.

## Remaining risks and readiness
- Independent queries can observe nearby commits; operational snapshots are not financial close snapshots.
- Work/outstanding lists show up to 30 with full counts. Existing appointment day lists retain their 500-row window; direct visit lookup bypasses that window without broadening scope.
- No speculative utilization, staff availability, general appointment wait, membership or conversion metrics are shown.
- Production rollout, representative peak-hour latency/query-load measurements and role-based staff UAT remain deployment gates.

Overall engineering readiness moves from **61/100 to 64/100**, approximately ±10. This is a provisional expert estimate, not a measured SLA or production certification. The increase reflects demonstrated unique-visit and local-date accuracy, tenant/branch isolation, financial-report consistency, recoverable dashboard states and verified workflow handoffs. Deployment, staff UAT and representative load evidence remain pending.

Recommended next phase: **Phase 5 — Customer Lifecycle**, beginning with its findings/dependencies review and execution plan. No Phase 5 implementation is included in this delivery.
