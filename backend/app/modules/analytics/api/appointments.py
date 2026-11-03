from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.api.appointment_permissions import (
    accessible_branch_ids,
    ensure_branch_permission,
)
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/appointment-operations")
async def appointment_operations_report(
    from_date: date = Query(),
    to_date: date = Query(),
    branch_id: UUID | None = None,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    if to_date < from_date:
        raise HTTPException(status_code=422, detail="to_date cannot precede from_date")
    if (to_date - from_date).days > 365:
        raise HTTPException(status_code=422, detail="Report range cannot exceed 366 calendar days")

    allowed_branch_ids = await accessible_branch_ids(session, current, "APPOINTMENT_VIEW")
    branch_query = select(Branch).where(
        Branch.organization_id == current.organization_id,
        Branch.status == "ACTIVE",
        Branch.id.in_(allowed_branch_ids),
    ).order_by(Branch.name)
    branches = list((await session.execute(branch_query)).scalars().all()) if allowed_branch_ids else []
    if branch_id is not None:
        await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
        if branch_id not in {branch.id for branch in branches}:
            raise HTTPException(status_code=404, detail="Branch not found")
        report_branches = [branch for branch in branches if branch.id == branch_id]
    else:
        report_branches = branches

    results = []
    for branch in report_branches:
        try:
            branch_zone = ZoneInfo(branch.timezone or "UTC")
        except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=f"Branch {branch.id} has an invalid timezone") from exc

        start_utc = datetime.combine(from_date, time.min, branch_zone).astimezone(timezone.utc)
        end_utc = datetime.combine(to_date + timedelta(days=1), time.min, branch_zone).astimezone(timezone.utc)
        local_date = func.date(func.timezone(branch.timezone or "UTC", Appointment.scheduled_start)).label("business_date")
        rows = await session.execute(
            select(local_date, Appointment.status, func.count(Appointment.id))
            .where(
                Appointment.organization_id == current.organization_id,
                Appointment.branch_id == branch.id,
                Appointment.scheduled_start >= start_utc,
                Appointment.scheduled_start < end_utc,
            )
            .group_by(local_date, Appointment.status)
            .order_by(local_date, Appointment.status)
        )
        days: dict[str, dict[str, int]] = {}
        totals: dict[str, int] = {}
        for business_date, status, count in rows.all():
            status_name = status.value if isinstance(status, AppointmentStatus) else str(status)
            day = business_date.isoformat()
            days.setdefault(day, {})[status_name] = int(count)
            totals[status_name] = totals.get(status_name, 0) + int(count)

        results.append({
            "branch_id": str(branch.id),
            "branch_name": branch.display_name or branch.name,
            "timezone": branch.timezone or "UTC",
            "status_counts": totals,
            "appointment_count": sum(totals.values()),
            "cancelled_count": totals.get(AppointmentStatus.CANCELLED.value, 0),
            "no_show_count": totals.get(AppointmentStatus.NO_SHOW.value, 0),
            "daily_counts": [
                {"business_date": day, "status_counts": counts, "appointment_count": sum(counts.values())}
                for day, counts in sorted(days.items())
            ],
        })

    return {
        "from_date": from_date.isoformat(),
        "to_date": to_date.isoformat(),
        "date_basis": "branch_local_scheduled_date",
        "available_branches": [
            {"id": str(branch.id), "name": branch.display_name or branch.name}
            for branch in branches
        ],
        "results": results,
        "limitations": [
            "Counts use the appointment's current status and scheduled start date; status transition dates are not reported.",
            "Cancellation and no-show counts are shown without rates because an eligible denominator and late-cancellation policy are not yet defined.",
        ],
    }
