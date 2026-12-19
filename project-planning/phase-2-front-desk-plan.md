# Phase 2 — Front Desk Excellence

## Entry review, 14 November 2026

Phase 1 engineering acceptance passed at revision `3a71d4be920c`. The live installation and staff sign-off have separate rollout steps. Phase 2 uses the scoped access manifest, existing appointment, service, staff/resource assignment, queue and event tables, and existing completed-visit checkout endpoint. Review covered the F05–F07 findings, booking and availability services, appointment and walk-in endpoints, operator UI and branch settings.

## Delivery sequence and acceptance

1. Correct occupancy. A booked, confirmed, checked-in or in-progress visit reserves its pending and in-progress segments. Completed and skipped lines release their scheduled capacity. Use half-open intervals, tenant-wide employee conflicts, and branch-specific resource conflicts. Validate active staff and effective branch assignments on the branch-local service date.
2. Serialize writes. Lock the visit before reading mutable progress, acquire employee then resource locks in stable order across the entire request, and serialize branch queue numbering. Validate the complete staff/resource set on reassignment, including empty sets. Reject conflicting writes atomically.
3. Keep walk-in and visit state consistent. Use one visit-first lock order across queue and calendar mutations, propagate start/close/cancel, retain converted queue history, and make repeated close safe. Test conversion against the visit’s own reservations and unrelated occupancy.
4. Make the operator UI match branch grants, preserve all selected staff, retain the selected customer on retry and show booking errors in the form. Keep branch/date selection stable and reject stale list responses. Keep workflow policies in Branch Settings.
5. Verify the production build, safe backend suite, role-aware browser journeys, and a disposable PostgreSQL rehearsal of the booking-to-checkout handoff, simultaneous bookings and lifecycle changes. Record the results separately from live salon acceptance.

## Architectural impacts and risks

Reuse existing transaction boundaries and row locks. Preserve existing HTTP shapes and legacy single-service booking input. Test adjacent slots, shared staff, released service lines, existing walk-ins, two-operator races and read-only reception access. Preserve existing branch policy defaults. No travel-time buffer or financial posting changes are introduced. Rollout should exercise the actual branch schedules, staff and roles after Phase 1 is installed.
