# Phase 4 — Operational Dashboard & UX
Started 23 November 2026. Mature the existing daily workspace; no new business modules, tables, permissions or policy settings.

## Findings and dependencies
Phase 3 engineering acceptance includes 69 disposable PostgreSQL scenarios and zero schema drift at 6c93f7da214e (84 tables). Live rollout and staff acceptance remain deployment gates. Phase 1 scoped permission manifests and Phase 2 canonical appointment/walk-in workflows are prerequisites.
The current dashboard counts linked walk-ins twice, derives counts from capped lists, combines currencies, misses older debt, replaces failed loads with zero activity, and loses branch/visit context on navigation. Flat permission unions display unavailable branch actions. Reviewed App, DailyOperationsPage, appointment/billing screens, authorization, reports and UI/KPI specifications.

## Execution sequence
1. Add narrow read endpoints within existing analytics: authorized context, operational snapshot, financial snapshot. Use SQL aggregates independent of bounded lists, canonical visit IDs, branch-local dates and existing Phase 3 financial definitions.
2. Replace browser aggregation with branch snapshots. Distinguish loading, empty, denied, failed and stale. Retain last good data only in the same authorized scope; cancel stale responses; avoid overlapping refreshes; pause hidden tabs.
3. Carry branch/date/visit/invoice into existing forms; direct check-in uses the existing endpoint. Branch-specific create, checkout and collection actions keep existing permission checks.
4. Validate roles, failure recovery, keyboard and mobile behavior. Add safe tests, synthetic browser journeys and a guarded disposable PostgreSQL verifier. Run regressions/build.
5. Update metric definitions, API/testing docs, results and rollout notes with evidence and remaining deployment gates.

## Metric contract
- One active branch, local date and currency; no mixed-currency total.
- Daily visits use local scheduled date, excluding draft/cancelled/no-show from active totals. Walk-in is an origin breakdown, not an extra visit.
- Checked in/in progress/completed are disjoint current visit states, not service counts.
- Current queue includes earlier arrivals and is labelled separately. Wait time uses recorded walk-in arrival only.
- Sales and collections reuse Phase 3 net definitions. Current outstanding includes older debt minus credits/transfers.
- Bounded lists never determine counts. Last-success timestamps describe polling freshness, not real-time or financial close evidence.

## Risks and acceptance
No migration expected. Existing API contracts retained; release new UI/API together. Nearby commits may appear in successive query results; authoritative reconciliation remains daily close. No invented utilization, membership usage or policy thresholds. Peak-load measurements and staff UAT remain staging gates.
Acceptance: tenant/branch denials, unique linked visits, counts beyond caps, DST/date boundaries, currency separation, older corrected debt, stale/failure states, no cross-scope data leakage, direct workflow handoffs, responsive keyboard access, safe regressions and disposable schema/restore checks.
Overall baseline readiness: provisional 61/100 (approximately ±10), inherited from Phase 3.

## Acceptance — 23 November 2026
All five delivery steps are complete. The final host rehearsal passed 28 PostgreSQL checks plus migration, schema and restore verification. Safe tests, production build and dashboard/billing browser regressions pass. See [results and evidence](phase-4-results.md). Live deployment, operator acceptance and representative load measurements remain separate rollout gates.
