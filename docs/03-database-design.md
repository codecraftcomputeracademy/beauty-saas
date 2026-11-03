# Database Models, ERD, Relationships & Standards

## Purpose and scope

Define normalized domain entities, key relationships, invariants, history, indexes, migration and retention standards. This document describes the target model; the live database schema must be verified independently before any migration or cleanup.

## Target relationship outline

```text
Organization ──< Branch
Organization ──< User ──< RoleAssignment >── Role ──< Permission
Organization ──< Employee ──< EmploymentPeriod
Employee ──< EmployeeAccountLink >── User
Organization ──< Customer ──< ContactPoint / Consent / Form / VisitTimeline
Lead ──(conversion link)── Customer
Appointment ──< AppointmentService ──< StaffAssignment / ResourceAssignment
Checkout ──> Invoice ──< InvoiceLine / TaxLine / Discount / Payment / Refund
Product ──< StockLedgerEntry ──< PurchaseOrder / GoodsReceipt / Transfer / Count
MembershipAccount ──< MembershipLedgerEntry; PackageAccount ──< RedemptionLedgerEntry
```

The inventory slice uses tenant-owned `ProductCategory` and `Product`, branch-specific `BranchProductPrice`, append-only `InventoryMovement`, and `BranchProductBalance` as a transactional quantity projection. `InventoryTransfer` records one completed cross-branch movement; each transfer writes one outbound and one inbound movement in the same transaction. `InventoryCountSession` groups per-product `InventoryCount` snapshots under a branch, count number and idempotency key; nonzero variances update balances and post ledger movements atomically. Procurement uses tenant-scoped `Supplier`, branch-scoped `PurchaseOrder` and lines, `GoodsReceipt` with receipt lines, and `SupplierReturn` with return lines linked to the original purchase order lines. Receiving and supplier returns update branch balances and append stock movements atomically. Retail checkout stores product ID and name/price snapshots on invoice lines and decrements stock in the same transaction as invoice/payment posting. Unit costs, tax, lot/expiry and inventory valuation remain unimplemented.

## Data standards

- Tenant-owned rows include `organization_id`; branch-owned rows include both `branch_id` and `organization_id`.
- Add composite uniqueness `(id, organization_id)` and composite FKs for tenant-owned relationships. Never rely on an unscoped FK for cross-tenant safety.
- Use UUID primary keys; human codes are separate tenant-scoped unique business keys.
- Store money as `NUMERIC(p,s)`, with ISO currency code and explicit rounding policy. Store source price/tax snapshots on completed transactions.
- Use UTC `timestamptz`; date-only business concepts stay `DATE`; branch timezone is required for business-day grouping.
- Add `created_at`, `updated_at`, actor and reason where appropriate. Audit/security/financial/stock events are append-only.
- Prefer status/deactivation and effective dates over hard deletion. Correct completed financial or stock events through reversal entries.
- Normalize customer contact channels and consent. Do not use employee email or contact email as login identity without an approved policy.

## Required invariants

1. No relationship may cross organizations; branch-linked rows must reference a branch in that organization.
2. A person may have one current employee employment period; one current employee account link; a terminated employee account cannot be reactivated as the new rehire identity.
3. An appointment cannot overlap an active staff/resource commitment. Enforce concurrency safety in the DB/transaction, not only a preflight availability query.
4. Invoice totals equal line/tax/discount policy; payment sum cannot exceed collectible amount unless explicit credit policy allows it; refunds cannot exceed captured tender.
5. Inventory on-hand is derived from ledger movements; membership/package balances are derived from sale and redemption entries.
6. Financial/stock identifiers are idempotent across retries and integration callbacks.
7. Inventory movements are append-only; branch on-hand cannot become negative, and each idempotency key can post at most one adjustment per organization.

## Migration procedure

Every migration needs: owner, preflight query, backup/restore checkpoint, estimated locks/duration, tenant impact, forward plan, rollback/compensation plan, validation queries, application compatibility window and production approval. Test against a restored staging backup with representative scale. Record actual Alembic head and verify physical schema; never mark a failed migration as complete by stamping. Destructive data cleanup is a separately scoped, reviewed operation.

## Content template for a model

```text
Entity and domain owner:
Business purpose:
Fields / types / nullability:
Tenant and branch keys:
Relationships / FK constraints:
Unique/check/exclusion constraints:
Indexes and expected query patterns:
PII / financial classification:
Lifecycle, retention and deletion:
Audit requirements:
Migration/backfill strategy:
```

## Ownership and updates

**Accountable:** Data architect / backend lead. Engineering proposes schema changes; data/privacy and product owners approve lifecycle and retention. Update for every model/API contract change, migration or reporting definition. Review migrations in code review and release readiness.

## Dependencies

Depends on approved business rules, architecture, retention/privacy requirements and API contracts. Feeds ORM models, migrations, fixtures, reporting and data export.

## Appointment invoice constraints

Invoices may carry one nullable `appointment_id` within the same organization. A unique organization/appointment constraint limits a visit to one invoice. Invoice lines may carry a nullable `appointment_service_id`; a unique organization/service-line constraint prevents rebilling the same completed service. Composite foreign keys preserve tenant ownership. Historical invoices remain valid with both references null.

Migration `c8f3a91d2b60` adds these nullable links and constraints; it follows `b8c4d2a7f610`.
