> **Roadmap superseded — 12 November 2026:** Phase/release numbering below is historical feature-first planning. Follow the [maturity-first Phase 0–10 roadmap](../project-planning/roadmap.md) for current execution order and gates. Existing domain requirements and ownership remain reference material; they do not authorize feature expansion.

# Modules, Phases, Priorities & Release Planning

**Planning assumption:** two-week sprints, one cross-functional delivery group of approximately 5–7 people, and provider/jurisdiction discovery during foundation. Estimates are initial sizing ranges, not commitments. Staffing, payment/tax provider and market scope can materially change them.

## Roadmap rules

- Build in the order a business is established and then operates: configure tenant → define catalog → staff the business → capture customers → configure service availability → take bookings → deliver and collect payment → manage repeat value and stock → close financials → grow and measure → mobile/enterprise/AI.
- Complete shared dependencies before consuming them. UI may be scaffolded early, but a feature is not release-ready until its backing domain and permissions are complete.
- Subscription enforcement, tenant security, audit, validation, file, notification and observability capabilities are cross-cutting release gates, not one-time tasks.
- Existing source code counts as a starting implementation only; acceptance requires the criteria below and tests in `09-testing-strategy.md`.

## Phase 1 — Foundation & Platform Readiness

- **Business objective:** safely provision and operate tenants and branches.
- **Modules/features:** tenant/domain lifecycle; organization and branch structure; subscription/entitlement skeleton; global/tenant/branch configuration; audit and security events; notification abstraction; file storage; common UI/API/error/validation components; observability and deployment baseline.
- **Dependencies:** none; this is the prerequisite for all phases.
- **Database:** tenant/branch composite constraints; plans/subscriptions/entitlements; audit event taxonomy; notification outbox; file metadata and retention; migration ledger/runbook.
- **API:** tenant provisioning, configuration, entitlement resolution, health/ready, audit access, notification/file APIs; versioning, idempotency and pagination standards.
- **UI/UX:** organization onboarding, branch setup, service status/error patterns, permission-aware navigation, responsive shared shell.
- **Reports:** tenant setup status, subscription status/usage, security/audit events, failed notifications/jobs.
- **Roles:** Platform Admin, Owner, Org Admin, Branch Admin, Support (time-limited, audited).
- **Integrations:** DNS/domain verification, email/SMS provider abstraction, object storage, secret manager, telemetry.
- **Risks:** tenant leakage; noisy neighbor; feature flag vs paid entitlement confusion; no restore procedure.
- **Deliverables:** stable SaaS Foundation; deployment environments; NFR/SLO baseline; tenant-isolation test suite.
- **Acceptance:** cross-tenant positive/negative tests pass for every tenant entity; branch unauthorized access denied; logs omit secrets/PII; tenant backup can be restored; entitlements enforced server-side; migrations validated on staging.
- **Estimate / release:** 2–3 sprints; **R0 Platform Foundation**.

## Phase 2 — Master Data Management

- **Business objective:** define controlled data that later workflows reference.
- **Modules/features:** service categories/services; product categories/products/brands/UOM; designation/skills; shared tax codes and payment-method catalogue; expense categories; membership/package plan types as definitions only.
- **Dependencies:** Phase 1. Separate definitions from operational use: active tax calculation waits for Phase 7; UOM and products feed Phase 9; membership/package definitions feed Phase 8.
- **Database:** tenant-owned catalog tables, effective-dated prices/tax rules, code normalization, archive/status fields and audit history.
- **API:** catalog CRUD/search/bulk import/export with tenant checks, versioning, validation and duplicate handling.
- **UI/UX:** guided catalog setup, reusable templates, import preview/errors, archive instead of destructive deletion.
- **Reports:** catalog completeness, duplicate/inactive entries, price and tax configuration coverage.
- **Roles:** Org Admin, Catalog Manager, Tax/Finance Admin, HR Admin.
- **Integrations:** controlled CSV import; jurisdiction-approved tax provider/source where selected.
- **Risks:** prematurely activating unsupported tax/payment data; duplicate catalogs across branches; unversioned price changes.
- **Deliverables:** Master Data Dependency Matrix and seeded setup pack.
- **Acceptance:** every downstream reference is tenant-safe; referenced inactive rows cannot be newly used; changes are audited; imports are previewable and idempotent.
- **Estimate / release:** 2–3 sprints; **R1 Business Setup**.

## Phase 3 — User, Role & Employee Management

- **Business objective:** establish who works in the organization and what each person may access.
- **Modules/features:** external and employee users; auth; RBAC; Employee profiles/employment periods; account linking; branch assignment; designation/skills; schedules/shifts; attendance/leave foundation.
- **Dependencies:** Phases 1–2 (skills/designations); branch and roles must exist before scoped access; attendance relies on shift schedules.
- **Database:** user principal type; employment periods; historical employee-account links; assignment validity; attendance/leave records and audit.
- **API:** employee onboarding with optional account; offboarding disables account; rehire creates fresh account; role/branch grants; attendance/leave lifecycle.
- **UI/UX:** role templates; unified create/edit account workflow; Employee-centered PII; separate external profile; compact permission review; manager/team views.
- **Reports:** active headcount by branch; schedule coverage; attendance/leave; access review and dormant accounts.
- **Roles:** Owner, Org Admin, Branch Manager, HR Admin, Employee, Platform Support.
- **Integrations:** identity provider/SSO later; optional time clock hardware only after attendance rules settle.
- **Risks:** status divergence; PII overexposure; branch role escalation; payroll assumptions embedded too early.
- **Deliverables:** Complete RBAC Model, employee onboarding/offboarding runbook.
- **Acceptance:** tenant/branch authorization tests pass; disabled user cannot authenticate; employee termination disables linked account atomically; rehire creates new account and role set; external user has no employee PII duplication.
- **Estimate / release:** 3–4 sprints; **R1 Business Setup**.

## Phase 4 — Customer & CRM Management

- **Business objective:** create a trustworthy customer record and lead-to-customer journey.
- **Modules/features:** customer profile/contact points; preferences/consents; notes/history; lead capture/follow-up; referrals as attribution only; customer merge/dedup.
- **Dependencies:** Phase 1 privacy/audit; Phase 2 service catalog for interest labels; Phase 3 roles for data visibility. Loyalty enrollment is deferred to Phase 8/12 when ledger/benefit rules exist.
- **Database:** tenant-scoped contacts; consent purpose/channel/time/source; lead conversion link; customer merge history; privacy hold/export metadata.
- **API:** CRUD/search, lead conversion, duplicate resolution, consent update, export/delete request.
- **UI/UX:** fast front-desk lookup; timeline; dedup warnings; explicit consent and communication preference controls.
- **Reports:** lead source/conversion, new/returning customers, contact completeness, consent coverage.
- **Roles:** Receptionist, Branch Manager, Marketing, Customer Support.
- **Integrations:** import existing customer data with preview; messaging providers later.
- **Risks:** duplicate profiles, lost source/contact data, privacy leakage, inaccurate merge.
- **Deliverables:** Customer Lifecycle Journey and migration mapping.
- **Acceptance:** lead conversion preserves contact channels and source, is idempotent, and stays within the tenant; export/delete requests are auditable; access is permission-scoped.
- **Estimate / release:** 2–3 sprints; **R1 Business Setup / R2 Core Operations**.

## Phase 5 — Service Operations

- **Business objective:** define what can be delivered, by whom, where and with what equipment.
- **Modules/features:** service catalog activation; branch pricing; durations/process/cleanup buffers; required skills/staff/resources; room/equipment mapping; availability rules.
- **Dependencies:** Phases 1–4; Employee skills/designations and branch records are required.
- **Database:** service/version snapshots; branch-service effective price/duration; resource requirements; skill eligibility; availability policy history.
- **API:** catalog availability, staff/resource eligibility and effective branch price/time lookup.
- **UI/UX:** service setup wizard; branch preview; clear unavailable configuration blockers.
- **Reports:** active services by branch; price variance; staffing/resource coverage.
- **Roles:** Catalog Manager, Branch Manager, Org Admin.
- **Integrations:** none required; later booking channels consume the same availability API.
- **Risks:** price drift and booking based on stale availability.
- **Deliverables:** publishable service menus for each pilot branch.
- **Acceptance:** every bookable service has valid price, duration, branch, staff/resource rules; changes are versioned and do not rewrite completed appointments.
- **Estimate / release:** 2 sprints; **R2 Core Operations**.

## Phase 6 — Appointments & Bookings

- **Business objective:** create and run a reliable appointment book, including walk-ins and online booking.
- **Modules/features:** staff calendar; walk-in queue; scheduled and public booking; waitlist; resource allocation; confirmations/reminders; reschedule/cancel/no-show; check-in, service lifecycle and completion.
- **Dependencies:** Phases 1–5; notification/outbox foundation; customer/service/staff/resource data complete.
- **Database:** appointment header/lines; immutable events; branch-local business date; idempotency; database-enforced conflict prevention and waitlist offers.
- **API:** availability search; create/update/cancel; walk-in; booking channel; lifecycle transitions; webhook/event contracts.
- **UI/UX:** receptionist calendar optimized for fast edits; customer mobile booking; staff day view; accessible slot selection and conflict feedback.
- **Reports:** occupancy, cancellation/no-show, wait time, lead time, channel conversion, schedule coverage.
- **Roles:** Receptionist, Branch Manager, Provider, Customer.
- **Integrations:** SMS/email/push; website widget; Google/social booking only after core flow.
- **Risks:** double booking under concurrency; timezone bugs; stale slot; reminder delivery failure.
- **Deliverables:** complete appointment lifecycle and online booking pilot.
- **Acceptance:** concurrent conflict test proves no staff/resource double-book; every transition emits actor/time event; booking and cancellation policies are tenant/branch scoped; messages are retry-safe and opt-out compliant.
- **Estimate / release:** 4–5 sprints; **R2 Core Operations**.

## Phase 7 — POS, Billing & Payments

- **Business objective:** close a completed service accurately, securely and quickly.
- **Modules/features:** service checkout; tax; discount; tips; split tender; payment provider; wallet/stored value; gift card; refund/void; cash drawer and closeout. Retail product checkout is activated only after Phase 9 stock integration.
- **Dependencies:** Phases 1–6; tax configuration from Phase 2 must be validated for launch jurisdiction; provider account and reconciliation design.
- **Database:** invoice/line/tax/discount/tip/payment/refund; provider transaction/idempotency; cash sessions; appointment and customer snapshots.
- **API:** quote/preview; finalize invoice; collect/authorize/capture; refund; provider webhooks; reconciliation import.
- **UI/UX:** keyboard/touch-first checkout; clear amount due/tax/tip; supervisor approval for sensitive refund/discount; receipt.
- **Reports:** sales by tender, tax, refunds, tips, discounts, cash variance, receivables.
- **Roles:** Cashier, Receptionist, Accountant, Branch Manager.
- **Integrations:** one supported payment processor; tax provider only if required; accounting export.
- **Risks:** incorrect tax/rounding, duplicate captures, PCI scope, refund abuse, branch settlement mismatches.
- **Deliverables:** service POS and reconciled payment pilot.
- **Acceptance:** retry-safe payment capture; invoice arithmetic invariant; refunds cannot exceed captured value; every adjustment is attributable; settlement/cash close reconciles to transaction ledger.
- **Estimate / release:** 4–5 sprints; **R3 Service-to-Cash**.

## Phase 8 — Memberships & Packages

- **Business objective:** sell recurring and prepaid value with correct liability and redemption tracking.
- **Modules/features:** membership/package plans; benefits/eligibility; sale/renewal; balance/entitlement ledger; redemption; expiry/pause/cancel/refund; gift cards if not in Phase 7.
- **Dependencies:** Phases 1–7; invoice/payment/refund ledger must be stable; CRM and consent ready.
- **Database:** plan versions; customer account; immutable liability/entitlement ledger; renewal schedule; redemption audit.
- **API:** quote, purchase, renew, pause/cancel, validate/redeem, refund and balance query.
- **UI/UX:** clear terms, remaining balance, eligibility and expiry at booking/checkout; owner plan editor.
- **Reports:** outstanding liability, sales/renewal/churn, redemptions, expiry exposure.
- **Roles:** Owner, Membership Manager, Receptionist, Cashier, Accountant.
- **Integrations:** payment recurring mandates only where compliant and supported.
- **Risks:** accounting liability errors, over-redemption, transferability and cancellation-law variations.
- **Deliverables:** sellable and redeemable membership/package products.
- **Acceptance:** duplicate webhook/retry does not double charge or redeem; ledger reconciles from sale to redemption/refund; clear customer terms are versioned.
- **Estimate / release:** 2–3 sprints; **R4 Repeat Revenue**.

## Phase 9 — Inventory & Procurement

- **Business objective:** control retail and backbar stock from purchase through use/sale.
- **Modules/features:** vendor; purchase order approval; goods receipt/GRN; lots/expiry; branch stock ledger; transfer; stocktake/adjustment; recipes/consumption; reorder points.
- **Dependencies:** Phases 1–2 product/UOM master; Phase 5 service recipes; Phase 7 invoice and Phase 8 stored value stable for sales/redemptions.
- **Database:** immutable stock ledger; PO/receipt/transfer/count; lot, cost, vendor and stock location; retail/backbar separation.
- **API:** receive, issue, transfer, consume, adjust, reserve, return, reorder and reconcile.
- **UI/UX:** scan-friendly receiving/counting; branch transfer approval; stock movement history and expiry alerts.
- **Reports:** on-hand/valuation, COGS, shrinkage, usage by service, aging/expiry, supplier spend and stockout.
- **Roles:** Inventory Manager, Branch Manager, Accountant, Provider (consumption entry).
- **Integrations:** supplier imports/EDI later; barcode scanner; accounting export.
- **Risks:** negative stock, valuation method mismatch, untracked backbar use, concurrent movement.
- **Deliverables:** controlled purchasing and branch inventory ledger; retail POS activation.
- **Acceptance:** on-hand equals ledger; all moves have actor/reason/source; concurrent transfers/count adjustments preserve invariants; service consumption and retail sales post once only.
- **Estimate / release:** 4–5 sprints; **R5 Inventory Control**.

## Phase 10 — HR & Performance Management

- **Business objective:** turn staff activity into fair, reviewable performance and compensation outcomes.
- **Modules/features:** attendance/leave completion; targets; tiered service/product commission; adjustments/approval; performance review; payroll export/pay run integration.
- **Dependencies:** Phase 3 workforce data; Phase 6 appointments/time; Phase 7 sales/tips/refunds; Phase 9 product sales/consumption for product commissions.
- **Database:** effective-dated rules; time entries/leave; commission basis and calculation snapshots; adjustment approvals; pay-period lock.
- **API:** calculate preview, approve, finalize, export, reverse/correct and employee statement.
- **UI/UX:** staff self-view; manager exception handling; clear calculation transparency and dispute route.
- **Reports:** attendance/leave; utilization; commission detail; target vs actual; pay-run reconciliation.
- **Roles:** HR, Payroll Admin, Branch Manager, Employee, Accountant.
- **Integrations:** payroll provider; time clock only if needed.
- **Risks:** wage law, tips and refund chargebacks, backdated edits, employee privacy.
- **Deliverables:** auditable performance and payroll-ready calculation.
- **Acceptance:** finalized pay period is immutable except correction; each amount traces to source sale/attendance/rule; employee access is limited to own permitted data.
- **Estimate / release:** 3–4 sprints; **R6 Workforce Operations**.

## Phase 11 — Financial Management

- **Business objective:** reconcile commercial activity and understand cash, liability and profitability.
- **Modules/features:** expense entry/approval; cash flow; accounts receivable/payable; settlement reconciliation; revenue/margin dashboard; branch profitability; accounting export.
- **Dependencies:** Phase 7 transaction/tax ledger; Phase 8 liabilities; Phase 9 COGS; Phase 10 payroll cost.
- **Database:** expense, payee, account mapping, settlement batch, adjustment and close-period records; avoid claiming full general ledger unless implemented.
- **API:** import/reconcile, approve, close period, report, export.
- **UI/UX:** finance workspace, exception queue, drill-down from metric to source record.
- **Reports:** cash flow, revenue/tax, gross margin, operating expense, settlement variance, branch contribution.
- **Roles:** Accountant, Owner, Finance Admin, Branch Manager (limited).
- **Integrations:** accounting package, bank/payment settlement feeds.
- **Risks:** double counting, period restatement, tax jurisdiction, incomplete cost allocation.
- **Deliverables:** month-end close pack and finance dashboards.
- **Acceptance:** every report total drills to source; reconcile totals against provider and accounting export; close has review and reopen audit.
- **Estimate / release:** 3–4 sprints; **R7 Financial Control**.

## Phase 12 — Marketing & Customer Retention

- **Business objective:** acquire and retain customers with consent-aware, measurable communication.
- **Modules/features:** loyalty engine; SMS/WhatsApp/email campaigns; referral; win-back; birthday/rebooking journeys; campaign suppression and attribution.
- **Dependencies:** Phase 4 CRM/consent; Phase 6 appointment outcomes; Phase 7/8 sales and membership; Phase 1 notification provider/outbox.
- **Database:** consent history; audience snapshot; campaign/template; send/delivery/click/conversion events; loyalty/referral ledgers.
- **API:** build segment, preview recipients, schedule/send, opt-out, referral attribution, loyalty accrue/redeem.
- **UI/UX:** campaign preview, test send, consent count, quiet hours, human approval and performance view.
- **Reports:** delivery, opt-out, bookings/revenue attributed, loyalty liability and referral conversion.
- **Roles:** Marketing Manager, Owner, Customer Support (limited), Customer.
- **Integrations:** SMS, WhatsApp Business API, email provider; consent and template approval by region.
- **Risks:** spam/consent violations, reputation damage, attribution bias, accidental sensitive-data targeting.
- **Deliverables:** measurable retention journeys with opt-out controls.
- **Acceptance:** no-send suppression is enforced at send time; every message has purpose/provider/status; loyalty balance reconciles and cannot go negative except explicit policy.
- **Estimate / release:** 3–4 sprints; **R8 Customer Growth**.

## Phase 13 — Reporting & Analytics

- **Business objective:** give each role trusted, comparable metrics and drill-down.
- **Modules/features:** executive, branch, employee, customer, revenue and inventory analytics; KPI catalog; scheduled exports; analytics read model.
- **Dependencies:** event and metric semantics stable in Phases 4–12; role/tenant scopes and retention policies.
- **Database:** dimensional/reporting store or read models; metric version and data freshness metadata.
- **API:** scoped query endpoints, cursor pagination, export job, scheduled report and audit.
- **UI/UX:** role-specific dashboard, date/branch filters, accessible visualizations, clear “as of” time and definitions.
- **Reports:** use the KPI catalog in `08-reports-kpi-catalog.md`.
- **Roles:** Owner, Manager, Reception, Accountant, HR, Marketing; each with scoped dimensions.
- **Integrations:** BI/data connector only after authorization model is defined.
- **Risks:** metric disagreement, re-identification in exports, OLTP impact.
- **Deliverables:** governed dashboard and report suite.
- **Acceptance:** metrics reconcile to source; branch filters cannot widen scope; freshness and definitions visible; export access audited.
- **Estimate / release:** 3–4 sprints; **R9 Analytics**.

## Phase 14 — Mobile Applications

- **Business objective:** support staff and customer tasks away from the desktop.
- **Modules/features:** staff mobile schedule/attendance/notifications; customer booking, membership, loyalty, receipts and preferences.
- **Dependencies:** stable APIs and workflows from Phases 3, 6–8, 10 and 12; mobile authentication/session policy.
- **Database:** device/session and push token registry; consent and notification preference; no duplicate business source of truth.
- **API:** mobile session, push registration, offline-safe read views, booking/payment intents and conflict resolution.
- **UI/UX:** native or PWA decision; accessibility, low-bandwidth, secure device logout, biometric unlock only as a local convenience.
- **Reports:** adoption, crash/performance, booking conversion, staff attendance submission.
- **Roles:** Employee, Customer, Manager.
- **Integrations:** app stores/push provider, deep links, payment SDK only if selected provider requires.
- **Risks:** lost device, offline stale booking, app-store scope, feature duplication.
- **Deliverables:** staff and customer mobile journeys with shared APIs.
- **Acceptance:** revoked user/device loses access; booking conflict checks are server-authoritative; privacy and push consent work; supported devices pass release matrix.
- **Estimate / release:** 4–6 sprints; **R10 Mobile**.

## Phase 15 — AI & Enterprise Features

- **Business objective:** improve decisions and franchise/enterprise control after dependable data exists.
- **Modules/features:** churn, revenue, inventory and demand forecast; recommendations; enterprise SSO/SCIM; white-label; franchise governance; data connector.
- **Dependencies:** Phases 1–14; quality historical data; consent/legal review; model evaluation, telemetry and incident controls.
- **Database:** feature/forecast snapshots, model/version/inputs, explanations, feedback and override; tenant boundaries in training and inference.
- **API:** scored recommendation/forecast endpoints with version, confidence, freshness and human override; enterprise provisioning APIs.
- **UI/UX:** explainable insights, confidence/range, source attribution, override and feedback; never silently change price, employee outcome or booking.
- **Reports:** forecast error, adoption, override, disparate-impact and model drift.
- **Roles:** Owner, Analyst, Platform Admin, Enterprise IT Admin.
- **Integrations:** identity/SCIM, data warehouse, approved model provider.
- **Risks:** low-quality data, privacy leakage, bias, automation errors and vendor lock-in.
- **Deliverables:** governed AI pilots and enterprise administration.
- **Acceptance:** offline and shadow evaluation meets agreed thresholds; drift alerts; human approval for material actions; no cross-tenant model leakage; rollback/disable control tested.
- **Estimate / release:** 4–6 sprints after readiness; **R11 Enterprise & Intelligence**.

## Release mapping

| Release | Phases | Outcome |
|---|---|---|
| R0 Platform Foundation | 1 | Secure tenant-ready foundation and migration/release controls |
| R1 Business Setup | 2–4 | Configure catalog, team, access and customer base |
| R2 Core Operations | 5–6 | Deliver services and manage bookings/walk-ins |
| R3 Service-to-Cash | 7 | Complete and reconcile service checkout |
| R4 Repeat Revenue | 8 | Membership/package/gift value is sold and redeemed |
| R5 Inventory Control | 9 | Purchasing, stock and retail checkout connected |
| R6 Workforce Operations | 10 | Attendance, commission and pay-ready outputs |
| R7 Financial Control | 11 | Close and profitability view |
| R8 Customer Growth | 12 | Consent-aware campaigns and loyalty |
| R9 Analytics | 13 | Trusted role-scoped reporting |
| R10 Mobile | 14 | Staff and customer mobile journeys |
| R11 Enterprise & Intelligence | 15 | Franchise, SSO, white label, governed AI |

## Phase 9 completion record — 11 December 2026

Customer self service now completes invitation/recovery, governed booking and changes, and owned financial/benefit visibility. See ../project-planning/phase-9-results.md for acceptance evidence and deployment limits. The next authorized roadmap phase is Phase 10 planning when requested; no Phase 10 implementation is included here.
