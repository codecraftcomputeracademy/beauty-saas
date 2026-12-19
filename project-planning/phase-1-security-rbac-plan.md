# Phase 1 — Security & RBAC execution plan

**Reviewed:** 13 November 2026. **Planning baseline:** Phase 0 entry gate passed on 13 November. See the [delivery record](phase-1-results.md) for the latest verification. This does not override the owner's required phase order.

## Outcome

An authorized receptionist, cashier, practitioner, branch manager, administrator or owner must see and perform only the operations permitted for the actual tenant, branch, resource and account state. Administrative actions must not create a path to greater authority than the actor may delegate. Password/session lifecycle changes must take effect on subsequent protected requests.

Preserve the modular monolith and existing user/employee separation. No new business module or navigation expansion is planned. Security persistence is justified only where necessary to complete the existing authentication, authorization, administration and audit workflows.

## Entry dependencies

1. Phase 0 clean dependency install and safe backend/frontend gate pass.
2. Installed schema/head comparison is reviewed; any drift affecting authentication/authorization is resolved before schema-dependent changes.
3. Migration and backup/restore rehearsal succeeds in disposable PostgreSQL. Existing salon data is not a test fixture.
4. Preserve the current owner identity/access, existing grants/history and unrelated uncommitted work. Do not use the old test-data deletion instruction.

The 13 November host report establishes live/source head `f28a1d6c9b40`, all 77 supported tables with no reported differences, full migration replay, synthetic restore and owned-container cleanup. The clean-install baseline passed 53 backend tests and identical frontend build artifacts. Phase 0 is complete; see its result/evidence record.

## Findings revalidated against current source

| Finding | Current implementation | Required change |
|---|---|---|
| F01 delegation | Organization-wide ROLE_ASSIGN can edit permission sets and assign equivalent administrator roles; no grant ceiling | Separate definition/composition/assignment powers; enforce permission and scope subset rules in mutation services |
| F02 protected recovery | USER_UPDATE reaches administrative password reset; service has no actor/owner check | Dedicated reset authority, target protection and reauthentication; owner uses current-password change or controlled recovery |
| F03 inconsistent effective access | Preview omits validity/user/branch conditions; summaries flatten scopes; branch existence check omits active status | One active-grant predicate/evaluator used by API checks, access manifest and preview |
| F04 lookup coupling | UsersPage uses Promise.all for user list, role administration and branch settings | Fetch only authorized sections; independent minimal lookups; permitted user listing must survive denied optional administration |
| F11 token lifecycle | JWT has jti but no server-side revocation; password reset/change leaves old token usable | Durable session/revocation state checked on every protected request; explicit logout/reset/offboarding behavior |
| Protected assignment mutation | Assignment replacement validates the new role/scope but does not protect the existing system assignment or require authority over its old scope | Authorize both old and proposed state; protect system/owner assignments, including no-op/reactivation routes |
| Multiple mutation entry points | User, Employee and branch-admin APIs call role assignment services; configuration APIs edit RolePermission directly | Shared policy enforcement beneath every HTTP entry point; no alternate bypass path |
| Name-based administrator discovery | Branch-admin setup identifies roles by ADMIN in name/code | Administrative eligibility must depend on explicit authority, not editable role labels |
| Registry ownership | Tenant ROLE_ASSIGN can activate predefined global permission rows | Platform-managed action registry; tenant administrators compose roles but cannot alter platform-wide permission availability |
| Access refresh | A transient refresh failure empties client permissions and redirects the operator, losing context | Explicit loading/stale/denied states; do not mistake a transport failure for authoritative revocation |

Sources reviewed include authorization_service, role_assignment_service/API, role management/permission services, employee configuration/management APIs, User model and management/authentication services, request dependencies, AuthContext, App, AppShell and UsersPage. The previous assessment remains evidence, not proof of a named user's currently installed grants.

## Incremental delivery sequence

### 1A — Authoritative access calculation and regression fixtures

- Extract common active-user, tenant, active-role/permission, valid-assignment and active-branch predicates into the existing authorization domain.
- Make scope explicit: organization-only, a particular active branch, navigation union, or approved organization-shared customer operations. Do not let the customer exception authorize other organization-wide administration.
- Keep existing code identifiers and compatible response fields initially; add an access manifest containing organization grants and branch-specific grants. The flat list remains a navigation hint only.
- Reuse the same predicates for admin role contributions; distinguish contributed permissions from aggregate effective access for a selected scope. Expired/future grants and inactive principals must not appear effective.
- Move common branch authorization helpers out of the scheduling API dependency direction while retaining compatibility imports until callers are migrated.
- Build disposable two-tenant/three-branch fixtures and test positive and negative decisions before replacing callers.

**Acceptance:** preview, navigation entry and API decision agree for active/disabled users, roles, permissions, branches, valid/future/expired grants and cross-tenant IDs. A branch grant never becomes organization administration.

### 1B — Safe delegated administration

- Define separate read/manage/composition/assignment actions. Candidate codes: ROLE_VIEW, ROLE_MANAGE, ROLE_PERMISSION_MANAGE, existing ROLE_ASSIGN, and USER_PASSWORD_RESET. Final registration is versioned and documented before seeding.
- Default-deny delegation outside the actor's permitted grant set or scope. A branch delegate cannot assign organization scope or another branch; editing an assignment requires authority over old and new scopes.
- Validate the complete new permission set and the existing role's reach when changing an already-assigned role. Prevent indirect self-elevation through role edits, reactivation or assignment replacement.
- Protect system/owner assignments on every mutation route; owner identity protection is not a general bypass of all business authorization.
- Apply checks in shared services used by User, Employee and Branch Settings flows. Use consistent lock order and database uniqueness to prevent concurrent checks/mutations from bypassing policy.
- Register platform permission definitions through provisioning/migrations; remove tenant access to global activation. Retain historical role assignments and immutable actor/reason audit evidence.
- Preserve owner administration during migration. Do not automatically expand every existing ROLE_ASSIGN holder into all new sensitive powers; provide a reviewed before/after grant report and explicit remediation list.

**Acceptance:** self-assignment, equivalent-admin custom role, existing-role expansion, protected system-role replacement, cross-branch reassignment and concurrent duplicate grant cases are denied or handled without partial writes. Valid narrow delegation succeeds through every API entry point.

### 1C — Account, credential and session lifecycle

- Introduce the minimum durable session/revocation contract required for jti validation, individual logout and revocation on password reset/change, disablement and offboarding. Reuse the identity domain and existing PostgreSQL transaction boundary.
- Bind tokens to tenant/session and validate required claims; retain short-lived expiry and active-account checks. Plan an explicit one-time re-login for pre-upgrade tokens rather than silently accepting tokens without the new security contract.
- Require dedicated administrative reset permission and actor-aware service checks. Protect the owner and equally/higher privileged targets; current-password self-change remains distinct from administrative reset.
- Revoke sessions in the same transaction as credential/account changes. Re-enabling an account must not revive an old bearer token.
- Update forced-password-change, sign-out and session-expiry UI together with the server contract. If changing a password requires signing in again, show that clearly and never keep a revoked token as the active UI session.
- Add bounded login-abuse controls with a shared enforcement strategy suitable for multiple workers; do not describe an in-memory counter alone as production enforcement. Privileged reauthentication/MFA and recovery must have tested enrollment/recovery behavior before being enabled.
- Retain the approved employee rules: inactive/terminated disables login; rehire creates a new account and employment period; external conversion disables the old account; email is not login/recovery identity.

**Acceptance:** token replay after logout/reset/disable/rehire is denied, tampered/expired/wrong-tenant tokens fail, forced reset has a complete usable journey, owner recovery cannot be invoked by an ordinary USER_UPDATE operator, and retry behavior is defined.

### 1D — Role-aware operator UI and diagnostics

- Consume one access manifest for navigation/action affordances and keep server checks authoritative.
- Gate Create/Update/Status/Reset/Assign actions individually; independent panel loading must not require unrelated HR, role or branch-configuration access.
- Preserve branch/customer/visit/draft context across recoverable refresh failures; distinguish denied access from stale/unavailable access data. Do not permit writes based only on a stale client snapshot.
- Reuse categorized permission accordions; label role contributions accurately and show the selected scope. Keep identity/profile PII out of operational reference lookups unless required and authorized.
- Add stable denial categories and request correlation to diagnostic logs without credentials, raw tokens or customer data. Return safe actionable messages using existing error conventions.

**Acceptance:** USER_VIEW-only user listing works; a receptionist with customer/appointment/billing grants does not need ROLE_ASSIGN/HR grants; access changes update the menu and actions without false denial or silent draft loss; keyboard and narrow-screen administration flows remain usable.

### 1E — Enforced policy boundaries and release evidence

- Review every registered business route's permission/scope requirement and cross-domain lookup dependency. Explicitly classify public probes/login and protected operations; add validation for unknown/mismatched permission codes.
- Keep feature configuration, entitlement/readiness and user authorization separate. Wire existing disabled capability behavior where contractually applicable; do not create subscription billing in Phase 1 or claim an absent entitlement adapter is implemented.
- Persist sensitive access/account/session audit events with restricted visibility and no secret values. Reuse the audit-writing infrastructure where semantics and access controls fit; document any necessary security-specific persistence.
- Review secrets/logging, authentication abuse, tenant/branch negative tests and protected recovery, then run operator UAT and migration rehearsal.
- Update provisioning, RBAC/API/database docs and phase evidence with the behavior changes. Report remaining limitations rather than scoring test counts as security maturity.

## Test matrix

| Area | Required cases |
|---|---|
| Tenant/scope | Same IDs from another tenant; unknown/inactive branch; organization grant; branch grant; shared customer exception only where approved |
| Grant validity | Future start, expired end, inactive assignment/role/permission/user, exact validity boundaries |
| Delegation | Permission ceiling, old/new scope, self-elevation, protected owner/system grant, role activation/edit, duplicate concurrent assignment |
| Credentials | Non-owner reset denial, own password change, privileged target, invalid current password, reset rollback/retry |
| Sessions | Expiry, wrong tenant, required claims, revoked jti, logout, disable/reactivate, password reset, employee termination/rehire |
| UI | Independent optional lookups, narrow-role menus/actions, stale refresh, expired login, forced change, scope display, preserved drafts |
| Audit | Actor/action/target/reason/correlation recorded; no password/hash/token/PII in audit or diagnostic payloads |
| Compatibility | Existing supported permission identifiers/API consumers preserved or explicitly migrated; owner access retained |

Unit tests establish policy truth tables; PostgreSQL integration tests establish actual query, constraint and concurrency behavior; browser journeys establish usable role workflows. Mocked SQL results alone are insufficient release evidence.

## Architectural impacts, risks and rollback

- **Authorization consolidation:** fewer implementations; risk of accidental broadening mitigated by shadow decision comparisons and negative tests before switching callers.
- **Permission split:** intentionally narrows dangerous combined powers; migration must preserve owner access and list changed administrator capabilities explicitly.
- **Session persistence:** an additive identity migration may be required; schema first, then compatible application rollout, then strict token enforcement. Old tokens require a planned re-login. Do not weaken revocation to preserve old sessions.
- **Concurrency:** all grant/account mutation paths must follow the same locking and policy rules; local API fixes alone are insufficient.
- **Audit/abuse controls:** avoid unbounded unauthenticated logging or shared counters that can be bypassed by another worker; document retention and capacity.
- **Rollback:** preserve schema/data/history, roll forward grant corrections where possible, and never re-enable old compromised sessions or broad delegated powers as a rollback shortcut.

No Phase 1 migration is required for increment 1A. Permission-registry/session migrations remain planned for later increments and must be rehearsed before deployment. This plan does not itself alter grants or accounts.

## Exit record

Publish improvements, debt removed, security/UX outcomes, modified files, database/documentation changes, test/UAT evidence, remaining risks, before/after readiness scores and recommendation for Phase 2. Baseline entering Phase 1 is the accepted Phase 0 scorecard; do not assign an improved score before implementation and validation.

The [increment history](phase-1-progress.md) and [Phase 1 delivery record](phase-1-results.md) track acceptance against this plan.
