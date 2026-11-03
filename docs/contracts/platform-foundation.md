# Group A — Platform & Enablement Contract

**Status:** Proposed baseline; implementation and schema must be reconciled before consumer teams treat this as a stable API.  
**Owner:** Platform/Backend Lead. **Approvers:** Principal Architect, Security/Privacy, Product Owner.  
**Scope:** tenant context, organization/branch scope, identity and authorization primitives, capability availability, audit, shared integration behavior. This contract does not define salon-domain records such as employees, appointments, invoices or inventory.

## Ownership and trust boundaries

- Organization is the tenant boundary. Tenant context comes from the validated request host/domain and authenticated principal; a client-supplied organization ID cannot override it.
- Branch-owned operations must resolve an active branch belonging to the tenant and verify the user's effective branch grant for the requested action.
- Identity owns credentials, account status, principal type and token/session lifecycle. Employee owns workforce personal/employment data. Role assignments own grants; domain services enforce them server-side.
- Each business module owns its tables and state transitions. Other modules read/write through its approved API/event or a recorded shared-transaction boundary; no cross-domain direct table writes.
- Client navigation may hide unavailable pages, but APIs remain the authorization boundary and must independently deny unauthorized requests.

## Shared interface baseline

Existing paths below describe the current application surface, not a promise of a frozen public API. Group A must compare them with generated OpenAPI before publishing a compatible contract.

| Operation | Current route | Contract behavior |
|---|---|---|
| Authenticate | `POST /auth/login` | Validate organization host, username and password; return a short-lived bearer token and force-password-change state. Never use employee contact email as login identity. |
| Resolve effective navigation permissions | `GET /users/me/access` | Return active permission codes for the authenticated user in the current tenant. This is a UI hint; protected APIs still enforce permission and scope. |
| Read current user context | `GET /users/me` (if/when exposed) | Return account identity and access context only; employee PII remains behind employee-profile permissions. |
| Resolve capabilities | `GET /configuration/capabilities/{capability_key}/availability` | Return tenant/branch effective capability and reason; deny disabled capabilities server-side for every operation. |

All responses use stable JSON error envelopes. Expected semantics: `401` missing/invalid session, `403` insufficient permission/scope or disabled capability, `404` inaccessible tenant-owned resource where enumeration is a risk, `409` conflicting state, `422` invalid input. Preserve existing error shape until an explicitly versioned migration is agreed.

## Data and lifecycle invariants

1. Tenant-owned records carry organization scope; branch references are constrained to the same organization in application validation and database constraints.
2. User status is checked before role evaluation. Inactive users cannot authenticate or perform protected actions; retaining historical role grants does not restore access.
3. Employee termination/inactivation disables its linked login in the same transaction. Rehire creates a new User and fresh role assignments as agreed in the business rules.
4. Organization Owner access is preserved through tenant bootstrap and migration. Bootstrap must be idempotent and must never create a second owner when one is already configured.
5. Capability evaluation is deterministic: tenant entitlement, tenant configuration and branch override are combined using the approved dependency/override policy; unavailable dependencies cannot be enabled by a branch override.
6. Audit records capture actor, tenant, action, target, outcome and timestamp, with safe metadata only. Do not include passwords, tokens, payment credentials or unnecessary PII.

## Cross-module contract

Consumers receive a validated tenant/user context, call authorization/capability policies through shared services, and produce domain events through the agreed outbox mechanism for cross-module side effects. Event envelopes should include `event_id`, `event_type`, `schema_version`, `occurred_at`, `organization_id`, optional `branch_id`, and a domain-owned payload. Consumers must be idempotent by event ID; producer retries must not duplicate business effects.

Group A owns the event envelope and shared delivery guarantees. Domain groups own event names, payload semantics and business state. Do not publish a domain event until its transaction commits; use an outbox or equivalent durable pattern.

## Dependencies and release gates

- Phase 1 tenant resolution, auth context, database scope constraints and permission dependency are prerequisites for all domain modules.
- Capability enforcement is required before a module can be disabled per tenant/branch.
- Outbox, audit and observability patterns must be approved before payment, booking, stock or notification side effects are enabled.
- A consuming module may develop against mocks after this contract's schema review. Integration/release requires generated API agreement, permission and tenant-negative evidence, migration validation, and an end-to-end consumer journey.

## Contract validation checklist

- OpenAPI matches implemented request/response/error schemas.
- Tenant and branch scope are derived and checked server-side; negative cross-tenant/branch cases are covered.
- Disabled user, missing permission and disabled capability fail closed.
- Token/session expiry and revocation behavior are defined and observable.
- Events are durable, versioned, replay-safe and do not leak secrets or PII.
- Consumer owners approve compatibility and fixtures before release.
