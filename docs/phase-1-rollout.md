# Salon Phase 1 deployment and recovery

The release changes sign-in, administrative actions and optional branch operations. Plan the release between shifts. An owner, a branch receptionist and an operator with database access should be available. Existing browser sessions require fresh sign-in after deployment.

## Before the maintenance window

1. Identify the target hostname and database using the normal deployment configuration. Verify a current backup can be restored into isolation. Retain that backup and the associated application release. The disposable fixture rehearsal exercises migration and restore mechanics with synthetic rows.
2. Confirm the designated owner points to an active account in the tenant and can sign in. Record the existing branch scopes of any administrators who manage accounts and roles. Review optional retail, inventory and staff incentive settings used at each branch. Service-only billing can operate independently.
3. Use a distinct deployment secret of at least 32 bytes in production. All API workers must use the same HS256 signing secret and consistent clocks. Configure HTTPS, the tenant hostname and trusted proxy handling for the actual deployment. The login budgets default to 120 attempts per peer and 12 per tenant hostname/username per 300 seconds. Review the peer budget against the number of desks sharing an address.
4. In a normal PowerShell terminal, run the preflight below using the application’s regular database configuration. Read-only grant reports contain account and tenant identifiers. Save comparison copies in an access-controlled operations location. The before report should identify the active designated owner and existing delegates. If the owner is missing, resolve the owner designation before migrating.

```powershell
Set-Location -LiteralPath 'C:\SK\Projects\beauty-saas\beauty-saas\backend'
& '.\.venv\Scripts\python.exe' -m alembic current
& '.\.venv\Scripts\python.exe' '.\scripts\diagnostics\report_security_grants.py'
```

The previous release head is `f28a1d6c9b40`. Check for case-only username conflicts within each tenant, for collisions with the four reserved permission codes, and for an existing global role named `PLATFORM_OWNER_SECURITY` before upgrading. Resolve conflicts with the affected account/role owner. Preserve history and verify subsequent sign-in. This read-only query returns conflicting IDs for review:

```sql
SELECT organization_id, array_agg(id ORDER BY id) AS conflicting_accounts
FROM users
GROUP BY organization_id, lower(username)
HAVING count(*) > 1;
```

## Apply the release

Drain the prior API workers and pause writes. From the same backend directory, run the forward migration. Stop if any command fails.

```powershell
& '.\.venv\Scripts\python.exe' -m alembic upgrade 3a71d4be920c
if ($LASTEXITCODE -ne 0) { throw 'Phase 1 migration failed' }
& '.\.venv\Scripts\python.exe' '.\scripts\diagnostics\check_schema.py'
if ($LASTEXITCODE -ne 0) { throw 'Schema verification failed' }
& '.\.venv\Scripts\python.exe' '.\scripts\diagnostics\report_security_grants.py'
```

Expect head `3a71d4be920c`, 79 registered tables and zero reported differences for this release. Compare each account and branch in the grant reports. The designated owner acquires `ROLE_VIEW`, `ROLE_MANAGE`, `ROLE_PERMISSION_MANAGE` and `USER_PASSWORD_RESET` via the protected system role. Existing delegates keep their assigned codes. An administrator who previously edited role definitions through `ROLE_ASSIGN` now needs the specific role administration action for that job. A platform operator can restore missing permission definitions through the global [commissioning procedure](../organization-onboarding/README.md). Adding a definition does not assign it to a user.

Deploy the matching backend and production frontend together. Start the updated workers, check `/health/ready`, then open a fresh login on the tenant hostname. Resume operations once the following checks pass.

| Operator | Acceptance check |
|---|---|
| Designated owner | Sign in, view Roles & Permissions, confirm the same owner account and review both existing and newly introduced actions. |
| Branch receptionist | Open Customers and Appointments, select the assigned branch, check the customer search and confirm that administration actions match the granted codes. Review an unassigned branch using a staging account. |
| Read-only user administrator | Open Users with `USER_VIEW`. The list loads independently of role-assignment or HR permission. |
| Account operator | In staging, reset a controlled test account using the actor's current password. Its former session must end, the temporary password must require change, then the new password must work. Log out from one of two sessions and confirm the second stays active. |
| Cashier or inventory operator | For each participating branch check the service-only workflow and the commissioned retail/inventory behavior. A disabled branch capability must remain unavailable to an otherwise authorized account. |

## Troubleshooting and recovery

- **401 following upgrade or reset.** Sign in again through the correct tenant host. If fresh sign-in still fails, check account status, tenant validity, worker clocks and configuration. A 429 includes the retry interval.
- **403 for an authorized-looking action.** Inspect the operation, active branch, grant validity, owner/system protection and effective feature setting. Use the request ID to correlate the denial. The role contribution shown for one assignment and the aggregate access manifest answer different questions.
- **Owner cannot use self-change.** A database operator can recover the currently designated active owner from an interactive terminal after confirming the organization and account IDs through the salon's identity-verification process. From the backend directory, run `& '.\.venv\Scripts\python.exe' '.\scripts\recover_owner_password.py' --organization-id <organization-uuid> --owner-id <owner-uuid>` with the actual UUIDs. Enter the temporary password at the hidden prompts. Recovery revokes the owner’s sessions and records a system audit event. Deliver the temporary password privately and have the owner change it at sign-in.
- **Migration or application failure.** Inspect the first error and current migration revision. Keep traffic paused during correction. Prefer a forward fix. If recovery from backup is necessary, restore the pre-upgrade backup to an isolated instance and reconcile writes before switching traffic. The migration deliberately disallows a downgrade that would discard session history and restore legacy tokens. Rotate the signing secret before returning a recovered legacy instance to traffic.
- **Operational follow-up.** Watch correlated 401/403/429 rates, login latency, session-table size, tenant grant-lock waits and growth of configuration audit history. Set access restrictions and retention with the salon operator. The disposable tests use synthetic identities and traffic.
