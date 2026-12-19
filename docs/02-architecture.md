# System Architecture & Technical Design

**Status:** Target architecture framework. Use ADRs for decisions; do not treat this target as a claim that production infrastructure already exists.

## Purpose and scope

Describe system boundaries, domain ownership, trust boundaries, deployment, integration and quality attributes. Detailed schema is in `03-database-design.md`; endpoint contracts are in `06-api-specification.md`.

## Target context

```text
Customer web/mobile ─┐
Staff/admin web/mobile ├─ API gateway / edge controls ─ Application services
Partner integrations ┘                               ├─ PostgreSQL OLTP
                                                     ├─ Object storage
                                                     ├─ Job queue / outbox workers
                                                     ├─ Payment / messaging providers
                                                     └─ Analytics read model / warehouse
```

Start with a modular monolith with explicit domain boundaries; extract services only when ownership, load or release independence justifies it. Avoid premature microservices. Every integration must have a timeout, retry policy, idempotency strategy, observability and reconciliation path.

## Domain boundaries

1. Platform: tenants, plans, billing, entitlements, provisioning and platform support.
2. Organization: business profile, branches, timezone, currency, local setup and policies.
3. Identity & authorization: Users, authentication, session lifecycle, roles, permissions and grants.
4. Workforce: Employee, employment periods, assignments, schedule, attendance, leave, compensation and payroll integration.
5. Customer: Customer, contact points, consent, lead conversion, forms and history.
6. Catalog: categories, services, products, prices, taxes, skills and resources.
7. Operations: availability, appointment lifecycle, walk-ins, check-in and service delivery.
8. Commerce: invoice, tender, payment, refund, stored value, membership and package liability.
9. Inventory: suppliers, purchasing, receipts, stock ledger, transfer, consumption and valuation.
10. Growth: campaigns, loyalty, referrals and retention journeys.
11. Analytics: governed metric definitions, reports, exports and data products.

### Delivery ownership and module integration

Planning groups own bounded work across these domain boundaries; the proposed mapping and operating cadence are maintained in [`../project-planning/delivery-groups.md`](../project-planning/delivery-groups.md). Keep the initial product as one modular monolith with explicit module/data ownership, versioned API/event contracts and shared tenant/auth conventions. Groups may implement in parallel against mocks, but cross-domain writes must use an owning module's API/event or an explicitly approved transaction boundary. Integrate continuously in the shared environment; group boundaries do not bypass business dependency or release gates.

## Architecture standards

- Derive tenant identity from a validated tenant/domain mapping; never accept organization scope solely from a client-supplied body field.
- Require both application-level authorization and tenant-aware database relationships. Evaluate PostgreSQL RLS as defense-in-depth after transaction tenant context and connection-pool behavior are specified.
- Keep core modules in one deployable application initially; use an outbox for reliable cross-domain events and external side effects.
- Store money as fixed-precision decimal with currency and source snapshots. Do not mutate completed invoices/payments; use adjustments/refunds.
- Store timestamps in UTC and retain branch timezone for display and business-date reporting.
- Object storage must use tenant-scoped keys, encryption, malware scanning, access checks and short-lived signed URLs.
- Use managed secrets, TLS, environment-specific configuration, connection pooling, backups and restore drills. SQL parameter echo is development-only.
- Define SLOs, trace IDs, structured logs without secrets/PII, metrics, alert ownership and incident runbooks before GA.

## Quality attributes to set before launch

Availability and recovery objectives; p95 latency by workflow; peak booking/payment throughput; RPO/RTO; data retention and deletion; supported browsers/devices; accessibility; encryption; regional data residency; tenant restore/export; planned maintenance policy.

## Ownership / change process

**Accountable:** Principal/Solution Architect. Each material choice gets an ADR with context, options, decision, consequences, owner and review date. Update on new domain, provider, deployment topology, NFR or security boundary. Review with engineering, SRE/security, product and data owners.

## Content template

```text
ADR-XXX — Decision title
Status / date / owners:
Context and requirement IDs:
Options considered:
Decision and rationale:
Security / tenant / operational consequences:
Migration and rollback:
Metrics and review trigger:
```

## Dependencies

Depends on product requirements, jurisdiction, volume profile and threat model. Informs schema, API, test strategy, deployment and release acceptance.

## Phase 0 stabilization implementation — 12 November 2026

The modular monolith is preserved. `app.core.config` now owns settings and structured database URL construction for runtime and Alembic; `app.config` is a compatibility re-export. Complete model registration is used by both startup and migrations. Runtime connections use pre-ping, bounded connect/pool waits and hidden SQL bind parameters; echo is opt-in and prohibited in production mode. Request correlation and bounded DB readiness are in place. This is a baseline, not completed tenant/session/security modernization. See [the Phase 0 report](../project-planning/phase-0-results.md) and [runbook](phase-0-runbook.md).


## Phase 6 — 27 November 2026

Phase 6 retains the modular monolith. Stock/purchasing commands reuse the atomic outcome pattern. Shared intent hashing accepts domain precision while retaining financial fingerprints. Shared browser recovery retains separate domain/user/tenant namespaces.


## Phase 8A — 29 November 2026

Phase 8A adds typed, append-only membership policy versions within the existing modular monolith. One organization-scoped transaction lock coordinates organization defaults, branch override grants and purchase snapshot preparation. Each override grant has a generation; revocation followed by regrant cannot revive dormant branch values. This is policy infrastructure, not a released sale/redemption workflow.

## Phase 8 integration — 7 December 2026

The existing modular monolith now connects immutable benefit plans/policies to customer contracts and append-only benefit events. Purchase, collection, correction and recovery reuse billing's financial command and tender/credit/return mechanisms. Account locks serialize quantity/value changes with service billing; original financial identity and published terms remain protected. Server preview shares the redemption state and Decimal calculation services. No second wallet or payment engine is introduced. See ../project-planning/phase-8-results.md for accepted scope and operational limits.


## Phase 9A customer access — 9 December 2026

Phase 9A introduces a distinct customer principal under customer/portal, with separate JWT audience/signing context and permanent Customer linkage. Credentials never become staff Users. Existing Argon2, shared throttling, tenant resolution and configuration audit infrastructure are reused. Scheduling policy resolution is shared; customer booking mutations remain a subsequent increment.

## Phase 9 completion — 11 December 2026

Customer booking now reuses BookingService, allocation locks and shared booking creation persistence. Separate customer principals never impersonate staff. Policy publication uses an exclusive tenant scheduling-policy lock; customer confirmation holds the shared lock and reviews current terms. Immutable account-owned operation receipts bind retries to original intent. Owned financial responses are explicit allowlists over existing invoices, deposits and contract projections. See ../project-planning/phase-9-results.md.

## Phase 10 portable runtime — 12 December 2026

The modular monolith and shared PostgreSQL design remain. Production staff/customer API calls default to the current origin, with request-host-bound tenant authentication. A portable launcher supplies bounded worker/concurrency settings and safe JSON logging. Exact schema-head readiness, configured connection/query budgets and a stable persistent storage root are deployment contracts. No cloud provider, RLS retrofit, new service or schema migration is introduced. See [operations](phase-10-operations.md) and [progress](../project-planning/phase-10-progress.md).
