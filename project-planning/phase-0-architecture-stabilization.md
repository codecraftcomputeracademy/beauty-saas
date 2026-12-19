# Phase 0 — Architecture Stabilization

**Started:** 12 November 2026. **Status:** complete; safe/clean-install/live-schema/disposable migration/restore gates passed on 13 November. See the [delivery and readiness record](phase-0-results.md).  
**Authority:** the owner's maturity-first roadmap supersedes the earlier feature-first release sequence. This phase preserves the React/FastAPI/PostgreSQL modular monolith.

## Current-state re-evaluation

The assessment findings were rechecked against the working source before implementation:

| Finding | Current evidence | Phase 0 response |
|---|---|---|
| F12 incomplete metadata | `app.model_registry` omits Lead and ServiceResourceRequirement; audit branch FK exists in migration but not ORM | Register Lead; retire the unused, unmigrated service-resource duplicate after host schema review; align existing constraints; add fresh-process metadata/mapper and migration graph regression checks |
| Configuration duplication | Runtime, legacy settings and Alembic each construct configuration; host/port hardcoded | One settings object and database URL contract, preserving current environment names and import compatibility |
| F11 sensitive SQL logging | Runtime engine unconditionally enables SQL echo | Opt-in local SQL logging, hidden bind parameters, production-safe default |
| Unsafe verification | Tests mix pure checks and hardcoded live-tenant mutation scripts; no default safe suite | Isolated test configuration, DB connection guard and explicit legacy test quarantine; preserve old files for deliberate conversion |
| Dependency/build reproducibility | Runtime imports Pillow and tests use httpx, neither declared; frontend has build but no explicit typecheck command | Declare required dependencies, retain lockfile, add repeatable baseline checks |
| No dependency readiness | `/health` always succeeds | Preserve liveness response; add bounded, sanitized database readiness and request correlation without changing business error payloads |
| Conflicting delivery roadmaps | Documentation still prioritizes new modules over workflow maturity | Establish one canonical Phase 0–10 sequence, mark previous release numbering historical, document gates and evidence |

Existing uncommitted application changes were recorded before editing and will be preserved. The nested repository can be inspected using explicit `--git-dir=.git --work-tree=.`; its local Git configuration is not changed by this phase.

## Dependencies and boundaries

There are no earlier maturity phases. Phase 0 establishes verification/configuration foundations needed by Phase 1. Existing business routes, permission names, employee-account rules, monetary calculations and workflow policies remain compatible. No new business module, entity or menu is introduced. The known privilege, scheduling and money findings remain tracked for their required phases and remain production-release risks.

No migration or seed will run against the configured salon database. Existing migration history is not rewritten. Schema verification against PostgreSQL must use a disposable environment. A successful source/build check does not imply a reconciled production schema.

## Incremental execution plan

1. **Baseline and planning:** record working tree, run the frontend build, inspect imports/tests/schema, publish this plan and the canonical maturity roadmap.
2. **Schema registration:** add missing model imports, restore the already-migrated audit FK in metadata, verify all declared tables and mapper relationships in a fresh process, verify one connected migration head. No DDL is required for these source corrections.
3. **Configuration:** consolidate existing settings, use structured SQLAlchemy URL construction for escaped credentials and configurable host/port, share it with Alembic online/offline paths, remove unconditional SQL echo and hide SQL bind values. Keep old imports as a compatibility re-export.
4. **Safe regression foundation:** make the default pytest invocation independent of `.env`, block unintended database connections, clearly isolate legacy tests that require named data, add meaningful metadata/configuration/startup/health regression tests, and retain safe existing arithmetic/storage/permission tests.
5. **Operational baseline:** retain `/health`; add bounded `/health/ready`, request IDs and sanitized error/access diagnostics; make CORS configurable with existing local defaults. Verify existing API contracts and startup.
6. **Repeatable verification and documentation:** add one baseline verification entry point, explicit frontend type checking, test/runtime dependency declarations, setup/troubleshooting instructions and CI where supported by the repository. Run checks, review the diff and publish a phase result with unverified gates stated explicitly.

Each increment must pass its relevant checks before the next depends on it. No sweeping page/service rewrite or migration autogeneration is part of this phase.

## Acceptance evidence

- All domain model tables are registered without relying on API import order; SQLAlchemy mappers configure successfully.
- Migration source graph resolves to one head, with no orphan revision; the audit branch constraint agrees with the existing migration.
- Runtime and Alembic use the same database URL; reserved characters in credentials are handled without string interpolation.
- Default tests do not read developer secrets or connect to the salon database; legacy DB-dependent coverage is reported, not silently claimed as passing.
- Existing safe invoice, shared-customer access and file-storage tests pass alongside new stabilization checks.
- Liveness stays backward compatible; readiness returns a bounded 503 for an unavailable DB and never returns connection details.
- Request correlation appears on normal/denied/failure responses without logging credentials, bodies, query values or database exception text.
- Frontend typecheck/build and backend startup/OpenAPI checks pass, with pre-existing failures distinguished from new regressions.
- Documentation lists changes, rollback, evidence, remaining risks and next-phase dependencies.

## Risks and architectural impacts

| Risk | Mitigation |
|---|---|
| Changing settings breaks local commissioning | Preserve existing POSTGRES/JWT names and local defaults; compatibility re-export; test paths and escaped credentials |
| Complete metadata exposes older physical drift | Do not autogenerate/apply changes; report live reconciliation as a separate gate |
| Test isolation hides legacy coverage | Explicit inventory/quarantine message and documented conversion queue; never label the safe suite as full integration coverage |
| Health checks exhaust a failing DB pool | Bound timeout; no schema mutation; separate liveness from readiness |
| Error logging leaks customer/credential data | Log route template, request ID, status and exception class only; preserve existing error contract |
| Existing working changes are overwritten | Small patches, initial inventory and final per-file diff review; no reset/cleanup/commit |
| Phase ordering is mistaken for release approval | Critical security/booking/payment findings remain release blockers until their respective phases are validated |

## Measurement and phase report

Assessment baseline: architecture **55/100**, overall product readiness **48/100**, security **38/100**; these are provisional review judgments, not measured certifications. Phase completion will report the same dimensions with evidence and limits; new tests alone cannot justify claiming production readiness.

The end-of-phase record must include improvements, debt removed, security and UX effects, modified files, database/documentation changes, test results, remaining risks, before/after scores and recommendation for Phase 1. If disposable-DB/restore/runtime evidence is unavailable, record that gate as pending rather than declaring the whole phase production-certified.
