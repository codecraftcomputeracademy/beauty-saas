# Navigation, Screens, Workflows & UX Standards

## Purpose, scope and owners

Define consistent role-aware journeys for desktop, tablet and mobile. **Accountable:** Product Design Lead; contributors are Product Owner, accessibility specialist, salon operators and frontend lead. Update when a workflow, permission, navigation item, device target or user research finding changes. Dependencies: requirements, RBAC, API state/error contracts and design system.

## Experience principles

- Optimize the front desk for speed, keyboard/touch use and recovery from mistakes.
- Keep customer self-service separate from staff administration.
- Show branch and business date clearly; retain a user's selected scope only when authorized.
- Use progressive disclosure for advanced configuration; group long permission/catalog lists.
- Explain empty, loading, denied, stale and failed states. A hidden menu item is not a user explanation.
- Preserve unsaved work and make destructive/financial actions confirmable, reversible where possible and auditable.
- Meet WCAG 2.2 AA target: keyboard access, visible focus, contrast, semantics, zoom/reflow and screen-reader names.

## Navigation baseline

Workspace; Appointments & Operations; Customers & CRM; Services & Products; Sales & Billing; Memberships & Loyalty; Inventory & Purchasing; Staff & HR; Finance; Reports & Analytics; Organization Settings; Branch Settings; User Management & Security; Platform Administration (platform role only). Navigation visibility is permission-derived; every API independently enforces access.

## Screen inventory and critical journeys

| Screen family | Primary journey | UX requirements |
|---|---|---|
| Tenant setup | Create organization → branch → preferences → plan | Setup progress, required vs optional fields, preview timezone/currency/tax, recoverable onboarding |
| Master data | Catalog, service, product, UOM, tax, roles | Import preview, validation, archive history, effective dates, duplicate warnings |
| Workforce | Employee onboarding → account/role → shifts → offboard | Employee PII single source, least privilege, compensation isolated, clear offboarding impact |
| Customer | Search/create → consent → lead convert → visit history | Fast lookup, duplicate merge with preview, preference/consent visibility, no unnecessary PII |
| Service operations | Configure service → branch/staff/resource availability | Show blockers and test availability before publish |
| Appointment book | Search slot → book → confirm → check in → deliver → close | Calendar performance, conflict feedback, waitlist, status history, customer context |
| Checkout | Load appointment → add services/products → tax/tip/tender → receipt | Fast cart, clear totals, split tender/refund roles, idempotent submission |
| Membership/inventory | Sell/redeem or receive/transfer/count | Live balance/stock with ledger history and warnings |
| Owner analytics | Compare branches → drill into source | Definitions, freshness, currency/timezone, authorized export |
| Mobile | Staff schedule / customer booking | Responsive layouts, touch target, offline/error messaging and secure session controls |

## Content template for a screen

```text
Screen ID / route / release:
Persona / jobs:
Entry points / prerequisites:
Primary action / secondary actions:
Information hierarchy:
Tenant and branch context:
Permission requirements:
Loading / empty / error / denied / stale states:
Validation / confirmation / undo:
Mobile, keyboard and accessibility:
Analytics events (privacy reviewed):
Acceptance and usability test tasks:
```

## Ownership and update process

Designer owns component and interaction specs; Product Owner approves workflow; engineering documents constraints; accessibility and operations participate in review. Before release run task-based usability tests with at least one owner/manager, receptionist/cashier and practitioner for affected workflows. Update after research or workflow change and link designs to requirements and sprint IDs.

## Phase 4 daily workspace
One branch/date control row; role-scoped quick actions; visit metrics and current work; independently authorized billing totals and older receivables. Unknown data uses a dash and error explanation; a successful empty result uses zero/empty wording. Refresh failures retain visibly stale data only within the same authorized scope. Branch/date/access changes immediately clear prior data and abort old requests.

Tables have one sticky header and contained horizontal/vertical scrolling. Money retains currency precision. Dashboard actions preserve destination context rather than forcing a second selection. The shell header is compact. On mobile, closed navigation is hidden and inert, opening moves focus into the menu, Tab stays within it, and Escape restores focus to the opener. Deployment-phase terminology is removed from the persistent shell.

## Phase 5 customer workspace

Keep Customers & CRM navigation. Customers open a modal workspace with profile, permission-scoped history, contact preferences and authorized duplicate resolution. Lists search/page on the server. Read-only actors see no mutation controls. Stale saves preserve the draft and offer explicit reload. Native customer dialogs trap focus and support Escape; tables scroll within the available viewport. Rebook opens the existing appointment form with selected customer and previously completed services still available, current prices and unassigned staff/resources; confirm a new date and availability.


## Phase 7 — 27 November 2026

Employee workspace uses server directory/manager search, reviewed saves, explicit conflict reload, read-only controls, independently governed pay/documents and employment/open-work history. Failed detail loads disable replacements. Open service times use branch timezone; rehire credentials stay out of browser storage.


## Phase 8A — 29 November 2026

Organization Settings → Membership & Package Policies uses categorized accordions, default values and per-setting branch override controls. Branch Settings → Branch Membership Policies distinguishes inherited, editable and locked values. Stale saves preserve drafts; explicit reload/discard is required. Reasons and paginated history are visible, and view-only users have no save controls.

## Phase 8 customer workflow — 7 December 2026

Customer workspace includes a permission-gated Memberships & packages section with branch scope, retained terms, remaining visits and paginated history. Purchase/renew requires review of quoted policy and plan terms, then uses the existing payment page. The receipt distinguishes pending funding from activation.

POS offers explicit membership and per-service package/quantity selection. Authoritative preview prevents proceeding with stale benefits; package coverage is not displayed as new payment or discretionary discount. Lifecycle actions require a reason and reviewed revision. Cancellation displays original tender allocations. Desktop/mobile layouts retain internal table scrolling. No separate membership cashier page is introduced.


## Phase 9A customer access — 9 December 2026

Staff access controls are in Customers & CRM > Customers > Open customer > Customer access. Customers enter /customer with a separate mobile layout and no staff navigation. Activation suggests the existing mobile and permits a unique family username. Private links are removed from history; credentials remain in page memory. Recovery codes appear once; remote recovery explicitly waits for manager approval.

## Phase 9 complete portal — 11 December 2026

/customer is a separate customer entry with My appointments, Book a visit, Bills & balances, Memberships & packages and Account security. Booking is search/select → branch-local time check → explicit quote/cutoff review → confirmation or pending staff approval. Reschedule preserves services and price; cancellation asks for confirmation. A rejected quote remains unavailable until reviewed again; revoked sessions clear the workspace. Interrupted commands can be recovered after signing in without duplicating visits.

Receipts have one item header and a scrollable narrow-screen grid, original totals, corrections/returns and a print action. Branch currencies and deposits are visibly separated. Benefits show remaining units and current funding/pause/expiry status. No online payment CTA is offered. Branch Settings → Appointment Settings groups customer self-service switches and exposes a collapsed organization-defaults section only to organization policy administrators. Revoking branch overrides immediately refreshes the branch form as read-only.
