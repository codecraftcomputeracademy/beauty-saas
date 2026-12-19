# Salon Phase 1 delivery record

**14 November 2026 · Security & RBAC · Engineering acceptance passed.** The live salon rollout and staff acceptance remain pending. The workstation rehearsal used disposable PostgreSQL. The last verified live schema was the Phase 0 head.

## Outcomes

| Existing workflow | Delivered behavior |
|---|---|
| Reception and branch operations | Access decisions use the active account, role, permission, assignment dates, tenant and branch. The menu and role contribution preview use the same grant rules. A branch receptionist can see Customers under the approved shared-customer policy. The same grant cannot authorize organization administration. |
| Role and account administration | Viewing roles, managing role details, composing permissions, assigning roles and resetting passwords have separate actions. Changes to assignments check the actor’s authority over both the old and proposed branch and role. Delegates can remove a retired permission while clearing a role. They cannot assign a role carrying dormant authority. |
| Owner and delegated access | System roles and owner assignments are protected. The upgrade retains existing assignments and supplies the four new actions through a dedicated owner-only assignment. Concurrent attempts to create the same grant commit once. |
| Joiner, leaver and rehire | Session validity is checked on each protected request. Logout ends the selected session. Password reset/change, disablement and offboarding revoke the account’s sessions. Rehire creates a fresh login and requires a new role assignment. |
| Operator experience | User listing works with `USER_VIEW` alone. A connectivity failure preserves the operator’s search and displays a retry action. A confirmed session expiry returns to sign-in. Forced password change and voluntary change share the credential workflow. The permission editor waits for the selected role before allowing a save. |
| Optional operations | Shipped retail, inventory/procurement and compensation actions consult effective feature configuration. Branch overrides apply where supported. Service-only checkout remains available independently of retail commissioning. |

## Technical debt and security

A shared grant query replaces diverging API, navigation and preview predicates. Shared branch permission helpers remove cross-module dependence on scheduling API internals while preserving compatibility imports. Administrative mutation services enforce scope and permission ceilings underneath the User, Employee and branch assignment entry points. The permission registry is owned by platform provisioning. Rerunning its seed updates metadata and preserves intentional deactivation.

PostgreSQL serializes grant changes by tenant and keeps session revocation in the credential/status transaction. Login attempt budgets apply across API workers. Administrative reset requires the actor’s current password, dedicated organization-level authority and a permitted target. Audit records capture sensitive successes and HTTP request correlation. Passwords, password hashes and bearer tokens are excluded from the administrative events. The protected owner recovery script uses an interactive terminal and records a system event.

## Verification

| Evidence | Result | What it establishes |
|---|---|---|
| Safe backend suite | 83 passed, three existing warnings | Policy, JWT, permission seed, input handling, authorization metadata and existing regression coverage. |
| PostgreSQL authorization | 71 passed | Grant validity, tenant/branch boundaries, shared-customer exception, delegation, owner protections, inactive permission removal. Two tenants and three branches. |
| PostgreSQL lifecycle, configuration and concurrency | 26 passed | Login, logout, reset, recovery, rehire, branch feature overrides, session revocation, duplicate grant and concurrent budget enforcement. |
| Populated upgrade | Passed independently of the 97 scenarios | Owner and delegate shared an existing role with `ROLE_ASSIGN`. Both retained their assignments. Exactly four new actions went to the owner and zero went to the delegate. |
| Empty migration and backup/restore | Passed | Head `3a71d4be920c` and 79 tables matched after migration and restore. The restored marker and revision matched. |
| API route inventory | 210 operations, zero reported issues | Three public operations and 207 bearer-protected operations. Checks declarations and identifiable permission references. Individual resource policies also need scoped behavioral tests. |
| Frontend | TypeScript and production build passed. 12 Chrome scenarios passed. | Desktop/mobile navigation for reception, cashier, practitioner, branch manager, restricted administrator and owner, plus refresh, sign-out, role editing and password journeys. The production bundle consumed synthetic API responses. |

[Release summary](evidence/phase1-release.json) · [PostgreSQL report](evidence/phase1-security.json) · [Browser scenarios](evidence/phase1-browser.json) · [Route inventory](evidence/phase1-routes.json)

## Files and database changes

Paths below are relative to the repository root. The earlier [increment record](phase-1-progress.md) identifies the files for the first two deliveries.

| Area | Principal files and directories |
|---|---|
| Policy and route enforcement | `backend/app/core/dependencies.py`, `core/auth_context.py` under the same app, `backend/app/modules/authorization/branch_permissions.py`, `permission_catalog.py`, `api/role_assignments.py`, `services/{authorization_service,administration_policy,role_assignment_service}.py` in authorization. Domain callers in scheduling, employee, billing, analytics, inventory and configuration. |
| Authentication and credentials | `backend/app/core/{config,security}.py`, `backend/app/modules/identity/api/{authentication,users}.py`, identity services `{authentication_service,user_management_service,login_limits}.py`, identity models `{user,security_session}.py`, its user repository and login/user schemas, `backend/main.py`. |
| Schema and provisioning | `backend/app/migrations/versions/3a71d4be920c_security_sessions.py`, `backend/app/model_registry.py`, `backend/scripts/seeds/seed_permissions.py`, `organization-onboarding/initial-scripts/provision_organization_defaults.py`, `.env.example`. |
| Optional workflow availability | `backend/app/modules/configuration/services/workflow_availability.py`, `api/governance.py` in configuration; billing, inventory/procurement and employee action guards. |
| Operator UI | `frontend/src/App.tsx`, `components/layout/{AppShell.tsx,navigation.ts}`, `features/auth/{AuthContext,LoginPage}.tsx`, `features/authorization/RolesPermissionsPage.tsx`, `features/users/UsersPage.tsx`, `lib/api.ts` under `frontend/src`. |
| Tests and operations | `backend/tests/unit/test_{authorization_manifest,authorization_rehearsal_safety,delegation_policy,security_lifecycle,user_access_lookups}.py`, `backend/scripts/diagnostics/{check_authorization,check_security_lifecycle,check_route_policies,report_security_grants}.py`, `backend/scripts/recover_owner_password.py`, `scripts/verify_phase1_authorization.py`, `scripts/verify_phase1_browser.cjs`. |
| Documentation | `docs/{03-database-design,06-api-specification,07-rbac-permissions,10-implementation-log,phase-1-rollout,README}.md`, `organization-onboarding/README.md`, Phase 1 plan, history, delivery record, evidence and canonical roadmap in `project-planning`. |

The migration introduces `user_sessions`, `login_attempt_buckets`, expiry indexes, a tenant-scoped case-insensitive username index, and the account-change revocation trigger. It provisions `ROLE_VIEW`, `ROLE_MANAGE`, `ROLE_PERMISSION_MANAGE` and `USER_PASSWORD_RESET`. Existing `ROLE_ASSIGN` continues to authorize delegation at its granted scope. Roll out the matching backend and frontend together and have operators sign in again. [Deployment, grant comparison and recovery](../docs/phase-1-rollout.md)

## Readiness and remaining risk

| Dimension | Phase 0 exit | Phase 1 exit | Basis |
|---|---:|---:|---|
| Security readiness | 39/100 | 64/100 | Tested scope boundaries, owner-safe upgrades, revocable sessions, protected recovery and concurrent enforcement. |
| Overall product readiness | 50/100 | 56/100 | The assessment weights security at 25%. Other scores are held at the accepted Phase 0 values pending workflow and operational evidence. |

These are engineering judgments with approximately ±10 points uncertainty. The overall estimate uses architecture 60 × 20%, security 64 × 25%, scalability 42 × 10%, workflow 52 × 25%, UX 60 × 15% and competitive readiness 32 × 5%. Real staff timings, mixed-tenant peak traffic and production deployment outcomes have not been measured.

- **Deployment and staff acceptance.** Compare the before/after live grant reports and run the smoke checks with the salon’s real role assignments. Browser fixtures do not establish that a particular live user has the required grants.
- **Operations at scale.** Monitor shared login budgets behind the actual proxy, tenant lock wait times, session expiry cleanup and audit growth. Peak load, retention and disaster recovery with an actual salon backup remain deployment work.
- **Assurance.** Static route classification cannot prove object-level behavior on every operation. MFA and a commercial subscription entitlement provider are outside this delivery. Operator recovery depends on restricted workstation and database access.
- **Workflow risk.** Scheduling conflicts and financial reconciliation remain open in their designated phases. Keep the live rollout review distinct from broad product release approval.

## Recommendation

After installing the security release and confirming owner and receptionist access, proceed to **Phase 2 — Front Desk Excellence**. Exercise an appointment and a walk-in from booking through check-in, staff allocation and service completion, ending at the billing handoff. Keep financial reconciliation in Phase 3.
