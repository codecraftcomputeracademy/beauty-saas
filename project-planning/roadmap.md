# Maturity-First Roadmap

**Effective:** 12 November 2026. **Status:** owner-approved direction; Engineering acceptance complete through Phase 10 within documented portable scope. Production deployment acceptance remains open. Live salon deployment and operator sign-off remain pending.

This is the canonical delivery sequence. It supersedes previous feature-first phase/release numbering in module, release, sprint and delivery-group documents. The former master roadmap is retained in [the archive](archive/feature-first-roadmap.md) for traceability, not execution.

## Operating principles

Preserve the modular monolith. Complete and stabilize existing salon workflows before expanding scope. Every change must improve security, authorization, data/financial integrity, reliability, UX, maintainability, scalability, multi-branch or SaaS readiness. A new entity/menu/module is justified only when needed to complete an approved workflow; feature counts are not success measures.

Use small runnable increments, existing patterns and explicit contracts. Improve backend, frontend, database, security and UX together. Integrate continuously. Domain delivery groups are ownership boundaries, not permission to skip phase gates or develop later capabilities ahead of the sequence.

## Mandatory order and gates

| Phase | Focus | Principal maturity outcome / exit evidence |
|---:|---|---|
| 0 | Architecture Stabilization | Complete metadata, shared configuration, safe regression baseline, startup/readiness diagnostics, reproducible builds and documented migration/deployment limits |
| 1 | Security & RBAC | Consistent actor/action/scope decisions, delegation ceilings, privileged recovery, session lifecycle, negative tenant/branch tests, accurate menu/actions and access previews |
| 2 | Front Desk Excellence | Reliable booking/check-in/walk-in/service transitions, global staff occupancy, complete assignment validation, recoverable context and role-aware daily UAT |
| 3 | Billing & Financial Integrity | Exactly-once financial intent, governed price/discount/value corrections, receipts/refunds, deposit/account allocation and reconciled daily close |
| 4 | Operational Dashboard & UX | Accurate unique-visit/date/currency metrics, honest stale/error states, direct operational actions, accessible desktop/tablet/mobile task completion |
| 5 | Customer Lifecycle | Consistent search/contact identity, governed conversion/merge/history/consent and reliable visit-to-rebooking handoff |
| 6 | Inventory & Procurement | Reconciled stock ledger/projection, safe receipt/transfer/count/return and purchasing exceptions; supplier billing only if needed to close the approved workflow |
| 7 | Workforce Management | Dependable joiner/mover/leaver/rehire, branch assignments, schedules, availability and access separation; no payroll expansion without workflow necessity |
| 8 | Memberships & Packages | Approved sale/redemption/expiry/reversal workflow with accountable entitlements/liabilities and reconciled checkout; no isolated CRUD launch |
| 9 | Customer Self Service | Secure customer-scoped existing booking/payment/profile journeys using the same reliable domain rules; no parallel booking engine |
| 10 | Multi-Branch Enterprise Readiness | Evidence-based regional/branch scope, currency/legal boundaries, deployment/restore/load/security operation and SaaS tenancy readiness |

Later phases remain planning placeholders until their entry review. They do not authorize new standalone features. Critical findings remain release blockers even if their implementation phase has not started; finishing Phase 0 is not permission for a production launch.

## Before each phase

1. Re-evaluate related assessment findings against current source, schema, API, UI and documentation.
2. Identify dependencies and unresolved gates from earlier phases.
3. Publish an execution plan with bounded increments, acceptance tests, compatibility, risks, architectural impacts and rollback.
4. Establish baseline readiness measures and the evidence required to move them.

## During implementation

Keep the application runnable. Test each meaningful change; preserve unrelated working changes. Avoid uncontrolled refactoring and duplicate implementations. Document behavior/schema/permission changes in the same increment. Never describe a build, mock or source inspection as a passing live business journey.

## End-of-phase report

Record what improved; debt removed; security/UX improvements; modified files; database and documentation changes; automated/manual evidence; remaining risks; before/after readiness scores with their basis; and the recommendation for the next phase. Mark unavailable evidence as pending. Advance only when the prior gate is satisfied or its bounded remaining work is explicitly addressed; do not silently renumber deferred work.

## Current delivery

- [Phase 0 plan](phase-0-architecture-stabilization.md)
- [Phase 0 delivery and readiness record](phase-0-results.md)
- [Phase 0 operational runbook](../docs/phase-0-runbook.md)
- [Phase 1 Security & RBAC execution plan](phase-1-security-rbac-plan.md) and [increment history](phase-1-progress.md).
- [Phase 1 delivery, readiness and evidence](phase-1-results.md). The workstation rehearsal passed 97 PostgreSQL cases plus the existing-owner upgrade. Use the [rollout guide](../docs/phase-1-rollout.md) to apply the release and confirm access with salon staff.
- [Phase 2 execution plan](phase-2-front-desk-plan.md) and [delivery evidence, readiness and operator acceptance](phase-2-results.md).
- Phase 3 — Billing & Financial Integrity engineering acceptance is complete. [Results, limits and readiness](phase-3-results.md), [execution plan](phase-3-billing-financial-plan.md), [increment history](phase-3-progress.md), and [rollout guide](../docs/phase-3-rollout.md). The final rehearsal passed 69 PostgreSQL checks, existing-data upgrade and restore at 6c93f7da214e with zero schema differences. Phase 4 engineering acceptance is now complete; see its delivery record below.

The previous assessment scores (architecture 55, security 38, product health 48) are judgment-based baselines. Test counts and new files alone do not raise readiness. Link score changes to demonstrated outcomes and preserve uncertainty until live validation.

- Phase 4 — Operational Dashboard & UX engineering acceptance is complete: 125 safe tests, 12 dashboard and 10 billing browser journeys, production build, and 28 disposable PostgreSQL checks. Migration/restore passed at 6c93f7da214e with 84 tables and zero drift. [Execution plan](phase-4-execution-plan.md), [results and remaining deployment gates](phase-4-results.md), and [rollout guide](../docs/phase-4-rollout.md). Phase 5 — Customer Lifecycle engineering acceptance is now complete; see its delivery record below.

Phase 5 — Customer Lifecycle engineering acceptance is complete: 145 safe tests, 10 customer/12 dashboard/10 billing browser journeys, production build, 41 PostgreSQL cases, preserved legacy upgrade and restore at 7da4c8eb325f with 85 tables and zero drift. See [delivery, readiness and remaining gates](phase-5-results.md) and [rollout guide](../docs/phase-5-rollout.md). Phase 6 engineering acceptance is complete: 159 safe tests, 11 inventory browser journeys, 10 billing and 12 dashboard browser regressions, 32 PostgreSQL cases, preserved legacy upgrade and restore. Schema: 8eb5d9fc4360, 86 tables, zero differences. See [delivery evidence and readiness](phase-6-results.md) and [rollout](../docs/phase-6-rollout.md). Phase 7 Workforce Management engineering acceptance is complete: 178 safe tests, 10 workforce browser journeys plus 22 billing/dashboard regressions, production build, 26 PostgreSQL scenarios, populated upgrade and backup/restore. Schema: 9fc6ea0d5471, 86 tables, zero differences. See [execution plan](phase-7-execution-plan.md), [delivery and remaining live gates](phase-7-results.md), [rollout](../docs/phase-7-rollout.md). Phase 8 Memberships & Packages policy decisions are approved. The 8A organization/branch policy settings pass 207 safe tests, build and 11 browser journeys; 21 real PostgreSQL scenarios, populated upgrade and restore also pass with 87 tables and zero drift at a0d7fb1e6582. The full purchase/redemption workflow is now engineering-accepted; see the final Phase 8 entry below. See [execution plan](phase-8-execution-plan.md), [progress](phase-8-progress.md) and [rollout](../docs/phase-8-rollout.md). Phase 8 engineering acceptance is complete; live deployment remains separate.

## Phase 8 delivery — 8 December 2026

Policies and plan prerequisites are accepted. Purchase/payment activation, benefit consumption, correction/cancellation/pause and branch reconciliation now pass engineering acceptance: 301 safe tests, production build, 53 synthetic browser journeys and 41 actual PostgreSQL scenarios. Empty/populated upgrade and restore pass at c2f91d3087a4 with 91 tables and zero differences. Readiness estimate: 73→76/100 (±10), subject to live UAT and production operational gates. No salon migration was performed by the agent.

See [delivery, file inventory and remaining risks](phase-8-results.md), [progress](phase-8-progress.md) and [rollout](../docs/phase-8-rollout.md). Phase 9 began on 8 December; live Phase 8 deployment remains a separate operator gate.

## Phase 9 entry — 8 December 2026

Customer self service has started with [the execution plan](phase-9-execution-plan.md). Authentication and payment decisions are approved. The customer access foundation passed 329 safe tests, 12 portal browser journeys, 20 customer/billing browser regressions, and 30 PostgreSQL cases with preserved populated upgrade and zero-drift restore at d30a2e4198b5 (94 tables). See [9A delivery](phase-9-customer-access-results.md), [progress](phase-9-progress.md) and [rollout](../docs/phase-9-rollout.md). Customer-owned booking and financial-history workflows remain in progress. Readiness remains 76/100; Phase 10 is unstarted.

## Phase 9 delivery — 11 December 2026

Customer Self Service engineering acceptance is complete. Invitation/recovery, governed customer booking/changes and owned financial/benefit visibility pass 345 safe tests, the production build, 56 browser journeys, 295 route-policy checks and 113 actual PostgreSQL scenarios. Empty/populated upgrades and backup/restore pass at e41b3f52a9c6 with 95 tables and zero schema differences. No live salon migration or public enablement was performed. Readiness estimate: 76→79/100 (±10), subject to deployment, operator UAT, optional SMTP and peak-load gates.

This supersedes the pending whole-phase status in the 9A entry. See [final delivery and file inventory](phase-9-results.md), [increment history](phase-9-progress.md) and [rollout guide](../docs/phase-9-rollout.md). Phase 10 — Multi-Branch Enterprise Readiness is next and has not started; begin with an entry assessment and bounded implementation plan.

## Phase 10 progress — 12 December 2026

Phase 9 engineering acceptance completed with 113 actual PostgreSQL cases, 345 safe tests and 56 browser journeys. Phase 10 now preserves portable deployment: its initial runtime/tenant-entry rehearsal passes 130 PostgreSQL cases with zero schema/restore drift at e41b3f52a9c6. Commissioning safeguards and coordinated database/file recovery also passed 93 scenarios. Phase 10 portable engineering acceptance is complete; live deployment remains a separate gate. See [the final report](phase-10-results.md). See [execution plan](phase-10-execution-plan.md), [progress](phase-10-progress.md) and [operations](../docs/phase-10-operations.md).
