# Phase 9 — Customer Self Service delivery

11 December 2026. **Phase 9 engineering acceptance is complete.** Implementation, automated workflow validation, migration/restore rehearsal and release documentation are complete. Live deployment and salon operator acceptance remain separate. Phase 10 has not started.

## Delivered workflow

- Staff invite an existing Customer. Mobile is the default login, with a unique username for shared-family numbers. CRM contact edits cannot change established login/recovery identity. There is no public registration or family impersonation.
- Customer credentials and revocable sessions are separate from staff RBAC. Activation and recovery proofs are single-use; optional verified recovery email, saved-code-plus-manager approval, in-person fallback, password changes and recovery-code rotation are available.
- Customers choose an active own-tenant branch, search its services and check a branch-local time. The existing scheduling engine reserves available employees and required rooms. Booking status follows automatic confirmation or staff approval.
- Customers reschedule or cancel eligible unstarted, unbilled appointments within current branch cutoffs. Rescheduling preserves original service identity, quantity and price. Reception handles checked-in/in-progress/billed visits and requests outside policy.
- Durable account-owned command receipts prevent duplicate bookings and recover interrupted responses. Customer actors are retained in appointment events and correlated audit records.
- Own appointments, invoices, printable receipts, payments/returns, credits, transferred balances, deposit activity and purchased benefits are visible. Branch currencies are kept separate. Final payments and financial changes remain at the salon.
- Responsive navigation covers appointments, booking, bills/balances, memberships/packages and account security. Sessions/proofs remain in memory. A pending scheduling request is retained in tab-scoped sessionStorage for identical retry after sign-in; it contains identifiers/time/review data, not credentials or customer profile text.

## Debt removed and architecture retained

Appointment policy resolution and creation persistence now live in shared scheduling services. Customer booking uses existing workforce/room availability, skill validation, conflict queries and allocation locks. There is no second appointment store or parallel reservation engine. Existing Customer is the profile source; existing invoice/deposit/benefit ledgers and contract projections remain authoritative. Staff front-desk and benefit workflows are included in the real PostgreSQL regression rehearsal.

The customer API returns explicit allowlists rather than broad staff serializers. Billing history hides staff identifiers, internal notes and tender references. The browser clears its workspace on revoked sessions and retains stale-quote errors until the customer reviews again.

## Security and policy changes

APPOINTMENT_POLICY_MANAGE now protects organization/delegated branch appointment settings. APPOINTMENT_UPDATE alone cannot change online-booking policies. An isolated owner role receives the new authority; shared roles/delegates are not enriched. Onboarding preserves this separation.

Branch Settings now exposes Appointment Settings directly. Organization policy administrators can publish defaults there; branch administrators see only their delegated scope. Revoking branch overrides refreshes and locks the branch form immediately. APPOINTMENT_VIEW permits inspection without granting policy changes.

New booking defaults off. Organization defaults and the existing branch-override policy govern customer booking, cancellation and rescheduling. Policy publication serializes with customer confirmation; changed terms invalidate an old quote. Stopping new bookings does not silently prevent eligible cancellation of existing visits.

All customer object reads derive tenant and customer identity from the session. Object IDs and operation receipts cannot cross customers. Account/session state is rechecked under locks before writes. Database constraints retain tenant ownership and immutable command/event evidence. Customer endpoints cannot create payments, override prices, mark service completion or use staff APIs.

## Evidence and limits

| Gate | Result |
|---|---|
| Safe backend suite | 345 passed; database connections blocked; two existing dependency deprecation warnings |
| Production frontend | TypeScript and Vite build passed |
| Access/recovery browser | 12 production-bundle journeys passed against synthetic HTTP |
| Complete portal browser | 11 production-bundle journeys passed, including interrupted response recovery, stale review, mobile receipts and session revocation |
| Policy browser | 4 passed: organization defaults, override revocation, delegated branch editing and read-only access |
| Existing workflow browser | 29 passed: 9 front desk, 10 customer, 10 billing |
| Route policy inventory | 295 operations inspected; zero uncovered authorization-policy issues |
| Real PostgreSQL | 113 checks passed: 30 access, 13 staff scheduling, 41 benefits, 29 portal workflows |
| Empty migration | e41b3f52a9c6, 95 registered tables, zero schema differences |
| Existing-data upgrade | Accounts, customers, visits and staff actors preserved; owner gets one policy permission; delegates get zero; no fabricated commands or automatic booking enablement; rerun passed |
| Backup/restore | Passed at the same head with zero schema differences; owned container stopped |

[Full database rehearsal](evidence/phase9-self-service.json) and [suite details](evidence/phase9-self-service-api.json) were generated on the workstation using disposable PostgreSQL only. Browser HTTP and email delivery are synthetic. These checks do not claim a live salon migration, public deployment, real SMTP delivery, production load certification or operator UAT.

There are 56 passing browser journeys in total. [Portal workflows](evidence/phase9-self-service-browser.json), [access and recovery](evidence/phase9-customer-browser.json), [policy administration](evidence/phase9-policy-browser.json) and the release manifest retain the individual scenarios. Counts describe exercised checks, not a measured production-readiness percentage.

## Database changes

- `d30a2e4198b5`: three customer access/session/challenge tables; customer audit actors; tenant, identity, proof and revocation protections; isolated owner access permissions.
- `e41b3f52a9c6`: `customer_portal_commands`, appointment-event customer actor linkage, immutable command/event ownership checks and isolated appointment-policy permission.
- Final registered table count: 95. Online policies are additional keys in existing appointment settings, not a new configuration system. No existing customer is automatically invited; no old staff actor is rewritten.
- Migrations refuse destructive downgrade. Use a forward fix or an assessed, isolated pre-upgrade restore.

## Files and documentation

The final [release manifest](evidence/phase9-release.json) lists exact source paths and SHA-256 fingerprints. Main areas are:

| Area | Files / directories |
|---|---|
| Customer backend | `backend/app/modules/customer/portal/`, portal account/command models, existing customer lifecycle integration |
| Scheduling | `booking_creation.py`, `appointment_policy.py`, staff appointment handlers, appointment event model |
| Database / permission setup | Both Phase 9 migrations, model registry, permission catalogue/seed, organization onboarding |
| Customer UI | `frontend/src/features/customerPortal/`, staff CustomerAccessPanel and workspace integration |
| Policy UI | AppointmentSettingsSection, branch operations and appointment settings access checks |
| Tests | Customer-security and self-service unit tests; access and full-workflow diagnostics; browser verification and upgrade fixtures |
| Shared documentation | Architecture, schema, API, RBAC, UX, testing, implementation log, roadmap and Phase 9 rollout |

## Remaining deployment risks

- Apply the migration and deploy matching frontend/backend together. Staff appointment creation also uses the new event column, even when the customer portal is disabled.
- Confirm tenant host routing, HTTPS, explicit CORS and SPA fallback; perform representative receptionist/manager/customer UAT before public enablement.
- Real SMTP must be verified if optional email recovery is enabled. Saved-code/manager and in-person paths work without it. SMTP is synchronous; a delivery followed by failed commit may require a fresh proof.
- JWT_SECRET_KEY rotation currently invalidates sessions, outstanding proofs and saved recovery codes. Coordinate replacement/recovery; this operational dependency is documented, not silently removed.
- Automatic allocation locks the branch candidate workforce conservatively. Measure contention under representative peak load before expanding traffic. No production throughput claim is made.
- Background delivery, public signup, family delegation, SMS, online payments and automated marketing remain outside approved Phase 9 scope.

## Readiness and next phase

Provisional platform readiness: **76 → 79/100 (±10)**. This is an architectural judgment, not a measured certification. The increase reflects complete governed customer booking/recovery and owned financial visibility with isolation/concurrency/restore evidence. Production enablement remains conditional on the rollout checks above.

The next roadmap phase is **Phase 10 — Multi-Branch Enterprise Readiness**. Start with the previous assessment, dependencies and a detailed plan; prioritize peak-load behaviour, branch/tenant operations, deployment recovery and observability. Do not begin new modules to inflate coverage.
