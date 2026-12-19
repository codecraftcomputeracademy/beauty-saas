# Dashboards, KPIs, Reports & Definitions

## Purpose and ownership

Create a single governed definition for each metric and report. **Accountable:** Analytics/Product Owner; finance owns money definitions, operations owns service metrics, privacy approves exports. Update when source events, accounting rules, or dashboard consumers change. Dependencies: billing, appointment, inventory, workforce and marketing data semantics.

## KPI definition template

```text
Metric ID / display name:
Business question / user:
Numerator / denominator / exclusions:
Source events/tables:
Date basis and timezone:
Currency/tax/refund treatment:
Branch and tenant scope:
Refresh/freshness target:
Drill-down and access policy:
Known limitations:
Owner / version / acceptance reconciliation:
```

## Initial catalog

| KPI | Definition direction | Primary users |
|---|---|---|
| Gross and net sales | Gross service/product lines less discounts/refunds; specify tax/tip treatment | Owner, Accountant |
| Collected cash | Captured tender less refunds/chargebacks; separate cash/card/provider settlement | Owner, Accountant |
| Invoiced sales (current report) | Issued invoice total after discounts and tax, excluding carried balances; net invoiced sales subtract credits on their posting date. Tips are not modelled | Owner, Manager |
| Payments recorded (current report) | Sum of recorded payment entries by branch-local received date; not provider settlement or bank deposit | Owner, Accountant |
| Occupancy | Booked/delivered service minutes divided by available eligible staff minutes; define blocked time | Owner, Manager |
| Revenue per available hour | Net service sales over available provider hours; document attribution | Owner, Manager |
| Rebooking rate | Eligible completed visits followed by a booking within defined window | Manager, Marketing |
| No-show/cancellation rate | Count and revenue exposure by status; define late-cancel rules | Manager, Reception |
| Appointment counts by status (current report) | Current appointment status grouped by scheduled branch-local date; cancellation/no-show counts shown without rates | Manager, Reception |
| New vs returning clients | First-ever visit vs prior completed visit in tenant policy | Owner, Marketing |
| Retention / lapse | Cohort return within 30/60/90/180-day business-specific windows | Owner, Marketing |
| Average ticket | Net invoice value per completed checkout; state whether retail/tax/tip included | Owner, Manager |
| COGS / gross margin | Stock cost consumed/sold against net sale; declare inventory valuation policy | Owner, Accountant |
| Labor / commission ratio | Approved payroll and commissions divided by comparable net sales | Owner, HR |
| Membership liability | Unredeemed stored value/benefit obligation per approved accounting policy | Accountant, Owner |
| Lead conversion | Converted leads divided by qualified leads; preserve source and cohort | Marketing |
| Campaign ROI | Attributed incremental net margin less campaign cost; define attribution window | Marketing, Owner |

## Report set by persona

Owner: branch comparison, revenue/margin, utilization, retention, cash, inventory and staffing risk. Manager: daily schedule, gaps, no-show, staff performance, stockout and cash close. Receptionist: today/next appointments, waitlist, outstanding balances and follow-up tasks. Accountant: tax, payment tender, refunds, settlement, AR/AP, tips and export. Marketing: source, consent, deliverability, conversion and win-back. HR: hours, leave, commission, pay-run reconciliation and skills status.

## Governance

Every report must be tenant/branch scoped, permission-gated, timestamped with freshness, filterable with stable semantics, drillable to authorized source records, and export-audited. Avoid aggregate exports that can re-identify individuals. Reconcile financial reports against immutable ledgers before release.

## Operational dashboard contract — Phase 4, 23 November 2026
The implemented dashboard selects exactly one authorized active branch. No cross-currency sum or currency conversion is presented. The business date defaults to the branch's current date, not the browser date. Bounds are local midnight inclusive to the next local midnight exclusive, including 23/25-hour daylight-saving days.

| Display | Source and exclusions | Time basis / drilldown |
|---|---|---|
| Visits | Unique appointments in BOOKED, CONFIRMED, CHECKED_IN, IN_PROGRESS or COMPLETED. A linked queue row is never added again. Draft, cancelled and no-show are excluded. | Selected local scheduled date; appointment workspace |
| Expected | BOOKED + CONFIRMED current visit states, including waiting walk-ins whose canonical visit is still booked | Same date; does not assert a customer has not arrived |
| Checked in / In progress / Completed | Disjoint canonical visit status counts, not individual services | Same date; current state, not historical as-of state |
| Walk-in visits | WALK_IN origin subset of Visits; converted appointments follow their current origin | Same date; never added to Visits |
| Past scheduled start | BOOKED/CONFIRMED visits whose scheduled start precedes snapshot time | Same selected date; not a policy-defined late-arrival or no-show judgment |
| Awaiting checkout | Completed visit with a completed service, no unresolved lines and no linked invoice | Same selected date; existing checkout validates again |
| Waiting now / average walk-in wait | WAITING/ASSIGNED queue entries linked to a waiting WALK_IN visit, or legacy standalone entries. Duplicate visit links collapse to earliest arrival. Excludes converted/terminal/in-service visits and future arrival timestamps. | Current queue, including earlier arrival dates; elapsed minutes from recorded arrival; no general appointment wait inferred |
| Net invoiced sales | Phase 3 net_invoiced_total: issued own-sale total less posted credits; tax included, carried debt excluded | Selected local posting date; a credit for an older invoice reduces this date's net sales |
| Net recorded collections | Gross non-deposit invoice tender + deposit receipts - non-deposit payment returns - deposit refunds | Selected local receipt/return date. Deposit applications/corrections excluded; not provider settlement |
| Outstanding now | Invoice total - net paid - credited - transferred; all dates | Current balance; oldest open invoice identity opens directly |
| Deposit liability now | Branch deposit ledger sum | Current branch/currency liability, not selected-date closing balance |

Headline totals use SQL aggregates; displayed work and outstanding lists are limited to 30 with independent totals. Daily metrics are current statuses grouped by scheduled date, not point-in-time historical snapshots. Work prioritizes checked-in, in-progress, ready-to-checkout, then expected visits. Financial summaries reuse the sales report without a second money formula. Each section has an independent last-success timestamp, 60-second visible-tab polling, manual refresh, failure/denial and stale indicators. Scope or access changes discard old snapshots; missing data is never rendered as zero. Nearby concurrent commits may be observed across separate read queries; use the governed daily close for reconciliation.

Operations requires APPOINTMENT_VIEW at the branch. Finance requires BILLING_VIEW. Mutation buttons require the corresponding branch grant and use existing guarded APIs. No inferred utilization, conversion, rebooking, membership or availability KPI is represented as measured.

## Phase 8 package value projections — 7 December 2026

Sales/revenue results include package_delivered_net_value and package_delivered_original_tax at the serving branch for the selected posting period, net of service restorations. membership_service_discounts similarly nets reversed usage. unused_package_allocation_as_of_now and unspent_package_funding_as_of_now are current selling-branch projections for open packages, including expired unspent contracts. Cancellation removes the unused obligation while retaining delivered history. These current balances are not historical as-of-period balances.

Prepaid service coverage is excluded from new invoice net sales. Original purchase collections are counted once. Never add delivered allocation to sales/collections as if it were another receipt, or aggregate different currencies. Operational projections are not statutory accounting recognition.
