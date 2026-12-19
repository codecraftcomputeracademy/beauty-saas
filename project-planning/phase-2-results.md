# Phase 2 delivery record — Front Desk Excellence

**14 November 2026. Engineering acceptance passed.** The salon staff acceptance check remains a deployment step. The release uses the Phase 1 security schema at `3a71d4be920c`. Phase 2 adds no migration, permission, seed or business module.

## Results against the assessment

| Finding or workflow | Behavior delivered |
|---|---|
| F05 — Check-in released staff and rooms | Booked, confirmed, checked-in and in-progress visits reserve pending and in-progress service segments. Completing or skipping a line releases that segment while the next service can still reserve its slot. A service ending at 11:00 and another starting at 11:00 can use the same employee. |
| F06 — Staff collisions between branches | Employee reservations cover the whole organization. Rooms and equipment stay branch-specific. Allocation checks use the local service date, active staff, effective branch assignments, shifts, breaks and exceptions. A conflict at another branch does not disclose the other customer or visit. |
| F07 — Reassignment and simultaneous writes | Reassignment validates the proposed team and retained rooms together. Multi-line bookings take employee locks in a consistent order before resource locks. Calendar, checkout and linked queue mutations share a visit-first locking order. Branch-local numbering serializes simultaneous walk-in arrivals. A PostgreSQL deadlock or serialization cancellation on a scheduling write returns a retryable 409. |
| Walk-in and appointment handoff | Queue priority can change without advancing the visit. Starting and closing service from the calendar updates the linked queue. Converting a waiting walk-in preserves its visit ID and queue history and ignores its own old slots during validation. Repeating close leaves the completion history intact. Checkout receives completed service lines and their saved prices. |
| Reception usability | The appointment list opens the list. A new booking uses the selected calendar date and branch time zone. A conflict appears inside the form and preserves the team, notes and selected customer, including a customer created during that attempt. A team change is submitted once with the entire proposed selection. A slow response for another branch/date cannot replace the current schedule. |
| Scoped operator actions | Appointment create, update and checkout controls follow branch grants. A view-only operator can inspect a visit. Editing requires a selected branch. A transient data failure offers a retry. Appointment policy edits use the shared Branch Settings form, including organization defaults when the operator has that scope. |

## Verification

| Check | Result |
|---|---|
| Safe backend suite | 93 tests passed, with three existing warnings. Includes legacy and multi-line input, duplicate allocation rejection, scope and overlap predicates, and retry behavior for transaction errors. |
| PostgreSQL through actual API routes | 13 scenarios passed in disposable databases. Includes a checked-in two-person visit with a required room, concurrent bookings at two branches, simultaneous arrivals, cancel versus convert, skipped-line exclusion and checkout for a walk-in. |
| Replay and restore | The empty migration and restored database both matched the source head and 79 registered tables. The restore marker and head passed. |
| Production frontend | TypeScript and Vite passed. Nine Chrome journeys used synthetic HTTP responses, including a visible visit in a read-only branch, a delayed response, and a New York browser booking at a Kolkata branch. |
| Branch clock | Five checks covered the Kolkata half-hour offset, the New York 23- and 25-hour days, and skipped or ambiguous local input. |
| API inventory | 210 operations, zero reported authentication declaration or permission reference issues. |

[Release evidence](evidence/phase2-release.json) · [PostgreSQL report](evidence/phase2-front-desk.json) · [Browser report](evidence/phase2-browser.json) · [Execution plan](phase-2-front-desk-plan.md)

## Technical debt removed and principal files

Paths are relative to the repository root.

| Area | Changes |
|---|---|
| Scheduling model and services | `backend/app/modules/scheduling/models/appointment.py` holds reservation states shared by the employee and resource conflict services. `services/booking_service.py`, `employee_availability_service.py`, `resource_availability_service.py`, `employee_conflict_service.py` and `resource_conflict_service.py` under scheduling implement interval, staffing, scope and lock rules. |
| API | `backend/app/modules/scheduling/api/appointments.py`, `appointment_operations.py`, `appointment_permissions.py`. Creation, editing, reassignment, progress, conversion and close use existing tables and endpoints. Staff lookup accepts an optional branch-local date. |
| Frontend | `frontend/src/App.tsx`, `frontend/src/lib/api.ts`, `frontend/src/features/appointments/AppointmentsPage.tsx` and `branchTime.ts`. The operator time-zone conversion is isolated and role checks consume Phase 1 grants. `frontend/src/features/branchOperations/AppointmentSettingsSection.tsx` and `BranchOperationsPage.tsx` share policy editing with the appointment workspace. |
| Tests and diagnostics | `backend/tests/unit/test_front_desk.py`, `backend/scripts/diagnostics/check_front_desk.py`, `scripts/verify_phase2_front_desk.py`, `scripts/verify_phase2_browser.cjs`. |
| Documentation | Phase 2 execution plan, this report, evidence, canonical roadmap, API specification, testing strategy and implementation log. |

## Operator acceptance and remaining risks

1. Verify the target salon database is on `3a71d4be920c` and the matching Phase 1 sign-in and access checks have passed. If it still needs Phase 1, use the [security rollout guide](../docs/phase-1-rollout.md). Deploy the matching Phase 2 API and frontend together.
2. Using approved staging accounts, open **Appointments & Operations → Appointment List**. Choose a branch and a date. Book and check in a multi-service visit. Confirm the shared employee is unavailable at the second branch for that slot, and another eligible person can be assigned. Use **Walk-ins & Waiting List** to check priority and conversion.
3. Complete one service, skip another with a reason, close the visit and open checkout. Confirm the correct branch, customer, completed line and price. Check a view-only operator sees the visit without edit controls. Record staff sign-off before production use.

The disposable and browser fixtures establish workflow behavior. Peak-hour latency, actual salon staff acceptance and overlapping bookings created before this fix remain deployment checks. The upgrade does not rewrite historical visits. Scheduled intervals govern capacity. Travel time between branches and overruns beyond the scheduled end require a separate operating policy. In-form recovery covers ordinary validation and availability conflicts; closing the browser discards the draft. Existing cancellation and rescheduling cutoff preferences are stored; this phase does not impose new restrictions on staff acting at the desk.

## Readiness and next phase

| Engineering estimate | Phase 1 exit | Phase 2 exit |
|---|---:|---:|
| Workflow reliability | 52/100 | 60/100 |
| UX | 60/100 | 62/100 |
| Overall product readiness | 56/100 | 58/100 |

The workflow increase reflects demonstrated collision handling, consistent visit/queue transitions and verified checkout handoffs. The UX increase reflects branch-scoped actions and measured-in-test recovery of the booking form. The original assessment weights yield 58.1 overall with architecture 60, security 64, scalability 42 and competitive readiness 32 held constant. These are provisional review judgments with approximately ±10 points uncertainty. Live operator timing and peak-load measurements remain outstanding.

**Phase 3 — Billing & Financial Integrity** is next. Begin its entry review with the completed-visit handoff and follow a single financial intent through payment retry, invoice/receipt, deposit allocation and reconciliation.
