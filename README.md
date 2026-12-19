# Beauty & Salon SaaS

React/TypeScript frontend, FastAPI/SQLAlchemy backend and PostgreSQL 17. Development now follows the [maturity-first roadmap](project-planning/roadmap.md), starting with [Phase 0 architecture stabilization](project-planning/phase-0-architecture-stabilization.md). Existing module descriptions are capability references, not approval to expand scope.

## Local setup

Use Python 3.14 and Node 22. Install the backend dependencies in a virtual environment and frontend dependencies from the lockfile:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
Set-Location frontend
npm ci
```

Linux/macOS use `backend/.venv/bin/python`. Preserve an existing root `.env`; for a new installation only, copy `.env.example` to `.env` and replace its development placeholders. Runtime and Alembic read the root `.env` independent of launch directory. Existing POSTGRES/JWT environment names remain supported; environment variables override the file. Never put secrets in Git, issue descriptions or test fixtures.

From `backend`, run `.venv/Scripts/python.exe -m uvicorn main:app --reload`. From `frontend`, run `npm run dev`. `VITE_API_BASE_URL` selects the frontend API endpoint; its existing development fallback is `http://test-beauty.localhost:8000`. Configure the organization hostname consistently with the application tenant records.

Do not run migrations or provisioning against an existing database until its backup, current revision and reviewed change plan are confirmed. Commissioning assets remain in [organization-onboarding](organization-onboarding/README.md).

Before testing sign-in, check `/health/ready` on the API host. An incompatible schema means the running code and database need to be aligned. Staff sign-in returns 503 before checking credentials or consuming an attempt in that case. From the repository root, run `backend/.venv/Scripts/python.exe backend/scripts/diagnostics/check_schema.py` to compare the installed and expected migrations without changing data. A passing disposable rehearsal leaves the configured database at its original revision. After a reviewed upgrade, verify readiness again.

## Verification

From the repository root:

```powershell
backend/.venv/Scripts/python.exe scripts/verify_baseline.py
```

This runs the safe backend suite and TypeScript/production frontend build. The test suite supplies synthetic settings, isolates file storage and rejects SQLAlchemy database connections before the driver connects. It does not need `.env` or a PostgreSQL service. Existing seeded/manual DB scripts remain in `backend/tests` but are outside default discovery until converted to disposable fixtures. They are not claimed as passing integration coverage. Do not invoke those scripts directly against the salon database.

Backend only: from `backend`, `.venv/Scripts/python.exe -m pytest -q`. Frontend only: from `frontend`, `npm run typecheck` or `npm run build`. The build includes type checking. GitHub Actions has the equivalent safe baseline workflow; it runs only when the repository is pushed there.

Read the [Phase 0 runbook](docs/phase-0-runbook.md) for configuration, diagnostics, pending live checks and rollback. Passing this baseline does not certify RBAC, payment concurrency, migrations, backup restoration or production readiness.

## Current maturity delivery — 12 December 2026

Phase 9 customer self-service engineering acceptance is complete: [delivery and evidence](project-planning/phase-9-results.md), [deployment and operator workflow](docs/phase-9-rollout.md). Source head is e41b3f52a9c6 (95 tables). This does not assert that the salon database has been upgraded.

Phase 10 — Multi-Branch Enterprise Readiness has completed its portable engineering scope: [delivery and remaining deployment gates](project-planning/phase-10-results.md). Hosting remains portable. See the [execution plan](project-planning/phase-10-execution-plan.md), [progress](project-planning/phase-10-progress.md), and [portable operations guide](docs/phase-10-operations.md). Production frontend releases use `python scripts/build_frontend.py` so a developer's local API URL cannot silently enter the bundle. The portable API launcher is `python scripts/run_api.py`; deployment preflight is `python scripts/check_deployment.py`. Use the project virtual-environment interpreter and review the guide before production use.
