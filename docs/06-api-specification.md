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

## Phase 0 operational contracts — 12 November 2026

Existing business routes and HTTP permission/validation bodies are preserved. `GET /health` remains `200 {"status":"ok"}`. `GET /health/ready` performs a bounded database connectivity probe and returns 200 ready or 503 not_ready, with no connection details. Application responses receive server-generated `X-Request-ID`, exposed to configured CORS origins; CORS preflight remains handled by CORS middleware. Unexpected unhandled errors now return generic JSON `{"detail":"Internal server error"}` with correlation. No new business API/version or permission schema is introduced. See [the runbook](phase-0-runbook.md).

## Phase 1 access contract — 13 November 2026

`GET /users/me/access` adds `organization_grants` (actual organization authority), `branch_grants` (direct grants keyed by branch UUID), and `shared_customer_permission_codes` (approved shared-customer navigation). Existing `permission_codes` and `organization_permission_codes` remain navigation unions for compatibility; the latter legacy name must not be treated as organization-wide authority. Branch effective authority combines organization grants with that branch's direct grants, and the server must validate the requested active branch on each operation.

`GET /role-assignments/branches` requires organization USER_VIEW and returns only active tenant branch `id`, `code`, `name`, `status` for account administration. Assignable-role lookup accepts ROLE_ASSIGN in an effective tenant scope or organization ROLE_VIEW; mutation services validate both current and requested scope and permission ceilings. `POST /configuration/permissions/register` now returns 410: global permission definitions are managed by system provisioning, never a tenant action. Role preview keeps its response shape while excluding ineffective assignments.

### Identity and administration at revision `3a71d4be920c`

| Operation | Client contract |
|---|---|
| `POST /auth/login` | Use the tenant hostname, username and password. Success creates a named server session. Invalid credentials return 401. A shared attempt budget returns 429 with `Retry-After`. |
| `POST /auth/logout` | Authenticated, including during forced password change. Revokes the current named session and returns 204. |
| `PATCH /users/me/password` | Submit `current_password` and `new_password`. Success revokes the account's sessions and requires signing in again. |
| `POST /users/{user_id}/password-reset` | Requires organization `USER_PASSWORD_RESET`, a permitted target, `actor_password` and `temporary_password`. Next sign-in is limited to password change or logout. |
| Protected business requests | Validate token signature, issuer, audience, expiry, tenant host, active account and persisted session. Former sessions require a fresh login after upgrade. |

Sensitive administration permissions and optional feature behavior are defined in the [RBAC contract](07-rbac-permissions.md).

## Phase 2 scheduling contract

Appointment and walk-in writes reserve employee time across the tenant and physical resources within their branch. Reserved intervals include their start and exclude their end. Use the existing service employee/resource replacement endpoints with the complete proposed set. Repeated IDs within a booking service input return 422. A booking conflict or a transient transaction conflict returns 409; keep the draft for review and retry.

`GET /appointment-staff?branch_id=<id>&on_date=YYYY-MM-DD` looks up effective staff assignments for that branch-local date. Omitting the date uses today at the branch. Walk-in conversion retains the visit ID; the queue record remains available as converted history. Completed visits use the existing billing checkout context, which includes only completed services. [Phase 2 acceptance](../project-planning/phase-2-results.md)

## Phase 3A financial command contract

All invoice, payment, deposit-receipt and correction POST commands require a UUID idempotency_key. The original body, target and branch are fingerprinted; a successful replay returns the original response without another write. Changed intent returns 409. GET /billing/commands/{key} waits behind the operation lock and returns COMMITTED plus the original response, or NOT_COMMITTED. Current tenant and branch authorization still apply.

POST /billing/customers/{id}/deposits/receipts accepts amount, method, reference and key under BILLING_CREATE. Noncash tender requires a reference. The existing adjustment route now requires BILLING_DEPOSIT_CORRECT and a nonzero amount/reason/key. Invoice price, discount and nonzero manual tax changes require their respective BILLING_PRICE_OVERRIDE, BILLING_DISCOUNT and BILLING_TAX_OVERRIDE grants. GET /billing/invoices/{id} requires BILLING_VIEW. Read-only billing context supports view-only branches.

Appointment checkout must match completed source quantities and prices. New customer display snapshots are immutable. See the [phase progress](../project-planning/phase-3-progress.md) for limits and acceptance status.

## Phase 3 correction and reconciliation commands
All new POST bodies include an idempotency_key UUID. Recovery GET /billing/commands/{key} requires the original action's branch permission.
- POST /billing/invoices/{id}/credits: BILLING_REFUND; kind CREDIT or VOID, amount, meaningful reason, original-payment returns (payment_id, amount, reference), optional return_all_retail. Full physical retail return also requires INVENTORY_ADJUST.
- POST /billing/invoices/{id}/payments/{payment_id}/reverse: BILLING_REFUND; amount/reason/reference. Reopens debt without deleting the original payment.
- POST /billing/deposit-receipts/{id}/refunds: BILLING_REFUND; amount/reason/reference. The source must be a tender-backed receipt.
- GET/POST /billing/branches/{id}/settings: BILLING_POLICY_MANAGE; default_tax_rate_percent and allow_credit_sales.
- GET /billing/branches/{id}/reconciliation?business_date=YYYY-MM-DD: BILLING_VIEW; branch-local totals, preview fingerprint and close history.
- POST /billing/branches/{id}/close/{date}: BILLING_CLOSE; preview_fingerprint, opening_float, counted amounts for CASH/CARD/UPI/BANK_TRANSFER/OTHER, optional reason (required for variance).
- POST /billing/closes/{id}/reopen: BILLING_CLOSE; meaningful reason.

Invoice create accepts omitted tax_rate_percent to inherit branch policy. A supplied different rate requires BILLING_TAX_OVERRIDE. Carry-forward requires balance_invoice_ids and expected_carried_balance. Stale selections return 409. Invoice reads include credited_amount, credited_tax_amount, effective_total and net paid/balance. Detail reads include immutable credits/returns and each original payment's returned_amount.

## Phase 4 operational dashboard reads
- GET /dashboard/context: authenticated; active own branches accessible through APPOINTMENT_VIEW, BILLING_VIEW or BILLING_CREATE. Returns branch time zone, currency and local today. No personal/financial data.
- GET /dashboard/operations?branch_id=UUID&business_date=YYYY-MM-DD: APPOINTMENT_VIEW at that branch. Returns exact daily visit status/origin counts, current deduplicated waiting queue, up to 30 actionable visits, work_total, list_limit and generated_at.
- GET /dashboard/finance?branch_id=UUID&business_date=YYYY-MM-DD: BILLING_VIEW. Reuses the governed single-branch sales report; includes current outstanding count, up to 30 oldest invoice references and the selected day's close state.
- GET /appointments adds optional appointment_id, preserving tenant/branch/date filters and permission checks. Used for a specific dashboard visit beyond the list window. Existing clients remain compatible.
Frontend drilldowns carry branch/date/visit/invoice identity into existing appointment and billing screens. There is no new dashboard write API or permission bypass. Refresh timestamps do not assert a database-wide consistent snapshot.

## Phase 5 customer lifecycle contract

GET /customers and /leads accept server q/status/offset/limit; customers also accept sort. GET /customer-relationships searches both names/type using joins. include_total=true returns {items,total} (customers and relationships also include offset/limit); absent retains array response. Customer lookup by id and /customers/matches support explicit duplicate review. Phone comparison strips punctuation and an explicit 00 prefix without guessing country; LIKE wildcards are escaped. Alias queries return the retained identity.

Customer/lead PATCH and status require expected_updated_at from the read. Conflicts return 409 and require review. Customer writes accept allow_shared_contact=false by default. POST /leads/{id}/convert requires LEAD_UPDATE and either CUSTOMER_CREATE with customer_code or CUSTOMER_VIEW with existing_customer_id; exactly one target. New conversion requires expected_updated_at, performs an atomic link, and an identical retry returns the original link. Ordinary lead writes cannot set CONVERTED.

GET /customers/{id}/workspace exposes authorized history kinds. /history accepts kind CHANGES|VISITS|INVOICES|LEADS and paging; visits/invoices independently filter branch permissions, leads require organization LEAD_VIEW. POST /customers/{id}/merge requires org CUSTOMER_MERGE, target_customer_id, expected_source_updated_at, expected_target_updated_at and reason; only unused sources qualify.

GET /customers/{id}/consents exposes current contacts/decisions plus 50 recent events. POST requires CUSTOMER_UPDATE with contact_point_id, purpose APPOINTMENT|MARKETING, channel SMS|WHATSAPP|EMAIL|CALL, decision GRANTED|DENIED, evidence and expected_event_id (null for first decision). Unknown is not granted; contact replacement appends withdrawal, and concurrent/stale decisions require review. No sending endpoint is introduced.


## Phase 6 — 27 November 2026

Phase 6 counts require expected_revision per line; supplier/order edits require expected_updated_at; PO creation/closure require idempotency_key; closure also requires reason. Added scoped recovery, operational lookups, reconciliation and receipt history. Full contract: contracts/commerce-supply.md. Coordinated API/frontend rollout required.


## Phase 7 — 27 November 2026

Individual employee mutations require If-Match = reviewed Employee.updated_at and return X-Employee-Revision; missing/stale review uses 428/409. GET /employees remains compatible; /employees/directory adds search/status/offset/limit with items/total. /employees/{id}/history returns periods, bounded open work and non-sensitive summaries. /employees/lookups/workspace reports compensation capability availability.


## Phase 8A — 29 November 2026

Policy governance: GET /memberships/policies/context returns authorized scopes; GET /memberships/policies reads organization defaults or ?branch_id=... effective values; PUT at the same path requires expected_revision, expected_organization_revision, values and reason. Organization writes also supply overridable_keys; branch writes replace only permitted overrides. GET /memberships/policies/history supports branch_id, offset and limit. Stale review returns 409; forbidden override authority returns 403/422. No Phase 8 purchase/redemption endpoint is released in 8A.

## Phase 8B plan prerequisite — 30 November 2026

GET /memberships/plans/context returns organization access, management authority and permitted branches. GET /memberships/plans accepts kind, branch_id, literal name/code search, include_archived, offset and limit; returns items/total/can_manage. GET /memberships/plans/lookups is organization-administrator-only and pages active service choices.

POST /memberships/plans requires unique code, definition and reason. PUT /memberships/plans/{id} requires expected_revision, replacement definition and reason; appends a published version. PUT /memberships/plans/{id}/status accepts expected_revision, ACTIVE/ARCHIVED and reason. GET /memberships/plans/{id}/versions pages immutable history for organization readers. Stale writes return 409. Branch readers cannot publish or read organization history.

Definitions contain kind, name, description, currency_code, validity_days, price, discount_percent, eligible_branch_ids and components. Memberships require a positive all-services percentage and no components. Packages require unique service_id, integral quantity and allocated_value for each row; summed row allocations must equal price. A row amount covers all its visits. Selected branches must be active/same tenant/same currency; component services must be active and offered at every selected branch.

This prerequisite exposes plan administration only. Purchase/payment activation and redemption endpoints are not released.

## Phase 8 customer benefits — 7 December 2026

| API | Contract |
|---|---|
| GET /memberships/accounts/context | Active authorized branches; can_sell requires both sale and invoice authority plus commissioning |
| POST /memberships/accounts/quote | branch_id, customer_id, plan_id; returns current plan_version_id and quote_hash with frozen terms; requires explicitly saved org policy |
| GET /memberships/accounts | customer_id, branch_id, offset, limit; scoped items and exact total |
| GET /memberships/accounts/{id} and /history | branch_id required; history paginated and independently branch-scoped |
| POST /billing/invoices | Existing command; benefit_purchase contains plan_id, plan_version_id, quote_hash for a dedicated customer purchase |
| POST /billing/benefit-preview | Invoice-shaped request; authoritative read-only pricing and eligibility, no consumption |
| POST /memberships/accounts/{id}/pause, /resume, /branches | idempotency_key, expected_revision, reason; days or eligible_branch_ids where appropriate |
| GET /memberships/accounts/{id}/cancellation-quote | Returns revision (send as expected_revision), quote_hash, credit/tax/refund and available original payments |
| POST /memberships/accounts/{id}/cancel | Reviewed revision/hash/reason/key and returns bound to original payment IDs |
| POST /memberships/accounts/{id}/reverse-payment | Reviewed revision/reason/key, payment_id, amount and tender reference |
| POST /billing/invoices/{id}/restore-benefits | Reasoned command; fully corrected service bill or zero charge; restores original evidence once |

Ordinary invoice service lines may supply package_account_id and integer package_quantity no greater than delivered quantity. Header membership_account_id applies governed service discounts. Coverage is returned as prepaid_amount, separately from discount_amount. /billing/commands/{key} recovers the original command result after rechecking current authority. Optional absent fields retain ordinary historical request fingerprints. 409 means refreshed terms/revision/availability are required; transport uncertainty must retry the same key and intent. See phase-8-rollout.md.


## Phase 9A customer access — 9 December 2026

Customer endpoints use /portal: context, invitation/preview, activate, login, logout, me, recovery/request, recovery/complete, recovery/email, recovery-email, recovery-email/verify, recovery-code and password. Staff controls live under /customers/{customer_id}/portal-account with invitation, recovery, recovery/{challenge_id}/approve, recovery-in-person and status. Proofs use request bodies; responses are no-store; customer-owned authentication is not a staff permission bypass.

## Phase 9 complete customer workflow — 11 December 2026

All routes below require current_customer (host-bound tenant, active customer/account and revocable customer session). They never accept customer_id as an ownership selector. List routes expose exact totals and bounded limit/offset pagination; response allowlists exclude internal notes, staff IDs and tender references.

| Route | Purpose |
|---|---|
| GET /portal/branches | Active own-tenant branches and online-booking state |
| GET /portal/services?branch_id=&q= | Active priced branch service search |
| GET /portal/appointments and /{id} | Own retained visits, reviewed revision and allowed actions |
| POST /portal/availability | Branch-local time validation, real allocation check and reviewed quote; optional owned appointment for reschedule |
| POST /portal/appointments | Confirm current quote with operation_key; server allocates staff/rooms |
| POST /portal/appointments/{id}/reschedule | Original branch/services/prices; expected_revision and current quote required |
| POST /portal/appointments/{id}/cancel | Reviewed eligible visit cancellation, reason and operation_key |
| GET /portal/commands/{key} | Own original committed scheduling response |
| GET /portal/invoices and /{id} | Own bill list and printable receipt data, including corrections/returns/transfers |
| GET /portal/balances | Own outstanding/deposit totals by branch and currency |
| GET /portal/deposits | Own paginated deposit journal, without staff reasons/references |
| GET /portal/benefits | Own funded contract status, expiry, eligibility and remaining units |

New customer bookings require customer_booking_enabled. Branch cutoff/window/interval and confirmation policy are enforced under transaction locks. Availability is advisory. 409 requires renewed review; transport uncertainty retries the identical request/key or reads its committed result. Customer financial writes are not provided. Existing PUT /appointment-settings now requires APPOINTMENT_POLICY_MANAGE at the appropriate scope; APPOINTMENT_UPDATE is insufficient.

## Phase 10 transport and readiness contract — 12 December 2026

Staff `/auth/login` retains its body schema, but a supplied hostname must match the HTTP request hostname. A conflicting body/forwarded-host hint returns generic 401 before issuing a session. Correctly addressed clients remain compatible. `/health` remains independent process liveness; `/health/ready` also checks the exact packaged Alembic head and returns sanitized 503 on schema incompatibility. Successful readiness includes `checks.schema = "ok"`.

API responses use no-store, no-referrer and nosniff headers. Pool/statement/lock timeouts produce sanitized 503 with Retry-After, where no response has started. Clients must query a committed operation result before retrying the same command key. The intended production routing is same-origin HTTPS with explicit allowed hosts; see [portable operations](phase-10-operations.md).
