# Phase 0 operational and verification runbook

## Configuration contract

`app.core.config.Settings` is the source of runtime and migration configuration. `app.config` re-exports it for compatibility. Database URLs are structured SQLAlchemy URL objects, avoiding string interpolation of credentials. Online and offline Alembic operations use the same endpoint; the placeholder in `alembic.ini` no longer selects a different offline target.

| Setting | Default / behavior |
|---|---|
| `APP_ENV` | `development`; also `test` and `production` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Existing required fields |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `localhost`, `5432` |
| `JWT_SECRET_KEY`, algorithm, token expiry | Existing names/behavior retained; secrets hidden from settings repr |
| `DATABASE_ECHO` | `false`; production rejects `true`; bind parameters hidden even for local echo |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | 5 seconds |
| `DATABASE_POOL_TIMEOUT_SECONDS` | 5 seconds |
| `READINESS_TIMEOUT_SECONDS` | 3 seconds for the DB probe |
| `CORS_ORIGINS` | Existing three local frontend origins; JSON list; wildcard rejected because credentials are enabled |

Tests set `APP_ENV=test` before application imports; that mode bypasses the root `.env`. The test harness replaces DB/auth settings with synthetic values and blocks actual SQLAlchemy connections. It also redirects file storage to a temporary directory. Run tests in a fresh Python process.

Storage configuration retains the existing environment-based factory. Set `FILE_STORAGE_ROOT` and `FILE_STORAGE_BACKEND` in the process environment if overriding them; do not assume putting unrelated keys in `.env` exports them to `os.environ`.

## Health and support diagnostics

- `GET /health`: existing liveness response `200 {"status":"ok"}`; no DB dependency.
- `GET /health/ready`: `200` only after a bounded `SELECT 1`; `503` when unavailable or timed out. Responses have `Cache-Control: no-store`. It checks connectivity, not business data or migration parity.
- HTTP responses handled by the application have a server-generated `X-Request-ID`; permitted CORS origins can read it. CORS preflight is handled by the CORS layer and is not a business request.
- Logger `beauty.requests` records request ID, method, route template, status and elapsed time. Unexpected errors record exception class only; HTTP validation/permission detail responses remain compatible. No request body, token, raw query, customer ID or exception text is logged by this middleware.
- Configure the hosting log handler to collect `beauty.requests` at INFO. Uvicorn/proxy access logs are separate: disable raw access logging (`--no-access-log`) or redact query strings at the host. Do not claim all existing application/proxy logs have been audited by this phase.
- Readiness errors intentionally omit connection details. Check host/port, service health, firewall and secret configuration locally without pasting credentials into support tickets.

## Model and migration safety

All current domain tables must be loaded through `app.model_registry`, before API imports can mask missing registrations. The safe suite validates this in a fresh process, resolves foreign keys, compiles PostgreSQL table DDL and configures ORM mappers. The audit branch FK now reflects migration `e4b82d6f1a30`; no new migration is needed for that metadata alignment.

Migration history remains unchanged. Source graph checks are not proof of an applied revision or model/schema parity. Before deployment:

1. Identify the installed revision using a read-only connection and compare it with the source head.
2. Restore an approved backup into a disposable PostgreSQL database, using separate credentials and endpoint.
3. Run the reviewed forward migrations there; compare constraints, indexes, defaults and row counts.
4. Run tenant/branch, scheduling/payment concurrency and lifecycle integration cases with synthetic data.
5. Rehearse backup restoration and the deployment rollback procedure; retain results.

Do not autogenerate and apply a migration simply because metadata coverage improved. Existing drift must be reviewed first. Never use `create_all()` to repair a live migrated database.

## Test boundaries

`backend/pytest.ini` lists the safe suite explicitly. It includes existing invoice arithmetic, shared-customer scope, capability/metadata and unauthorized employee API tests, plus new stabilization tests. Storage main-script assertions are exercised through temporary-file wrappers. No manual seeded test is deleted or silently counted as covered.

Convert legacy DB tests phase by phase to synthetic multi-tenant fixtures and disposable PostgreSQL; then expand the gate. Calling a legacy file explicitly through pytest still encounters the DB connection guard. Calling it directly with Python bypasses pytest and is unsafe against the application environment.

The baseline runner fails on test/build failure or timeout. CI uses the same command, without a database or production secrets. A clean dependency installation is a separate verification from using the existing developer virtual environment.

If a restricted Windows runner denies access to its OS temporary directory, point the process `TEMP` and `TMP` variables at an empty writable `.test-tmp` folder inside this repository before starting Python. This directory is ignored by Git. Keep the normal storage assertions and cleanup enabled; do not suppress failures to make the gate pass.

For a read-only installed-schema comparison, run `python scripts/diagnostics/check_schema.py` from `backend` using the intended environment. It sets a read-only transaction, bounds query duration, checks applied versus source revisions and compares metadata without server-default evaluation. Exit 0 means no differences found by these checks; 2 means drift; 1 means unverified. It does not print connection credentials, query tenant rows, generate migrations or execute DDL. Even exit 0 does not replace restore/concurrency testing.

## Host-side Phase 0 database verification

When the agent sandbox cannot access Docker's Windows named pipe or the database security-filter device, run this block in normal PowerShell. Docker Desktop must be running with Linux containers, the backend virtual environment must contain the declared requirements, and the existing application database configuration must be available. Docker may download the PostgreSQL 17 image on its first run.

```powershell
Set-Location -LiteralPath 'C:\SK\Projects\beauty-saas\beauty-saas'
& '.\backend\.venv\Scripts\python.exe' '.\scripts\verify_phase0_environment.py'
```

Keep the backslash between `backend` and `.venv`. The `&` operator runs the quoted executable path; `backend.venv` is a different, nonexistent path.

The command:

1. Inspects the configured live database in a bounded read-only transaction.
2. Creates a uniquely labelled `postgres:17` container, exposing only an automatically assigned `127.0.0.1` port, with temporary in-memory database storage and synthetic credentials.
3. Replays the existing Alembic history into the empty disposable database and compares metadata.
4. Dumps that disposable database, restores it to a second disposable database and verifies a synthetic marker, migration revision and metadata.
5. Checks the container ownership label before stopping only its own container. It neither migrates nor dumps/restores/seeds/deletes the live salon database.

The JSON report is saved to `project-planning/evidence/phase0-environment.json`. Exit 0 means both checks passed; exit 1 means review is required. Inspect `failed_stage`, `reason`, schema differences and `cleanup` before retrying. A failed cleanup leaves a uniquely named disposable container for local inspection; verify its ownership label before removing it. Do not stop unrelated containers, apply schema differences automatically or disable security software. The rehearsal establishes empty-install and synthetic restore evidence; it does not establish restoration of a real production backup, business concurrency correctness or production readiness.

If npm reports `UNABLE_TO_VERIFY_LEAF_SIGNATURE` on a host using an organization-managed certificate authority, Node 24 can use the OS trust store for that process:

```powershell
$env:NODE_OPTIONS = "$env:NODE_OPTIONS --use-system-ca".Trim()
npm --prefix frontend ci
```

Only use the existing trusted OS certificate store; keep TLS verification enabled. The verified retry used this option and did not change npm's `strict-ssl` setting. The frontend stylesheet explicitly scans `src` and `index.html`; a clean copy and the current checkout now produce identical output files. See [clean-install evidence](../project-planning/evidence/phase0-clean-install.json).

## Rollback

These changes do not modify data or migration revisions. To roll back application behavior, restore only Phase 0 source/configuration files from the reviewed patch or commit, preserving unrelated existing edits. Restart the API. No database rollback is required. Keep SQL logging disabled even if an earlier application version is restored. The new optional environment variables can be removed to return to previous local host/port/CORS defaults.

If a new readiness probe causes load-balancer failures, investigate dependency availability and timeout before temporarily reverting the probe configuration. Do not replace readiness with unconditional success and describe the dependency as healthy.

## Implementation references

Structured URL handling and hidden SQL bind parameters follow the [SQLAlchemy engine configuration documentation](https://docs.sqlalchemy.org/en/20/core/engines.html). Explicit safe-suite discovery uses [pytest collection configuration](https://docs.pytest.org/en/stable/example/pythoncollection.html). These references support the implementation approach; local regression tests provide the project-specific evidence.

The disposable drill follows the PostgreSQL 17 [pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html) contracts and Docker's [container run options](https://docs.docker.com/reference/cli/docker/container/run/). The certificate option is documented in the [Node 24 CLI reference](https://nodejs.org/download/release/v24.20.0/docs/api/cli.html). Explicit CSS source registration follows [Tailwind source detection](https://tailwindcss.com/docs/detecting-classes-in-source-files).
