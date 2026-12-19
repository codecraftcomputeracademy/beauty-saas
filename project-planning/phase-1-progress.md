# Phase 1 — Security & RBAC progress

See the [14 November delivery record](phase-1-results.md) for the current implementation and acceptance results. The entries below preserve the earlier increments.

**Historical checkpoint, 13 November 2026.** Phase 0 is closed with passing live-schema, clean-install, disposable migration and synthetic restore evidence.

## Increment 1A: shared grant decisions

Implemented one active-assignment predicate for authorization, navigation and role-contribution previews. It checks active user/role/assignment, tenant ownership, inclusive validity dates and active branch membership. Protected branch operations additionally validate the requested branch, including for organization-wide grants. The shared-customer exception is limited to the six approved customer codes; other actions require actual organization scope.

`GET /users/me/access` returns explicit organization grants, direct branch grants and shared-customer codes in one query. Existing union fields remain for compatibility and are navigation hints, never server authority. The frontend prefers the explicit customer field and labels selected-role contributions accurately. Customer denial logs use route templates and correlation IDs.

Validation: the preserved [1A PostgreSQL report](evidence/phase1A-authorization.json) passes **47 cases** using two synthetic tenants and three branches; fixtures roll back. Full migration replay, schema comparison, synthetic restore and owned-container cleanup pass. No salon data or grant changed; no new migration for 1A.

Changed runtime files: authorization_service, role_assignments API, users API, dependencies, frontend App and UsersPage. Added manifest and rehearsal-safety unit tests plus the disposable authorization verifier. The Phase 0 rehearsal runner accepts an optional post-migration check, reusing its ownership/cleanup safeguards.

## Increment 1B: first delegation safeguards

Implemented permission ceilings at the requested scope. Administrators cannot combine grants from different branches or delegate powers they do not hold. Assignment replacement checks old and proposed states, protects owner/system assignments and rechecks authorization even for no-op/reactivation requests. Assignment/role-definition mutations acquire a tenant row lock before reading authority; refreshed assignment state avoids stale objects loaded before the lock. Role definition changes require organization authority over both existing and proposed permission sets and cannot modify a role protecting the owner's access. These rules apply beneath User, Employee and branch-admin assignment entry points.

Successful assignment/status/permission-set changes append audit records using the existing audit table and the same transaction. Tenant `POST /configuration/permissions/register` now returns 410 without writing; the UI directs missing definitions to system provisioning. No new permission names or grants are introduced in this increment. The split of ROLE_ASSIGN into dedicated administrative actions remains a separately migrated rollout.

The mutation API now lets the shared service evaluate the requested branch instead of applying an unrelated organization-only guard first. Role lookup permits authorized branch delegates. The expanded PostgreSQL matrix covers ceilings, old/new scopes, owner/system protection, duplicates, no-op checks, reactivation and audit writes. The expanded [PostgreSQL report](evidence/phase1-authorization.json) now passes **67 cases**, including these additions, with successful migration replay, schema comparison, synthetic restore and cleanup. Concurrency/lock-contention validation remains outstanding.

## User administration usability increment

User listing no longer depends on EMPLOYEE_VIEW or unrelated configuration endpoints. Minimal branch labels use USER_VIEW; role choices load only for delegates. Optional lookup failures leave user records available and show a retry message. Create/update/status/assignment controls use explicit organization/branch grants; Users and role-definition navigation require the correct organization scope. Branch-access summaries use currently effective assignments. A transient access-refresh failure retains the current page and draft state, shows a retry banner and keeps server-side authorization authoritative; 401/403 causes sign-out. Overlapping refreshes are prevented.

Two API regressions prove USER_VIEW-only access to users/scope labels and denial without USER_VIEW. The final safe baseline passes **67 backend tests** (three existing warnings) and the frontend production build (44 modules). Syntax, encoding and Git whitespace checks pass. Interactive browser UAT is still required.

## Work outstanding at the 13 November checkpoint

1. Complete mutation concurrency testing and audit coverage; replace name-based branch-admin discovery with explicit authority.
2. Split sensitive role/password-reset actions, protect recovery and preserve owner access deliberately during provisioning.
3. Complete session revocation, forced-change/logout and login abuse controls.
4. Complete the wider route/action audit and role-specific browser UAT; the Users page improvements do not establish coverage for every business screen.
5. Run expanded PostgreSQL and operator/browser acceptance checks, document migration/rollout and publish the final scorecard.

Branch-helper extraction and the wider route audit remain in Phase 1; 1A does not claim every business route has been reviewed. Readiness scores remain the Phase 0 estimates until phase completion. No production readiness or Phase 2 approval is implied.

## Files and compatibility

- Backend runtime: `app/modules/authorization/services/authorization_service.py`, `administration_policy.py`, `role_assignment_service.py`; authorization `api/role_assignments.py`; identity `api/users.py`; employee `api/configuration.py`; `app/core/dependencies.py`.
- Frontend: `src/App.tsx`, `src/components/layout/AppShell.tsx`, `navigation.ts`, `src/features/users/UsersPage.tsx`, `src/features/authorization/RolesPermissionsPage.tsx`.
- Verification: `scripts/verify_phase0_environment.py`, `scripts/verify_phase1_authorization.py`, backend `scripts/diagnostics/check_authorization.py`, unit tests for manifests, delegation, rehearsal safety and account lookups.
- Documentation/evidence: this progress record, Phase 1 execution plan, RBAC/API/implementation docs and dated evidence files.

No schema migration, tenant cleanup or role/account provisioning was performed. The access manifest adds fields while preserving old unions. Platform permission registration is deliberately unavailable through the tenant API. Role/assignment edits may now be denied when the actor lacks the necessary scope/permission ceiling; this is intentional security enforcement, not a request to grant all users broad permissions. Preserve existing unrelated edits when deploying or rolling back these source changes.

Current limitation: strict delegation checks include inactive permission definitions to avoid hidden future powers. Roles containing such definitions can require platform-assisted cleanup before ordinary delegated edits or assignment; the dedicated permission-management rollout must provide a tested removal-only path without weakening the ceiling. Existing USER_UPDATE-based password reset remains a production risk until the next credential/session increment; owner assignment protection is not owner credential protection.
