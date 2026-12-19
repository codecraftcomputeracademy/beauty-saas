"""Customer booking orchestration over the existing scheduling authority."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import select
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.branch_service_resource_requirement import BranchServiceResourceRequirement
from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
from app.modules.scheduling.models.appointment_service import AppointmentService
from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
from app.modules.scheduling.services.booking_service import BookingService
from app.modules.scheduling.services.booking_message_catalog import booking_validation_message
from app.modules.scheduling.services.appointment_policy import validate_booking_window


def digest(value):
    def canonical(item):
        if isinstance(item, datetime):
            return item.astimezone(timezone.utc).isoformat()
        return str(item)
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=canonical).encode()).hexdigest()


def local_instants(value, timezone_name):
    """Return zero/one/two real instants; never silently adjust a DST gap."""
    if value.tzinfo is not None:
        raise HTTPException(422, "Enter the date and time in the branch's local timezone")
    zone = ZoneInfo(timezone_name)
    values = set()
    for fold in (0, 1):
        instant = value.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == value:
            values.add(instant)
    return sorted(values)


def check_slot(start, branch, policy, now=None):
    validate_booking_window(start, now or datetime.now(timezone.utc), policy)
    local = start.astimezone(ZoneInfo(branch.timezone))
    if local.second or local.microsecond or (local.hour * 60 + local.minute) % int(policy["slot_interval_minutes"]):
        raise HTTPException(422, f"Choose a time on a {policy['slot_interval_minutes']}-minute interval")


async def visit_lines(session, org_id, visit_id):
    rows = list(await session.scalars(select(AppointmentService).where(
        AppointmentService.organization_id == org_id, AppointmentService.appointment_id == visit_id,
    ).order_by(AppointmentService.scheduled_start, AppointmentService.id)))
    result = []
    for row in rows:
        employees = list(await session.scalars(select(AppointmentServiceEmployee.employee_id).where(
            AppointmentServiceEmployee.organization_id == org_id, AppointmentServiceEmployee.appointment_service_id == row.id)))
        resources = list(await session.scalars(select(AppointmentServiceResource.resource_id).where(
            AppointmentServiceResource.organization_id == org_id, AppointmentServiceResource.appointment_service_id == row.id)))
        result.append((row, sorted(employees, key=str), sorted(resources, key=str)))
    return result


def visit_revision(visit, lines):
    return digest([str(visit.id), str(visit.customer_id), str(visit.branch_id), visit.status,
        visit.scheduled_start, visit.scheduled_end,
        [[row.id, row.branch_service_id, row.status, row.quantity, row.duration_minutes, str(row.unit_price),
          row.scheduled_start, row.scheduled_end, employees, resources] for row, employees, resources in lines]])


def change_allowed(visit, lines, policy, action, now=None):
    now = now or datetime.now(timezone.utc)
    if visit.status not in {"BOOKED", "CONFIRMED"} or visit.booking_source == "WALK_IN" or not lines or any(row.status != "PENDING" for row, _, _ in lines):
        raise HTTPException(409, "This visit needs reception assistance to change")
    if not policy.get(f"customer_{action}_enabled", False):
        raise HTTPException(409, "Contact reception to change this appointment")
    cutoff = policy["cancellation_cutoff_minutes" if action == "cancel" else "reschedule_cutoff_minutes"]
    if visit.scheduled_start <= now or visit.scheduled_start - now < timedelta(minutes=cutoff):
        raise HTTPException(409, f"The {cutoff}-minute change cutoff has passed. Contact reception.")


async def prepare_booking(session, org_id, branch, service_ids, start, policy, *, retained=None, visit_id=None):
    check_slot(start, branch, policy)
    if not service_ids or len(service_ids) > 10:
        raise HTTPException(422, "Choose between one and ten services")
    rows = (await session.execute(select(BranchService, Service).join(Service,
        (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id)
    ).where(BranchService.organization_id == org_id, BranchService.branch_id == branch.id,
        BranchService.id.in_(service_ids), BranchService.status.is_(True), Service.status == "ACTIVE"
    ).with_for_update(read=True, of=BranchService))).all()
    catalogue = {row.id: (row, service) for row, service in rows}
    if any(id not in catalogue for id in service_ids):
        raise HTTPException(409, "A service is no longer available at this branch. Contact reception.")
    requirements = (await session.execute(select(BranchServiceResourceRequirement).where(
        BranchServiceResourceRequirement.organization_id == org_id,
        BranchServiceResourceRequirement.branch_id == branch.id,
        BranchServiceResourceRequirement.branch_service_id.in_(service_ids)))).scalars().all()
    required = {id: [r.resource_id for r in requirements if r.branch_service_id == id] for id in service_ids}
    candidates = sorted(set(await session.scalars(select(EmployeeBranchAssignment.employee_id).where(
        EmployeeBranchAssignment.organization_id == org_id, EmployeeBranchAssignment.branch_id == branch.id,
        EmployeeBranchAssignment.status == "ACTIVE"))), key=str)
    engine = BookingService(session)
    old_employees = {id for _, ids, _ in retained or [] for id in ids}
    old_resources = {id for _, _, ids in retained or [] for id in ids}
    # All employee locks precede every resource lock, including multi-line visits.
    await engine.lock_allocations(org_id, branch.id, set(candidates) | old_employees,
        {id for ids in required.values() for id in ids} | old_resources)
    resolved, quote_lines = [], []
    cursor = start
    zone = ZoneInfo(branch.timezone)
    for index, id in enumerate(service_ids):
        bs, service = catalogue[id]
        old = retained[index] if retained else None
        duration = old[0].duration_minutes * old[0].quantity if old else bs.duration_minutes or service.duration_minutes
        if not duration or duration <= 0:
            raise HTTPException(409, "This service needs a configured duration. Contact reception.")
        end = cursor + timedelta(minutes=duration)
        team = list(old[1]) if old else []
        rooms = sorted(set(required[id]) | set(old[2] if old else []), key=str)
        if not team:
            available = []
            for employee in candidates:
                if await engine.employee_availability.is_employee_available(org_id, employee, branch.id,
                    cursor.astimezone(zone).replace(tzinfo=None), end.astimezone(zone).replace(tzinfo=None)) and not await engine.employee_conflict.has_conflict(
                        organization_id=org_id, employee_id=employee, branch_id=branch.id,
                        requested_start=cursor, requested_end=end, exclude_appointment_id=visit_id):
                    available.append(employee)
            if not available:
                raise HTTPException(409, "No staff are available at this time. Choose another time or contact reception.")
            team = available
            # Retain a qualified team, minimizing reserved staff without exposing identities.
            for employee in reversed(available):
                trial = [id for id in team if id != employee]
                if trial and (await engine.staffing_validation.validate_staffing(org_id, bs.service_id, trial, cursor.astimezone(zone).date())).allowed:
                    team = trial
        validation = await engine.validate_booking(org_id, branch.id, id, cursor, end, team, rooms, exclude_appointment_id=visit_id)
        if not validation.allowed:
            raise HTTPException(409, booking_validation_message(validation))
        item = SimpleNamespace(branch_service_id=id, employee_ids=team, resource_ids=rooms)
        resolved.append((bs, int(duration), cursor, end, item))
        quote_lines.append({"branch_service_id": str(id), "name": service.name, "duration_minutes": int(duration),
            "quantity": old[0].quantity if old else 1, "unit_price": str(old[0].unit_price if old else bs.price)})
        cursor = end
    quote = {"branch_id": str(branch.id), "currency_code": branch.currency_code, "timezone": branch.timezone,
        "scheduled_start": start.astimezone(timezone.utc).isoformat(), "scheduled_end": cursor.astimezone(timezone.utc).isoformat(),
        "services": quote_lines, "confirmation_mode": policy["confirmation_mode"],
        "cancellation_cutoff_minutes": policy["cancellation_cutoff_minutes"], "reschedule_cutoff_minutes": policy["reschedule_cutoff_minutes"]}
    quote["review"] = digest([quote, policy])
    return resolved, quote
