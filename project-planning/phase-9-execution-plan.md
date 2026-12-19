# Phase 9 — Customer Self Service execution plan

Entry review: 8 December 2026. Phase 8 engineering acceptance is complete (301 safe tests; 41 benefit-workflow PostgreSQL cases; c2f91d3087a4, 91 tables). Live salon migration/operator acceptance is not inferred from disposable evidence. Phase 9 is in progress.

## Approved decisions
- Approved: staff invitation to a specific existing Customer. No public self-registration or automatic account linking by shared phone/email.
- Approved: recovery email is optional. Only a verified recovery address can receive password resets; ordinary CRM contact edits cannot replace recovery authority.
- Approved: controlled staff-assisted recovery may occur in person or remotely, authorized by a manager/owner with dedicated recovery permission. Staff do not choose or learn the customer's password.
- Approved: remote recovery without verified email requires the customer's saved recovery code issued at activation and authorized manager approval. No SMS dependency. Code is shown once, stored hashed, rotated after recovery; sessions are revoked. Without verified email or code, use in-person verification.
- Approved: mobile number + customer-chosen password by default, with a unique username exception for shared numbers. Identity remains linked to Customer and does not change automatically with CRM contact edits.
- Approved: own bills, receipts, deposits and balances are viewable; payment remains at the salon. No online payment collection/provider in Phase 9.
- Workflow rules belong in Branch Settings, under organization-governed defaults where the existing application supports delegation. Do not expose policy editing in the customer portal.

## Current implementation assessment
Staff authentication uses tenant-host binding, Argon2 password hashes, revocable database sessions, JWT issuer/audience checks and shared rate-limit buckets. There is no customer principal, account invitation, customer session, SMS/email delivery adapter or verified online payment provider. Customers and normalized contact points already support shared family contacts; those are not login proof.

Appointment creation/editing currently live in staff API handlers. BookingService supplies shared operating-hours, staff/qualification/resource availability, conflict checks and deterministic locks. Several handlers duplicate organization/branch policy resolution and advance-notice rules. Appointment settings already define notice/window, confirmation and customer-relevant cancellation/reschedule cutoffs. Staff routes require RBAC and must remain inaccessible to portal credentials.

Customer changes use reviewed versions and normalized contacts/consent. Existing visits, invoices/payments, benefit accounts and deposit ledgers remain the domain source. Internal notes, workforce identifiers, other customers and administrative history must not be returned as customer-visible history.

## Incremental delivery
### 9A — identity and owned records
Introduce only the storage needed for one customer access identity, invitation proof and revocable sessions. Keep personal data in Customer. Use a distinct principal and token audience; reuse security primitives and shared throttling. Do not assign customers staff roles or fabricate staff actors.

Staff issuance requires a dedicated scoped permission and reviewed Customer linkage. Tokens are random, short-lived, hashed at rest, consumed atomically, invalidated on replacement/revocation, and never logged or stored in browser persistence. Only the account owner chooses credentials. Lost/replayed/expired invitations fail generically. Recovery must establish fresh authority and revoke prior sessions. Shared contact never enables access to another person's record.

Expose minimum own-profile, future/past appointments, receipts/balances and benefit status through dedicated allowlisted responses. Derive customer and tenant from the session, not request IDs. Every object query includes tenant/customer ownership and active customer/account checks. Customer edits cannot change identity links, prices, status, membership entitlements or staff-only notes.

### 9B — governed appointment journey
Extract the existing booking mutation/validation paths incrementally so staff and customer actions share the same transaction rules. Reuse slot intervals, operating hours, required qualifications/resources, existing conflicts and original appointment/service records.

Customer booking, reschedule and cancellation bind a durable operation key and reviewed state. Revalidate actual availability under existing locks before commit; never treat a displayed slot as a reservation. Honor branch windows/cutoffs, service eligibility and confirmation mode. Do not let the customer mark arrival, completion, no-show or another administrative transition. Preserve actor type and source in audit/event history.

### 9C — financial visibility and approved payment path
Show only the customer's retained receipt/balance/benefit/deposit information, separated by branch and currency. Keep manual pay-at-salon behavior unless a verified provider workflow is approved and configured. Any online collection requires server-owned amount/currency/customer/invoice binding, verified provider evidence, replay/concurrency controls and reconciliation into the existing payment journal. Never trust browser success or arbitrary tender references as funds received.

### 9D — acceptance and rollout
Finish mobile portal journeys, staff invitation administration and clear empty/error/pending states. No staff navigation or privileged data in the portal bundle/session. Test invitation/login recovery, customer-to-customer and tenant boundaries, staff/customer token substitution, booking retries/races, cutoff/date rules, original receipt privacy and backwards-compatible staff workflows. Rehearse empty/populated migration and backup/restore using owned disposable PostgreSQL only.

## First implementation boundary
Consolidate appointment policy resolution in scheduling services and preserve staff endpoint behavior with focused tests. This avoids a parallel rule engine. The approved identity increment is now engineering-verified; keep public access disabled while the remaining owned workflows are completed. See phase-9-customer-access-results.md.

## Risks and controls
- Family/shared contacts: explicit staff linkage, never contact-only account discovery.
- Account takeover/replay: hashed one-time invitation, current-session revocation, throttling and no secret logs.
- Staff privilege confusion: separate customer context/audience, deny customer credentials at existing staff endpoints.
- Booking oversubscription: shared engine/locks, reviewed mutation and durable retry; availability is advisory.
- Privacy: explicit portal response schemas; no reuse of broad staff serializers.
- Financial fraud: no customer-manufactured manual receipt or balance adjustment.
- Scope creep: no campaigns, family delegation, new payment engine or new booking engine.

## Acceptance and readiness
Baseline remains 76/100 (provisional ±10). Do not increase the score before complete workflow evidence. Keep the application runnable; publish migration/API/RBAC/UI/operator changes per increment. Phase 10 remains unstarted. A sign-in screen or passing unit suite alone does not complete Phase 9.

## Completion execution plan — 9 December 2026
9A is accepted: 30 real PostgreSQL cases, 329 safe tests and 12 access browser journeys. The remaining work is authorized under Phase 9.

1. Add branch-governed online booking, cancellation and rescheduling switches to the existing appointment settings. New bookings default off. Protect policy changes with APPOINTMENT_POLICY_MANAGE, initially granted only to designated owners through an isolated role. Serialize policy publication with customer booking checks.
2. Extract creation persistence from the staff handler into scheduling services. Customer requests use the same BookingService, active catalogue, workforce availability, skills, rooms and allocation locks. Automatically allocate qualified available staff; do not promise unlimited unassigned capacity. A requested local time is checked before confirmation, including DST gaps/ambiguity. Availability remains advisory.
3. Store immutable, account-owned operation receipts for booking/change/cancellation. Replays return the original committed result; changed intent conflicts. Retain the customer actor on appointment events. Rescheduling preserves original line identity, quantity and agreed price; cancellation never rewrites financial history. Only unstarted, unbilled appointments within the branch cutoff are changeable.
4. Add paginated customer-owned appointment and invoice reads, printable receipts, branch/currency balances, deposits and purchased-benefit projections. Explicit response allowlists exclude internal notes, payment references, staff identifiers, other customers and administrative evidence. No customer financial mutation routes.
5. Complete responsive portal navigation, time-check/review/confirm flow, retry recovery, clear pay-at-salon messages and account security. Retain the existing invitation/recovery flows.
6. Add focused safe tests, real PostgreSQL isolation/concurrency/upgrade/restore rehearsal and production-build browser journeys. Update API/schema/RBAC/UX/operator documentation and evidence. Final readiness and completion depend on these results; live deployment is a separate operator action.

Architectural impact: one durable customer-command table, customer actor linkage on appointment events, a dedicated policy permission and shared scheduling helpers. Existing appointment, invoice, deposit and benefit records remain authoritative. Risks to validate: staff/customer concurrent allocation, policy revocation races, stale appointment reviews, ambiguous network responses, account revocation while writing, branch-local time and receipt privacy. Conservative allocation locks may serialize busy online checks; bound request sizes and measure before scaling.
