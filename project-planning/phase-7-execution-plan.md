# Phase 7 — Workforce Management execution plan

Status: engineering acceptance complete, 29 November 2026. See phase-7-results.md for evidence and rollout limits. Entry baseline: Phase 6 engineering acceptance complete; live rollout remains separate. Readiness baseline 70/100 (expert estimate, ±10).

## Findings and scope

Employee/Employment/User separation and Phase 1 session revocation are retained. Current workforce endpoints allow lost updates; branch/service replacement deletes operational history; profile dates and manager chains are insufficiently validated; schedule changes do not review booked work; the employee list searches only its first 100 records; read-only users see write controls.

## Incremental delivery

1. Add reviewed employee revisions using existing updated_at, a shared row lock coordinated with booking, correlated audit records, manager-cycle/date validation and explicit employment history. Reject missing/stale write review; coordinate frontend and diagnostic callers.
2. Preserve branch/service assignment history. Validate schedules and exceptions against current reservations under the same employee lock. Offboarding disables access immediately and retains appointments for explicit reassignment; rehire starts a new period and account without reviving old operational assignments or roles.
3. Improve existing employee workspace: server search/pagination, permission-aware sections/actions, fresh-review conflict handling, lifecycle history and offboarding impact. Keep organization-wide HR authority separate from branch operational lookups; employee assignment never grants a user role.
4. Add narrowly scoped database integrity constraints with a non-destructive legacy preflight; no payroll engine, attendance product, new navigation modules or automated leave approval.
5. Validate safe backend tests, production frontend build, browser journeys, actual API concurrency/lifecycle and populated migration rehearsal in disposable PostgreSQL. Publish rollout/results and source-linked evidence. Live database changes remain a separate rollout step.

## Architectural and operational decisions

- Reuse existing Employee, Employment, User, scheduling and audit structures.
- Ordinary schedule/branch/service changes that invalidate open reservations are rejected for explicit reassignment first. Urgent offboarding must remain possible; pending work is displayed for follow-up and history is retained.
- Rehire uses a new employment period, username/password and explicit roles. It does not restore prior schedules, branch/service assignments or compensation automatically.
- Employment end is an immediate action; future dated exits are rejected until scheduled lifecycle processing exists. No silent early disable for a future date.
- Temporary passwords never enter audit payloads or persistent browser retry storage.
- Existing salary access remains governed by dedicated compensation permissions. Workforce history excludes sensitive salary/contact/document contents.

## Risks and acceptance

Coordinated frontend/backend deployment is required for write preconditions. Lock order must remain compatible with booking; conflicts must roll back all workforce changes. Migration must refuse inconsistent legacy rows without inventing employment/assignment history. Multi-timezone recurring shifts need conservative validation and exact branch-local appointment checks. Existing deployed data and real workstation acceptance cannot be claimed from disposable fixtures.

Acceptance: stale and concurrent writes cannot overwrite; cycles/invalid periods rejected; history retained; unauthorized and foreign-tenant access denied; booking/workforce races consistent; offboarding revokes access; rehire leaves old account disabled and requires fresh setup; list search reaches beyond first page; permitted read-only workspace loads without forbidden calls; all evidence recorded honestly.
