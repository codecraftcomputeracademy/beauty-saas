"""Workforce writes share employee locks with booking and require a reviewed version."""
from datetime import date, datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import Depends, Header, HTTPException, Request, Response
from sqlalchemy import select, text, event
from sqlalchemy.orm import Session, attributes
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.dependencies import get_current_user_context, get_db_session
from app.core.auth_context import CurrentUserContext
from app.core.request_context import request_correlation
from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_employment import EmployeeEmployment
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent


async def lock_hierarchy(session, organization_id):
    # Serialize hierarchy writers before employee locks, preventing A->B/B->A races.
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                          {"key": f"workforce:{organization_id}"})


def audit_workforce(session, current, employee_id, action, **details):
    session.add(ConfigurationAuditEvent(
        organization_id=current.organization_id, actor_user_id=current.user_id,
        scope_type="ORGANIZATION", subject_key=f"employee:{employee_id}",
        action=action, details={"request_id": request_correlation.get(), **details}))


async def review_employee_write(
    employee_id: UUID, request: Request, response: Response,
    if_match: str | None = Header(default=None),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    await lock_hierarchy(session, current.organization_id)
    employee = (await session.execute(select(Employee).where(
        Employee.id == employee_id, Employee.organization_id == current.organization_id
    ).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if employee is None:
        raise HTTPException(404, "Employee not found")
    if not if_match:
        raise HTTPException(428, "Reload the employee before saving; a reviewed version is required.")
    try:
        reviewed = datetime.fromisoformat(if_match.strip('"').replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "Invalid employee review version")
    if reviewed.tzinfo is None or reviewed != employee.updated_at:
        raise HTTPException(409, "This employee changed since you opened it. Reload and review before saving.")
    previous = employee.updated_at.isoformat()
    employee.updated_at = datetime.now(timezone.utc)
    session.info["employee_review"] = (employee, employee.updated_at)
    response.headers["X-Employee-Revision"] = employee.updated_at.isoformat()
    parts = request.scope["route"].path.strip("/").split("/")
    route = parts[2] if len(parts) > 2 else "profile"
    # Audit only field names for personal, credential and compensation changes.
    details = {"section": route, "method": request.method, "previous_revision": previous,
               "revision": employee.updated_at.isoformat()}
    if request.headers.get("content-type", "").startswith("application/json"):
        body = await request.json()
        details["fields"] = sorted(body) if isinstance(body, dict) else ["rows"]
        if isinstance(body, dict) and route in {"profile", "rehire"}:
            details["lifecycle_change"] = {key: body[key] for key in ("status", "joined_on", "exit_date") if key in body}
        if route in {"branches", "skills", "services", "schedules", "schedule-exceptions"}:
            details["reviewed_change"] = reviewed_setup_change(route, body)
    details["previous_setup"] = await operational_snapshot(session, current.organization_id, employee_id)
    audit_workforce(session, current, employee_id, "WORKFORCE_UPDATED", **details)
    return employee


def validate_period(started_on, ended_on=None, probation_end_date=None, confirmation_date=None, today=None):
    today = today or date.today()
    if started_on > today:
        raise ValueError("Employment cannot start in the future; create it on the joining date.")
    if ended_on and (ended_on < started_on or ended_on > today):
        raise ValueError("Exit date must be between the joining date and today; offboarding takes effect immediately.")
    if probation_end_date and probation_end_date < started_on:
        raise ValueError("Probation end cannot precede the joining date")
    if confirmation_date and confirmation_date < started_on:
        raise ValueError("Confirmation cannot precede the joining date")


async def validate_manager(session, organization_id, employee_id, manager_id):
    seen = {employee_id}
    while manager_id:
        if manager_id in seen:
            raise ValueError("Reporting hierarchy cannot contain a cycle")
        seen.add(manager_id)
        manager = (await session.execute(select(Employee).where(
            Employee.id == manager_id, Employee.organization_id == organization_id,
            Employee.status == "ACTIVE"))).scalar_one_or_none()
        if manager is None:
            raise ValueError("Reporting manager must be an active employee in this organization")
        manager_id = (await session.execute(select(EmployeeEmployment.reporting_manager_id).where(
            EmployeeEmployment.organization_id == organization_id,
            EmployeeEmployment.employee_id == manager_id,
            EmployeeEmployment.status == "ACTIVE"))).scalar_one_or_none()


async def open_allocations(session, organization_id, employee_id):
    from app.modules.scheduling.models.appointment import Appointment, RESERVING_VISIT_STATUSES, RESERVING_SERVICE_STATUSES
    from app.modules.scheduling.models.appointment_service import AppointmentService
    from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
    from app.modules.organization.models.branch import Branch
    return (await session.execute(select(AppointmentService, Branch).join(
        Appointment, Appointment.id == AppointmentService.appointment_id).join(
        AppointmentServiceEmployee, AppointmentServiceEmployee.appointment_service_id == AppointmentService.id).join(
        Branch, Branch.id == Appointment.branch_id).where(
        Appointment.organization_id == organization_id,
        AppointmentServiceEmployee.employee_id == employee_id,
        AppointmentServiceEmployee.organization_id == organization_id,
        Appointment.status.in_(RESERVING_VISIT_STATUSES),
        AppointmentService.status.in_(RESERVING_SERVICE_STATUSES)
    ).order_by(AppointmentService.scheduled_start, AppointmentService.id))).all()


async def validate_reserved_work(session, organization_id, employee_id, removed_services=None):
    from app.modules.scheduling.services.employee_availability_service import EmployeeAvailabilityService
    from app.modules.catalog.models.branch_service import BranchService
    from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
    from app.modules.scheduling.services.staffing_validation_service import StaffingValidationService
    await session.flush()
    availability = EmployeeAvailabilityService(session)
    for line, branch in await open_allocations(session, organization_id, employee_id):
        start = line.scheduled_start.astimezone(ZoneInfo(branch.timezone))
        end = line.scheduled_end.astimezone(ZoneInfo(branch.timezone))
        allowed = await availability.is_employee_available(organization_id, employee_id, branch.id, start, end)
        service_id = (await session.execute(select(BranchService.service_id).where(
            BranchService.id == line.branch_service_id))).scalar_one()
        team = list((await session.execute(select(AppointmentServiceEmployee.employee_id).where(
            AppointmentServiceEmployee.organization_id == organization_id,
            AppointmentServiceEmployee.appointment_service_id == line.id))).scalars())
        staffing = await StaffingValidationService(session).validate_staffing(
            organization_id, service_id, team, start.date())
        allowed = allowed and staffing.allowed
        if removed_services:
            allowed = allowed and (branch.id, service_id) not in removed_services
        if not allowed:
            raise HTTPException(409, "This change conflicts with open booked work. Reassign or reschedule the employee's services first.")


async def end_operational_assignments(session, organization_id, employee_id):
    from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
    from app.modules.employee.models.employee_service_assignment import EmployeeServiceAssignment
    from app.modules.employee.models.employee_designation import EmployeeDesignation
    from app.modules.employee.models.employee_compensation import EmployeeCompensation
    from app.modules.scheduling.models.employee_work_schedule import EmployeeWorkSchedule
    from app.modules.scheduling.models.employee_schedule_exception import EmployeeScheduleException
    from sqlalchemy import delete
    today = await organization_today(session, organization_id)
    # Keep dated assignment/compensation history; schedule snapshots are retained in audit.
    for model in (EmployeeBranchAssignment, EmployeeServiceAssignment, EmployeeDesignation):
        rows = (await session.execute(select(model).where(model.organization_id == organization_id,
                model.employee_id == employee_id, model.to_date.is_(None)))).scalars()
        for row in rows:
            row.to_date = max(today, row.from_date)
            if hasattr(row, "status"):
                row.status = "INACTIVE"
    for row in (await session.execute(select(EmployeeCompensation).where(
        EmployeeCompensation.organization_id == organization_id, EmployeeCompensation.employee_id == employee_id,
        EmployeeCompensation.effective_to.is_(None)))).scalars():
        row.effective_to = max(today, row.effective_from)
    for model in (EmployeeWorkSchedule, EmployeeScheduleException):
        await session.execute(delete(model).where(model.organization_id == organization_id, model.employee_id == employee_id))

@event.listens_for(Session, "before_flush")
def retain_review_stamp(session, flush_context, instances):
    review = session.info.get("employee_review")
    if review and review[0] in session.dirty:
        employee, stamp = review
        employee.updated_at = stamp
        attributes.flag_modified(employee, "updated_at")


def review_headers(session):
    review = session.info.get("employee_review")
    return {"X-Employee-Revision": review[1].isoformat()} if review else {}

async def operational_snapshot(session, organization_id, employee_id):
    from app.modules.scheduling.models.employee_work_schedule import EmployeeWorkSchedule
    from app.modules.scheduling.models.employee_schedule_exception import EmployeeScheduleException
    from app.modules.employee.models.employee_service_assignment import EmployeeServiceAssignment
    snapshot = {}
    for model, fields in (
        (EmployeeWorkSchedule, ("branch_id", "day_of_week", "starts_at", "ends_at", "break_starts_at", "break_ends_at")),
        (EmployeeScheduleException, ("branch_id", "exception_date", "exception_type", "starts_at", "ends_at")),
        (EmployeeServiceAssignment, ("branch_id", "service_id", "from_date", "to_date", "status")),
    ):
        rows = (await session.execute(select(model).where(
            model.organization_id == organization_id, model.employee_id == employee_id))).scalars()
        snapshot[model.__tablename__] = [{field: str(getattr(row, field)) if getattr(row, field) is not None else None
                                          for field in fields} for row in rows]
    return snapshot

async def organization_today(session, organization_id):
    from app.modules.organization.models.organization import Organization
    zone = (await session.execute(select(Organization.timezone).where(Organization.id == organization_id))).scalar_one()
    return datetime.now(ZoneInfo(zone)).date()


def reviewed_setup_change(section, body):
    """Audit known operational fields only, never arbitrary request properties."""
    fields = {
        "branches": {"ids"}, "skills": {"ids"},
        "services": {"branch_id", "service_id", "skill_level", "from_date"},
        "schedules": {"branch_id", "day_of_week", "starts_at", "ends_at", "break_starts_at", "break_ends_at"},
        "schedule-exceptions": {"branch_id", "exception_date", "exception_type", "starts_at", "ends_at"},
    }.get(section, set())
    def clean(row):
        return {key: value for key, value in row.items() if key in fields} if isinstance(row, dict) else None
    return [clean(row) for row in body] if isinstance(body, list) else clean(body)
