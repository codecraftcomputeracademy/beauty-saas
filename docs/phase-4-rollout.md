# Phase 4 — Dashboard rollout and acceptance
Engineering acceptance passed on 23 November 2026, including the 28-check disposable dashboard rehearsal and migration/restore verification. Release the API/frontend together; live rollout and staff UAT remain pending. Phase 3 schema head 6c93f7da214e is required; Phase 4 adds no migration, permission seed or data rewrite. No live salon records were altered during development.

## Checks
1. Complete any pending Phase 3 migration and operator acceptance using its rollout guide; retain backups and deployment evidence.
2. Run the safe backend suite, production frontend build, Phase 4 browser scenarios and Phase 3 billing browser regression.
3. Start Docker Desktop and run the repository-root command: backend/.venv/Scripts/python.exe scripts/verify_phase4_dashboard.py. Require pass for API scenarios, empty migration, schema comparison and restore. Fixtures are disposable; do not point diagnostics at the salon database.
4. Deploy matching API and frontend. Open Workspace > Dashboard with receptionist, cashier, manager and owner accounts. Verify branches and actions against actual assigned scopes.
5. Compare today's counts to visits, including one linked walk-in, and compare finance with the existing single-branch sales report. Check a prior-date credit, old unpaid invoice and current deposit balance. Date filters use the branch time zone.
6. Check in a permitted visit, open its service workflow and checkout, create a walk-in, and open an older unpaid invoice from the dashboard. Retain ordinary staff approval for any real financial operation.
7. Disconnect/reconnect in staging: initial failure must not become zero; later failures show stale data; switching branch cannot display the previous branch's customers or money. Confirm keyboard, tablet and mobile navigation.
8. Measure refresh endpoint latency/query load with representative peak-hour data and concurrent users. The automated fixture is correctness evidence, not a production load benchmark.

## Recovery and limits
The existing screens remain accessible through the menu. If the dashboard fails, use those screens and record the failing section/branch/date with request correlation from logs. Do not change grants broadly to hide a denial. Roll back matching code assets if necessary; Phase 4 needs no schema rollback. Preserve all Phase 3 financial tables/history.

Snapshots poll every minute while visible and are independent read queries, not transactionally frozen financial closes. Work/debt lists show at most 30 with full counts. Appointment day lists retain their pre-existing 500-row window; dashboard single-visit lookup is independent of it. No utilization or assumed staff availability is invented. Daily-close controls remain in Payments & Balances, and workflow policies remain in Branch Settings.

Production deployment, representative load measurements and staff UAT require recorded evidence before claiming production readiness.
