# Phase 6 — Inventory & Procurement execution plan

Status: engineering acceptance complete 27 November 2026. Implementation started 24 November and continued 26 November. See phase-6-results.md for final evidence and live deployment gates. Phase 5 disposable rehearsal passed 41 checks with zero schema differences. Baseline engineering readiness: 67/100 (provisional, ±10); this is not production acceptance.

## Review and dependencies
Reviewed existing stock, purchasing, goods receipts, supplier returns, retail sale/credit writers, permission manifests, recovery conventions, schema and earlier phase evidence. Preserve the modular monolith and existing navigation. Reuse Phase 1 tenant/branch authorization, Phase 3 atomic command/recovery patterns, Phase 4 stale-response handling and Phase 5 populated-upgrade verification.

Existing weaknesses: combined permission lists used instead of selected-branch grants; eager unrelated inventory API calls; physical counts lack a reviewed stock version; replay responses/intent comparisons vary; stock history lacks database immutability; purchase edits lack concurrency checks; list limits can hide records.

## Incremental execution
1. Establish this plan and focused tests before mutation changes.
2. Preserve original stock-command intent and result in an atomic, tenant-scoped journal. Recovery must recheck action authority, including both transfer branches. Preserve legacy keyed requests.
3. Add balance revisions and require reviewed versions on every counted product. Reject the entire stale count. Protect posted stock evidence against rewriting, bound quantities, retain deterministic locking and add scoped ledger reconciliation.
4. Add supplier/order concurrency checks, explained cancellation and short closure of partially received orders. Retain ordered/received quantities and return eligibility. Improve receipt/history visibility.
5. Use branch-specific actions, focused tab loading, stale-response protection and durable uncertain-request recovery in existing inventory screens. Keep compact searchable tables and reviewed count snapshots.
6. Validate safe backend tests, frontend build, browser workflows and real PostgreSQL concurrency, authorization, ledger reconciliation, populated upgrade and backup/restore. Document rollout and results with explicit unverified gates.

## Invariants and scope
Stock uses three decimal places. Balances cannot be negative or overflow; receipts cannot exceed orders; returns cannot exceed receipts or available stock. Transfers remain immediate paired movements. Counts cannot overwrite intervening activity, including activity with zero net change. Original posted records and legacy idempotency keys remain usable.

Supplier billing, accounts payable, valuation, lots/expiry, unit conversion, in-transit logistics and automated service consumption remain deferred. No new menu or unrelated capability. Workflow policy belongs in branch settings.

## Risks and migration
A populated upgrade must detect inconsistent legacy ledger/balance pairs and stop for explicit investigation; it must not invent opening stock or rewrite history. Coordinate frontend/backend rollout for required count versions. Verify POS sale/credit writers against the revision mechanism. Retain actor and request correlation. Browser recovery data is scoped to user and tenant. Production deployment, live backup and live schema checks remain separate from disposable verification.

## Exit gates
Quantity and concurrency tests; exact original replay and changed-intent conflicts; branch/tenant denial; stale and multi-line counts; opposite transfers; receipt/return limits; ledger equality; safe edit/close races; populated legacy upgrade and deliberate drift refusal; frontend build and browser recovery tests. Record modified files, migration, documentation, remaining risks and readiness before/after. Do not begin Phase 7.
