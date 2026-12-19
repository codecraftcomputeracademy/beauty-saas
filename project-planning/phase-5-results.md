# Phase 5 — Customer Lifecycle delivery record
Updated 24 November 2026. **Engineering acceptance complete.** Live rollout and staff UAT remain separate deployment gates.

## Improvements delivered
- Shared normalized customer search across directory, appointment lookup and existing POS search; full/display names, code, email and formatted phone; alias lookup after duplicate resolution.
- Server filtering/count/pagination for customer, lead and relationship lists. Relationship queries use joins instead of one lookup per row.
- Customer and lead optimistic versions, contact serialization, explicit shared-contact review and correlated lifecycle audits.
- Atomic lead conversion to a new or explicitly selected existing customer. Ordinary edits cannot fabricate conversion, reopen converted leads or bypass customer authority.
- Customer workspace with independently authorized visit/invoice/lead history, current-contact consent and rebooking through the existing appointment form.
- Restricted duplicate resolution retaining the source, protecting historical/financial records and refusing unsafe merges. Database guards coordinate concurrent references.
- Append-only contact/purpose/channel decisions; missing consent is unknown, sharing/merging never transfers grants, and contact changes withdraw previous grants.
- Role-aware customer/lead/relationship controls, accessible modal navigation, stale-draft recovery, mobile table scrolling and current-price rebooking.

## Debt, security and UX
Removed first-batch-only customer search, divergent appointment search, silent contact sharing, stale profile overwrites, fake conversion through status, relationship N+1 reads and mutation buttons shown to readers. Tenant constraints, owner-isolated merge authority, branch-scoped history and immutable evidence strengthen authorization and identity integrity. Existing module/menu architecture remains in use.

## Evidence
- Safe backend suite: 145 passed (includes 20 new customer lifecycle tests).
- Production frontend build: passed, 51 transformed modules.
- Dashboard browser regression: 12 passed on Phase 5 changes.
- Phase 5 browser journeys: 10 passed, no browser errors; desktop/mobile screenshots inspected. Billing recovery/control browser regression: 10 passed.
- First host rehearsal: new migration passed at 7da4c8eb325f, 85 tables, no schema differences. It reached the populated legacy-upgrade fixture, which omitted contact_points.is_verified. Fixture corrected; the attempt is archived in evidence/phase5-initial-fixture-failure.json. Do not treat this as full PostgreSQL acceptance.
- Final host rehearsal: **41 PostgreSQL cases passed**, including conversion/contact/consent races, booking-versus-merge serialization, tenant/branch history scope and immutable records. Existing-data upgrade preserved owner-only authority, two shared assignments, contacts and lead links; no fabricated consent. Upgrade rerun passed.
- New and restored schemas: **7da4c8eb325f, 85 tables, zero differences**. Backup/restore marker and migration head passed; owned container cleaned up. Final report: evidence/phase5-customer-lifecycle.json. Source fingerprints and consolidated checks: evidence/phase5-release.json (33 files); verified unchanged against the tested source before closure.

## Files and database
Backend: customer APIs/models/services; new lifecycle API, customer search, consent event model and lifecycle helpers; scheduling customer lookups/locks; billing customer reference lock; model registry/main router; permission metadata/seeds; 7da4c8eb325f migration.
Frontend: ClientsPage, LeadsPage, CustomerRelationshipsPage; new CustomerWorkspace/customerUi; App handoffs, DashboardHandoff type, AppointmentsPage rebooking and stable quick-create code; customer API types/version payloads.
Verification: safe customer tests, check_customer_lifecycle.py, verify_phase5_customer_lifecycle.py and verify_phase5_browser.cjs.
Documentation: execution plan, this record, rollout, API/schema/RBAC/UX/testing/implementation notes and commissioning guide.

Migration adds one table (customer_consent_events), customer merge pointer/index/constraints, tenant-composite lead FK and protection triggers. The only new action is organization-level CUSTOMER_MERGE, initially granted to the designated owner through an isolated system role. No financial amounts or historical identities are rewritten.

## Risks and readiness
Overall engineering readiness moves from **64/100 to 67/100**, approximately ±10. This provisional expert estimate reflects demonstrated prevention of duplicate/concurrent identity writes, reliable lead conversion, contact-specific consent withdrawal, protected historical identity and independently authorized history. It is not a measured SLA or production certification. Live deployment, staff UAT and representative load measurements remain required. Historical merges are unsupported; contact country inference is not attempted; recording consent does not establish legal compliance. API/frontend writers must deploy together because version checks tighten write contracts.

Recommend a separate **Phase 6 — Inventory & Procurement** findings/dependency review and execution plan next. No Phase 6 implementation is included.

## Source file inventory

Paths are relative to the repository root; documentation/evidence are listed above.

- backend/app/modules/customer/api/customers.py
- backend/app/modules/customer/api/leads.py
- backend/app/modules/customer/api/relationships.py
- backend/app/modules/customer/api/lifecycle.py
- backend/app/modules/customer/models/customer.py
- backend/app/modules/customer/models/lead.py
- backend/app/modules/customer/models/customer_consent_event.py
- backend/app/modules/customer/services/contact_service.py
- backend/app/modules/customer/services/customer_search.py
- backend/app/modules/customer/services/lifecycle.py
- backend/app/modules/scheduling/api/appointment_operations.py
- backend/app/modules/scheduling/api/appointments.py
- backend/app/modules/billing/api/invoices.py
- backend/app/model_registry.py
- backend/main.py
- backend/app/modules/authorization/permission_catalog.py
- backend/scripts/seeds/seed_permissions.py
- backend/app/migrations/versions/7da4c8eb325f_customer_lifecycle.py
- organization-onboarding/initial-scripts/provision_organization_defaults.py
- frontend/src/features/clients/ClientsPage.tsx
- frontend/src/features/clients/LeadsPage.tsx
- frontend/src/features/clients/CustomerRelationshipsPage.tsx
- frontend/src/features/clients/CustomerWorkspace.tsx
- frontend/src/features/clients/customerUi.tsx
- frontend/src/features/appointments/AppointmentsPage.tsx
- frontend/src/features/dashboard/DailyOperationsPage.tsx
- frontend/src/App.tsx
- frontend/src/lib/api.ts
- backend/tests/unit/test_customer_lifecycle.py
- backend/scripts/diagnostics/check_customer_lifecycle.py
- scripts/verify_phase5_customer_lifecycle.py
- scripts/verify_phase5_browser.cjs
- backend/scripts/diagnostics/check_route_policies.py
