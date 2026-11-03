# Group D — Service Operations Contract

**Status:** Proposed baseline; reconcile API and migration details against generated OpenAPI/deployed schema before freezing.  
**Owner:** Operations Product/Backend Lead. **Approvers:** Product Owner, Salon Operations SME, Principal Architect, QA.  
**Scope:** branch service availability, staff/resource eligibility, appointment booking and lifecycle, walk-ins and service delivery. Billing owns invoices and payments.

## Ownership and data rules

- Group B owns Employees, employment, branch assignment, skills and schedules. Group D consumes those records and must not mutate workforce data.
- Group B owns service definitions; Group D consumes branch service price/duration and availability policy. A booking stores the selected branch service and price/duration snapshot needed to preserve history.
- Group C owns Customers and contact points. Appointments reference active tenant-scoped customers; a customer's later inactivation does not erase appointment history.
- Group D owns appointments, appointment service lines, resource assignments, walk-in queue entries and appointment lifecycle events.
- Group E billing consumes appointment and service-line identifiers plus completion state. Billing owns invoice/payment/refund state and must not directly mutate appointment lifecycle.

## Booking invariants

1. Branch and tenant scope are derived/validated from the authenticated context; branch permissions are checked for each operation.
2. Bookings require an active branch service and active customer. Employee and resource assignments must be eligible, available and assigned to the branch.
3. Timestamps must be timezone-aware instants. Store instants consistently and validate opening hours, employee schedules and resource schedules in the branch timezone.
4. Multi-service appointments allocate service lines sequentially using their configured durations. Persist price/duration snapshots for downstream billing and historical display.
5. Overlap checks use half-open intervals (`existing_start < requested_end` and `existing_end > requested_start`) and consider only active appointment statuses.
6. Allocation checks acquire row locks on sorted Employee IDs, then sorted Resource IDs, before conflict queries. Every write path that creates, reschedules or assigns allocated resources must use the shared booking validation service and commit the validation plus allocation in the same transaction.
7. Status transitions are explicit and append an actor/timestamp event. Closed appointments cannot be edited; completed service lines are not rewritten.

## Current interface surface

| Operation | Route | Contract behavior |
|---|---|---|
| List/create appointments | `GET/POST /appointments` | Tenant and branch-scoped operations with active customer, branch service and allocation validation. |
| Edit/reschedule | `PATCH /appointments/{appointment_id}` | Keep the branch fixed; revalidate all lines and allocations atomically. |
| Transition appointment status | `PATCH /appointments/{appointment_id}/status` | Validate lifecycle transition, cancellation/no-show details and event history. |
| Assign employees to service line | `PUT /appointments/{appointment_id}/services/{service_id}/employees` | Revalidate with the current line excluded from self-conflict checks; serialize employee allocation. |
| Manage walk-in queue | `/appointments/walk-ins...` | Preserve queue history and use the same availability/allocation rules when scheduling or converting a walk-in. |

Permission codes and branch-scope rules are defined in canonical RBAC/API docs. UI calendar visibility is not authorization.

## Checkout handoff

On completion, consumers may read the appointment ID, customer ID, branch ID, service-line IDs, selected branch service, quantity, effective unit-price snapshot, duration and lifecycle state. Billing should create its own immutable invoice snapshot and reference source appointment/service-line IDs. Appointment completion does not imply payment, and payment/refund events must not silently rewrite service delivery history.

## Release acceptance

- Concurrent requests for the same employee/resource cannot both pass allocation validation and commit overlapping active appointments through supported write paths.
- Tenant/branch negative cases fail closed; inactive branches, services, customers, employees or resources cannot be newly booked.
- Branch-timezone schedule validation and UTC overlap checks agree across daylight-saving boundaries and business-date transitions.
- Booking, reschedule, cancellation, no-show, check-in and completion preserve actor/time event history.
- Walk-in conversion preserves queue history and cannot create a conflicting appointment.
- Checkout can read stable completed service snapshots without mutating appointment data.
