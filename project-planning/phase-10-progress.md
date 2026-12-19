# Phase 10 progress — 12 December 2026

Phase 10 portable engineering scope is complete. Hosting remains deliberately portable. Readiness estimate: 79 → 82/100 (judgment, ±10). No production deployment or live salon migration has been performed. See [the final delivery report](phase-10-results.md).

## Accepted runtime and tenant-entry increment

The host-run [enterprise rehearsal](evidence/phase10-enterprise.json) passed **130 actual PostgreSQL scenarios**: 71 authorization, 18 runtime/tenant entry, 13 staff-booking and 28 branch-reporting checks. Empty migration, restored schema and backup marker passed at **e41b3f52a9c6**, with **95 tables and zero schema differences**. No new migration was introduced.

The first run failed because front-desk and dashboard fixtures reused the same organization client ID. [Original failure](evidence/phase10-initial-fixture-failure.json) is retained. Each suite now receives a separate UUID identity, paired with its database ownership marker. Container cleanup still uses the original ownership label. Incremental evidence identifies the failing suite and retains completed results.

Implemented: production same-origin API resolution and a build wrapper that overrides local development API configuration; request-host-bound staff login; explicit allowed hosts/CORS; exact-head readiness independent of liveness; bounded database pool/statement/lock/idle waits; stable persistent storage configuration; sanitized JSON request logs and timeout responses; API no-store headers; portable process launcher and read-only deployment preflight.

The synthetic mixed-tenant measurement completed 50 reads at concurrency 10: 14.97 requests/second, p50 543.79 ms, p95 895.91 ms, maximum 906.35 ms, with zero unexpected failures. This measures in-process ASGI plus disposable PostgreSQL on the workstation. It does not establish production throughput, edge/network latency or an accepted SLO.

## Local validation

- Safe backend suite: **391 passed**, two existing dependency deprecation warnings. Real database connections are blocked in this suite.
- Production frontend build: passed through `scripts/build_frontend.py`.
- Production-bundle browser acceptance: **140 journeys** across host routing, security, front desk, billing, dashboard, customers, inventory, workforce, memberships and customer self-service/policy. All passed using synthetic HTTP.
- Configuration, preflight, logging privacy, schema readiness, retry responses, fixture isolation and backup-file checks have focused safe tests.

## Recovery and commissioning increment

The review found two commissioning rerun defects: missing role-permission links were restored on existing roles, and revoked security/administrator owner assignments could be recreated. Provisioner patch version **1.1.1** initializes permissions only for newly created template roles and respects any prior owner assignment. Existing role status/name, capability choices, audiences and appointment settings remain retained. Permission additions for an existing role require explicit administration, not rerunning onboarding.

`scripts/verify_phase10_recovery.py` passed on the host with **93 scenarios**, including financial, booking, commissioning and coordinated restore. It runs existing financial and scheduling API scenarios, tests concurrent/repeated commissioning, backs up the quiescent synthetic database and generated tenant files, restores into a separate database/directory, and compares all table row counts/checksums, schema, file hashes and tenant-owned references. It leaves salon data and uploads untouched. The real PostgreSQL rehearsal passed: 96 public tables (including Alembic metadata), two tenant files, zero schema differences. Synthetic backup took 1.926 seconds; restore plus validation took 12.957 seconds. These times are not production recovery targets.

## Remaining gates

Engineering gates are complete; [the final report](phase-10-results.md) and [release manifest](evidence/phase10-release.json) retain the evidence. [Portable operations guide](../docs/phase-10-operations.md) covers release/drain, rollback, backup consistency and commissioning.

Deployment acceptance remains separate: chosen hosting, actual HTTPS/proxy routing, runtime role grants, persistent/shared storage, restore from a real approved backup, backup retention and RPO/RTO, peak-load profile, monitoring ownership and operator UAT. Do not label synthetic measurements as production certification or enable public customer access through this phase automatically.
