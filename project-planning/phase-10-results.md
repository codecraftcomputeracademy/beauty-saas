# Phase 10 — Multi-Branch Enterprise Readiness

**12 December 2026: portable engineering scope complete. Production deployment acceptance remains open.** Hosting is still undecided, as requested. No salon database, live uploads, production secrets or public access settings were changed.

## Improvements and technical debt removed

- **Tenant entry:** staff login now binds organization identity to the HTTP request host. Conflicting body/forwarded-host hints cannot mint another tenant's session. The production frontend defaults to the same origin for staff and customer APIs; the release builder prevents a developer's local API URL from silently entering a release.
- **Runtime reliability:** readiness checks exact packaged/installed migration agreement while liveness stays independent. Connection pools and statement/lock/idle-transaction waits have explicit bounds. Timed-out database work rolls back and pooled connections remain usable. Client responses explain that saved operation outcomes must be checked before retrying.
- **Portable operations:** explicit production hosts/CORS, stable persistent storage configuration, a portable launcher, bounded concurrency and a read-only deployment preflight replace working-directory and development-host assumptions. No cloud-specific architecture or new application module was added.
- **Observability/privacy:** allowlisted JSON request logs retain request IDs, route templates, status and timing without raw URLs, bodies, credentials or exception messages. API responses are noncacheable. Runtime preflight identifies administrative/owner database credentials, without changing privileges.
- **Commissioning:** onboarding patch 1.1.1 no longer restores removed permissions on existing roles or recreates revoked security/administrator owner assignments. Tenant choices and other tenants remain unchanged on repeated/concurrent initialization.
- **Recovery:** a repeatable disposable rehearsal captures API-created financial/booking records together with generated tenant files and verifies an isolated restoration. The guide covers coordinated write pauses, safe release/drain, authentication-state recovery and the distinction between full-database and selective tenant recovery.

The first Phase 10 runtime rehearsal exposed a test-fixture identity collision. It was corrected by separating suite identities, without changing database uniqueness. Completed suite results now survive later failures. The original failure is retained as evidence.

## Security, UX and compatibility

Correctly addressed login clients retain the existing request/response shape. Misconfigured cross-tenant hints now fail immediately. Roles, permission codes and branch/currency policies remain unchanged. No new permissions or schema migration are introduced.

The UX improvement is operational: consistent tenant routing, clearer temporary-busy responses and retained recovery workflows across the existing screens. The 140 browser journeys cover fast front-desk/billing workflows, permission-driven navigation, stale edits, lost-response recovery and mobile layouts. No new menus or visual redesign were introduced to meet an enterprise label.

Exact-head readiness requires an assessed drain/migrate/deploy sequence; compatibility for overlapping schema versions is not claimed. Historical upload locations must be reviewed before setting the production root. Existing tenant role definitions now require explicit administration for new grants; rerunning onboarding is not permission repair.

## Validation evidence

| Gate | Result |
|---|---|
| Safe backend suite | **391 passed**, zero failures/errors/skips; two existing dependency deprecation warnings; real DB connections blocked |
| Production frontend | TypeScript/Vite build passed using the portable build wrapper |
| Route policy inventory | 295 operations, zero uncovered declaration/reference issues; this static check supplements actual authorization tests |
| Browser regressions | **140 passed** across 14 production-bundle suites; synthetic HTTP, no salon accounts |
| Runtime/tenant database rehearsal | **130 passed**: authorization 71, runtime 18, booking 13, branch reporting 28 |
| Recovery/commissioning rehearsal | **93 passed**: financial 69, booking 13, commissioning 8, coordinated restore 3 |
| Empty migration / restored schema | **e41b3f52a9c6**, **95 registered tables**, zero differences in both rehearsals |
| Coordinated recovery | All **96 public tables** (95 application tables plus Alembic metadata) retained row counts/checksums; two tenant files retained SHA256 hashes and ownership |
| Cleanup | Both owned disposable containers stopped; generated recovery artifacts retained under ignored `.test-tmp` for inspection |

The two PostgreSQL rehearsals contain **223 scenario executions**, including the same 13 booking regressions run in each; this is not 223 unique business scenarios. Existing Phase 9 customer access/booking/benefit PostgreSQL acceptance remains separately documented; current customer browser regressions were rerun.

The recovery source contained four tenants, six branches, 15 invoices, 11 tender rows, 34 financial command records and 11 appointments. Backup took **1.926 seconds**, and restore plus validation **12.957 seconds**, for these synthetic fixtures. This is not a production RTO or a demonstration of point-in-time recovery from a real salon backup.

The mixed-tenant measurement completed 50 reads at concurrency 10, with zero unexpected failures: **14.97 requests/second**, **p50 543.79 ms**, **p95 895.91 ms**, **maximum 906.35 ms**. These are workstation ASGI/PostgreSQL measurements; no production throughput or latency target is inferred.

Evidence: [runtime rehearsal](evidence/phase10-enterprise.json), [recovery rehearsal](evidence/phase10-recovery.json), [route inventory](evidence/phase10-routes.json), and [final source/evidence manifest](evidence/phase10-release.json). The manifest records browser counts and exact fingerprints. Historical phase manifests remain dated records rather than being rewritten to match later source.

## Files and database changes

The release manifest lists exact paths and SHA256 fingerprints. Main changes:

| Area | Files |
|---|---|
| Runtime/authentication | `backend/app/core/{config,health,request_context,operational_logging,deployment_preflight}.py`, `backend/app/database.py`, `backend/main.py`, identity authentication API |
| Storage | `backend/app/infrastructure/storage/{local,factory}.py` |
| Frontend API routing | `frontend/src/lib/{apiOrigin,api}.ts`, `frontend/src/features/customerPortal/api.ts` |
| Portable release tools | `scripts/{build_frontend,run_api,check_deployment,verify_baseline}.py` |
| Commissioning | Organization defaults provisioner, manifest 1.1.1 and onboarding README |
| Verification | Enterprise runtime/commissioning diagnostics, two Phase 10 database runners, Phase 10 browser script, existing browser fixture-origin adapters and focused safe tests |
| Documentation | Execution plan/progress/results, portable operations guide, architecture, API, RBAC, testing, implementation log, roadmap and README/index |

**Database changes: none.** Source head remains e41b3f52a9c6 and the registered application table count remains 95. The commissioning patch affects future initialization/reruns only; it was exercised solely on disposable tenants. No live provisioning, permission repair, storage move, migration or deployment was performed.

## Remaining risks and deployment gates

1. Hosting, network topology and actual HTTPS/proxy behavior still require selection and validation. Independent replica disks are unsupported; multiple serving instances require shared persistent files.
2. The real runtime role must be reviewed and tested with least-privilege grants. Preflight detects common owner/admin powers but does not certify the complete table/sequence/function grant matrix.
3. A real approved database/files backup must be restored in isolation. Backup destination/encryption/retention, RPO/RTO and monitoring ownership remain operator decisions. Selective tenant restoration is not implemented.
4. Restoring an old database can revive previously revoked authentication state; follow the documented session/proof invalidation and recovery-code replacement procedure before cutover.
5. Peak-load testing on the selected deployment, real email delivery where used, operator UAT, financial reconciliation and jurisdiction-specific acceptance remain open. Local synthetic results do not replace them.
6. Two dependency deprecation warnings remain. No unrelated dependency upgrade was introduced during operational stabilization.

## Readiness and next recommendation

Engineering readiness estimate: **79 → 82/100 (±10)**. This is a judgment, not a test pass percentage or certification. The increase reflects corrected tenant entry, bounded/observable runtime behavior, preserved commissioning authority and verified database/file recovery. Deployment-specific gaps keep it below production acceptance.

The approved maturity roadmap through Phase 10 is now engineering-complete within its documented boundaries. The next step is a **controlled production-readiness pilot**, not a new feature phase: select hosting, set the operational targets/owners, prepare runtime credentials and persistent storage, rehearse a real approved backup, then conduct branch/operator UAT before an explicitly authorized rollout. Follow the [portable operations guide](../docs/phase-10-operations.md).
