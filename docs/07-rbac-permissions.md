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
