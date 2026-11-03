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
