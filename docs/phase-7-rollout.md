# Phase 7 — Workforce Management rollout
Updated 29 November 2026. Engineering verification is complete, including populated upgrade and restore. Live deployment and operator acceptance remain separate gates.

## Deployment sequence
1. Retain a tested pre-upgrade backup and matching application build. Coordinate API/frontend release: old employee editors cannot provide the required review header.
2. In normal PowerShell at the repository root, run:
~~~powershell
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker engine is not ready' }
& '.\backend\.venv\Scripts\python.exe' '.\scripts\verify_phase7_workforce.py'
~~~
This creates owned disposable databases only, with actual API concurrency/lifecycle and populated migration checks. No salon records are used.
3. After engineering gates pass, schedule the live migration under the existing release process. From backend with the virtual environment and salon connection, run `python -m alembic upgrade head`. Target: `9fc6ea0d5471`; 86 tables. This guide does not execute it.
4. Deploy matching API/frontend assets, restart workers and sign in again. Run the read-only schema diagnostic and retain live evidence separately.
5. Designated owners receive the isolated workforce document role. Explicitly delegate `EMPLOYEE_DOCUMENT_VIEW` / `EMPLOYEE_DOCUMENT_MANAGE` through custom roles to authorized HR users. Migration/provisioning does not enrich shared administrator roles.
6. Complete operator acceptance below.

## Review and recovery contract
Every individual employee mutation requires `If-Match` equal to reviewed `updated_at`. Successful writes return `X-Employee-Revision`; clients carry that version to the next section save. Missing review returns 428; stale review returns 409. CORS exposes the revision header. The existing list format remains supported; `/employees/directory` adds bounded search/status/pagination and exact total.

Stale or uncertain writes are not automatically retried with a new version. Retain the draft, reload deliberately and compare the persisted result before saving again. For lost onboarding/account responses, search the employee code/username and inspect the account before another creation attempt. Temporary passwords never enter audit values or persistent browser retry storage.

The same employee row lock used by booking protects workforce mutations. Organization-level workforce locking serializes reporting hierarchy changes. Staff Incentives must be commissioned before compensation operations are available.

## Lifecycle and operational behavior
- Joining creates Employee + Employment with an optional new User atomically. Temporary password change and explicit role grants are required.
- Reporting managers must be active, same-organization and outside a cycle.
- Lifecycle dates use the organization's timezone. Future employment starts/exits are not scheduled by this release; enter them when the action should take effect. Same-date rehire after completed offboarding is permitted because periods have date granularity.
- Offboarding immediately revokes login sessions and closes current branch/service/designation/pay periods. Skills remain personal qualifications. Existing bookings are retained for reassignment, not automatically cancelled.
- Rehire creates a new Employment and User. Old accounts stay disabled. Roles, branches, services, shifts and pay require fresh review.
- Branch/service removals, shift/leave changes and skill changes reject invalidation of open booked work. Reassign/reschedule first. Urgent offboarding remains available with open work.
- Recurring shifts are checked across branch timezones and the coming annual DST cycle. Overnight shifts are unsupported; use valid same-day intervals. Actual booking checks exact availability/global conflicts and a covering active employment period.
- Compensation uses dated periods. A later period closes the preceding open one; overlapping periods are rejected. No payroll calculation is added.
- Employment and dated branch/service rows are retained. Replaced shifts/exceptions are snapshotted in correlated workforce audit records. History shows periods, recent change summaries and open services.

## Legacy preflight and rollback
Migration refuses invalid branch/service date ranges and duplicate current branch assignments before changes. Investigate original records; do not delete genuine history or automatically choose a winner.

Read-only inspection:
~~~sql
SELECT organization_id,employee_id,branch_id,count(*)
FROM employee_branch_assignments
WHERE status='ACTIVE' AND to_date IS NULL
GROUP BY organization_id,employee_id,branch_id HAVING count(*)>1;

SELECT id,organization_id,employee_id,from_date,to_date
FROM employee_branch_assignments WHERE to_date < from_date;
SELECT id,organization_id,employee_id,from_date,to_date
FROM employee_service_assignments WHERE to_date < from_date;

SELECT e.id,e.organization_id,e.employee_code
FROM employees e WHERE e.status='ACTIVE' AND NOT EXISTS (
 SELECT 1 FROM employee_employments p
 WHERE p.organization_id=e.organization_id AND p.employee_id=e.id AND p.status='ACTIVE'
);
~~~
Review active legacy employees without employment periods before deployment; none are fabricated automatically. Also review legacy manager cycles/inactive managers and overlapping pay/shift records. Application validation prevents new inconsistencies without rewriting prior evidence.

No destructive downgrade is provided. Fix forward or restore a pre-upgrade backup into an isolated environment with matching assets; never overwrite later salon activity.

## Operator acceptance
- Reader: search beyond the first page, view history, no salary/documents without separate grants, no working save controls.
- Joiner: create profile/login, change temporary password, explicitly assign role/branch/schedule.
- Mover: remove a branch with a pending visit; confirm conflict, reassign visit, then save. Verify history and unchanged user-role scope.
- Leave: reject OFF over reserved work; allow unaffected exceptions.
- Concurrent desks: second stale edit must require review. Failed details loading must not erase setup.
- Leaver: old login/session fails immediately, and pending work remains visible.
- Rehire: same Employee, new Employment/User, old User disabled, no inherited access/operational setup.
- Pay/documents: verify feature/permission boundaries and explicit HR delegation.
- Desktop/mobile: contained scrolling, clear errors and branch-local service times.

## Limits and production gates
Leave balances/approvals, attendance/time clocks, payroll, future-dated lifecycle automation, capacity forecasting, arbitrary long-horizon timezone-law changes and automatic external conversion remain excluded. External conversion follows the approved manual policy: disable the external account, then create a new Employee/User. No new modules/menus.

Production DB privileges must restrict alternate writers; application guards do not replace operational controls. Live migration, realistic lock/load measurements, retention/backup policies and staff UAT remain release gates.
