# Organization onboarding and provisioning

This folder contains the repeatable data-provisioning workflow for a newly commissioned Beauty+ organization. It is deliberately separate from Alembic schema migrations: migrations change the database structure; onboarding scripts populate system catalogues and tenant defaults after the organization, its owner account, and at least one branch have been created.

## Folder layout

```text
organization-onboarding/
  README.md
  config/
    organization-defaults.json
    environments/
      development.json
      staging.json
      production.json
  initial-scripts/
    manifest.json
    run_onboarding.py
    provision_organization_defaults.py
```

- `config/organization-defaults.json` is the reviewed source for new-organization Service Audience records, capability states, appointment defaults, and starter role templates. It contains no secrets.
- `config/environments/<environment>.json` contains non-secret commissioning overrides for that environment, such as optional capabilities enabled by default. Database credentials remain in deployment secret management and the repository-root `.env`.
- `initial-scripts/manifest.json` declares the ordered, versioned provisioning steps. Add new steps here; do not renumber or silently change the behavior of a released step. Add a new versioned step for behavior changes.
- `initial-scripts/run_onboarding.py` validates inputs, prints the plan, and runs manifest steps in order. It calls the existing global permission and capability seed modules, then the tenant-specific provisioner.
- `initial-scripts/provision_organization_defaults.py` seeds role definitions and permissions, role assignment for the recorded organization owner, capability states, and organization appointment settings.

## Prerequisites

1. Python dependencies from `backend/requirements.txt` are installed in the active environment.
2. PostgreSQL is available and the repository-root `.env` contains valid `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and authentication settings. The existing backend configuration reads this file; do not put database credentials in this folder or pass them on the command line.
3. The target environment is backed up and the database is reachable.
4. The target organization, active owner user, and at least one branch already exist. The organization must reference its owner through `organizations.administrator_user_id`.
5. Apply all database migrations first, from `backend/`:

   ```powershell
   alembic upgrade head
   ```

6. Run provisioning from `backend/` so Python resolves the application package and environment consistently.

## Execution order

The runner uses `manifest.json` order. The current order is:

1. **`001-global-permissions` v1.0.0** — invokes `scripts.seeds.seed_permissions`. Creates missing permission definitions and refreshes the canonical metadata for existing system permission codes. This is global, not organization-scoped.
2. **`002-global-capabilities` v1.0.0** — invokes `scripts.seeds.seed_capabilities`. Creates/refreshes the system capability catalogue and dependency definitions. It does not change existing organization capability choices.
3. **`003-organization-defaults` v1.1.1** — creates missing service audience master rows (**Men**, **Women**, **Unisex**), starter role records and role-permission links, assigns the protected Organization Administrator role to the active organization owner only when no prior assignment exists, creates missing organization capability records, and creates the organization-level appointment settings record.

The schema migration also provisions the three audience values for organizations that already exist and assigns their existing services to **Unisex**. The onboarding script supplies these values for organizations commissioned after the migration.

Global seeds are intentionally run before tenant data so all referenced permissions and capabilities exist. Each existing global seed and the tenant provisioner are safe to re-run. The tenant provisioner preserves existing settings and capability choices, never reactivates a manually inactive role assignment, and initializes permission links only for newly created template roles. Existing role definitions, including deliberately removed permission links, are preserved.

### Preview and run

From the `backend/` directory:

```powershell
python ..\organization-onboarding\initial-scripts\run_onboarding.py --organization-id <ORG_UUID> --environment development --plan-only
python ..\organization-onboarding\initial-scripts\run_onboarding.py --organization-id <ORG_UUID> --environment development
```

Supported environment labels are `development`, `staging`, and `production`. The label selects the matching non-secret profile under `config/environments/`; it does not select credentials. The database connection always comes from the application environment configuration. Explicit command-line capability flags are combined with the profile values.

For a deliberate optional module enablement during commissioning, provide one or more explicit capability keys:

```powershell
python ..\organization-onboarding\initial-scripts\run_onboarding.py --organization-id <ORG_UUID> --environment production --enable-optional-capability RETAIL_PRODUCTS
```

Only active optional capability definitions can be enabled this way. Core capabilities use the defaults file and are enabled by default. An omitted optional capability is provisioned disabled. Existing capability rows are preserved on rerun, including explicit owner choices.

### Configuration parameters

Edit `config/organization-defaults.json` through review before changing the defaults for newly commissioned organizations:

- `capability_defaults`: initial state for `CORE` and `OPTIONAL` capability classifications.
- `service_audiences`: the initial organization-owned audience master (**Men**, **Women**, **Unisex**). Existing services are backfilled to **Unisex** by the migration.
- `appointment_settings`: organization-level booking, walk-in, assignment, and cancellation behavior.
- `role_templates`: starter roles and the permission codes granted by each role. `ORGANIZATION_ADMINISTRATOR` is protected and receives active template permissions excluding the four owner security actions; the organization owner is the only account automatically assigned that role. Other templates are organization-owned custom roles and are not automatically assigned to employees.

Use UUIDs for `--organization-id`. Do not accept tenant IDs or schema names from untrusted input. Never commit secrets or organization-specific customer data into the defaults file.

## Idempotency and versioning rules

- Each script has an immutable manifest `id` and semantic `version`. Released steps must not be repurposed. Add `004_...` for the next independent onboarding step and list it after its dependencies. A documented patch release may correct an implementation defect without adding new defaults or reviving withdrawn authority.
- Use stable business keys (`permission.code`, `role.organization_id + role.code`, `capability_id + organization_id`, and settings `scope_key`) rather than generating a new row on every run.
- Prefer insert-if-missing and additive updates. Never overwrite tenant-customized settings, delete role-permission links, hard-delete historical records, or reactivate a deactivated account/assignment during routine provisioning.
- A step must validate prerequisites, run in a transaction where possible, and report its organization ID, step ID/version, counts, and errors without printing secrets.
- Structural changes belong in Alembic migrations. A provisioning step may use a new table only after the corresponding migration has been applied.

## Rollback and recovery

Provisioning is additive and there is no blanket destructive rollback command. This avoids removing tenant data or permission history that may already be in use.

1. If a run fails, stop and retain the full console output. Rerun the same command after correcting the cause; completed steps are idempotent.
2. If defaults were incorrect, review the tenant's role assignments, role permissions, capability choices, and appointment settings first. Correct them through the application or a reviewed, organization-scoped repair script. Do not delete all rows for an organization as a rollback.
3. If an unrecoverable data change must be reversed, restore the pre-provisioning database backup or point-in-time snapshot using the environment's standard DBA procedure. Global catalogue seed changes may affect other organizations, so assess them separately.
4. To retire a starter role, deactivate it through the application after reassigning users. Keep its assignments and audit history. Do not downgrade Alembic migrations as a data rollback.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `Organization not found` | Verify the UUID and that organization creation completed in the selected database. |
| Owner missing/inactive | Verify `administrator_user_id` points to an active user in the same organization. Provisioning intentionally stops rather than guessing an owner. |
| Branch prerequisite error | Create/activate the initial branch before onboarding; the current platform commissioning flow requires one. |
| Permission/capability foreign-key failure | Run `alembic upgrade head`, then rerun the global catalogue steps or the full idempotent runner. |
| Connection refused/authentication error | Check PostgreSQL availability and the repository-root `.env`; never paste credentials into logs or chat. |
| A role exists but lacks a newly added permission | Confirm the permission is active and that the role template includes its code. Review the existing organization role through permission administration; reruns intentionally preserve its current definition. |
| Optional feature is unavailable | Confirm the capability exists, is active, and was enabled for this organization. Check capability dependencies and any application authorization separately. |

## Extending the framework

Add future master data, templates, and preferences as small, versioned scripts under `initial-scripts/`, register them in `manifest.json`, and document prerequisites and recovery behavior here. Put only non-secret defaults in `config/`; use deployment secret management for credentials. Environment-specific profile files can be added when defaults genuinely differ by environment. Database schema migrations remain in `backend/app/migrations/versions` and must precede any provisioning step that relies on them.

### Permission registry ownership (Phase 1 hardening)

Permission definitions are platform-managed assets. Tenant administrators cannot create or reactivate global definitions through `/configuration/permissions/register`; that endpoint returns 410. Run the documented global permission seed through the operator-controlled commissioning workflow, then provision tenant defaults. Role assignment/composition through the application now enforces the actor's permission ceiling and scope and protects owner/system assignments. Do not bypass those checks by granting ROLE_ASSIGN broadly to resolve a lookup problem. At revision `3a71d4be920c`, commissioning grants the designated owner the protected system role `PLATFORM_OWNER_SECURITY`. It supplies `ROLE_VIEW`, `ROLE_MANAGE`, `ROLE_PERMISSION_MANAGE` and `USER_PASSWORD_RESET`. The standard `ALL_ACTIVE` template excludes these four actions. Rerunning the permission seed refreshes display metadata and preserves inactive definitions. Administrators explicitly assign narrower custom roles after reviewing their scope. Existing installations use the [Phase 1 rollout guide](../docs/phase-1-rollout.md).

### Finance permission registry (Phase 3)

Migration 5b82e6cf103d supplies the isolated PLATFORM_OWNER_FINANCE role with BILLING_PRICE_OVERRIDE, BILLING_DISCOUNT, BILLING_TAX_OVERRIDE and BILLING_DEPOSIT_CORRECT. New-organization commissioning assigns it only to the designated owner. The ALL_ACTIVE template excludes these powers; an existing finance assignment, including a revoked one, is preserved on rerun. Existing installations use the [Phase 3 rollout preparation](../docs/phase-3-rollout.md) and review grants in the application. Provisioning remains an initialization workflow, not an automatic repair of revoked tenant permissions.

Revision 6c93f7da214e adds BILLING_REFUND, BILLING_CLOSE and BILLING_POLICY_MANAGE to the same isolated owner finance role. All seven finance actions are excluded from shared ALL_ACTIVE templates. Branch billing defaults are zero tax with credit sales enabled until an authorized manager changes Branch Settings; rerunning commissioning does not overwrite branch policies.

### Customer identity controls (Phase 5)

Revision 7da4c8eb325f adds CUSTOMER_MERGE and the protected PLATFORM_OWNER_CUSTOMER role. Commissioning assigns it only to the designated organization owner, excludes it from shared ALL_ACTIVE templates and preserves any prior assignment (including a revocation) on rerun. The migration and provisioning do not merge customers or invent consent. Apply the schema migration before provisioning; see [Phase 5 rollout](../docs/phase-5-rollout.md).


## Phase 7 — 27 November 2026

Migrate through 9fc6ea0d5471 before provisioning. The workforce owner role grants EMPLOYEE_DOCUMENT_VIEW and EMPLOYEE_DOCUMENT_MANAGE to the designated owner only; shared ALL_ACTIVE templates exclude them. HR delegation is explicit.


## Phase 8A — 29 November 2026

Migrate through a0d7fb1e6582 before provisioning. PLATFORM_OWNER_MEMBERSHIPS grants MEMBERSHIP_POLICY_VIEW and MEMBERSHIP_POLICY_MANAGE to the designated owner only. Shared ALL_ACTIVE templates exclude these powers, and any prior owner assignment—including a revocation—is retained. No policy approval or customer benefit is fabricated. Organization Settings is the policy authority; branches may override only explicitly permitted fields.

### Phase 8 plan administration
Apply migrations through b1e80c2f7693 before running the current provisioner. The designated owner receives PLATFORM_OWNER_BENEFIT_PLANS only when no assignment already exists; inactive/revoked assignments are preserved. MEMBERSHIP_VIEW and MEMBERSHIP_PLAN_MANAGE are excluded from shared ALL_ACTIVE role templates. New organizations receive no fabricated plan, policy approval or customer entitlement; administrators prepare and publish their own terms.

### Phase 8 customer benefit workflows — 7 December 2026

Apply the reviewed migration chain through c2f91d3087a4 before this version of the provisioner. PLATFORM_OWNER_BENEFIT_WORKFLOWS grants MEMBERSHIP_SELL, MEMBERSHIP_REDEEM, MEMBERSHIP_MANAGE and MEMBERSHIP_CANCEL only to the designated owner when no assignment already exists; prior inactive/revoked assignments remain retained. Shared ALL_ACTIVE templates exclude these actions.

Provisioning invents no customer purchase, activation, entitlement, payment or approved policy. Before commissioning new sales, administrators explicitly save organization policies/branch override authority, publish eligible plans, assign operator permissions and enable Memberships & Packages for the intended scope. Existing paid benefits remain serviceable if new sales are subsequently disabled. Follow ../docs/phase-8-rollout.md; this documentation does not indicate that the live salon has been migrated.

## Phase 9 customer self-service defaults

Use schema head e41b3f52a9c6 or later. Provisioning assigns the designated owner the isolated PLATFORM_OWNER_CUSTOMER_ACCESS and PLATFORM_OWNER_APPOINTMENT_POLICY roles. Their permissions are excluded from shared ALL_ACTIVE templates. Existing customer records are not automatically invited, and new online booking stays off until branch hours, resources, staffing and policies are reviewed. See ../docs/phase-9-rollout.md for invitation, recovery, public-host configuration and controlled enablement.

## Phase 10 commissioning correction — 12 December 2026

Provisioner patch **1.1.1** corrects the existing rerun contract. It creates template permission links only with a new role. Existing roles are not expanded when the global catalogue or template changes. A prior organization-administrator or owner-security assignment, including an inactive/revoked one, prevents creation of a replacement assignment. This is a safety correction, not a new provisioning step or a migration of existing tenant choices. Missing permissions must be reviewed through the application; provisioning is not access repair.

The disposable `scripts/verify_phase10_recovery.py` rehearsal checks concurrent reruns, withdrawn role permissions, revoked owner assignments, inactive definitions, retained tenant settings and isolation from another tenant. Never run diagnostic fixtures against the salon database. See [Phase 10 progress](../project-planning/phase-10-progress.md) for acceptance status.
