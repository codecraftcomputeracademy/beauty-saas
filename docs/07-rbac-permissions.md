# Roles, Permissions & Access Matrix

## Purpose, scope, ownership

Define least-privilege roles, permission codes, tenant/branch scope and sensitive-data boundaries. **Accountable:** Security Owner with Product Owner; HR/finance/privacy approve their domains. Update when roles, endpoints, data classifications or organizational policies change. Dependencies: requirements, architecture and API contracts.

## Role baseline

| Role | Default scope | Typical access | Explicitly excluded by default |
|---|---|---|---|
| Platform Super Admin | Platform, break-glass | Tenant provisioning, operational support | Silent tenant impersonation; routine customer PII access |
| Organization Owner | All branches in tenant | Organization, subscription, users, finance overview | Cross-tenant platform actions |
| Organization Admin | Tenant | Organization and delegated branch setup | Platform billing/support controls |
| Branch Manager | Assigned branch(es) | Schedule, service ops, staff oversight, branch reports | Other branches, bank details/payroll unless granted |
| Receptionist | Assigned branch(es) | Customer lookup, booking, check-in, limited checkout | HR, compensation, role administration, bulk export |
| Cashier | Assigned branch(es) | Checkout, tender, approved refund/void | Customer clinical notes, user administration |
| Practitioner (beautician/stylist/nail artist) | Own schedule/assigned clients | Own appointments, relevant notes, service status | Other staff records, unrestricted customer export |
| Inventory Manager | Assigned branch(es) or org inventory | PO/receipt/transfer/count | Payroll/customer treatment notes |
| HR Manager | Tenant/assigned branches | Employee PII, employment, attendance/leave | Bank/financial data unless separately granted |
| Accountant | Tenant/assigned branches | Invoices, taxes, settlements, expenses, exports | Employee treatment/consultation records |
| Marketing Manager | Tenant/consented audience | Campaigns, segments and attribution | Payment credentials and unnecessary sensitive data |
| Customer | Self | Own bookings, profile, membership, consent | Other customers and internal records |

## Permission dimensions

Use distinct actions: `VIEW`, `CREATE`, `UPDATE`, `DEACTIVATE`, `APPROVE`, `EXPORT`, `REFUND`, `MANAGE_SETTINGS`, `ASSIGN_ROLE`. Add branch scope, record ownership, data classification and validity dates. Avoid a single broad role-management permission covering role definition, permission editing and assignment. Sensitive financial actions require approval/segregation-of-duty policy where practical.

### Product and inventory permissions

| Permission | Scope | Intended actions |
|---|---|---|
| `PRODUCT_VIEW` | Tenant | View product/category master data |
| `PRODUCT_CREATE` | Tenant | Create product/category records |
| `PRODUCT_SELL` | Assigned branch | Sell active retail products through POS; requires `BILLING_CREATE` for the invoice branch |
| `PRODUCT_PRICE_MANAGE` | Assigned branch | Set branch retail selling prices |
| `INVENTORY_VIEW` | Tenant or assigned branch | View stock balance and movement history |
| `INVENTORY_ADJUST` | Assigned branch | Record reasoned stock adjustments and physical count variances |
| `INVENTORY_TRANSFER` | Source and destination branches | Complete an atomic transfer between two active branches; both scopes are required |
| `SUPPLIER_VIEW` | Tenant | View supplier master records |
| `SUPPLIER_CREATE` | Tenant | Create supplier master records |
| `SUPPLIER_UPDATE` | Tenant | Edit, deactivate and reactivate supplier records |
| `PURCHASE_ORDER_VIEW` | Assigned branch | View purchase orders and receipt status |
| `PURCHASE_ORDER_CREATE` | Assigned branch | Create purchase orders for an active supplier and products |
| `PURCHASE_ORDER_UPDATE` | Assigned branch | Amend an unreceived purchase order |
| `PURCHASE_ORDER_RECEIVE` | Assigned branch | Record goods receipts and post received quantities to stock |
| `PURCHASE_ORDER_CANCEL` | Assigned branch | Cancel an unreceived purchase order |
| `SUPPLIER_RETURN_VIEW` | Assigned branch | View supplier return records |
| `SUPPLIER_RETURN_CREATE` | Assigned branch | Post supplier returns against received quantities |

## Access matrix template

```text
Permission code / resource / action:
Data classification:
Allowed roles:
Scope: platform / tenant / branch / own / assigned:
Approval or dual control:
API routes and UI actions:
Audit event and retention:
Negative tests:
Owner / review date:
```

## Policy rules

- Server is authoritative; client-side navigation is usability only.
- Deny by default. A role must explicitly receive an active permission.
- Disabled user cannot log in or make authenticated calls; retain role history per policy.
- Employee termination disables the linked login; rehire receives a new login and role grant review.
- Owner transfer and break-glass elevation are audited, time-bounded and alertable.
- Review access quarterly and on joiner/mover/leaver events; remove stale access while preserving historical grants.

## Update process

Security and domain owner review every new route and data field. Add permission mapping before release, run positive/negative tenant and branch tests, seed codes in a versioned migration, and publish a changelog. Reconcile the permission catalog with navigation and API docs.

### Branch resource permissions

| Permission | Scope | Intended actions |
|---|---|---|
| `RESOURCE_VIEW` | Assigned branch | View rooms, equipment and weekly availability |
| `RESOURCE_MANAGE` | Assigned branch | Create/update resources and replace weekly availability |
| `APPOINTMENT_VIEW` | Assigned branch | View active resources offered for appointment allocation |
| `APPOINTMENT_UPDATE` | Appointment branch | Assign/reassign service resources before completion |

Navigation visibility does not grant access. Branch resources and allocation APIs enforce these permissions server-side.

## Phase 1 access policy — 14 November 2026

The current shared evaluator checks active principals/roles/permissions, assignment validity and tenant/active-branch scope. Organization-only checks cannot consume branch grants. Only the six CUSTOMER_* actions in `SHARED_CUSTOMER_PERMISSIONS` receive the approved organization-shared customer exception. Navigation unions are not authority for protected operations. Role-contribution previews reuse the active-assignment predicate.

Assignment mutations check existing and proposed scope, deny owner/system mutation and enforce a permission ceiling. Role definition/status changes require organization-wide authority over existing/proposed permissions and protect owner access. Tenant role/grant mutations serialize through the organization row and record sensitive grant/status/permission-set changes in the existing audit table. Tenant permission registration is disabled; definitions belong to platform provisioning. The following action split applies starting at migration `3a71d4be920c`.

| Action | Effective scope and behavior |
|---|---|
| `ROLE_VIEW` | Organization scope to browse role definitions. |
| `ROLE_MANAGE` | Organization scope to manage custom role details and activation within the actor’s authority. |
| `ROLE_PERMISSION_MANAGE` | Organization scope to change a custom role’s permission set within the actor’s authority. Inactive definitions may be removed. Including them in the proposed set is denied. |
| `ROLE_ASSIGN` | Assign, replace, deactivate or reactivate delegable custom roles at the actor’s permitted scope. Role assignment alone does not authorize role composition. |
| `USER_PASSWORD_RESET` | Organization scope and current actor password required. Delegates can reset accounts strictly below their authority. Self-change and designated-owner recovery use separate workflows. |

All protected requests validate the named session and tenant host. An offboarded employee loses access on the next request. Rehire creates a new account requiring fresh grants. Routine permission seeding preserves inactive definitions. The protected system role supplies the four newly introduced actions to each designated owner. Optional retail, inventory/procurement and compensation operations also check effective configuration, including the branch override where applicable.

For false denials, compare the requested branch and action with `organization_grants`, `branch_grants` and the supported shared customer codes. Check validity dates, active branch, role and account, then capability availability. Use the response request ID for server diagnostics. [Deployment and recovery](phase-1-rollout.md) · [Verification and limitations](../project-planning/phase-1-results.md)

## Phase 5 customer lifecycle scopes

The six shared customer actions remain unchanged. CUSTOMER_MERGE is organization-only and initially isolated in PLATFORM_OWNER_CUSTOMER for the designated owner; never infer it from a branch grant or shared ALL_ACTIVE template. Customer history needs CUSTOMER_VIEW plus APPOINTMENT_VIEW/BILLING_VIEW per included branch or organization LEAD_VIEW for leads. Consent recording requires CUSTOMER_UPDATE. Lead conversion requires organization LEAD_UPDATE and the shared customer action appropriate to new creation (CUSTOMER_CREATE) or existing linkage (CUSTOMER_VIEW). Frontend action visibility mirrors these rules; the server remains authoritative.


## Phase 6 — 27 November 2026

Phase 6 reuses existing permissions; no roles or grants are seeded. Branch context carries permitted actions. Operational lookups avoid product-master/contact authority. Recovery checks the original action and both transfer branches. Supplier administration remains organization-scoped.


## Phase 7 — 27 November 2026

Employee master administration requires organization authority. EMPLOYEE_DOCUMENT_VIEW / EMPLOYEE_DOCUMENT_MANAGE replace broad profile grants on document routes. New grants go only to designated owners and are excluded from shared ALL_ACTIVE templates. Compensation retains Staff Incentives commissioning and dedicated permissions. Workforce assignments never grant user access.


## Phase 8A — 29 November 2026

MEMBERSHIP_POLICY_VIEW permits policy/history review in the assigned scope; MEMBERSHIP_POLICY_MANAGE permits organization defaults with organization authority, or explicitly delegated settings with branch authority. Policy preparation does not require sales capability commissioning. Migration/provisioning isolates these permissions to PLATFORM_OWNER_MEMBERSHIPS for designated owners; shared roles are unchanged. View/manage do not confer future sale/refund authority.

## Phase 8B plan prerequisite — 30 November 2026

MEMBERSHIP_PLAN_MANAGE requires organization-wide authority to create/publish/archive/reactivate plan definitions and read administrative lookups. MEMBERSHIP_VIEW permits organization-wide plan/history reading or branch-scoped eligible-plan reading. Branch-only management is not promoted to organization authority. Navigation evaluates this mixed read/manage rule using organizationOnlyPermissions on the existing navigation metadata.

Migration b1e80c2f7693 assigns the isolated SYSTEM role PLATFORM_OWNER_BENEFIT_PLANS only to designated owners. It does not enrich shared custom roles. Onboarding grants only when no prior assignment exists, preserving revocations, and excludes both codes from shared ALL_ACTIVE templates. Denials log scope/action/request correlation; successful changes retain actor, reason and revision evidence.

## Phase 8 customer benefit authority — 7 December 2026

MEMBERSHIP_SELL requires BILLING_CREATE at the selling branch and commissioned new sales. MEMBERSHIP_REDEEM requires BILLING_CREATE at the serving branch. MEMBERSHIP_MANAGE controls reasoned pauses/resumes at the selling branch; customer branch exceptions additionally require organization-wide authority and purchased policy permission. MEMBERSHIP_CANCEL plus BILLING_REFUND protects cancellation/payment correction at the selling branch and restoration at the original service branch.

MEMBERSHIP_VIEW or a benefit action grants minimal scoped account reads; original purchase finance is included only with BILLING_VIEW at its branch. Customer workspace navigation separately requires customer visibility. Current action/scopes are checked before durable replay. Turning off new sales does not erase paid obligations.

PLATFORM_OWNER_BENEFIT_WORKFLOWS initially grants the four new actions only to designated owners. Migration/provisioning do not enrich shared ALL_ACTIVE roles or reactivate revoked owner assignments. Assign custom receptionist/cashier/manager roles deliberately.


## Phase 9A customer access — 9 December 2026

CUSTOMER_ACCESS_MANAGE permits organization-wide customer invitation administration. CUSTOMER_ACCESS_RECOVER permits controlled recovery and disable/restore, with staff password reauthentication and reviewed account generation. Only designated owners receive the new platform role automatically; shared roles/delegates receive nothing. CUSTOMER_VIEW/UPDATE and branch-only grants do not imply recovery authority. Portal customers have no staff roles.

## Phase 9 final authorization — 11 December 2026

Customer self-service routes use permanent account/customer ownership, not staff roles. Staff/customer JWT substitution, cross-host tokens, foreign customers and another person's command receipts are rejected. Financial access is read-only and allowlisted.

APPOINTMENT_POLICY_MANAGE separately controls organization defaults and delegated branch settings. APPOINTMENT_UPDATE controls visit actions only. Existing owners receive an isolated PLATFORM_OWNER_APPOINTMENT_POLICY assignment; shared roles do not gain the permission. New-organization provisioning retains this distinction and excludes owner-only grants from ALL_ACTIVE role templates. Policy administrators also need APPOINTMENT_VIEW for the existing settings workspace. Branch-scoped policy administrators cannot change organization defaults or delegate override authority.

## Phase 10 tenant entry and commissioning — 12 December 2026

Tenant identity at staff sign-in now follows the request host, matching later authorization checks. Body or forwarded-host hints cannot choose another tenant. Existing roles, permission codes and branch authority rules are unchanged. Onboarding patch 1.1.1 preserves all prior owner security/administrator assignments and existing template role definitions; rerunning initialization cannot restore a removed permission link or recreate a revoked assignment. Explicit role administration is required for changes to existing definitions. No new permissions are added. See [Phase 10 progress](../project-planning/phase-10-progress.md).
