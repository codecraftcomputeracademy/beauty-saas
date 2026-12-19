# Phase 0 — Stabilization delivery and readiness record

**Date:** 12 November 2026; verification retry 13 November 2026.  
**Status:** Phase 0 complete on 13 November 2026. Safe baseline, clean-install, live-schema, disposable migration and synthetic restore gates passed. Phase 1 may proceed. No production-release approval is implied.

## What improved

- Runtime and Alembic share one settings/database URL contract, including host/port and reserved-character-safe credentials. Existing environment names and the legacy settings import remain compatible.
- All **77 supported domain tables** register in a fresh process. The initial 78-table source inventory included an unused, unmigrated service-resource model; the host schema review established that the migrated branch-specific model is the active implementation. The obsolete model was retired. ORM relationships configure and PostgreSQL table definitions compile without relying on API import order.
- Audit-event metadata now includes the same tenant/branch FK already specified by migration `e4b82d6f1a30`.
- SQL echo defaults off, production rejects enabling it, and bind parameters are hidden. Settings repr and validation text do not display secret values.
- Existing `/health` liveness remains compatible. `/health/ready` checks the DB with a timeout and returns sanitized 503 responses on failure.
- Requests receive server-generated correlation IDs. New middleware logs route templates/status/duration without bodies, tokens, query values or exception messages. Unexpected failures use a generic JSON error; existing HTTP permission/validation responses remain unchanged.
- The default test suite uses synthetic configuration and temporary storage; a pre-connection guard blocks SQLAlchemy database access even when a legacy DB test is explicitly selected.
- One verification command runs safe backend checks and the frontend typecheck/build. A GitHub Actions workflow records the same gate, ready to run on push/PR.
- The maturity-first Phase 0–10 roadmap is now canonical; earlier feature-first numbering is explicitly historical.
- Fresh Python/npm dependency installations now pass the safe baseline. Tailwind scans explicit application sources so checkout location and surrounding files cannot change the generated utility stylesheet; all 23 build output files match the existing installation byte for byte.
- A host-side verification command inspects the live schema read-only and rehearses migrations/backup/restore in a uniquely labelled, loopback-only disposable PostgreSQL container. Eight safety tests cover port validation and container ownership before cleanup.

## Technical debt removed

Removed duplicate settings initialization and hand-built runtime/migration URL strings, stale Alembic implementation blocks, missing explicit model registration and one known metadata/migration mismatch. Declared the existing Pillow runtime and httpx test dependencies, pinned PyJWT to the already-tested installed version, and normalized the requirements file to UTF-8. Existing file-storage main-script assertions now participate in automated verification. Added an explicit frontend typecheck command without changing frontend dependencies or business UI.

Large feature pages, route-heavy domain logic, other schema drift and seeded/manual test scripts remain. They were not rewritten or removed to inflate the completion claim.

## Security and UX outcomes

Security improved through safer SQL diagnostics, secret-conscious configuration, bounded dependency probes and prevention of accidental test access to salon data. The new request ID supports diagnosis without exposing raw backend exceptions.

No screen layout or business action changed. Existing frontend behavior built successfully before and after the work. Operator-facing error details for known HTTP errors remain compatible; support can correlate an unexpected failure by request ID. UX maturity is therefore unchanged rather than credited for an untested redesign.

Role delegation, privileged password reset, session revocation, permission consistency and field-level access findings remain open for **Phase 1**. These are still production risks.

## Verification performed

| Check | Result |
|---|---|
| Frontend baseline before changes | TypeScript and production build passed |
| Final safe baseline command | Passed |
| Backend regression tests | **53 passed**, 3 warnings in a fresh Python environment, including four schema reconciliation regressions |
| Registered metadata | **77/77** supported domain tables in an isolated Python process; unused duplicate model retired |
| Mapper and FK resolution | Passed; PostgreSQL table DDL compiles without executing it |
| Migration source graph | One connected head; no duplicate/orphan revision detected |
| Runtime/API smoke | OpenAPI generated; checked business routes remain, operation IDs unique; unauthorized employee requests still return 401/403 |
| Health behavior | Liveness, ready/unavailable/timeout, cancellation and sanitized failure checks passed |
| Correlation/CORS | Unique server IDs, preserved 403 response, sanitized 500, configured origin exposure and untrusted-origin denial passed |
| Test safety | Actual engine connection rejected before driver access; synthetic test DB/settings verified |
| Existing business checks | Invoice discounts/tax, shared-customer permission helper, capability metadata/factory and storage isolation checks passed |
| Python syntax | 344 backend Python files parsed successfully |
| Frontend explicit typecheck and final build | Passed; final Vite build processed 44 modules |
| Installed dependency consistency | `pip check`: no broken requirements |
| Diff whitespace check | Passed; Git reports existing LF/CRLF conversion notices |
| Clean dependency installation | **Passed**: fresh Python 3.14.7 venv, pip install/check, 49 tests; fresh `npm ci`, TypeScript and Vite build; all 23 output files have identical SHA-256 hashes across installations |
| Hosted CI | Workflow declared; hosted execution not performed |
| Installed database comparison | **Passed**: installed/source head `f28a1d6c9b40`, 77 registered tables, no differences reported after reconciliation |
| Disposable PostgreSQL rehearsal | **Passed**: full migration replay and final metadata comparison, no differences reported |
| Synthetic backup restore | **Passed**: marker, migration head and restored schema match; owned container cleanup verified |
| Real backup restore / concurrency / role browser UAT / load | Not performed; separate operational/business release gates |

The initial asynchronous test attempt was blocked by Windows loopback socket restrictions; network permission resolved test execution. A subsequent run passed 38 tests and failed three storage cases because the OS temporary directory denied writes/cleanup. Re-running with a writable, Git-ignored project `.test-tmp` directory passed all 41 without removing assertions or suppressing cleanup failures.

On 13 November, the clean npm install initially failed certificate verification. Node's `--use-system-ca` allowed the existing OS trust store to validate the connection; TLS verification remained enabled. The clean build exposed environment-dependent Tailwind scanning (78,368 versus 47,520 CSS bytes). Explicit sources restored the original 47,520-byte stylesheet without changing its hash and made every output file identical across both installations. See [clean-install evidence](evidence/phase0-clean-install.json).

The agent environment cannot access Docker's Windows named pipe or the database security-filter device. The user ran the host-side command successfully after correcting a PowerShell path error. The [initial host report](evidence/phase0-environment-before-reconciliation.json) established matching live/source heads and successful empty migration replay and synthetic backup/restore, but reported metadata drift. Source inspection confirmed that no migration created the unused `ServiceResourceRequirement` and no runtime path used it; scheduling uses `BranchServiceResourceRequirement`. Retired the obsolete declaration and aligned the employment deletion restrictions/checks, account-link actor FK and lead status index with the existing published migrations. No migration/history/data change is needed. Four regressions compare these metadata definitions with recorded migration operations, without executing DDL or seed SQL. The [final host report](evidence/phase0-environment.json) passes all three schema comparisons with no differences, and confirms successful owned-container cleanup.

Warnings retained visibly: Starlette's httpx compatibility deprecation, an AnyIO alias deprecation and the existing billing `Field(ne=0)` Pydantic deprecation. The billing field merits explicit zero-adjustment validation in Phase 3; this phase does not claim that declaration enforces nonzero amounts.

## Database changes

**No new migration created or applied to the salon database. No tenant rows, grants, accounts or configuration data changed.** Model definitions now match the published employee/lead/audit constraints, and the unused unmigrated resource model was removed. The user-run rehearsal applied existing migrations only to a disposable database and restored only its synthetic dump. The live diagnostic remained read-only.

## Files changed by this phase

Paths are relative to the application root. Existing unrelated uncommitted application changes were preserved and are excluded from this list. No commit was created.

| Area | Files |
|---|---|
| Settings/database | `backend/app/config.py`; `backend/app/core/config.py`; `backend/app/database.py`; `backend/app/migrations/env.py` |
| Model coverage | `backend/app/model_registry.py`; `backend/app/modules/configuration/models/configuration_audit_event.py` |
| Schema reconciliation | `backend/app/modules/employee/models/employee_employment.py`; `backend/app/modules/employee/models/employee_user_link.py`; `backend/app/modules/customer/models/lead.py`; retired `backend/app/modules/catalog/models/service_resource_requirement.py`; `backend/tests/unit/test_schema_reconciliation.py` |
| Operations | `backend/app/core/health.py`; `backend/app/core/request_context.py`; `backend/main.py`; `backend/scripts/diagnostics/check_schema.py` |
| Tests | `backend/conftest.py`; `backend/pytest.ini`; `backend/tests/unit/test_configuration.py`; `backend/tests/unit/test_model_registry.py`; `backend/tests/unit/test_operational_contracts.py`; `backend/tests/unit/test_storage_regressions.py`; `backend/tests/unit/test_phase0_rehearsal_safety.py` |
| Build/setup | `backend/requirements.txt`; `backend/requirements-dev.txt`; `frontend/package.json`; `scripts/verify_baseline.py`; `.github/workflows/maturity-baseline.yml`; `.env.example`; `.gitignore` |
| Retry/build evidence | `frontend/src/assets/css/global.css`; `scripts/verify_phase0_environment.py`; `project-planning/evidence/phase0-clean-install.json` |
| Setup/runbook | `README.md`; `docs/phase-0-runbook.md`; `docs/README.md` |
| Canonical technical docs | `docs/02-architecture.md`; `docs/03-database-design.md`; `docs/06-api-specification.md`; `docs/09-testing-strategy.md`; `docs/10-implementation-log.md` |
| Maturity planning | `project-planning/roadmap.md`; `project-planning/phase-0-architecture-stabilization.md`; `project-planning/phase-0-results.md`; `project-planning/archive/feature-first-roadmap.md` |
| Next-phase preparation | `project-planning/phase-1-security-rbac-plan.md` (plan only; no Phase 1 implementation) |
| Superseded numbering notices | `docs/04-modules-roadmap.md`; `project-planning/releases.md`; `project-planning/sprint-plan.md`; `project-planning/dependency-matrix.md`; `project-planning/delivery-groups.md`; `project-planning/governance.md` |

## Readiness before and after

These remain provisional architecture-review judgments with approximately ±10 points uncertainty, not certification. The original score weighting is retained. Improvement reflects observable foundation changes, not feature count.

| Dimension | Before | After | Basis |
|---|---:|---:|---|
| Architecture | 55 | **60** | Consistent configuration/metadata and repeatable verification; no new runtime topology |
| Security | 38 | **39** | Reduced diagnostic/test exposure; critical RBAC/session risks unresolved |
| Scalability | 42 | **42** | Timeouts/pre-ping aid operation; no load/restore evidence to justify a scale-score increase |
| Workflow | 52 | **52** | Business workflow defects remain assigned to the required phases |
| UX | 60 | **60** | Existing UI preserved; no new usability measurement |
| Competitive | 32 | **32** | No feature expansion |
| Overall product readiness | 48 | **50** | Same weighted method, rounded; still below production-ready threshold |

Architecture subratings: maintainability 52→64, extensibility 62→64, modularity 58→64, performance 48→48; mean 55→60. These estimates do not override unresolved high-severity release risks.

## Gate closure and next-phase recommendation

All Phase 0 entry/exit checks are now satisfied: clean installs and the safe baseline pass; the user-run host report confirms live schema agreement, migration replay and synthetic restore. Scores above remain conservative estimates; this evidence closes the foundation gate without resolving the known security, financial or scheduling release risks. The schema check excludes server-default comparison and does not replace production-backup, concurrency or operator UAT.

The Phase 0 gate review passed. Continue with **Phase 1 — Security & RBAC**. Start by rechecking F01–F04 and F11: delegation ceilings, protected owner reset, one scope/validity evaluator, independent authorized page loading and session revocation. Publish its implementation plan before edits. Scheduling conflicts remain Phase 2 and financial correctness Phase 3; critical defects remain launch blockers throughout.

The [Phase 1 execution plan](phase-1-security-rbac-plan.md) is now prepared from a fresh source review. It includes the missing old-scope/system-role protection during assignment replacement, delegation ceilings, session lifecycle, truthful access previews and independent page loading. Implementation can now begin with increment 1A; later increments retain their own tests and migration review.

Rollback and local commands are documented in the [runbook](../docs/phase-0-runbook.md). The system remains a functional prototype with a stronger verification foundation; this record is not a production-release certificate.
