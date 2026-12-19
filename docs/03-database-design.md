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

## Phase 0 metadata reconciliation — 12 November 2026

The standalone model registry includes Lead and all 77 supported domain tables; mapper/FK resolution is tested in a fresh process. The 13 November host review showed that the initial 78-table inventory included an unused, unmigrated `ServiceResourceRequirement` model. It was retired: scheduling uses the existing migrated `BranchServiceResourceRequirement`, preserving branch ownership of physical resources. No new resource table is introduced.

ConfigurationAuditEvent metadata includes `fk_config_audit_branch_org`, already defined by migration `e4b82d6f1a30`. Employment deletion restrictions/checks, employee-user-link actor/tenant FK and the customer lead status index now match their published migrations. No salon DDL/data change is required. The host report verified installed head `f28a1d6c9b40`, full migration replay and synthetic backup/restore; final live/migrated/restored comparisons all pass with no reported differences, recorded in [Phase 0 results](../project-planning/phase-0-results.md). Commands and verification limits are in the [runbook](phase-0-runbook.md).

## Phase 1 security persistence

Revision `3a71d4be920c` follows `f28a1d6c9b40`. The `user_sessions` table stores each session UUID, tenant, account and expiry with a same-tenant composite foreign key. The `login_attempt_buckets` table stores a keyed digest, count and expiry per window. Both tables index expiry. Credential, status or forced-change updates on a user delete that account’s sessions in the same transaction. An organization-scoped unique index on `lower(username)` aligns authentication and identity uniqueness. Existing conflicting names stop the upgrade. The protected owner role and four action definitions are inserted during the migration. Operational commands and recovery are in the [rollout guide](phase-1-rollout.md).

### Phase 3B financial controls (6c93f7da214e)
Invoice credits and payment returns are separate append-only records with composite tenant/invoice/payment foreign keys. Invoice credited_amount/credited_tax_amount and net paid_amount are projections; original issue totals and payment receipts remain available. Deposit refunds reference their originating receipt. Branch billing policies are keyed by organization and branch. Daily closes retain immutable reconciliation snapshots and versioned reopen/reclose history; a partial unique index permits one active close per branch/day. Money commands and closing serialize with branch-scoped PostgreSQL advisory locks. Currency and time zone are fixed after financial activity.

## Phase 5 identity and evidence (7da4c8eb325f)

customers.merged_into_customer_id is a same-tenant self FK with inactive/non-self checks. Merges retain source history and cannot create chains; sources with visits, queue entries, invoices, deposits, relationships or aliases are refused. Guards serialize references through customer row locks and reject new references to merged identities. customer_leads.customer_id now has a tenant-composite FK; incompatible legacy links block migration for manual review.

customer_consent_events stores customer/contact/purpose/channel, explicit decision, evidence, actor, timestamp and increasing revision. All references are tenant-composite; unique scope/revision and PostgreSQL append-only triggers protect history. Contact changes append DENIED for previous GRANTED decisions; no permissions are copied to another contact/person. No financial schema/value changes.


## Phase 6 — 27 November 2026

Phase 6 revision 8eb5d9fc4360 adds inventory_commands, stock revision, ledger scope index, purchase close_reason/CLOSED and evidence/revision triggers. Schema target: 86 tables. Preflight refuses ledger/projection drift; no invented opening history. See phase-6-rollout.md.


## Phase 7 — 27 November 2026

Migration 9fc6ea0d5471 retains 86 tables. Branch/service date checks and current-assignment uniqueness preserve dated service history. Two document permissions and an isolated owner role avoid enriching shared roles. No employee history is backfilled/deleted; malformed assignment preflight fails. See phase-7-rollout.md.


## Phase 8A — 29 November 2026

Revision a0d7fb1e6582 adds membership_policy_versions (expected total 87 tables), composite tenant/branch/actor scope, unique scoped revision, JSON object checks, a latest-version index and append-only trigger. No existing financial/customer/workforce data is rewritten. Actual migration/schema/restore verification passed at 87 tables with zero differences.

## Phase 8B plan prerequisite — 30 November 2026

Revision b1e80c2f7693 adds benefit_plans and benefit_plan_versions (89 registered tables). Plan code/kind/tenant/creator identity is retained. Published JSON definitions include price, currency, validity, eligible branches, all-service membership percentage or package service quantities and allocated row values. Composite plan/actor foreign keys enforce tenant ownership; organization/code and plan/revision are unique. PostgreSQL triggers reject version rewriting, plan deletion and identity changes. Safe application edits advance the reviewed master revision.

The disposable host rehearsal passed empty/populated upgrades, 23 API scenarios and restore with zero schema differences. No benefit account or financial journal is created in this increment; no existing invoice, payment, policy or customer record is rewritten.

## Phase 8 purchased benefits — c2f91d3087a4

benefit_accounts retains the customer, selling branch, currency, original invoice and immutable plan/policy snapshot, one-time activation date and reviewed revision. benefit_events is an append-only quantity/value/lifecycle journal with original invoice/line and correction source references. Composite FKs enforce tenant ownership; unique references prevent duplicate grants, activations, consumption and restoration. Database triggers protect original terms/benefit-linked invoice amounts and reconcile benefit invoice lines to their contract/events at commit.

invoices.prepaid_amount and invoice_lines plan/account references, prepaid_amount and benefit_discount_amount distinguish prepaid coverage from discounts and new collections. Existing financial history is preserved. New migration adds two tables (91 registered total) and four owner-only initial workflow grants. Empty/populated upgrade and restore passed on disposable PostgreSQL; the agent did not migrate the salon database.


## Phase 9A customer access — 9 December 2026

Revision d30a2e4198b5 adds customer_portal_accounts, customer_portal_sessions and customer_portal_challenges (94 tables total). Composite tenant keys, immutable identity/proof evidence, typed audit actors and customer-deactivation revocation protect access. Existing customers are not auto-provisioned. See phase-9-rollout.md for migration/rollback.

## Phase 9 completion — 11 December 2026

Revision e41b3f52a9c6 follows d30a2e4198b5 and brings the registered schema to 95 tables. customer_portal_commands has account/tenant/appointment foreign keys, a unique account operation key, intent hash and immutable original result. appointment_events gains a nullable customer account actor, a staff/customer exclusivity check and ownership/evidence protection. Existing events retain staff attribution. An isolated owner role receives APPOINTMENT_POLICY_MANAGE; no shared delegate is enriched. Disposable empty/populated upgrade and restore passed with zero differences. No live salon migration was performed.
