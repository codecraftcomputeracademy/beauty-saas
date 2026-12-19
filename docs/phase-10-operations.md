# Phase 10 — Portable operations and release guide

11 December 2026. Hosting remains undecided. These contracts apply to Windows or Linux processes/containers behind a reviewed HTTPS edge; they do not claim that any production service has been installed. See the [execution plan](../project-planning/phase-10-execution-plan.md) and [progress/evidence](../project-planning/phase-10-progress.md).

## Tenant routing and frontend release

Build a release from the repository root using the backend Python interpreter:

```powershell
& '.\backend\.venv\Scripts\python.exe' '.\scripts\build_frontend.py'
```

Linux uses `backend/.venv/bin/python scripts/build_frontend.py`. This runs TypeScript and Vite, explicitly selecting same-origin API requests. It ignores a developer's `frontend/.env` API endpoint without editing that file. The usual `npm run dev` and explicit local Vite configuration remain available. `scripts/verify_baseline.py` uses this portable production build too.

An optional `--api-origin https://tenant.example` must be explicitly reviewed. It is not a way to route multiple tenant hostnames through an unrelated central API hostname. The login body hostname must match the HTTP request host; tenant identity is resolved by that host for staff and customers. Different frontend/API origins require deliberate tenant routing and CORS, not a body override. Same-origin routing is the default portable contract.

The HTTPS edge must preserve the intended tenant Host header, reject unknown hosts, route API paths to FastAPI, serve hashed frontend assets, and use SPA fallback only for UI paths such as `/` and `/customer`. Never return index.html for a failed API request. API responses carry `Cache-Control: no-store`; do not configure shared API-response caching. Hashed static assets can use a separate cache policy. Do not log raw invitation/reset fragments, credentials, sensitive query values or API bodies at the edge.

`ALLOWED_HOSTS` is an additional application allowlist, not tenant provisioning. A host allowed at the edge/application must still resolve to an active organization in the database. The application does not trust `X-Forwarded-Host` as an alternative organization selector.

## Production settings

Keep secrets outside Git and command-line arguments. Existing environment names continue to work. Production now fails configuration validation unless explicit hosts, safe CORS and persistent storage are supplied. Development/test defaults remain local.

| Setting | Contract |
|---|---|
| APP_ENV | `production` for production; never use `test` to bypass deployment checks |
| ALLOWED_HOSTS | JSON list of exact hostnames or reviewed `*.tenant-domain`; no bare `*`, scheme or port in production |
| CORS_ORIGINS | JSON list of explicit HTTPS origins; `[]` for same-origin only; no wildcard, paths, credentials or query strings |
| FILE_STORAGE_ROOT | Explicit absolute persistent directory in production, writable by the API account; do not expose it as a public static directory |
| FILE_STORAGE_BACKEND | Existing `local` provider; replicas must share the same persistent files |
| DATABASE_POOL_SIZE | Default 5 retained connections per worker |
| DATABASE_MAX_OVERFLOW | Default 10 additional connections per worker |
| DATABASE_POOL_TIMEOUT_SECONDS | Default 5 seconds waiting for a pool slot |
| DATABASE_CONNECT_TIMEOUT_SECONDS | Default 5 seconds establishing a connection |
| DATABASE_STATEMENT_TIMEOUT_MS | Default 30000; bounds individual SQL statements, not an entire business request |
| DATABASE_LOCK_TIMEOUT_MS | Default 5000, no greater than statement timeout |
| DATABASE_IDLE_TRANSACTION_TIMEOUT_MS | Default 60000; ends idle open transactions |
| READINESS_TIMEOUT_SECONDS | Default 3; bounds database plus schema probe |
| DATABASE_ECHO | Must remain false in production |
| JWT_SECRET_KEY / POSTGRES_PASSWORD | Deployment secrets; known development/test placeholders rejected in production |

Connection budget is **workers × replicas × (pool size + max overflow)**, plus migration, backup, diagnostics and maintenance connections. Do not increase workers without checking PostgreSQL's available connection budget and memory. Timeout defaults are an initial bound, not proof that current reports/peak demand meet a production SLO. Use the rehearsal and deployment measurements to tune them; do not remove limits solely to hide contention.

Alembic retains its separate NullPool migration path. API statement/lock limits are not silently applied to long schema migrations. Runtime and migration credentials should be separate: ordinary runtime must not own tables or have superuser/create-role/create-database/replication/bypass-RLS powers. A complete grant matrix remains an operator review; the preflight catches common excessive privileges but does not prove least privilege by itself.

## Storage compatibility

The implicit development root is now anchored at `backend/var/uploads`, independently of process working directory. This preserves the conventional backend launch location. Explicit relative development roots resolve under `backend`; explicitly supplied storage objects in tests still use their supplied paths.

Earlier launches from different directories may have written into another `var/uploads`. Before deployment, identify the directory containing the file keys referenced by the database and set `FILE_STORAGE_ROOT` to that absolute location. No files are moved, merged or deleted automatically. Do not switch roots by trial and error against live customers. Storage path validation and tenant-qualified keys remain in the existing provider.

Independent ephemeral disks on several API replicas are unsupported. Until shared persistent storage or a reviewed provider is configured, use one serving instance with a backed-up persistent root. Do not call a shared-database deployment highly available while its files exist on only one instance.

## Read-only deployment preflight

```powershell
& '.\backend\.venv\Scripts\python.exe' '.\scripts\check_deployment.py' --config-only
& '.\backend\.venv\Scripts\python.exe' '.\scripts\check_deployment.py'
```

The first command does not connect to a database. The second reads the explicitly configured database; it never changes schema, roles or tenant data. It checks production configuration, advertised storage-directory access, exact installed/source schema-head agreement and excessive runtime role flags/ownership. Exit 2 means blocked; exit 0 with `configuration_only` is not complete deployment acceptance. Output excludes connection credentials and file contents.

Directory access checks do not prove actual write durability, shared mounts, backup coverage, security-group policy or sufficient disk space. Verify these on the chosen host. The schema probe checks the migration identity, not all physical columns/constraints; run the existing read-only `backend/scripts/diagnostics/check_schema.py` and reviewed restore drill too.

## Portable process launch and probes

```powershell
& '.\backend\.venv\Scripts\python.exe' '.\scripts\run_api.py' --host 127.0.0.1 --port 8000 --workers 1
```

Linux uses the equivalent interpreter path. The launcher has no reload or auto-migration, uses a bounded concurrency setting (default 100), disables raw Uvicorn access URLs, emits allowlisted JSON logs and permits a 30-second graceful shutdown. Process supervision/restart belongs to the selected host. Bind externally only behind reviewed network access controls.

If a trusted reverse proxy supplies client-IP/protocol headers, add `--proxy-ip` with its explicit IP or CIDR, repeated when necessary. Wildcard trust is rejected. Without this option forwarded headers are disabled. Restrict direct network access to the API; a trusted proxy must overwrite client-supplied forwarding headers. Incorrect proxy configuration can combine many customers into one login peer limit or trust a forged client address.

- `/health`: process liveness; remains available during database/schema failure.
- `/health/ready`: database connectivity plus exact packaged Alembic head. Returns 503 when unavailable, timed out, missing/mismatched or ambiguous. It never runs migrations. Public responses omit revision details and secrets.
- Pool/statement/lock timeout responses return sanitized 503 and a short Retry-After. A financial/inventory/customer command must check its saved operation result before retrying the identical intent; a network or proxy failure is never proof that a write failed.

Use readiness to withdraw an incompatible instance from service. Do not replace it with liveness to force traffic onto an old schema. Exact-head readiness requires a coordinated drain/migrate/deploy release; safe rolling overlap needs a separately validated expand/contract strategy.

## Diagnostics and incident handling

JSON request events contain a generated request ID, matched route template, method, status and elapsed milliseconds. Safe authorization logs retain actor/tenant/branch IDs and permission code when available; no customer names or credentials. Arbitrary message/exception text is not emitted by the portable launcher. Route templates avoid record IDs in latency labels.

Aggregate request error rates and latency by template, not raw URL or customer. Track database connection use, lock waits, slow statements, storage capacity, readiness failures and backup freshness using the chosen infrastructure. Assign an operator/on-call owner before public release; no monitoring vendor or production SLO is silently selected here.

For an incident, record request ID, release, affected tenant/branch and symptom. Stop new traffic to failing instances, preserve immutable command/audit evidence, check saved financial/booking outcomes, and restore service through a reviewed forward fix. Never repair a retry by deleting operation receipts or rewriting posted financial history.

JWT secret rotation currently invalidates staff/customer sessions, outstanding proofs and saved customer recovery codes. Coordinate recovery-code replacement and the approved manager/in-person recovery path. Do not rotate that secret merely as a release habit.

## Coordinated release and rollback

1. Preserve the approved release artifact, source/evidence manifest and current non-secret configuration. Check dependency installation and run the portable frontend build. Review required migration revisions before stopping traffic.
2. Withdraw the serving instances from the edge and stop new writes from staff, customers, provisioning and other writers. Allow in-flight requests to finish within the configured shutdown budget. Preserve operation keys for interrupted financial, inventory and booking requests; check their recorded outcome after restart.
3. Create and validate a coordinated database/files backup while writers remain quiescent. Do not assume a database-only snapshot covers file replacement: an older file can be removed after a database commit. Keep the write pause through both captures unless a separately validated coordinated snapshot mechanism exists.
4. Apply reviewed migrations using migration credentials as a separate deployment step. Phase 10 itself adds no schema revision. Start the matching API release with runtime credentials and the same persistent file root, then run read-only preflight and schema checks.
5. Validate at least two tenant hostnames, assigned/unassigned branch behavior, customer/staff principal separation, a private file read and a recoverable operation result. Confirm TLS/proxy/cache behavior externally. Restore traffic progressively and observe errors, latency, pool pressure and business reconciliation.

For this no-schema-change increment, code rollback can use the prior release only after checking its configuration, routing and persistent file-root compatibility. If any other migration is included in a deployment, do not assume the older code can run against it. Prefer a forward fix. A whole backup restore discards later committed work and requires business reconciliation; it is not an ordinary application rollback. Do not run Alembic downgrade as an automatic recovery action.

## Recovery boundary

A valid backup set includes the shared PostgreSQL database, all referenced persistent uploads, release identity, migration head and non-secret configuration metadata. Secret recovery is separately controlled. Keep backups encrypted, access-controlled and off the serving disk. Retention, RPO and RTO need explicit operational acceptance once the hosting/traffic profile is known.

Restore into an isolated environment with outbound customer messaging and public access disabled. Verify migration/schema, tenant ownership, financial totals/immutable evidence and referenced file hashes before any cutover. Record backup age and actual restore-plus-validation duration. Existing disposable drills prove synthetic restore behavior, not recovery from a real salon backup or continuous point-in-time recovery.

An older database backup can also restore sessions or proofs that were subsequently revoked. Before a real restored service becomes reachable, apply a reviewed session/proof invalidation procedure. JWT secret replacement invalidates sessions, outstanding challenges and saved customer recovery codes, so arrange customer recovery-code replacement and manager recovery as part of the incident plan. Do not silently reopen a restored service with old authentication state.

Selective tenant restoration in this shared database is not implemented. Restore the full backup into isolation for investigation; do not copy one tenant's rows back into live tables through ad hoc SQL. Cross-tenant relationships, globally shared permission/catalog records, immutable ledgers and post-backup writes require a separate assessed recovery plan.

## Repeatable engineering rehearsals

`scripts/verify_phase10_enterprise.py` checks actual host-bound login, mixed-tenant reads, migration mismatch, lock/query timeout recovery, authorization, staff booking and branch reporting, empty migration and synthetic backup/restore. The accepted run passed 130 cases; see the progress report for measurements and their limits.

`scripts/verify_phase10_recovery.py` runs financial and booking API scenarios plus commissioning regression checks in another owned disposable PostgreSQL container. It captures a quiescent database dump and two generated tenant images under a new `.test-tmp/phase10-recovery-<run-id>` directory. It restores the host-side dump into a separate database and files into a separate directory, comparing all public-table row counts/checksums, schema, file SHA256 hashes and original tenant-owned file references. Row checksums detect accidental restoration differences; they are not an adversarial authenticity signature. The dump/file manifest contains SHA256 checksums and relevant source fingerprints.

The rehearsal neither reads nor backs up the salon database/uploads. Generated artifacts remain in the ignored `.test-tmp` folder for inspection; its owned container is stopped automatically. Run it with the project interpreter from the repository root. See [progress](../project-planning/phase-10-progress.md) for the actual acceptance status. A prepared script is not a passing recovery result.

Onboarding patch 1.1.1 preserves existing role definitions and any prior owner security/administrator assignment, including revocations. It initializes only missing defaults; it is not permission repair. No new schema migration or live rollout is part of this increment.

## Deployment decisions still required

| Decision | Evidence required before public release |
|---|---|
| Hosting and supervision | Selected process/container topology, restart/drain behavior and network isolation |
| Tenant edge | Real HTTPS certificates, host preservation, private API no-store behavior and blocked unknown hosts |
| Runtime credentials | Reviewed table/sequence/function privileges; no ownership/admin flags; successful actual workflows under that role |
| Persistent files | Durable mount, appropriate access, free-space monitoring and shared access if more than one instance serves files |
| Capacity | Peak staff/customer concurrency profile and deployment-level load/error/latency evidence |
| Recovery | Encrypted backup destination, retention, accepted RPO/RTO, restore from a real approved backup and auth-state recovery |
| Operations | Monitoring/incident owner, alert thresholds, operator UAT and business reconciliation sign-off |

These are deployment acceptance gates, not new product modules. No hosting provider, availability promise, retention period or recovery objective is invented by the code changes.

References: [SQLAlchemy engine/pool options](https://docs.sqlalchemy.org/en/20/core/engines.html), [Uvicorn trusted proxy/process settings](https://uvicorn.dev/settings/), [PostgreSQL timeout semantics](https://www.postgresql.org/docs/17/runtime-config-client.html).
