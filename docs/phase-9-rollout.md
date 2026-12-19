# Phase 9 — Customer Self Service rollout

Updated 11 December 2026. Phase 9 includes customer access, governed appointment booking/changes, owned receipts/balances/deposits and benefit visibility. See the final delivery record for engineering evidence. Public access and new online booking remain disabled by default; rollout and salon UAT are explicit operator steps.

## Customer and staff navigation

Staff navigation: Customers & CRM → Customers → Open customer → Customer access. The tab requires organization-level CUSTOMER_ACCESS_MANAGE or CUSTOMER_ACCESS_RECOVER. Customer profile permissions alone do not grant either authority.

Customer entry: /customer on the salon's tenant frontend hostname. Activation is by a private staff-issued invitation to one existing Customer. The customer's saved mobile is suggested; a distinct username is required when that login is already used. Editing a CRM phone never changes an established login. Customers never receive staff roles.

CUSTOMER_ACCESS_MANAGE permits invitations, including replacement of an unused invitation. CUSTOMER_ACCESS_RECOVER permits manager-reviewed restoration/disablement and recovery. Give recovery authority only to the organization's designated managers/owner. Remote recovery requires a saved recovery code first and a separate staff approval with password reauthentication and a reason. In-person recovery requires explicit in-person verification. A name, known phone number or booking history alone is not proof. Staff issue a private reset link; customers choose passwords themselves.

## Schema and deployment

The final revision is e41b3f52a9c6 (95 registered tables), following the 9A revision d30a2e4198b5 and Phase 8 c2f91d3087a4. The 9A migration adds customer_portal_accounts, customer_portal_sessions, customer_portal_challenges, typed customer actors on configuration audit events, tenant constraints and immutable identity/challenge/audit guards. Deactivation also revokes access through a database trigger. A separate PLATFORM_OWNER_CUSTOMER_ACCESS role grants two permissions to the designated organization owner; shared administrator roles and delegates are not enriched. Existing customers are not automatically invited.

1. Take and test a backup using the existing deployment procedure.
2. Apply the full phase to staging before updating its backend/frontend. From the repository root:

   ~~~powershell
   Set-Location -LiteralPath '.\backend'
   & '.\.venv\Scripts\python.exe' -m alembic upgrade e41b3f52a9c6
   ~~~

3. Deploy matching backend and frontend. Keep CUSTOMER_PORTAL_ENABLED=false until staging smoke tests and operator UAT are accepted. This is a deployment gate, not an editable booking policy.
4. In an isolated staging environment, set CUSTOMER_PORTAL_ENABLED=true to exercise customer access. Serve /customer through the frontend SPA fallback. Route /portal to the tenant API; preserve the validated tenant hostname. Production portal requests default to the same origin unless VITE_API_BASE_URL is explicitly configured. Use HTTPS and explicit CORS origins when frontend and API origins differ.
5. Review the designated owner's new authority. Grant a custom manager role only the required organization-level access permissions. Staff who need the customer workspace also need CUSTOMER_VIEW. Branch-only customer permissions cannot administer portal identity.
6. Test two family customers sharing a phone, a separate tenant, invitation replacement, recovery approval, session revocation, disabled customers, and restore after explicit review.

No live salon migration or public enablement was performed by the agent. The ordinary staff application remains the production entry point. Schema/backend deployment must be coordinated even while the portal gate is off, because customer lifecycle changes enforce account revocation.

## Recovery and optional email

An activation or successful reset shows a fresh recovery code once. Store it privately. Only its digest is retained. Code/password changes revoke all prior sessions and pending proofs. Invitation links expire after 30 minutes; reset/email proofs after 15 minutes. Remote approval must occur within the request's original expiry. Replacing a request invalidates its previous link. Closing the pending customer page loses its in-memory proof; the customer may request a new approval with their saved code.

Email is optional. A CRM email is never automatically a recovery address. The customer signs in, reauthenticates and proves the address through a separate email challenge. Failed delivery or an uncompleted challenge cannot replace the current verified address. Verification revokes existing sessions/pending proofs. Email reset gives the same response for known and unknown logins.

Optional server configuration:

| Variable | Purpose |
|---|---|
| CUSTOMER_PORTAL_SMTP_HOST | Trusted SMTP relay hostname |
| CUSTOMER_PORTAL_SMTP_PORT | Implicit TLS port, default 465 |
| CUSTOMER_PORTAL_SMTP_SENDER | Authorized sender address |
| CUSTOMER_PORTAL_SMTP_USERNAME | Relay authentication identity, if needed |
| CUSTOMER_PORTAL_SMTP_PASSWORD | Secret supplied by the deployment secret store |

Delivery uses SMTP over verified TLS with a bounded timeout. No SMS dependency exists. The rehearsal substitutes a synthetic delivery adapter; actual relay delivery and sender configuration still need staging verification if email is enabled. No real customer email was sent. Delivery is synchronous: a mail accepted just before a failed database commit can contain an unusable proof; request a new one. No committed reset is inferred merely from mail delivery.

Session signing and proof digests currently derive purpose-specific keys from JWT_SECRET_KEY. Rotating that deployment secret invalidates existing sessions, pending links and saved recovery codes. Plan the recovery-code replacement/customer communication before rotation; known-password login remains possible. Avoid treating a secret rotation as an invisible operation.

## Failure and retry handling

- Duplicate mobile: activation returns 409 and leaves the invitation usable for a unique username.
- Lost activation/reset response: do not reuse a consumed link. Try signing in with the chosen password; after password reauthentication, replace the recovery code if its one-time response was lost.
- Stale staff review: reload access before submitting again. Password fields are cleared after each action.
- Customer inactive: access stays disabled when the CRM profile is reactivated. An authorized manager must explicitly restore account access; revoked sessions stay revoked.
- Wrong/expired/used proof: request a fresh invitation/recovery as appropriate. Never bypass identity checks or alter hashes directly.
- SMTP unavailable: saved-code + manager approval and controlled in-person recovery still work.

The customer browser stores sessions and proof material only in page memory. Private invitation/reset links use fragments and are removed from history immediately. Customer APIs and staff access responses set no-store headers. Refreshing the page requires sign-in again; browser persistence is not used for customer credentials.

## Rollback

Disable CUSTOMER_PORTAL_ENABLED and withdraw public routing while investigating. Revoked sessions and retained audit history must not be restored through ad hoc SQL. The migration refuses a destructive downgrade. Prefer a forward fix; a pre-upgrade restore must be rehearsed in an isolated database and assessed for post-backup history loss before production replacement.

## Evidence and remaining gates

The [complete delivery record](../project-planning/phase-9-results.md) and [release manifest](../project-planning/evidence/phase9-release.json) link final safe tests, browser cases, 113 real PostgreSQL scenarios, populated upgrade and zero-drift backup/restore. The live salon database remains untouched. Complete the staging and operator checks below before enabling public service.


## Booking governance and customer workflow

`e41b3f52a9c6` adds immutable `customer_portal_commands`, customer actors on appointment events and the isolated `PLATFORM_OWNER_APPOINTMENT_POLICY` grant. Existing shared delegates do not receive `APPOINTMENT_POLICY_MANAGE`; review and explicitly grant that permission to appropriate policy administrators. `APPOINTMENT_UPDATE` continues to control visits but cannot edit policies. The frontend/backend and migration must be deployed together, including for ordinary staff appointment creation.

Configure **Branch Settings → Appointment Settings → Customer self service**. Organization defaults govern branch overrides through the existing appointment-policy controls. `customer_booking_enabled` defaults false; cancellation/rescheduling default true within existing cutoffs. Check branch hours, timezone, employee schedules/breaks/skills and room requirements before allowing online bookings. A service without real available staffing cannot be reserved through the portal. Turning off new bookings leaves eligible existing cancellation available; separate switches control customer changes.

The menu and settings reads require `APPOINTMENT_VIEW`. Give policy administrators that read permission alongside `APPOINTMENT_POLICY_MANAGE` at the intended scope. An organization administrator can expand **Organization appointment defaults** on this page to publish inherited values and allow or revoke branch overrides. Branch-only administrators cannot publish organization defaults. Saving organization defaults immediately reloads the branch form so withdrawn override authority cannot appear editable. Ordinary appointment operators can inspect settings without changing them.

Customers use `/customer` → My appointments / Book a visit / Bills & balances / Memberships & packages / Account security. They enter a branch-local date/time, check availability and review price/cutoff/confirmation terms before confirming. A displayed time is not held. Revalidation under allocation locks determines the final result. DST gaps are rejected; repeated local times display their distinct UTC offsets. MANUAL_APPROVAL creates a pending BOOKED visit for reception to confirm through the existing appointment workflow.

Rescheduling keeps original branch/services/line identities/quantity/prices. Checked-in, started, resolved, walk-in and billed visits require reception assistance. Booking cancellation does not create an invoice credit or refund. Customers cannot record payments, mark attendance, change prices, redeem benefits directly or amend financial history.

## Booking response recovery

A pending scheduling command stores its operation key and minimal scheduling request in sessionStorage under the customer account, for this browser tab. Tokens, passwords, invitation proofs and recovery codes are never stored there. Reload requires sign-in. Use **Check saved result** or **Retry same request**; the server returns the original committed result and never treats a changed payload as the same intent. Definitive validation/conflict errors remove the rejected quote and require review. For an unresolved request, give reception the operation reference; do not create replacement bookings without checking the appointment list.

Receipts show original charges plus posted credits, returned/reversed payments and transferred balances. Deposits and outstanding amounts are displayed separately by receiving branch and currency. Membership/package status and remaining visits come from existing funded contract projections. All payment collection is at the salon.

## Final staging/operator checks

1. Run `scripts/verify_phase9_self_service.py` against its disposable container; never point diagnostic fixtures at production. Record the final head, zero drift and restore result.
2. Apply migrations to staging, build/deploy matching code, and enable CUSTOMER_PORTAL_ENABLED there. Preserve tenant hostname validation across the reverse proxy; verify another tenant's token fails.
3. Invite two different customers sharing a phone. Activate separately, exercise saved-code + manager recovery and account disable/restore. Test real SMTP only if optional email is commissioned.
4. Enable online booking for one reviewed branch. Confirm hours, notice window, interval, employee break/skill and room rules. Book through customer and reception simultaneously; confirm only compatible capacity is reserved. Check manual approval appears pending.
5. Reschedule/cancel inside and outside cutoff, retry an interrupted request and refresh/sign in to recover it. Confirm retained agreed prices and customer audit actors.
6. Check customer receipts against existing invoices, corrections, carried balances, deposits in separate currencies and funded/paused/expired package states. Ensure no staff notes or tender references are visible. Print a receipt and exercise a narrow mobile viewport.
7. Review the designated owner's policy permissions, assign only intended administrators, then enable production customer access and approved branches during a controlled rollout. Observe denial/error logs by request ID and booking latency. Keep the documented disable/forward-fix path available.
