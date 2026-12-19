# Project Decisions, Changes, Technical Debt & Release Notes

## Purpose and ownership

Maintain a durable history of decisions and delivery state. **Accountable:** Delivery Manager; technical decision authors maintain ADRs; release manager publishes release notes. Update for each approved product decision, architectural change, migration, risk acceptance, debt item and release.

## 2026-11-02 — Group E product and stock adjustment foundation

- Added tenant product categories and retail/backbar products with tenant-unique codes/barcodes and UOM/reorder metadata.
- Added an append-only stock movement ledger, per-branch product balance projection, signed adjustments, negative-stock prevention, row-level concurrency serialization and per-tenant idempotency keys.
- Added product and inventory permissions, branch-scoped inventory navigation, product setup, stock review and adjustment UI.
- Added Alembic revision `b7c4d2e9a610`, which joins the two existing heads and creates the initial inventory schema. The user has applied this migration.
- Not in this slice: purchasing, transfer dispatch/receipt, lot/expiry tracking, valuation/COGS, service consumption, billing stock decrement or accounting reconciliation. Finance must approve costing rules before those workflows are enabled.
- Verification: reviewed the migration graph and ran a diff whitespace check; application tests/build were not run.

## 2026-11-02 — Group E atomic branch transfers

- Added `InventoryTransfer` and Alembic revision `c2f6a9d1b840` for tenant-scoped, idempotent transfer records.
- Added a one-step transfer API that requires `INVENTORY_TRANSFER` on both active branches, locks both branch balances in deterministic order, rejects insufficient source quantity, and commits paired immutable ledger movements with balance updates atomically.
- Added authorized transfer history and a Branch Transfers workspace view; transfer retries replay only when the request payload matches.
- This is an immediate transfer model; dispatch, in-transit stock, receipt, partial receipt and cancellation remain out of scope.
- Verification: source reviewed and diff whitespace check performed; application tests/build were not run.

## 2026-11-02 — Group E physical cycle counts

- Added tenant-scoped `InventoryCount` records and Alembic revision `d5e8a2c1f930`; the user has applied this and the prior transfer migration `c2f6a9d1b840`.
- Added per-product physical counts that snapshot system quantity under the balance row lock, retain zero-variance counts, and atomically update stock plus append a `COUNT_ADJUSTMENT` movement when variance exists.
- Added branch count history and a Stock Counts tab/navigation entry using existing `INVENTORY_ADJUST` for count submission and `INVENTORY_VIEW` for history.
- This is a single-product count operation, not a multi-product count session; blind counts, approvals and count freeze windows remain future policy decisions.
- Verification: migration graph and whitespace check; application tests/build were not run.

## 2026-11-02 — Group E purchasing and goods receipts

- Added tenant supplier records, branch purchase orders/lines, and goods receipt headers/lines with same-tenant and same-order constraints.
- Added supplier, purchase-order and receipt APIs with distinct tenant/branch permissions. Goods receipts support partial quantities and idempotent replay; they lock the purchase order and stock balances, update receipt/order state, and append stock ledger movements atomically.
- Added supplier/order/receipt screens to the inventory workspace and enabled the existing Suppliers and Purchase Orders navigation entries.
- Added tenant-scoped supplier edits and soft deactivation/reactivation, plus cancellation for unreceived purchase orders. Purchase orders retain a supplier-name snapshot so supplier edits preserve historical order display. Migration `f4b8c2d6a130` adds the snapshot and supplier-update/order-cancel permissions; it must be applied before deploying this slice.
- No unit costs, taxes, payment terms, supplier invoices or accounting liability are stored. Purchase order editing and stock costing remain future work.
- Added Alembic revision `e1c6b8a4d230`; the user has applied it. Application tests/build were not run.

## 2026-11-02 — Group E retail POS stock posting

- Added branch-specific retail selling prices and price management by branch.
- Extended invoice lines to snapshot retail products alongside service lines; product invoices require idempotency keys and request fingerprints.
- Retail checkout locks each branch/product balance in deterministic order, rejects insufficient stock, and commits invoice, payments, stock decrements and `RETAIL_SALE` movements in one transaction.
- Added branch-scoped `PRODUCT_SELL` and `PRODUCT_PRICE_MANAGE` permissions and connected product selection to POS.
- Retail quantities are whole units. Tax, discount, COGS, returns/refunds, service consumption and accounting posting remain out of scope.
- Added Alembic revision `a3d7f9c2b510`; the user has applied it. Python syntax and migration graph checks passed; application tests and frontend build were not run.

## 2026-11-02 — Group E low-stock alerts

- Added a branch-scoped low-stock alert endpoint for zero-stock items and items at/below a configured positive reorder level, with a suggested restock quantity.
- Added a Low Stock Alerts workspace view and enabled the corresponding navigation entry under `INVENTORY_VIEW`.
- No schema migration required. Python syntax and migration graph checks passed; application tests and frontend build were not run.

## 2026-11-02 — Group E multi-product purchase order entry

- Updated the purchase order form to support multiple distinct product lines, with per-line quantity entry and removal before submission.

## 2026-11-02 — Group E purchase order amendments

- Added branch-scoped amendment of an unreceived purchase order, including supplier, order number and full line set; orders with receipts or non-`ORDERED` status are protected from edits.
- Added `PURCHASE_ORDER_UPDATE` permission, branch selection support, and UI controls for editing eligible orders.
- Migration `9c2f6a1b7d40` registers the permission and follows `f4b8c2d6a130`; apply it before deploying this slice and grant the permission to authorized roles.

## 2026-11-02 — Group E supplier returns

- Added tenant-scoped return headers and lines linked to received purchase-order lines, branch-scoped permissions, and an inventory-workspace return flow with history.
- Return posting is idempotent, serializes against order receipts and other returns, checks previously returned quantities and current branch stock, and appends negative ledger movements in the same transaction.
- Added branch-level supplier return history with supplier/order context and linked the Supplier Returns navigation entry to its own history view.
- Migration `71b5c9d3e240` adds the return tables and `SUPPLIER_RETURN_VIEW` / `SUPPLIER_RETURN_CREATE`; apply it and grant those permissions to the relevant roles.

## 2026-11-02 — Group E multi-product count sessions

- Added a branch count session that records up to 200 distinct products under one count number and idempotency key while retaining the existing per-product count history and endpoint.
- All stock balances are locked in stable product order; session header, count snapshots, projection changes and variance movements commit atomically.
- Migration `c4a7d2e9b610` adds count session records and links new count rows to their session; apply it before deployment.
- This aligns the UI with the existing API support for multi-line orders; no schema or API migration required. Frontend tests/build were not run.

## Decision record template

```text
DEC-YYYY-NNN — Title
Date / status (proposed, accepted, superseded):
Decision owner / approvers:
Context / requirement IDs:
Decision and rationale:
Alternatives:
Impacts: customer, data, security, cost, support, roadmap:
Dependencies / migration:
Review trigger / supersedes:
```

## Technical debt register template

```text
TD-NNN — Short name
Observed condition and evidence:
Customer/business impact:
Risk/severity and likelihood:
Workaround:
Resolution approach:
Dependencies/estimate:
Owner / target release / status:
```

## Change log template

```text
Release/version and date:
Customer-visible additions/fixes:
API/database/configuration changes:
Migration and rollback notes:
Security/privacy changes:
Known limitations:
Support/customer action:
Approver and deployment environment:
```

## Update process

Delivery Manager reviews weekly and before each release. Decisions are append-only; supersede rather than erase. Link to roadmap phase, sprint, ADR, issue, test evidence and deployment ID. Risk acceptance includes compensating control and expiry date.

## Dependencies

This log is the cross-link between requirements, architecture, schema, API, test, RBAC, report definitions, sprint and release documents.

## 2026-11-02 — Salon service operations: resource allocation and branch setup

- Added branch-scoped room/resource administration under Branch Settings: create/update resources, activate/deactivate, and configure weekly availability intervals.
- Added appointment and walk-in resource selection plus reassignment. Multi-resource selections are supported for services that require more than one resource.
- Aligned walk-in creation with scheduled booking checks for branch hours, employee/resource availability, conflicts and configured service-resource requirements.
- Wired the existing walk-in queue, check-in, service delivery, branch assignment and employee schedule navigation entries to their implemented pages.
- Added `RESOURCE_VIEW` and `RESOURCE_MANAGE`; apply migration `b8c4d2a7f610` and grant the permissions to intended roles. Existing appointment permissions still govern day-to-day allocation.
- Backend Python syntax compilation and frontend TypeScript no-emit type-check passed. Frontend tests/build and runtime/UAT were not run.
- Salon operations still need end-to-end verification of service requirement setup, conflict handling under concurrent requests, checkout from completed visit, and branch-specific role grants. Supplier billing and broader procurement payables remain Phase 2 scope.

## 2026-11-02 — Appointment-to-POS checkout

- Added checkout actions for completed appointments and completed walk-ins. POS opens with the visit customer and all completed service lines; skipped service lines are omitted.
- Invoice lines retain appointment-service references and use the booked service price. The server requires every completed service line, validates the appointment/customer/branch scope, and rejects unresolved visits.
- Checkout locks the appointment and database uniqueness permits only one invoice per appointment and one billed invoice line per appointment service. Existing unlinked/manual POS bills remain supported.
- Migration `c8f3a91d2b60` adds the invoice appointment and invoice-line appointment-service links; apply it after `b8c4d2a7f610`.
- Backend Python syntax compilation and frontend TypeScript no-emit check passed. Tests, production build and runtime/UAT were not run.

## 12 November 2026 — Maturity-first Phase 0 stabilization

Adopted the owner's strict Phase 0–10 maturity sequence and marked previous feature-first release numbering historical. Implemented shared runtime/migration settings, complete model registration, audit-FK metadata alignment, safe SQL defaults, readiness and request diagnostics, isolated automated regression checks, a repeatable verification command and CI definition. Retained existing business architecture, UI behavior and uncommitted changes. No migration, seed, user/grant or tenant-data change; no commit created.

Validation: 41 safe backend tests, frontend typecheck/build, mapper/FK/source-graph checks, installed dependency check and syntax/diff checks passed. Installed DB comparison and Docker rehearsal were blocked by local access controls; those gates remain pending. Architecture estimate 55→60 and overall readiness 48→50; critical RBAC/payment/scheduling risks remain. See [the full phase record](../project-planning/phase-0-results.md) for modified files, limits and next-phase entry requirements.

## 13 November 2026 — Phase 0 verified and closed

Fresh dependency installations pass 53 backend tests and reproducible frontend builds (23 identical output files). The user-run live/disposable/restored schema checks pass at f28a1d6c9b40 with 77 supported tables and no reported differences. Retired the unused unmigrated service-resource model; preserved the active branch-specific model; aligned employment/account-link constraints and lead index with published migrations. No new migration or salon data change. Phase 1 entry review passed; central authorization consistency is the first increment. See the Phase 0 results and Phase 1 plan.

## 13 November 2026 — Phase 1 authorization and delegated access increments

Centralized active-assignment evaluation; added explicit organization/branch/shared-customer manifest scopes and accurate role contributions. The 1A host rehearsal passes 47 PostgreSQL cases and migration/restore checks. Added delegation ceilings, old/new-state checks, owner/system protections, tenant mutation locking and audit records; the expanded PostgreSQL rehearsal passes 67 cases with migration/restore/schema checks. The final safe baseline passes 67 backend tests and the frontend build. Disabled tenant activation of global permissions. Decoupled user listing from HR/role lookups, scoped account actions and menus, and preserved current pages on transient access refresh failure. No new migration or salon data/grant change. Phase 1 remains in progress; session revocation, protected password reset, dedicated administration actions, full route audit, concurrency and browser UAT are outstanding.

## 14 November 2026 — Salon Phase 1 engineering acceptance

Delivered scoped delegation, owner-safe permission separation, credential recovery, named sessions, transactional revocation and shared login budgets. User and role administration consume scoped grants. Commissioned retail, inventory/procurement and compensation operations check effective configuration. The safe suite passed 83 tests, the production frontend built, 12 browser scenarios passed and the inventory covered 210 API operations. Disposable PostgreSQL passed 97 scenarios plus the populated owner upgrade, migration and restore at revision `3a71d4be920c`. Applying that revision to the salon database and checking access with staff are deployment steps. [Delivery record](../project-planning/phase-1-results.md) · [Rollout guide](phase-1-rollout.md)

## 14 November 2026 — Phase 2 Front Desk Excellence

Retained staff and room reservations through check-in, enforced cross-branch staff conflicts, validated whole-team assignment, and serialized competing visit and queue mutations. The booking form retains customer and service details on conflict and interprets times at the selected branch. The Phase 2 engineering gate passed with 93 safe backend tests, 13 disposable PostgreSQL scenarios, nine browser journeys and a successful production build. Database head remains `3a71d4be920c`. [Delivery record and staff acceptance](../project-planning/phase-2-results.md)

## 20 November 2026 — Phase 3A financial commands in verification

Added durable command replay, uncertain-response recovery, tender-backed deposits, separate finance permissions, invoice quantity/name safeguards and collection/liability reporting. The first PostgreSQL run exposed child-before-parent invoice/deposit insertion; the parent now flushes first in the same transaction. Safe tests pass 107 cases and six synthetic browser journeys pass. Corrected PostgreSQL and populated-upgrade verification remain pending. Phase 3 refunds and daily close are not complete. [Progress](../project-planning/phase-3-progress.md)

### 2026-11-20 — Phase 3B/3C implementation
Added governed append-only invoice credits/payment returns, receipt-backed deposit refunds, full retail returns, explicit carried-balance selections, branch billing policy and daily close/reopen. Existing money operations now serialize with close and use an explicit posting timestamp. Added revision 6c93f7da214e and three isolated owner finance permissions. Updated billing history/payment screens, branch settings and sales reporting. 120 safe tests and production build pass; expanded PostgreSQL acceptance remains pending. No live database changes.

Phase 3 final engineering acceptance: 69 disposable PostgreSQL checks passed, with owner-only upgrade, historical-data preservation and backup/restore at 6c93f7da214e (84 tables, zero drift). Local suite 120 and browser journeys 10 passed. See project-planning/phase-3-results.md. Live deployment/UAT remain pending.

## 23 November 2026 — Phase 4 operational dashboard implementation
Added branch-scoped dashboard read models and canonical visit aggregates, reused Phase 3 financial definitions, and preserved context in existing appointment/billing actions. Added independent snapshot freshness/error handling, branch-race cancellation, role-specific sections and accessible mobile navigation. Safe suite: 125; production build: pass; synthetic Phase 4 browser: 12; retained Phase 3 browser: 10. No migration or live data mutation. Final workstation PostgreSQL rehearsal passed 28 checks after Docker startup. Empty migration, metadata and backup/restore passed at 6c93f7da214e with 84 tables and zero drift. Phase 4 engineering acceptance is complete; source hashes match the local acceptance record. Live rollout/UAT and load measurements remain pending. See project-planning/phase-4-results.md. No Phase 5 work started.

### 24 November 2026 — Phase 5 Customer Lifecycle acceptance

Implemented normalized/paginated customer and relationship search, versioned/audited profile and lead updates, explicit conversion, scoped customer workspace/history/rebooking, contact-specific consent and restricted retained duplicate resolution. Added migration 7da4c8eb325f and owner-only CUSTOMER_MERGE provisioning. 145 safe tests, production build and 12 dashboard browser checks pass. First database attempt passed new migration/schema, then failed on omitted is_verified in the legacy fixture; corrected. Final acceptance passed 41 PostgreSQL cases, legacy upgrade, restore and schema parity (85 tables), plus 10 customer and 10 billing browser journeys. Engineering acceptance is complete; live rollout/UAT remain pending; see project-planning/phase-5-results.md and docs/phase-5-rollout.md. No live data changes or Phase 6 work.


## Phase 6 — 27 November 2026

Phase 6 inventory/procurement hardening implemented: transfer headers, immutable/replayable effects, reviewed counts, purchase versions/closure, branch UI and receipt history. 159 safe tests, 11 inventory browser journeys, 32 PostgreSQL cases, populated upgrade, drift refusal and restore all pass. Engineering acceptance is complete. No live database changes or supplier billing expansion.


## Phase 7 — 27 November 2026

Phase 7 workforce stabilization: reviewed writes, booking-aware roster/leave changes, lifecycle/history preservation, private document authority, complete-directory search and safe loading. No payroll/attendance modules added. Database acceptance tracked in project-planning/phase-7-results.md.

Phase 7 engineering acceptance completed 29 November 2026: 178 safe tests, 32 browser journeys including regressions, 26 PostgreSQL scenarios, populated upgrade and restore passed. Schema 9fc6ea0d5471 has 86 tables and zero drift. Live salon migration is not performed.


## Phase 8A — 29 November 2026

Implemented Phase 8A organization/branch policy settings after sequential policy approval. Added immutable policy revisions, explicit override delegation/revocation, stale review protection, correlated audits, scoped permissions, provisioning and categorized settings screens. Local evidence: 207 safe tests, build and 11 browser journeys pass. Host PostgreSQL rehearsal passed: 21 scenarios, populated upgrade and restore at 87 tables with zero drift; no live schema changes. Phase 8B financial/customer workflows remain outstanding.

## 30 November 2026 — Phase 8B plan prerequisite

Implemented shared membership/package plan administration, immutable published versions, exact package row allocations, organization-only definition writes, scoped reading/navigation, archive/reactivation and correlated history. Added b1e80c2f7693, owner-only grants and repeatable onboarding. Verification: 263 safe tests; production build; 13 plan and 11 policy browser journeys; 23 real PostgreSQL cases, populated upgrade and restore, zero schema differences (89 tables).

Phase 8 remains in progress. Customer purchases, activation, redemption, original-source financial corrections, pauses and cancellation remain the next integration boundary. Salon database deployment and operator acceptance have not been claimed.

## 7 December 2026 — Phase 8 customer benefit acceptance

Integrated quoted purchases/manual renewal, original-payment activation, POS membership discounts/package coverage, account lifecycle/corrections, source restoration and branch financial projections. Reused billing command/tender/credit mechanisms and added c2f91d3087a4 with immutable contracts/events and owner-isolated grants. Corrected cancellation's reviewed revision mapping, customer benefit permission propagation and refreshed preview invalidation.

Validation: 301 safe tests; production build; 9 benefit, 13 plan, 11 policy and 20 billing/customer browser journeys; 41 PostgreSQL cases, preserved populated upgrade and restore, 91 tables with zero drift. The disposable fixture explicitly provisions missing legacy billing permission prerequisites. Readiness estimate 73→76/100 (±10); live rollout/UAT and operational/tax review remain. Phase 9 unstarted. Details: ../project-planning/phase-8-results.md.


## Phase 9A customer access — 9 December 2026

9 December 2026: Phase 9A customer invitation/authentication/recovery foundation engineering-verified: 329 safe tests, build, 12 new browser journeys, 20 customer/billing regressions, 30 PostgreSQL cases; zero-drift migration/restore at d30a2e4198b5, 94 tables. Duplicate-login autoflush and async timestamp serialization defects found by rehearsal were corrected with regressions. No live deployment; full Phase 9 remains in progress.

## Phase 9 completion — 11 December 2026

Delivered governed customer booking/reschedule/cancellation with existing allocation authority, original-price preservation, durable retry receipts and typed customer actors. Added owned receipts, branch/currency balances, deposits and benefit projections. Introduced dedicated appointment-policy administration and organization-default visibility. Corrected stale-quote feedback being cleared by refresh. 345 safe tests, production build and 113 disposable PostgreSQL cases pass; final browser evidence and source manifest are linked from ../project-planning/phase-9-results.md. The salon database remains unchanged and Phase 10 has not started.


### Phase 9 acceptance closure — 11 December 2026

The complete customer self-service release is engineering-accepted: 345 safe tests, production build, 56 browser journeys, 295 route-policy checks and 113 disposable PostgreSQL scenarios; populated upgrade and restore retain 95 tables with zero drift at e41b3f52a9c6. Added a direct Appointment Settings menu, organization-default editing within the existing settings workspace, and immediate branch reload on override revocation. Browser regressions distinguish the navigation menu from the branch action and wait for receipt content before checking its single header. No salon migration, public enablement or Phase 10 work was performed. See [final report](../project-planning/phase-9-results.md) and [rollout](phase-9-rollout.md).

## 2026-12-12 — Phase 10 portable runtime and commissioning safeguards

- Request-host-bound tenant login, explicit production API origin, schema-aware readiness, bounded database waits, stable storage and a portable launcher/preflight strengthen the existing architecture.
- Added safe structured logs and noncacheable API responses. The first disposable rehearsal fixture collision is fixed without weakening tenant uniqueness; all 130 database checks now pass.
- Corrected onboarding reruns that could restore deliberately withdrawn authority. Patch 1.1.1 preserves existing role definitions and prior owner assignments. Recovery rehearsal passed, covering database records and referenced files. Final acceptance: 391 safe tests, 140 browser journeys and 223 PostgreSQL scenario executions (including 13 repeated booking cases).
- No new schema migration, live database change, file move or production deployment. [Execution plan](../project-planning/phase-10-execution-plan.md), [progress](../project-planning/phase-10-progress.md), [operations](phase-10-operations.md).
