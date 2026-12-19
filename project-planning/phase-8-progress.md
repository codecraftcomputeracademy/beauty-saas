# Phase 8 — Memberships & Packages progress

Updated 8 December 2026 (verification completed 7 December). **Approved workflow engineering acceptance is complete. Live rollout/operator acceptance remains outstanding. Phase 9 is unstarted.**

## Accepted increments
- 8A organization/branch policy governance: 21 PostgreSQL scenarios, populated upgrade and restore at a0d7fb1e6582; 87 tables, zero drift.
- 8B plan foundation: 23 PostgreSQL scenarios, retained versions, owner/delegate upgrade and restore at b1e80c2f7693; 89 tables, zero drift.
- 8B purchase and benefit integration: customer contracts, original invoice funding, current POS preview, package quantities and original values, member discounts, lifecycle/correction/refund and branch reporting.
- 8C verification: 301 safe tests, production build, 9 benefit / 13 plan / 11 policy browser journeys and 10 billing / 10 customer regressions. Latest workstation rehearsal passes 41 actual PostgreSQL scenarios, populated upgrade and restore at c2f91d3087a4 with 91 tables and zero differences.

## Approved rules retained
Organization defines categorized policies and which settings branches may override. Published plans select same-currency eligible branches. Authorized member exceptions retain reason/history. Membership percentage covers all services per plan. Purchases freeze the reviewed plan and resolved policies; renewal creates a separate current purchase. Full-payment activation is the membership default. Refunds, stacking, pauses and other permitted funding modes follow purchased policy. Collection belongs to the selling branch; original delivered package value belongs to the serving branch.

## Delivery record
See [results, evidence, files, risks and readiness](phase-8-results.md), [workflow contract](phase-8B-benefit-workflow-plan.md) and [rollout](../docs/phase-8-rollout.md). Historical prerequisite release artifacts remain unchanged; the latest source inventory is evidence/phase8-release.json.

No salon database was migrated or capability commissioned by the agent. Readiness estimate moves from 73 to 76/100 (±10), subject to live UAT, financial review and load/operational gates. No Phase 9 implementation is included.
