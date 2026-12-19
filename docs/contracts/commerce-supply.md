# Group E — Commerce & Supply Contract

**Status:** Proposed baseline; reconcile schemas and generated OpenAPI before freezing.  
**Owner:** Commerce Product/Backend Lead. **Approvers:** Finance/Accounting SME, Product Owner, Principal Architect, QA.  
**Scope:** service checkout, retail product checkout, invoices, payment recording, refund/tender rules, memberships/packages and inventory/procurement ledgers. Current slices cover service and retail billing, product/adjustment stock foundations, atomic branch transfers, audited cycle counts and basic purchasing/receiving; valuation and memberships remain future work. Phase 3 governs implemented tax, credits/refunds and daily closing; Phase 6 stabilizes stock/procurement.

## Current product and stock foundation

The first inventory slice covers tenant product categories/products and branch stock adjustment history:

| Operation | Route | Contract behavior |
|---|---|---|
| List/create product categories | `GET/POST /inventory/categories` | Tenant-scoped category codes; active categories may be assigned to products. |
| List/create products | `GET/POST /inventory/products` | Tenant-scoped retail/backbar master data, UOM, barcode and reorder level. |
| List/set branch retail prices | `GET /inventory/branch-prices?branch_id=...`, `PUT /inventory/branch-prices/{product_id}?branch_id=...` | Branch-scoped price snapshot source; only active retail products can be priced. |
| List branch options | `GET /inventory/branches` | Return only active branches where the user has an applicable inventory view, adjustment, transfer, pricing or purchase-order scope. |
| List low-stock alerts | `GET /inventory/alerts/low-stock?branch_id=...` | Return zero-stock products or products at/below a configured positive reorder level for a branch the user may view. |
| Read branch on-hand | `GET /inventory/stock?branch_id=...` | Read balance projection for an authorized active branch. |
| Read movement history | `GET /inventory/stock/movements?branch_id=...` | Return immutable movement records, bounded to the latest 500. |
| Adjust stock | `POST /inventory/stock/adjustments` | Append a reasoned signed movement using required idempotency key; reject negative resulting stock. |
| List count history | `GET /inventory/stock/counts?branch_id=...` | Return the latest physical counts for an authorized branch, including system/count quantities and variance. |
| Record physical count | `POST /inventory/stock/counts` | Capture system quantity under row lock, record counted quantity and variance; post a `COUNT_ADJUSTMENT` movement only when variance is nonzero. |
| Record multi-product count session | `POST /inventory/stock/count-sessions` | Atomically record up to 200 distinct products under one count number and idempotency key; lock balances in product order and post variance movements with the count records. |
| List/create suppliers | `GET/POST /inventory/suppliers` | Tenant-scoped supplier master; supplier codes are unique within the organization. |
| List/create purchase orders | `GET/POST /inventory/purchase-orders` | Branch-scoped order header and product quantities; no cost or tax is captured in this slice. |
| Receive goods | `POST /inventory/purchase-orders/{id}/receipts` | Idempotent partial receipt; locks order and branch balances, updates received quantities, posts receipt lines and stock movements atomically. |
| List supplier returns | `GET /inventory/purchase-orders/{id}/returns` | Return history for an authorized order branch. |
| List branch supplier returns | `GET /inventory/supplier-returns?branch_id=...` | Bounded branch-level history with supplier, purchase order, reason and returned line details. |
| Post supplier return | `POST /inventory/purchase-orders/{id}/returns` | Idempotently return received quantities; locks order and stock, rejects returns exceeding net received quantities or current on-hand stock, and appends negative stock movements atomically. |
| Load POS context | `GET /billing/context` | Includes branch retail products, prices and on-hand quantities only where the user has `PRODUCT_SELL`. |
| Create service/retail invoice | `POST /billing/invoices` | Optional service lines plus retail product lines. Product sales require an idempotency key and `PRODUCT_SELL`; invoice, payments, stock decrement and `RETAIL_SALE` movements commit atomically. |
| List branch transfers | `GET /inventory/transfers?branch_id=...` | Return completed transfers touching an authorized branch, bounded to 500. |
| Transfer stock | `POST /inventory/transfers` | Move one product between two active, authorized branches atomically; append paired outbound/inbound movements and reject insufficient source stock. |

`InventoryMovement` is the history source; `BranchProductBalance` is a transactionally maintained projection. On-hand quantity must equal the sum of ledger deltas. Stock rows are locked per tenant/branch/product, adjustments cannot make stock negative, and idempotency keys are unique per tenant. Opening counts are positive adjustments with an explicit opening-count reason.

Transfers complete immediately in one database transaction: there is no in-transit stock, dispatch/receipt workflow, partial receipt or cancellation. A retry with the same tenant idempotency key returns the original transfer only when the request payload matches. Both branches must grant `INVENTORY_TRANSFER`; history reads require `INVENTORY_VIEW` on the selected branch.

Physical counts can be submitted individually or grouped into one multi-product session per branch. A session has a unique tenant count number and idempotency key; the system quantity for each distinct product is read while balances are locked in stable product order, so counts serialize with adjustments and transfers without deadlocks from different product ordering. Session header, per-product count records, updated projections and nonzero variance movements commit atomically. Count submission requires `INVENTORY_ADJUST`, while history requires `INVENTORY_VIEW`.

Purchase orders are created as `ORDERED`, then move to `PARTIALLY_RECEIVED` or `RECEIVED` as receipts are posted. An authorized user may amend or cancel only an `ORDERED` order with no received quantities; cancellation, amendment and receipt posting serialize on the order row. An amendment may update the supplier, order number and complete line set. Supplier edits and deactivation are tenant-scoped, and deactivated suppliers cannot be selected for new orders. Each order stores the supplier name as it was at creation or latest amendment so subsequent supplier edits do not rewrite its historical display. Receipts may cover selected order lines and partial quantities but cannot exceed ordered quantities. Supplier returns are recorded against received order lines, cannot exceed the net quantity received or current branch stock, and reduce stock while appending ledger movements in the same transaction. Return numbers and idempotency keys are unique per tenant. Receipt posting increases branch on-hand and appends ledger movements in the same transaction as receipt/order-line updates. This initial procurement slice does not capture supplier pricing, tax, payment terms, invoices, or accounting liabilities; it is a quantity receiving record only.

Retail products require a branch-specific selling price. POS invoices snapshot the selected price, quantity, and product name. Stock is locked in product-id order and cannot go below zero. Invoice request fingerprints make idempotent retries return the original invoice and reject reuse with a different payload. The cashier must have both `BILLING_CREATE` and `PRODUCT_SELL` scoped to that branch. Whole-number unit quantities are supported; fractional retail units are deferred.

Transfer dispatch/receipt, lots/expiry, unit conversion, valuation/COGS and service consumption remain deferred. Multi-product count sessions, discounts, post-discount tax, credits/refunds and stock reconciliation are implemented in existing workflows. Jurisdiction-specific production tax policy and finance sign-off remain separate gates.

## Service billing ownership

- Group E owns invoice, invoice-line and payment records, monetary totals, tender history and billing permissions.
- Group D owns appointment/service-delivery state and branch-service selection. Billing consumes completed service/price snapshots when that integration is enabled; it does not update appointment state.
- Group C owns customer identity/contact. Billing may reference a tenant-scoped customer; historical invoices remain available if the customer is later inactive.
- Group B owns branch services and their configured prices; invoices copy the price and service name at sale time so later catalog changes cannot rewrite the transaction.
- Finance/reporting consumers derive paid/balance values from immutable invoice/payment records and approved reversals, not from UI totals.

## Current service billing API

| Operation | Route | Contract behavior |
|---|---|---|
| Load POS context | `GET /billing/context` | Return only branches allowed for `BILLING_CREATE`, with active branch services and branch currency. |
| List invoices | `GET /billing/invoices` | Return records only for branches the user may view, bounded by a maximum result count. |
| Create invoice | `POST /billing/invoices` | Validate branch/customer/service scope; snapshot service name, price, quantity and currency; create invoice, lines and initial payments atomically. |
| Record balance payment | `POST /billing/invoices/{invoice_id}/payments` | Lock invoice, reject overpayment, append payment and update paid/status totals atomically. |

Methods: CASH, CARD, UPI, BANK_TRANSFER, OTHER. Invoice amount fields use fixed precision and the backend is authoritative for totals. UI-displayed totals are estimates until saved.

## Tender and money rules

- A single invoice may be paid with multiple tender lines. Each line records amount, method, optional reference, actor and received timestamp. Sum of payment lines cannot exceed total due.
- Unpaid balances are allowed and remain collectible through a separate payment operation.
- Repeated payment submission must not exceed invoice balance; invoice-row locking serializes concurrent collections. Provider capture/refund flows require durable idempotency keys before any external provider is enabled.
- Invoice and payment history is append-only. Refunds, voids, discounts, tax and cash drawer close are separate reviewed capabilities; do not mutate prior payments or imply these policies are already implemented.
- Current service invoices exclude taxes and discounts. They must not be used for tax-compliant production checkout until the launch jurisdiction, tax configuration, rounding policy, receipt requirements and finance sign-off are implemented.

## Group D handoff and Group F consumption

When appointment integration is activated, accept only the approved completed appointment/service-line identifiers and source snapshots. Enforce that a service line is billed at most once under the chosen partial/split policy. Persist source references on the invoice line.

Group F may read invoices and payments for sales/settlement metrics. KPI definitions must distinguish gross sales, collected cash, refunds, balance due, tax and discounts. Do not treat invoice creation as payment capture.

## Release acceptance

- Split tender records sum to no more than invoice total; partial payments and outstanding balances reconcile.
- Concurrent payment requests cannot overpay an invoice.
- Branch/tenant access is enforced on POS context, invoice reads, invoice creation and collection.
- Invoice lines preserve service description and price snapshots after catalog edits.
- Payment method, amount, reference, actor and timestamp are retained for audit/reconciliation.
- Tax, discount, refund, provider capture, inventory, membership and appointment integration remain disabled or explicitly out of scope until their own policies and gates are approved.

## Phase 6 contract update — 27 November 2026
This section supersedes earlier count/closure/retry descriptions. Counts require an expected revision for each reviewed balance; stale activity rejects the entire session. New stock writes and purchase creation bind a durable key to full intent and retain original responses atomically. GET /inventory/commands/{key} rechecks action authority, including both transfer branches.

Supplier/order edits require expected_updated_at. POST /inventory/purchase-orders/{id}/cancel requires a key, reviewed version and reason; it cancels an unreceived order or closes a partially received remainder as CLOSED, preserving quantities and eligible returns. GET on the receipts subresource exposes original deliveries. Order list line/return reads are batched.

GET /inventory/branches includes per-branch permission_codes; /inventory/lookups supplies minimal operational product/supplier fields under existing inventory/purchasing authority. /inventory/stock supplies revision; /inventory/stock/reconciliation compares balances and movement sums in one snapshot. Products and bounded stock histories support deterministic offset/limit paging.

Migration 8eb5d9fc4360 adds the command journal, stock revision, close reason/status, evidence protection and ledger index. It refuses legacy ledger/projection drift, preserves existing rows and grants no new authority. See [rollout and legacy review](../phase-6-rollout.md). Supplier billing remains deferred.


## Phase 8A — 29 November 2026

The approved Phase 8 policy direction supersedes prior single-selling-branch proposals: plans select eligible same-currency branches; admins may authorize individual exceptions. Selling branch owns collection attribution; serving branch owns delivered value attribution. Organization policies control activation, refund modes/fees, stacking and pauses; each branch override must be permitted. Original purchase terms persist; renewals are manual. Membership percentages cover all services. 8A implements policy governance only; sale/redemption/refund integration remains pending and is not an endpoint commitment.

## Phase 8 implemented contract — 7 December 2026

Purchase/redemption/correction integration is implemented and has passed its engineering acceptance; this supersedes the earlier pending-integration note. Dedicated original purchase invoices freeze reviewed terms. Existing service invoices retain prepaid coverage and append source-linked usage without new collection. Cancellation reduces original debt first, returns only eligible original tender and retains consumed value. Full service corrections restore only the original benefit evidence once. Scope, financial permissions, lifecycle revisions and durable keys remain mandatory. Customer history is not reassigned or fabricated. See ../phase-8-rollout.md.
