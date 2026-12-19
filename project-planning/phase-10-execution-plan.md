# Phase 10 — Multi-Branch Enterprise Readiness

Plan prepared 11 December 2026. Updated 12 December: portable engineering increments accepted; see [delivery and remaining deployment gates](phase-10-results.md). Baseline is Phase 9 engineering acceptance, not a claim that the salon is deployed. The user chose to keep deployment portable because hosting is undecided.

## Objective and boundaries

Make the existing modular monolith operable across tenants and branches with predictable release, failure, capacity and recovery behavior. Preserve organization isolation, explicit branch permissions, original currencies and branch-local dates. Do not add regions, franchises, legal entities, subscription billing, SSO, a second booking engine or new menus merely to label the product enterprise-ready.

Keep PostgreSQL, FastAPI and the React application. No cloud provider or operating system is selected. Shared-database RLS would require transaction context and pool/reset design across every writer; do not bolt it on without that review. Existing tenant predicates, composite constraints and negative API checks remain authoritative. No live migration, provisioning, data cleanup, deployment or secret rotation is part of this implementation run.

## Entry evidence and re-evaluation

The original 12 November assessment identified incomplete production logging/session controls (F11), unsafe schema/deployment assumptions (F12), onboarding grant preservation (F13), and unmeasured scale/restore boundaries. Phases 0–9 addressed the domain and authorization defects, with dedicated database scenarios for tenant/branch denial, cross-branch staff conflicts, stock transfers, deposit currencies and immutable financial history. Reuse those checks rather than replacing them with superficial status probes.

Accepted Phase 9 evidence: 345 safe backend tests, 56 synthetic browser journeys, 113 real PostgreSQL cases, 95 registered tables and zero drift/restore differences at e41b3f52a9c6. Actual production load, real tenant routing, persistent upload recovery and actual salon-backup restoration remain unverified. The full original assessment is retained in `C:/Users/SK/Documents/Codex/2026-10-31/can/salon-assessment-2026-11-12/Beauty-Salon-SaaS-Assessment.md`.

Fresh source findings:

| Finding | Current evidence | Required improvement |
|---|---|---|
| A production staff bundle defaults to a fixed development tenant API | `frontend/src/lib/api.ts`; customer portal already has a safer production default | One shared API-origin resolver: same origin in production; documented development fallback and explicit override |
| Staff login selects the tenant from a body hostname, while later requests use HTTP host | Identity login endpoint/service versus current-user dependency | Bind sign-in to request host and reject conflicting body tenant hints; retain the request shape for compatible clients |
| Readiness checks SELECT 1 only | `app/core/health.py` | Check exact installed/source migration agreement without DDL; fail closed on missing, older or unexpected revisions; preserve liveness |
| Pool capacity and query waits lack a documented deployment budget | `app/database.py` | Explicit per-process pool limits and bounded statement/lock/idle-transaction waits; test rollback and connection reuse |
| Upload root changes with launch directory | `infrastructure/storage/local.py` | Stable configured storage root; explicit absolute persistent root in production; no automatic file moves |
| Application request logs are not wired into a portable production launch command | Request middleware plus default Uvicorn launch | Safe structured request/outcome logs, route templates and correlation; no raw URL/query/body/credentials in launch access logs |
| Only database development Compose exists | `docker-compose.yml`, baseline CI and rollout guides | Portable launch and read-only preflight contracts; no invented cloud deployment or availability promise |
| Restore evidence is synthetic and infrastructure-specific acceptance is unsettled | Earlier disposable rehearsals | Rehearse migrated data and files together, verify tenant ownership after restore, record durations and state the actual recovery boundary |
| README release status is stale | Root README still describes Phase 8/9 as next | Update current release documentation and preserve dated evidence records |

## Dependencies

- Phase 1: session revocation, current access manifests and delegation limits.
- Phase 2/9: shared staff/resource allocation and customer command receipts.
- Phase 3/8: immutable financial commands, retained branch currencies and purchased obligations.
- Phase 4–7: branch-local projections, customer ownership, stock/workforce integrity.
- Phase 0: full migration registry, safe tests, synthetic disposable runner with ownership checks.

## Delivery increments and exit checks

### 10A — Portable release and tenant entry

1. Correct production API-origin selection and exercise two distinct tenant hosts in the production browser bundle.
2. Bind staff login to the request hostname. Prove mismatched body/host cannot mint a session, and existing correctly addressed login remains compatible.
3. Make readiness compare installed revision to the packaged Alembic head. Keep `/health` independent of database state. Return sanitized readiness failures; never migrate at process startup.
4. Establish explicit database pool and wait limits; keep migrations on their existing separate connection path.
5. Make storage root deterministic and require explicit persistent configuration in production. Preserve existing backend-local default in development and document alternate prior roots for operator review.
6. Add a portable API launcher and read-only deployment preflight. Validate production CORS/host/configuration requirements, schema, database privilege posture and storage prerequisites without printing secrets.

Exit: safe negative tests, frontend build, host-routing browser checks and real disposable database probe/login/timeout checks. No schema migration is planned for this increment.

### 10B — Observable capacity and failure behavior

1. Wire allowlisted structured logs for request ID, route template, method, status, duration and safe denial context. Keep credentials, query strings and arbitrary exception messages out of logs.
2. Rehearse concurrent traffic across synthetic tenants/branches with bounded concurrency. Report throughput, p50/p95/max, expected denials, unexpected failures and pool/lock recovery separately. A local result is a measurement, not a production capacity guarantee.
3. Exercise database unavailable/timeout/mismatched-head behavior, request retry semantics and independent tenant results. Reuse scheduling/financial conflict scenarios where mutations are involved.
4. Verify tenant/customer data cannot be reused across hosts by the browser or shared proxy cache; document no-store behavior and proxy requirements.

Exit: privacy-tested logs and a repeatable workload/failure report. Any thresholds are labelled provisional until a deployment/traffic profile is approved.

### 10C — Recovery, commissioning and operations

1. Reuse idempotent onboarding and isolated owner grants; add only missing cross-tenant/rerun evidence, without restoring withdrawn privileges.
2. Define a portable backup set: PostgreSQL plus persistent uploads and matching release/configuration metadata; secrets are separately managed. Restore into an isolated environment before any cutover.
3. Verify restored row ownership and representative immutable financial/booking references, along with stored-file hashes. Keep whole-database restoration distinct from selective tenant restoration; never replay one tenant's rows into live shared tables without a separately reviewed procedure.
4. Provide release, restart/drain, rollback/forward-fix, incident and secret-rotation procedures. Keep JWT proof-digest rotation implications explicit.
5. Record deployment-specific decisions still required: topology, peak operator/customer concurrency, monitoring owner, backup retention and RPO/RTO. Do not fabricate operational sign-off.

Exit: safe rehearsal evidence and portable operator guide. Actual hosting and real backup/UAT remain explicit deployment acceptance gates if undecided.

### 10D — Consolidated acceptance

Run the safe suite/build, host/privacy browser checks, the relevant authorization/front-desk/financial/portal regressions, migration/schema checks and recovery drill. Record exact artifacts and gaps. Update architecture/API/RBAC/testing/operations docs and provide final improvement/debt/security/UX/file/schema/risk/readiness report. Do not declare all enterprise or production gates passed from synthetic tests.

## Architectural impacts, risks and compatibility

- Existing correctly addressed clients retain endpoint shapes. Cross-host login attempts that previously returned an unusable token will fail immediately; update misconfigured clients instead of allowing a tenant-body override.
- Exact schema readiness means mixed incompatible application releases cannot be simultaneously advertised ready. Use an assessed maintenance/drain release until expand/contract compatibility is designed.
- Conservative query limits can expose slow reports or lock contention. Capture and test failures, tune from measured workloads, and keep command retries bound to their original operation keys.
- Per-worker database connection ceilings multiply by process/replica count. Reserve connections for maintenance/migrations and monitor the shared database budget.
- Relative upload paths may have produced more than one historical directory. Do not merge/delete them automatically. Choose the real persistent root and verify existing file keys before deployment.
- Multi-replica file access requires the same persistent storage; local independent replica disks are not supported. No object-storage provider is selected in this portable increment.
- Existing runtime database credentials may have owner/superuser powers. Preflight should flag them; separate migration/runtime roles need an operator-managed grant review rather than silent privilege changes.

## Readiness baseline

79/100 (judgment-based, ±10). Keep this unchanged until acceptance evidence shows a measurable operational improvement. Hosting undecided is not permission to invent deployed HA, SLO, RPO/RTO, independent security certification or real operator sign-off.

Implementation references: [SQLAlchemy pool/engine settings](https://docs.sqlalchemy.org/en/20/core/engines.html), [Alembic source revision API](https://alembic.sqlalchemy.org/en/latest/api/script.html), [Uvicorn process/proxy/logging settings](https://uvicorn.dev/settings/), and [PostgreSQL timeout behavior](https://www.postgresql.org/docs/17/runtime-config-client.html). Installed versions and local tests govern compatibility; no dependency upgrade is included.
