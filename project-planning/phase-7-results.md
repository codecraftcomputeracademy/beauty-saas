# Phase 7 — Workforce Management delivery record
Updated 29 November 2026. **Engineering acceptance complete.** Live salon deployment and operator acceptance remain separate gates.

## Improvements and technical debt
- Reviewed employee versions, coordinated row locks and correlated audits replace silent workforce overwrites.
- Manager-cycle/date validation stabilizes joiner/mover/leaver/rehire.
- Offboarding closes operational setup while preserving employee/employment/assignment evidence and open visits for reassignment. Rehire creates new credentials and requires fresh setup.
- Schedule, leave, branch/service and skill changes protect open booked work. Booking checks a covering active employment period.
- Service assignments retain history; compensation periods cannot overlap through the API.
- Employee/manager searches query the complete directory. Read-only/private sections follow permissions, stale edits require explicit review, and failed detail loads cannot submit empty replacements.
- Optional compensation commissioning is checked before loading, avoiding a permission error for the whole workspace.

## Security and UX
Profile, compensation, private documents and account administration use separate permissions. Audit snapshots allow only known operational fields; private notes and arbitrary request properties are excluded. New document grants go only to designated owners; shared roles are preserved. Branch assignment never grants system access. Passwords stay outside audits/persistent browser storage. Existing workspace gains employment/branch history and open-work follow-up without a new menu.

## Evidence
- Safe backend suite: 178 passed, 2 warnings.
- Production frontend build: passed.
- Workforce browser: 10 journeys passed, desktop/mobile screenshots inspected.
- Browser regressions: billing 10 and dashboard 12 passed.
- Empty migration: passed at 9fc6ea0d5471, 86 tables, zero differences.
- Actual PostgreSQL: 26 scenarios passed, including persisted state after the booking/roster race, lifecycle/access, search, history, compensation and audit checks.
- Populated upgrade: duplicate assignments refused without mutation; employment/branch history and both shared role assignments preserved; two document permissions granted to the owner and none to the delegate; rerun passed.
- Backup/restore marker and head passed. Restored schema: 86 tables at 9fc6ea0d5471 with zero differences. The owned disposable container was stopped.
- Final source fingerprints and consolidated verification: evidence/phase7-release.json.
- Earlier diagnostic stopped at UTC string formatting and missing Staff Incentives commissioning in its fixture, and an incorrect expected 422 instead of the existing 409 booking conflict; corrected. The latter also prompted a UI feature-gating fix.

## Database and documentation
No new tables. Migration 9fc6ea0d5471 adds branch/service date checks and current-assignment uniqueness, replacing lifetime service uniqueness with an active-only index. Two document permissions and an isolated owner role avoid shared-role escalation. Preflight refuses malformed legacy rows without rewriting history.

Execution plan, rollout, workforce contract, API/schema/RBAC/testing/UX/implementation notes and roadmap are updated. See [rollout](../docs/phase-7-rollout.md).

## Readiness and remaining risks
Before: 70/100. After: **73/100** (provisional expert estimate, approximately ±10), reflecting demonstrated workforce consistency, access separation and operator recovery. Builds/counts are not production certification. Live rollout, original-data review, realistic lock/load testing, retention/backup controls and operator UAT remain necessary. Overnight shifts, scheduled lifecycle changes, payroll/attendance/leave-balance features and automatic external conversion remain deferred.

Recommend Phase 8 — Memberships & Packages entry review next. It is not started; the maturity-first sequence remains in force.

## Source files changed
- backend/main.py
- backend/app/modules/employee/api/employees.py
- backend/app/modules/employee/api/management.py
- backend/app/modules/employee/api/pictures.py
- backend/app/modules/employee/services/__init__.py
- backend/app/modules/employee/services/employee_service.py
- backend/app/modules/employee/services/account_lifecycle.py
- backend/app/modules/employee/services/workforce_integrity.py
- backend/app/modules/employee/services/workforce_schedule.py
- backend/app/modules/employee/schemas/employee.py
- backend/app/modules/employee/models/employee_branch_assignment.py
- backend/app/modules/employee/models/employee_service_assignment.py
- backend/app/modules/authorization/permission_catalog.py
- backend/app/modules/scheduling/services/employee_availability_service.py
- backend/app/migrations/versions/9fc6ea0d5471_workforce_integrity.py
- backend/tests/unit/test_workforce_integrity.py
- backend/scripts/diagnostics/check_workforce_integrity.py
- backend/scripts/diagnostics/check_front_desk.py
- frontend/src/App.tsx
- frontend/src/lib/api.ts
- frontend/src/features/employees/EmployeesPage.tsx
- frontend/src/features/employees/EmployeeManagerPicker.tsx
- organization-onboarding/initial-scripts/provision_organization_defaults.py
- scripts/verify_phase7_workforce.py
- scripts/phase7_upgrade_fixture.py
- scripts/verify_phase7_browser.cjs

## Documentation inventory
- project-planning/phase-7-execution-plan.md
- project-planning/phase-7-results.md
- project-planning/roadmap.md
- docs/phase-7-rollout.md
- docs/contracts/workforce-setup.md
- docs/README.md
- docs/03-database-design.md
- docs/05-ui-ux-specification.md
- docs/06-api-specification.md
- docs/07-rbac-permissions.md
- docs/09-testing-strategy.md
- docs/10-implementation-log.md
- organization-onboarding/README.md
