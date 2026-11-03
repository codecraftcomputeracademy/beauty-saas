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
| Invoiced sales (current report) | Sum of invoice totals by branch-local issue date; current service billing excludes tax/discount/refund/tip | Owner, Manager |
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
