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
