# API Standards, Endpoints & Integration Guidelines

## Purpose and ownership

Establish API contracts for first-party clients and integrations. **Accountable:** API/Backend Lead; contributors: architect, frontend, security and integration owners. Update with every contract change. Dependencies: architecture, data model, RBAC and requirement IDs.

## Standards

- Use versioned resource paths; JSON UTF-8; OpenAPI is generated, reviewed and checked for breaking changes.
- Derive tenant context from authenticated principal and validated host/domain. Ignore or reject client-supplied organization IDs that conflict.
- Scope branch operations through explicit authorized branch IDs. Enforce permissions in dependencies/services, not frontend menus.
- Use `401` unauthenticated, `403` authenticated but unauthorized, `404` for inaccessible resource where enumeration risk matters, `409` conflicts/idempotency, `422` validation, `429` rate limit, and stable error codes.
- Use cursor pagination for growing collections; bounded page size and consistent sort key. Avoid unbounded list endpoints and N+1 serialization.
- Require idempotency keys for booking creation, payment capture/refund, membership redemption, stock movement and provider webhooks.
- Define optimistic concurrency (`ETag`/version) for editable records; use DB transaction/locking for money, stock and availability invariants.
- Use UTC timestamps; include tenant/branch business timezone only as display/context metadata.
- Never log secrets, full payment credentials, passwords, health data, or unnecessary PII. Log request ID, actor, tenant, action and outcome safely.

## Endpoint contract template

```text
Operation ID / method / path / version:
Requirement / release / owner:
Purpose and supported roles:
Tenant/branch scope:
Request schema and validation:
Response schema and examples:
State transitions / transaction boundary:
Idempotency / concurrency:
Permissions / privacy classification:
Errors and recovery:
Audit/events/notifications:
Pagination/filter/sort:
Rate limits / SLO:
Deprecation and migration:
```

## Integration requirements

For each provider specify credentials/storage, signature verification, webhook replay window, retries/backoff, timeout, idempotency, reconciliation, provider outage behavior, data retention, regional availability and support owner. Webhook processing must be asynchronous, deduplicated and observable. External side effects should use an outbox or equivalent reliable delivery pattern.

## Endpoint domains

Platform/tenants; organization/branches; users/roles; employees; customers/leads/consent; catalog/prices; availability/appointments; billing/payments/refunds; membership/package; inventory/procurement; HR/payroll; marketing; reports/exports; audit and integrations. Exact OpenAPI paths must be generated from approved implementations; roadmap entries are not endpoint commitments.

## Update process

Changes require contract review, generated OpenAPI diff, permission/privacy review, consumer impact and compatibility plan. Breaking changes require versioning or a documented deprecation window. Include contract tests and examples in the release checklist.

## Branch resources and appointment allocation

- `GET /branch-operations/branches/{branch_id}/resources` lists rooms/equipment under `RESOURCE_VIEW`; create/update and weekly schedule replacement use `RESOURCE_MANAGE`.
- Weekly schedules accept zero or more branch-local intervals per weekday. Empty weekdays mean unavailable. Intervals are ordered and overlap-checked before atomic replacement.
- `GET /appointment-resources?branch_id=...` returns active resources to users with `APPOINTMENT_VIEW` for that branch.
- Booking and walk-in service lines accept `resource_ids`; assignment updates use `PUT /appointments/{appointment_id}/services/{service_id}/resources` and require `APPOINTMENT_UPDATE` for the appointment branch.
- The booking service validates branch/service ownership, resource schedule and conflict, and configured service-resource requirements. Walk-ins use the same validation path as scheduled bookings. Conflicts return `409`; malformed schedules return `422`.
- Apply migration `b8c4d2a7f610` and grant `RESOURCE_VIEW` / `RESOURCE_MANAGE` to the appropriate branch roles before enabling resource administration.

## Appointment-linked service checkout

- `GET /billing/appointments/{appointment_id}/checkout-context` requires `APPOINTMENT_VIEW` and `BILLING_CREATE` at the appointment branch. It returns only completed service lines and reports if the visit already has an invoice.
- Create the invoice through `POST /billing/invoices` with `appointment_id`, every completed service's `appointment_service_id`, and an idempotency key. The server rejects unresolved visits, mismatched branch/customer/service references, omitted completed services, and duplicate checkout.
- The invoice uses the appointment's booked service prices; optional retail items and split-tender payments continue through existing POS fields. Skipped services are excluded.
- Checkout serializes on the appointment row and uses a unique tenant/appointment constraint as the final duplicate guard. Each appointment service can appear on at most one invoice line.
- Apply migration `c8f3a91d2b60` after `b8c4d2a7f610` before using appointment checkout.
