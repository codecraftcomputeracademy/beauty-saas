# Phase 9A — Customer access foundation

Historical increment record. The complete phase was accepted on 11 December 2026; see [Phase 9 delivery and final evidence](phase-9-results.md). The dated 9A scope and counts below are retained as recorded.

9 December 2026. Engineering verification for invitation, sign-in and recovery is complete. **Phase 9 overall remains in progress**; owned appointments, booking changes and financial/benefit history are not yet delivered. Public access is disabled by default.

## Improvements

- Explicit staff invitation binds one account permanently to an existing tenant/customer. No public registration or contact-only identity matching.
- Mobile login is suggested; family members can choose unique usernames. CRM contact edits cannot change login/recovery authority.
- Customer authentication has a separate principal, signing context and token audience. Existing staff routes reject customer tokens, and customer routes reject staff tokens.
- Database sessions, generation checks and current customer/account status enforce logout, deactivation and recovery revocation. CRM reactivation cannot revive access.
- One-time invitations, recovery-code possession plus separately reauthenticated manager approval, in-person verification, optional proved recovery email, self password change and recovery-code rotation are implemented.
- Existing Customer remains the profile source. Customer access administration does not expose recovery secrets to staff. Protected audit events use an honest staff or customer actor and request correlation.
- Staff administration lives in the existing customer workspace. The /customer frontend is independent of staff navigation and keeps secrets only in memory. Mobile layout was visually inspected.

## Debt removed and compatibility

The repeated staff appointment-policy resolver and booking-window validation now share one scheduling service, retaining existing behavior. Customer identity reuses Argon2, shared rate-limit storage, tenant resolution and the existing audit infrastructure rather than creating a parallel workforce/user model.

The shared HTTP helper accepts an optional base URL; existing staff calls retain their previous default. Existing customer and billing browser workflows pass. Duplicate login conflicts are caught during SQLAlchemy autoflush, not only commit; status responses explicitly refresh server-generated timestamps to avoid implicit async IO.

## Evidence

| Gate | Result |
|---|---|
| Safe backend suite | 329 passed; two existing dependency deprecation warnings |
| Frontend production build | Passed, including TypeScript |
| Customer access browser | 12 synthetic production-bundle journeys passed; mobile capture inspected |
| Existing customer browser | 10 passed |
| Existing billing browser | 10 passed |
| Actual PostgreSQL APIs | 30 cases passed on the workstation |
| Empty migration/schema | d30a2e4198b5; 94 tables; zero differences |
| Populated upgrade | Customers, branches and two shared assignments preserved; two new owner permissions, zero new delegate permissions; no fabricated accounts; rerun passed |
| Backup/restore | Passed at the same head; zero differences; owned container stopped |

Evidence: [actual API/migration/restore](evidence/phase9-customer-access.json), [API and existing-data upgrade](evidence/phase9-customer-access-api.json), [browser journeys](evidence/phase9-customer-browser.json). Safe tests explicitly block database access. Browser HTTP and mail delivery are synthetic. Actual PostgreSQL scenarios are disposable and do not use salon data. These are distinct evidence levels; none implies live deployment or email delivery acceptance.

The first two workstation rehearsals found real bugs: an early unique-login flush escaping conflict handling, and expired server-generated updated_at causing MissingGreenlet on account restoration. Both are fixed with regression tests; the latest rehearsal passes all scenarios.

## Database, permissions and documents

Revision d30a2e4198b5 adds three access tables, customer audit attribution, tenant constraints and identity/challenge/audit protections. Existing customer deactivation/merge paths now preserve portal identity and revoke sessions. The isolated PLATFORM_OWNER_CUSTOMER_ACCESS grant and onboarding exclusion from ALL_ACTIVE prevent silently enriching shared roles.

Source inventory and fingerprints are in [the increment manifest](evidence/phase9-access-release.json). Main changes: customer portal services/models/routes; lifecycle integration; scheduling policy consolidation; permission catalog/seeding/onboarding; standalone customer entry and staff workspace tab; migration; unit/browser/PostgreSQL verification; execution plan, progress, roadmap and [rollout guide](../docs/phase-9-rollout.md).

## Remaining risks and readiness

- Complete customer-owned visits/booking/cancellation/rescheduling, receipts/balances and benefit history before exposing the portal as the complete Phase 9 product.
- Public hostname/TLS configuration, real SMTP delivery if enabled, representative operator UAT and live migration remain deployment work.
- Proof digests currently depend on JWT_SECRET_KEY. Key rotation also invalidates saved recovery codes; the rollout guide describes this operational dependency.
- Synchronous SMTP can deliver a proof whose subsequent transaction fails; requesting a new proof is safe. No outbox or background delivery claim is made.
- Family delegation, public registration, online payment collection and SMS recovery are outside approved scope.

Readiness stays **76/100 → 76/100 (provisional ±10)** until the whole customer self-service workflow is validated. This increment closes customer identity risks but does not establish end-to-end Phase 9 readiness. Continue with the shared booking workflow, then owned financial visibility; Phase 10 remains unstarted.
