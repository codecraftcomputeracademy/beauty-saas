# Phase 6 — Inventory & Procurement delivery record
Updated 27 November 2026. **Engineering acceptance complete.** Live salon deployment and operator UAT remain separate gates.

## Improvements
- Fixed missing transfer headers and retained paired movements.
- Added atomic original-intent/result replay and recovery under original branch permissions.
- Added database balance revisions and reviewed single/multi-product counts; stale activity rejects the complete session.
- Protected posted evidence against rewriting, bounded resulting quantities and exposed scoped ledger reconciliation.
- Added supplier/order edit versions, reasoned cancellation/partial closure, preserved return eligibility and on-demand receipt history.
- Corrected branch-specific UI actions, removed unrelated eager reads, ignored old-branch responses, paged histories/products and added explicit recovery/recount actions.
- Batched purchase-order line/return reads. Shared durable browser recovery and intent hashing preserve billing behavior.

## Debt, security and UX
Removed missing transfer history, stale count overwrites, volatile retry keys, changing replay responses, silent purchase edits, unrelated permission failures, branch response races and per-order list queries. Stock commands have correlated actor/request audits. Minimal operational lookups avoid broad product-master or supplier-contact authority. Existing architecture and menus remain in use.

## Evidence
- 159 safe backend tests passed, including 14 inventory integrity tests.
- Frontend production build passed.
- Inventory browser: 11 journeys passed; desktop and mobile screenshots inspected, including contained scrolling, server pagination and receipt history.
- Billing regression: 10 browser journeys passed. Dashboard regression: 12 passed.
- Saved PostgreSQL API report: 32 checks passed, including transfer/count/receipt/return concurrency, action scopes, stock reconciliation, immutable evidence, closure races and POS sale/return revisions.
- Empty-database migration/schema passed at 8eb5d9fc4360: 86 tables, zero differences.
- Initial populated fixture omitted mandatory branch country_code; corrected. A later attempt stopped at Docker readiness. The final host rehearsal passed.
- Final populated upgrade, deliberate drift refusal without mutation and upgrade rerun passed. Original movements/balances were preserved; no command history was fabricated. Backup/restore marker and head passed. Both migrated/restored schemas have 86 tables at 8eb5d9fc4360 with zero differences; the owned container was cleaned up.

Consolidated source fingerprints and checks: evidence/phase6-release.json. Full database rehearsal: evidence/phase6-inventory.json.

## Database and documentation
One new table: inventory_commands. Added balance revision, movement scope index, purchase close_reason/CLOSED status and revision/evidence protection triggers. No financial history or stock quantities are rewritten. Upgrade refuses inconsistent legacy stock. No new permissions.

Execution plan, rollout, contract, API/schema/RBAC/testing/implementation notes and canonical roadmap document the changes. See [rollout and legacy review](../docs/phase-6-rollout.md).

## Remaining risks and readiness
Before: 67/100 (provisional, approximately ±10). After: **70/100** (provisional, approximately ±10). This is an expert estimate of demonstrated reliability, not production certification. Legacy transfers without headers need review. Load/latency measurements, deployment, live restore and staff UAT remain separate gates. Supplier billing and the deferred capabilities in the rollout guide are excluded.

Recommend Phase 7 — Workforce Management entry review next, following the maturity-first sequence. No Phase 7 implementation has started.

## Source file inventory
Paths are relative to the repository root. Earlier phase work is preserved.
- backend/app/core/command_intent.py
- backend/app/model_registry.py
- backend/app/modules/inventory/api/inventory.py
- backend/app/modules/inventory/api/procurement.py
- backend/app/modules/inventory/models/__init__.py
- backend/app/modules/inventory/models/stock.py
- backend/app/modules/inventory/models/procurement.py
- backend/app/modules/inventory/models/command.py
- backend/app/modules/inventory/services/commands.py
- backend/app/modules/billing/services/financial_commands.py
- backend/app/modules/billing/api/financial_controls.py
- backend/app/migrations/versions/8eb5d9fc4360_inventory_integrity.py
- backend/tests/unit/test_inventory_integrity.py
- backend/scripts/diagnostics/check_inventory_integrity.py
- frontend/src/lib/useDurableCommand.ts
- frontend/src/features/billing/useFinancialCommand.ts
- frontend/src/features/inventory/InventoryPage.tsx
- frontend/src/features/inventory/ReceiptHistory.tsx
- scripts/verify_phase6_inventory.py
- scripts/phase6_upgrade_fixture.py
- scripts/verify_phase6_browser.cjs
