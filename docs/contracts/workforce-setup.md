# Group B — Business Setup & Workforce Contract

**Status:** Phase 7 engineering baseline accepted, 29 November 2026; live deployment and operator acceptance remain separate gates in the delivery record.
**Owner:** Workforce/Backend Lead. **Approvers:** Product Owner, HR/Salon Operations SME, Security/Privacy, Principal Architect.  
**Scope:** employee and employment lifecycle, employee login linkage, external accounts, branch assignments, role grants for workforce accounts, and organization setup/master data consumed by salon operations.

## Source of truth and ownership

- Employee is the workforce person record and the source of truth for personal, contact and identification data. Employment-specific values and reporting hierarchy belong to effective-dated employment records.
- User is authentication and authorization only. An employee's contact email is not the login or recovery identity. Do not copy employee PII into user-list responses.
- External principals may have a separate external profile and role grants without an Employee record or place in the workforce hierarchy.
- `EmployeeUserLink` records the account relationship history. At most one current User may link to an Employee and at most one Employee may link to a User within an organization. Database uniqueness is authoritative under concurrent requests.
- Employee/Employment and assignment history is retained. Deactivation ends access and current relationships; it does not erase historical payroll, attendance, booking or audit references.
- Organization and branch setup own their corresponding organization and branch records. Shared catalog masters have one owning module; workforce references them by stable IDs and never writes their tables directly.

## Agreed lifecycle rules

### New employee

1. Create the Employee and first Employment record.
2. Optionally create a linked EMPLOYEE User in the same database transaction. Creating the login additionally requires `USER_CREATE`.
3. The new account starts active with forced password change. Role assignment is explicit and scoped to authorized branches; no role is inferred from designation or employee status.
4. If account creation or the relationship uniqueness check fails, roll back the Employee and Employment creation as one unit.

### Offboarding

1. Employee inactivation/termination ends the current employment and current account link and disables the linked User in the same transaction.
2. Preserve historical role assignment rows. A disabled account cannot authenticate; role evaluation occurs only after successful authentication and active-user validation.
3. If the User is the organization administrator, block offboarding until ownership is transferred. Do not strand the tenant.

### Rehire

1. Reactivate the existing Employee identity and create a new Employment period.
2. Create a new User account with a new username/credentials and newly reviewed role grants. The previous User stays inactive and its ended link and grants remain for audit.
3. Validate the manager is another active Employee in the same tenant; validate new branch scope and assignments before enabling work access.

### Standalone external user

Create an EXTERNAL User without an Employee link. Store only external-account profile fields in the external profile. The user receives access through explicit tenant/branch-scoped role assignment and remains outside employee scheduling, HR and payroll flows. External conversion follows the approved policy: disable the external account, then create a new Employee/User; do not relink or inherit external credentials/roles.

## Current interface surface

These paths are confirmed in the current application code. They are internal application interfaces until OpenAPI review and versioning policy establish otherwise.

| Operation | Route | Key behavior |
|---|---|---|
| Create employee | `POST /employees` | Accept Employee data and optional `login_account`; create linked account atomically when requested. |
| Update/inactivate employee | `PATCH /employees/{employee_id}` | Inactivation disables the linked User in the same transaction. |
| Rehire | `POST /employees/{employee_id}/rehire` | Start a new employment period and create a new User; prior account remains disabled. |
| Create login for existing employee | `POST /employees/{employee_id}/user-account` | Require employee-update and user-create permissions; enforce one current link. |
| Assign employee role | `POST /employees/{employee_id}/role-assignments` | Require role-assignment permission, active linked account, available role and valid branch assignment. |
| Resolve effective permissions | `GET /users/me/access` | Navigation hint only; all protected endpoints re-check authorization server-side. |

Request/response schemas, error codes and pagination are governed by the canonical API specification. User APIs must not return duplicate Employee personal/contact fields; callers needing Employee PII must use Employee APIs with employee-profile permissions.

## Security and scope invariants

- Every employee, employment period, link, branch assignment and custom role reference is scoped to the authenticated organization. Same-organization composite constraints are required where applicable.
- Never authorize from navigation visibility or a client-supplied organization/branch ID. Validate requested branch ownership, employee assignment and actor permission server-side.
- A login-disabled Employee must not retain API access through existing bearer tokens; session/token revocation or active-user revalidation behavior is part of the identity contract.
- Access to profile PII, compensation, documents and account administration is governed by distinct permissions. List responses return only fields justified by their permission and workflow.
- Audit create, update, employment transition, link end, account status, role grant and branch-scope changes with actor and reason where applicable.

## Dependencies and consumer contract

- Depends on Group A tenant/auth/permission primitives and Group B organization/branch/master-data identifiers.
- Group D (scheduling) consumes active employee, branch assignment, skills/designations and availability, but cannot create or mutate workforce records.
- Group E (billing) may reference provider/employee IDs for attribution; payment and invoice history must survive employee offboarding.
- Group F (payroll/analytics) consumes effective-dated employment and workforce events; historical calculations use the period effective at the event time.
- A consumer develops against contract fixtures and stable IDs. Employment schema changes, permission changes or event payload changes require consumer review and a migration/compatibility note.

## Release acceptance

- Concurrent attempts cannot create duplicate current employee-user links.
- Concurrent account-link requests serialize on the Employee row or lose to the database uniqueness constraint and return a recoverable `409`, not a server error.
- Employee account creation and rehire are atomic, tenant-safe and auditable.
- Inactivation disables the account; subsequent authentication and protected actions fail, while history remains queryable to authorized roles.
- Rehire retains the same Employee identity, creates a new Employment period and a distinct User with no inherited roles unless explicitly granted.
- External users can authenticate and receive scoped access without being exposed as Employees or receiving employee PII fields.
- Employee email changes do not change login/recovery identity.
- Role/branch access is verified on API operations; frontend navigation is only a usability layer.


## Phase 7 review contract
Individual employee writes require reviewed `updated_at` in `If-Match`. Success returns `X-Employee-Revision`; stale review is 409, missing review is 428. Never fetch a fresh stamp to silently retry a stale payload. Passwords do not enter persistent command recovery.

`GET /employees/directory` provides exact-total search/status pagination; legacy list remains compatible. `GET /employees/{id}/history` exposes periods, branch history, bounded open work and non-sensitive change summaries. `GET /employees/lookups/workspace` reports compensation availability.

Workforce writes serialize with booking and reject invalidation of reservations, except urgent offboarding, which retains work for reassignment. Rehire starts fresh operational setup/credentials. Document permissions are isolated owner grants until delegated. Compensation retains its dedicated permissions and Staff Incentives gate. See [rollout and limits](../phase-7-rollout.md).
