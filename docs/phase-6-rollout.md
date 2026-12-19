# Phase 6 — Inventory & Procurement rollout
Updated 27 November 2026. Engineering verification is complete, including populated upgrade and restore. Live rollout and operator acceptance remain pending.

## Deployment order
1. Retain a tested pre-upgrade backup and current application build. Recover outstanding stock requests before coordinated API/frontend deployment.
2. Run the disposable rehearsal from the repository root in normal PowerShell:
~~~powershell
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker engine is not ready' }
& '.\backend\.venv\Scripts\python.exe' '.\scripts\verify_phase6_inventory.py'
~~~
The runner uses owned temporary databases only, never the salon database.
3. After it passes, schedule the live migration under the existing release process. From backend, with the existing virtual environment and salon connection, run python -m alembic upgrade head. Target: 8eb5d9fc4360. This guide does not execute it.
4. Deploy matching API/frontend assets, restart workers and sign in again. Existing permissions are reused; no broad new grants are seeded.
5. Run the existing read-only schema diagnostic. Retain live evidence separately and complete operator acceptance.

## Changed contracts
- Counts require expected_revision per product from GET /inventory/stock. It represents a reviewed observation, not a value refreshed silently on submission. Activity invalidates it even if final stock returns to its original quantity.
- Purchase creation requires idempotency_key. Supplier/order edits require expected_updated_at. Cancellation/closure requires a key, reviewed timestamp and reason.
- Partial orders close as CLOSED; unreceived orders become CANCELLED. Neither accepts more receipts. Original quantities and eligible supplier returns remain intact.
- New stock mutations journal full normalized intent and original response atomically. Changed intent under one key returns 409. GET /inventory/commands/{key} waits on that key and checks original action scope. Transfers require both branches for mutation and recovery.
- Use Check original result after connection loss. Do not clear storage or create a replacement to bypass recovery. Financial recovery retains its original storage namespace and fingerprints.
- Legacy keyed records retain legacy replay branches. Settle pre-upgrade pending physical counts before switching clients because reviewed revisions are mandatory.

## Migration and legacy review
The migration compares each tenant/branch/product balance with existing movement sums before changing the schema. A mismatch stops the transaction. Investigate original documents; never fabricate opening movements, erase history or suppress the guard.

PostgreSQL maintains balance revisions for every quantity writer, including POS sales/credits. Posted movements, counts, transfers, goods receipts, supplier returns and command results reject updates/deletes. Balance identity/rows are retained. Stock keeps three decimal places.

Older versions could post transfer movements without persisting a header. These movements are not deleted or reconstructed automatically. Before production rollout, inspect references lacking a matching header and retain a reviewed resolution. Ledger equality does not certify historical document completeness.

Read-only investigation:
~~~sql
SELECT coalesce(b.organization_id,m.organization_id) organization_id,
       coalesce(b.branch_id,m.branch_id) branch_id,
       coalesce(b.product_id,m.product_id) product_id,
       b.quantity_on_hand,m.quantity ledger_quantity
FROM branch_product_balances b
FULL JOIN (
 SELECT organization_id,branch_id,product_id,sum(quantity_delta) quantity
 FROM inventory_movements GROUP BY organization_id,branch_id,product_id
) m USING (organization_id,branch_id,product_id)
WHERE coalesce(b.quantity_on_hand,0) <> coalesce(m.quantity,0);

SELECT m.organization_id,m.branch_id,m.reference,count(*) movement_rows
FROM inventory_movements m LEFT JOIN inventory_transfers t
 ON t.organization_id=m.organization_id AND m.reference='TRANSFER:' || t.id::text
WHERE m.movement_type IN ('TRANSFER_IN','TRANSFER_OUT') AND t.id IS NULL
GROUP BY m.organization_id,m.branch_id,m.reference;
~~~

There is no destructive downgrade. Fix forward or restore the pre-upgrade backup into an isolated environment for review. Do not restore over later sales. Run matching application assets against the restored schema.

## Operator acceptance
- Stock by Branch: compare stock, movements and reconciliation; investigate discrepancies.
- Adjustments: retain a meaningful reason; recover a simulated lost response exactly once.
- Counts: review quantities, count physically and post. Another desk's sale/receipt must invalidate the old count. Refresh, select Review current stock and recount, and enter a fresh observation. One stale line rejects the complete session.
- Transfers: authorize both branches; verify one header and paired movements. Recovery must not move stock again.
- Purchasing: part-receive, inspect receipt history, close the remainder with a reason and return eligible stock. Operational lookups must not require broad master/contact authority.
- Concurrent edits: reject stale supplier/order saves. A receipt invalidates earlier closure review.
- Readers and branch switching: hide ungranted actions and ignore late old-branch responses.
- Desktop/mobile/keyboard: contained scrolling, paged histories, visible conflict/recovery messages.

## Limits and production gates
Supplier billing, AP, valuation/COGS, lots/expiry, UOM conversion, service consumption and in-transit transfers remain deferred. Transfers are immediate; returns do not reopen ordered quantities; retail sales remain whole units.

Reconciliation detects drift; it is not a deferred SUM constraint on every database write. Production privileges must prevent bypassing application writers or disabling triggers. Load tests, retention policy, live backup/restore and staff sign-off remain required. Operational pickers and reconciliation load the permitted catalogue; benchmark realistic branch volumes before enterprise rollout.
