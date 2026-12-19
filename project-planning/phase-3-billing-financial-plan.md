# Phase 3 — Billing & Financial Integrity

## Entry review — 19 November 2026
Phase 2 engineering evidence passed: 93 safe tests, 13 disposable PostgreSQL scenarios, nine synthetic browser journeys. Phase 1 provides scoped grants, session revocation and owner-safe permission provisioning. Both phases' live deployment and staff acceptance remain separate prerequisites.

Review: F08 (duplicate financial intent), F09 (cashier authority and unsupported deposit credit), F16 (checkout quantity and historical snapshots), billing models/API/calculations, POS/payment/receipt/history UI, sales reports, role provisioning, schema and concurrency tests. Existing invoices have an optional idempotency key; payment/deposit commands have none. Customer row locks protect deposit balance, but do not prevent duplicate intent. Invoice locks cap collection without identifying replay. Frontend regenerates invoice keys on edits and loses them on reload.

## Approved operating policy
The owner approved branch- and currency-specific deposits and manual tender recording with references. Separate scoped permissions govern refunds, deposit corrections, discounts, price overrides and tax overrides. Collecting and applying value remains an ordinary billing operation. Payment-provider integration, cross-branch wallets and supplier billing are outside this phase.

## Incremental execution
1. **3A: financial command integrity.** Mandatory stable UUID keys and canonical fingerprints for every issued invoice, balance collection and deposit command. Transactionally store original results; replay returns the original result, changed payload rejects. Preserve uncertain requests in the browser across reload; stop competing submissions until resolution. Separate tender-backed deposit receipts from privileged corrections and application. Enforce invoice amount bounds, completed appointment quantity/price, historical customer snapshots and branch permissions.
2. **3B: governed corrections and reconciliation.** Append corrections with actor/reason and original-entry linkage; retain issued amounts/history. Complete a bounded refund/void workflow with deposit/retail implications made explicit. Reconcile collections, deposits, refunds and balances using branch business dates and currency; preserve historical carried-balance transfers without double-counting sales. Daily close must record expected/count/variance and actor, serialize against late writes, and retain exceptions.
3. **3C: operator and release verification.** Keep full-width POS and separate payment step. Reflect permissions and transaction state in controls; show item/bill discounts, tax, tender receipts and remaining due consistently. Run safe regressions, production build, browser uncertain-response recovery, actual HTTP/DB concurrency and migration/restore in disposable databases.

Each increment remains runnable after its migration; do not mark the phase complete while a correction/reconciliation or acceptance gate is outstanding.

## Schema, compatibility and provisioning
Use the existing modular monolith, invoice/payment/deposit records and transaction boundaries. Introduce only persistence necessary for command replay and existing money workflows. Preserve historic invoice/payment/deposit rows, nullable backfill markers and carried-balance history. New write requests require idempotency keys; release API/frontend together. Dedicated permissions are provisioned to the designated owner only, using an isolated system role; never extend a shared administrator role. Re-running organization provisioning must not restore revoked grants.

## Acceptance scenarios
- Concurrent identical invoice/payment/deposit commands commit once; changed body or target under the same key returns 409.
- Lost success response, reload and retry returns original financial record. Validation rejection allows correction; uncertain response never creates a second key.
- Overpayment, negative wallet, over-discount, arithmetic overflow, mismatched appointment quantity and unauthorized overrides reject atomically.
- Cashier cannot manufacture deposits or correct/return value; owner can delegate specific branch authority.
- Deposit receipt has currency/tender/reference; application reduces liability without new cash revenue; two desks cannot spend the same deposit.
- Tenant/branch-negative lookup/replay and inactive permissions remain denied.
- Refund/correction retains source linkage and reconciles original amounts, stock and deposit effects as applicable.
- Branch-local daily reports separate invoiced sales, new collections, deposit liability, corrections and legacy transfers; close/late-write races cannot silently change signed-off figures.
- Migration from the Phase 2 head preserves existing owner/shared delegate grants and historical money records; empty replay and restore agree with metadata.

## Risks and rollout
Manual tender is an operator record, not verified provider capture or settlement. Legacy deposit adjustments have no tender evidence and must stay labelled as legacy; do not invent receipts. Existing branch currency changes require guarding once money is recorded. Prohibit unsupported corrections rather than guess their accounting. Preserve financial history; recover deployment via forward fix, or isolated verified pre-upgrade restore only before new financial writes. Apply schema in staging, deploy matched API/UI, assign narrow grants and run salon staff acceptance before production.

## Baseline and exit report
Overall readiness enters at 58/100 (provisional assessment estimate). Score only demonstrated workflow outcomes. Final report must include changes/debt/security/UX, files, schema/docs, evidence, limits and recommendation; Phase 4 cannot start before this phase's gates are accounted for.
