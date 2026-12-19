"""Scoped operational read models. Lists are bounded; totals are SQL aggregates."""
from datetime import date, datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.branch_permissions import accessible_branch_ids, ensure_branch_permission
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_service import AppointmentService
from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry
from app.modules.customer.models.customer import Customer
from app.modules.billing.models.invoice import Invoice
from app.modules.billing.models.financial_controls import BillingDayClose
from app.modules.billing.services.business_day import day_bounds
from app.modules.analytics.api.sales import sales_revenue_report

router = APIRouter(prefix="/dashboard", tags=["Reports & Analytics"])
LIST_LIMIT = 30
ACTIVE = ("BOOKED", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS", "COMPLETED")


def visit_counts(grouped):
    counts = {}
    walk_ins = 0
    for status, source, count in grouped:
        key = status.value if isinstance(status, AppointmentStatus) else str(status)
        counts[key] = counts.get(key, 0) + int(count)
        if key in ACTIVE and source == "WALK_IN":
            walk_ins += int(count)
    return {
        "visits": sum(counts.get(key, 0) for key in ACTIVE),
        "walk_ins": walk_ins, "expected": counts.get("BOOKED", 0) + counts.get("CONFIRMED", 0),
        "checked_in": counts.get("CHECKED_IN", 0), "in_progress": counts.get("IN_PROGRESS", 0),
        "completed": counts.get("COMPLETED", 0), "cancelled": counts.get("CANCELLED", 0),
        "no_show": counts.get("NO_SHOW", 0),
    }


def stamp(branch, day):
    return {"branch_id": str(branch.id), "business_date": day.isoformat(),
            "timezone": branch.timezone or "UTC", "currency_code": branch.currency_code,
            "generated_at": datetime.now(timezone.utc).isoformat(), "list_limit": LIST_LIMIT}


async def branch_for(session, current, branch_id, permission):
    await ensure_branch_permission(session, current, permission, branch_id)
    branch = await session.scalar(select(Branch).where(
        Branch.organization_id == current.organization_id, Branch.id == branch_id, Branch.status == "ACTIVE"))
    if branch is None:
        raise HTTPException(404, "Branch not found")
    return branch


@router.get("/context")
async def dashboard_context(current: CurrentUserContext = Depends(get_current_user_context),
                            session: AsyncSession = Depends(get_db_session)):
    ids = set()
    for permission in ("APPOINTMENT_VIEW", "BILLING_VIEW", "BILLING_CREATE"):
        ids.update(await accessible_branch_ids(session, current, permission))
    branches = list(await session.scalars(select(Branch).where(
        Branch.organization_id == current.organization_id, Branch.status == "ACTIVE", Branch.id.in_(ids)
    ).order_by(Branch.name)))
    result = []
    for branch in branches:
        try:
            today = datetime.now(ZoneInfo(branch.timezone or "UTC")).date().isoformat()
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            today = None  # Configuration error must not silently use the operator's time zone.
        result.append({"id": str(branch.id), "name": branch.display_name or branch.name,
                       "timezone": branch.timezone or "UTC", "currency_code": branch.currency_code,
                       "today": today})
    return {"branches": result}


@router.get("/operations")
async def dashboard_operations(branch_id: UUID, business_date: date,
                               current: CurrentUserContext = Depends(get_current_user_context),
                               session: AsyncSession = Depends(get_db_session)):
    branch = await branch_for(session, current, branch_id, "APPOINTMENT_VIEW")
    start, end = day_bounds(branch, business_date)
    scope = (Appointment.organization_id == current.organization_id, Appointment.branch_id == branch_id,
             Appointment.scheduled_start >= start, Appointment.scheduled_start < end)
    grouped = (await session.execute(select(Appointment.status, Appointment.booking_source, func.count())
        .where(*scope).group_by(Appointment.status, Appointment.booking_source))).all()
    metrics = visit_counts(grouped)
    now = datetime.now(timezone.utc)
    metrics["past_due"] = int(await session.scalar(select(func.count()).select_from(Appointment).where(
        *scope, Appointment.status.in_(("BOOKED", "CONFIRMED")), Appointment.scheduled_start < now)) or 0)
    invoiced = select(Invoice.id).where(Invoice.organization_id == current.organization_id,
        Invoice.appointment_id == Appointment.id).exists()
    delivered = select(AppointmentService.id).where(
        AppointmentService.organization_id == current.organization_id,
        AppointmentService.appointment_id == Appointment.id, AppointmentService.status == "COMPLETED").exists()
    unresolved = select(AppointmentService.id).where(
        AppointmentService.organization_id == current.organization_id,
        AppointmentService.appointment_id == Appointment.id,
        AppointmentService.status.notin_(("COMPLETED", "SKIPPED"))).exists()
    checkout = and_(Appointment.status == "COMPLETED", ~invoiced, delivered, ~unresolved)
    actionable = or_(Appointment.status.in_(("BOOKED", "CONFIRMED", "CHECKED_IN", "IN_PROGRESS")), checkout)
    metrics["awaiting_checkout"] = int(await session.scalar(
        select(func.count()).select_from(Appointment).where(*scope, checkout)) or 0)
    customer_name = func.coalesce(func.nullif(Customer.display_name, ""),
        func.trim(Customer.first_name + " " + func.coalesce(Customer.last_name, "")))
    rows = (await session.execute(select(Appointment.id, Appointment.appointment_number, Appointment.status,
        Appointment.scheduled_start, Appointment.booking_source, customer_name.label("customer_name"),
        checkout.label("checkout_ready"))
        .join(Customer, and_(Customer.id == Appointment.customer_id,
                             Customer.organization_id == Appointment.organization_id))
        .where(*scope, actionable)
        .order_by(case((Appointment.status == "CHECKED_IN", 0), (Appointment.status == "IN_PROGRESS", 1),
                       (checkout, 2), else_=3), Appointment.scheduled_start, Appointment.id)
        .limit(LIST_LIMIT))).mappings().all()
    # A linked queue entry is a representation of the same visit, never another daily visit.
    # Group legacy duplicate links by canonical visit; retain standalone queue IDs.
    queue = (select(func.coalesce(WalkInQueueEntry.appointment_id, WalkInQueueEntry.id).label("visit_id"),
             func.min(WalkInQueueEntry.arrived_at).label("arrived_at"))
        .outerjoin(Appointment, and_(Appointment.id == WalkInQueueEntry.appointment_id,
                                    Appointment.organization_id == WalkInQueueEntry.organization_id))
        .where(WalkInQueueEntry.organization_id == current.organization_id, WalkInQueueEntry.branch_id == branch_id,
               WalkInQueueEntry.status.in_(("WAITING", "ASSIGNED")), WalkInQueueEntry.arrived_at <= now,
               or_(WalkInQueueEntry.appointment_id.is_(None), and_(
                   Appointment.booking_source == "WALK_IN", Appointment.status.in_(("BOOKED", "CONFIRMED", "CHECKED_IN")))))
        .group_by(func.coalesce(WalkInQueueEntry.appointment_id, WalkInQueueEntry.id)).subquery())
    waiting, average, oldest = (await session.execute(select(func.count(), func.avg(
        func.extract("epoch", now - queue.c.arrived_at) / 60), func.min(queue.c.arrived_at)).select_from(queue))).one()
    return {**stamp(branch, business_date), "metrics": metrics,
            "current_queue": {"waiting": int(waiting), "average_wait_minutes": round(float(average), 1) if average is not None else None,
                              "oldest_arrival": oldest},
            "work": [dict(row) for row in rows],
            "work_total": metrics["expected"] + metrics["checked_in"] + metrics["in_progress"] + metrics["awaiting_checkout"]}


@router.get("/finance")
async def dashboard_finance(branch_id: UUID, business_date: date,
                            current: CurrentUserContext = Depends(get_current_user_context),
                            session: AsyncSession = Depends(get_db_session)):
    branch = await branch_for(session, current, branch_id, "BILLING_VIEW")
    # Reuse the governed Phase 3 report; do not introduce a second financial calculation.
    report = await sales_revenue_report(business_date, business_date, branch_id, current, session)
    balance = Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount - Invoice.credited_amount
    scope = (Invoice.organization_id == current.organization_id, Invoice.branch_id == branch_id, balance > 0)
    count = int(await session.scalar(select(func.count()).select_from(Invoice).where(*scope)) or 0)
    rows = (await session.execute(select(Invoice.id, Invoice.invoice_number, Invoice.customer_name_snapshot,
        Invoice.created_at, Invoice.currency_code, balance.label("balance_due")).where(*scope)
        .order_by(Invoice.created_at, Invoice.id).limit(LIST_LIMIT))).mappings().all()
    closed = await session.scalar(select(BillingDayClose.id).where(
        BillingDayClose.organization_id == current.organization_id, BillingDayClose.branch_id == branch_id,
        BillingDayClose.business_date == business_date, BillingDayClose.reopened_at.is_(None)))
    return {**stamp(branch, business_date), "summary": report["results"][0],
            "outstanding_count": count, "outstanding": [dict(row) for row in rows],
            "day_closed": closed is not None}
