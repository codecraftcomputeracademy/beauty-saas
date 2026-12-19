# Phase 5 — Customer Lifecycle rollout
Prepared 24 November 2026. Engineering acceptance passed on 24 November 2026: 145 safe tests, production build, 10 customer/12 dashboard/10 billing browser journeys, 41 PostgreSQL cases, existing-data upgrade and new/restored schema parity. Live rollout and staff acceptance remain pending. No salon data has been changed by this implementation.

## Delivery order and compatibility
1. Finish Phase 4 acceptance and preserve a tested backup of the current salon database. Current predecessor is 6c93f7da214e.
2. Run the safe backend suite, frontend production build, customer browser scenarios, dashboard/billing regressions and scripts/verify_phase5_customer_lifecycle.py. The rehearsal creates owned disposable databases only; require successful new/legacy migration, actual API checks, schema comparison and restore.
3. Schedule API/frontend deployment together, with writes paused during the migration. From backend, use the existing deployment environment and run .venv/Scripts/python.exe -m alembic upgrade head. Expected head: 7da4c8eb325f, 85 registered tables. This is an operator rollout step, not something the development verifier runs on salon data.
4. Deploy the matching API and frontend and restart workers. List APIs retain their array response unless include_total=true. Customer/lead edit and status APIs now require expected_updated_at from the latest read; stale or missing versions return 409. Conversion requires its own action and explicit target. Existing old frontend writers must be upgraded.
5. Sign in again and verify the designated owner's CUSTOMER_MERGE grant. The migration grants only PLATFORM_OWNER_CUSTOMER to organizations.administrator_user_id. Existing shared roles/delegates are preserved. Delegate only through the existing permission-ceiling workflow after explicit business review.
6. Run read-only schema diagnostics using the existing runbook and retain deployment evidence.

## Operator acceptance
- Receptionist: Customers & CRM > Customers. Search a full/display name, formatted mobile, code and email; check pagination past the first 500 records. Create a new person, review an existing-contact match, and explicitly confirm a genuinely shared family contact.
- Two desks: edit the same profile; the second save must request review and preserve its draft. Use Reload latest profile only after reviewing the discarded draft. Contact replacement withdraws previous grants; reusing an old number does not restore consent.
- Leads & Enquiries: record a dated follow-up, convert once to a new customer, and explicitly link another lead to an existing customer. A converted lead cannot be reopened through a status dropdown. Historical CONVERTED leads without a customer are labelled for review; resolve deliberately.
- Read-only user: profile/history/preferences remain readable but create, edit, consent recording and duplicate-resolution controls are absent.
- Customer workspace > History: verify visits and invoices independently against the user's branch grants. No financial or lead history without its own authority. Open an invoice and verify its original customer snapshot/currency. Rebook a prior visit; review the new date, current prices, available services and fresh staff/resource allocation before saving.
- Contact preferences: select the current contact, purpose and channel, record evidence of an explicit grant or withdrawal, and inspect history. NOT RECORDED is not permission. No messages/campaigns are sent by Phase 5.
- Owner > Resolve duplicate: review source and retained target, enter a reason and confirm identity. Only unused source records qualify. Source becomes an inactive searchable alias; target profile is preserved, only absent contact types are copied, and consent is never inherited. Any source with visits, queue entries, invoices, deposits, relationships or prior aliases is refused. No ledger or balance movement.
- Customer Groups & Relationships: search/paginate links, select both people through server search, and verify viewer/manager controls. Cross-tenant and merged identities cannot be linked.
- Desktop, mobile and keyboard: dialog focus/Escape, contained table scrolling, error recovery, and rebooking notices visible inside the appointment form.

## Migration and recovery
The migration adds the merge pointer and same-tenant/self/inactive constraints, a tenant-bound lead/customer FK, and append-only consent evidence with unique revisions. Database triggers reject references to merged sources, unsafe merges and consent history rewrites.

Legacy cross-tenant lead links cause a clear migration failure. Investigate the identity with an authorized administrator; do not guess a replacement, suppress the constraint or delete records. Historical contacts remain intact and are normalized on comparison. Local and international numbers are not equated by guessing a country code.

A failed migration transaction should roll back; retain the error and check the Alembic head before retrying. Fix the cause and rerun. The upgrade is additive but intentionally has no destructive downgrade: use a forward fix or restore the tested pre-upgrade backup into an isolated environment. Once new consent/merge events exist, do not remove them to run old code. Keep matching API/frontend assets and do not restore over later financial activity.

## Limits and remaining production gates
Historical/financial customer merges remain deliberately blocked; there is no bulk identity cleanup, automatic messaging, campaign engine, consent/legal certification or new membership/loyalty module. Country inference is not performed. Search is paginated and uses existing indexes plus normalized expressions; peak-volume query/load measurements remain required. Live rollout, real role-based staff UAT and production retention/privacy policy validation remain separate gates. Phase 6 is not started.
