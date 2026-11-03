from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.scheduling.api.appointment_permissions import require_appointment_permission, ensure_branch_permission, accessible_branch_ids
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_audience import ServiceAudience
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint
from app.modules.customer.api.customers import _response as customer_response
from app.modules.organization.models.branch import Branch
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.scheduling.api.appointments import AppointmentServiceInput, _appointment_out
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_event import AppointmentEvent, AppointmentEventType
from app.modules.scheduling.models.appointment_service import AppointmentService
from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
from app.modules.scheduling.models.appointment_settings import AppointmentSettings
from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry
from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.services.booking_service import BookingService

router = APIRouter(tags=["Appointment Operations"])

DEFAULT_SETTINGS = {
    "confirmation_mode": "AUTO_CONFIRM",
    "employee_assignment_required_at_booking": False,
    "employee_assignment_required_before_start": True,
    "new_customer_mode": "CREATE_PROFILE",
    "reminders_enabled": False,
    "branch_overrides_allowed": True,
    "walk_ins_enabled": True,
    "walkin_queue_order": "FIFO",
    "allow_walkin_conversion": True,
    "slot_interval_minutes": 15,
    "minimum_advance_minutes": 0,
    "maximum_advance_days": 90,
    "cancellation_cutoff_minutes": 120,
    "reschedule_cutoff_minutes": 120,
    "require_skip_reason": True,
    "auto_close_when_services_resolved": False,
}
ALLOWED_SETTINGS = set(DEFAULT_SETTINGS)


class SettingsSave(BaseModel):
    branch_id: UUID | None = None
    settings: dict


class WalkInCreate(BaseModel):
    branch_id: UUID
    customer_id: UUID
    services: list[AppointmentServiceInput] = Field(min_length=1, max_length=20)
    notes: str | None = Field(default=None, max_length=4000)
    priority: int = Field(default=0, ge=0, le=10)


class WalkInStatusUpdate(BaseModel):
    status: str = Field(pattern="^(WAITING|ASSIGNED|IN_SERVICE|COMPLETED|CANCELLED)$")
    priority: int | None = Field(default=None, ge=0, le=10)
    notes: str | None = Field(default=None, max_length=4000)


class WalkInConvert(BaseModel):
    scheduled_start: datetime


async def _settings_record(session: AsyncSession, org_id: UUID, scope_key: str):
    return (await session.execute(select(AppointmentSettings).where(
        AppointmentSettings.organization_id == org_id,
        AppointmentSettings.scope_key == scope_key,
    ))).scalar_one_or_none()


@router.get("/appointments/context", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def appointment_context(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    allowed_ids = await accessible_branch_ids(session, current, "APPOINTMENT_VIEW")
    accessible = (await session.execute(select(Branch).where(Branch.organization_id == current.organization_id, Branch.status == "ACTIVE", Branch.id.in_(allowed_ids)).order_by(Branch.name))).scalars().all() if allowed_ids else []
    assignments = (await session.execute(select(RoleAssignment.branch_id).where(RoleAssignment.organization_id == current.organization_id, RoleAssignment.user_id == current.user_id, RoleAssignment.status == "ACTIVE", RoleAssignment.branch_id.is_not(None)))).scalars().all()
    assigned_ids = list(dict.fromkeys(str(x) for x in assignments if x is not None and str(x) in {str(b.id) for b in accessible}))
    default_branch_id = assigned_ids[0] if len(assigned_ids) == 1 else (str(accessible[0].id) if len(accessible) == 1 else None)
    from app.modules.authorization.services.authorization_service import AuthorizationService
    can_manage_organization_settings = await AuthorizationService(session).has_permission(current.organization_id, current.user_id, "APPOINTMENT_UPDATE")
    return {"default_branch_id": default_branch_id, "branch_selection_required": default_branch_id is None and len(accessible) > 1, "can_manage_organization_settings": can_manage_organization_settings, "branches": [{"id": str(b.id), "name": b.name, "timezone": getattr(b, "timezone", None) or "Asia/Kolkata"} for b in accessible]}


@router.get("/appointment-resources")
async def appointment_resources(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
    rows = (await session.execute(select(Resource).where(
        Resource.organization_id == current.organization_id,
        Resource.branch_id == branch_id,
        Resource.status == "ACTIVE",
    ).order_by(Resource.resource_type, Resource.name))).scalars().all()
    return [{"id": str(row.id), "code": row.code, "name": row.name, "resource_type": row.resource_type} for row in rows]


@router.get("/appointment-services", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def appointment_services(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    """Return active branch-priced services for appointment and walk-in booking."""
    await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
    rows = (await session.execute(
        select(BranchService, Service, ServiceAudience.name)
        .join(Service, (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id))
        .join(ServiceAudience, (ServiceAudience.id == Service.service_audience_id) & (ServiceAudience.organization_id == Service.organization_id))
        .where(
            BranchService.organization_id == current.organization_id,
            BranchService.branch_id == branch_id,
            BranchService.status.is_(True),
            Service.status == "ACTIVE",
        )
        .order_by(Service.name)
    )).all()
    return [{
        "id": str(branch_service.id),
        "service_name": service.name,
        "service_audience": audience_name,
        "price": str(branch_service.price),
        "duration_minutes": branch_service.duration_minutes or service.duration_minutes,
    } for branch_service, service, audience_name in rows]


@router.get("/appointments/customer-search", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def search_appointment_customers(
    q: str = Query(min_length=1, max_length=100),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    term = q.strip()
    if not term:
        return []
    pattern = f"%{term}%"
    normalized_term = "".join(term.split())
    phone_matches = select(CustomerContactPoint.customer_id).join(
        ContactPoint, ContactPoint.id == CustomerContactPoint.contact_point_id,
    ).where(
        CustomerContactPoint.organization_id == current.organization_id,
        ContactPoint.organization_id == current.organization_id,
        ContactPoint.contact_type == "PHONE",
        ContactPoint.status == "ACTIVE",
        or_(ContactPoint.value.ilike(pattern), ContactPoint.normalized_value.ilike(f"%{normalized_term}%")),
    )
    customers = (await session.execute(
        select(Customer).where(
            Customer.organization_id == current.organization_id,
            Customer.status == "ACTIVE",
            or_(Customer.customer_code.ilike(pattern), Customer.first_name.ilike(pattern), Customer.last_name.ilike(pattern), Customer.display_name.ilike(pattern), Customer.id.in_(phone_matches)),
        ).order_by(Customer.created_at.desc()).limit(20)
    )).scalars().all()
    return [await customer_response(session, current.organization_id, customer) for customer in customers]


@router.get("/appointment-settings", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def get_appointment_settings(
    branch_id: UUID | None = None,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    org_record = await _settings_record(session, current.organization_id, "ORG")
    effective = {**DEFAULT_SETTINGS, **(org_record.settings if org_record else {})}
    branch_record = None
    if branch_id:
        await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
        branch = (await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
        if branch is None:
            raise HTTPException(status_code=404, detail="Active branch not found")
        branch_record = await _settings_record(session, current.organization_id, f"BRANCH:{branch_id}")
        if branch_record and effective.get("branch_overrides_allowed", True):
            effective.update(branch_record.settings)
    return {
        "organization_settings": {**DEFAULT_SETTINGS, **(org_record.settings if org_record else {})},
        "branch_settings": branch_record.settings if branch_record else {},
        "effective_settings": effective,
        "scope": "BRANCH" if branch_id else "ORGANIZATION",
        "branch_overrides_allowed": bool((org_record.settings if org_record else {}).get("branch_overrides_allowed", DEFAULT_SETTINGS["branch_overrides_allowed"])),
    }


@router.put("/appointment-settings", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def save_appointment_settings(
    request: SettingsSave,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    unknown = set(request.settings) - ALLOWED_SETTINGS
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unsupported appointment settings: {', '.join(sorted(unknown))}")
    enum_values = {
        "confirmation_mode": {"AUTO_CONFIRM", "MANUAL_APPROVAL"},
        "new_customer_mode": {"CREATE_PROFILE"},
        "walkin_queue_order": {"FIFO", "PRIORITY_FIFO"},
    }
    for key, allowed in enum_values.items():
        if key in request.settings and request.settings[key] not in allowed:
            raise HTTPException(status_code=422, detail=f"Invalid value for {key}")
    bool_keys = {"employee_assignment_required_at_booking", "employee_assignment_required_before_start", "reminders_enabled", "branch_overrides_allowed", "walk_ins_enabled", "allow_walkin_conversion", "require_skip_reason", "auto_close_when_services_resolved"}
    for key in bool_keys:
        if key in request.settings and not isinstance(request.settings[key], bool):
            raise HTTPException(status_code=422, detail=f"{key} must be true or false")
    number_ranges = {"slot_interval_minutes": (5, 120), "minimum_advance_minutes": (0, 10080), "maximum_advance_days": (1, 730), "cancellation_cutoff_minutes": (0, 10080), "reschedule_cutoff_minutes": (0, 10080)}
    for key, (minimum, maximum) in number_ranges.items():
        if key in request.settings and (not isinstance(request.settings[key], int) or isinstance(request.settings[key], bool) or not minimum <= request.settings[key] <= maximum):
            raise HTTPException(status_code=422, detail=f"{key} must be an integer between {minimum} and {maximum}")
    if request.branch_id:
        if "branch_overrides_allowed" in request.settings:
            raise HTTPException(status_code=422, detail="Branch users cannot change the organization-wide branch-override policy")
        await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", request.branch_id)
        branch = (await session.execute(select(Branch).where(Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
        if branch is None:
            raise HTTPException(status_code=404, detail="Active branch not found")
        org_record = await _settings_record(session, current.organization_id, "ORG")
        org_settings = {**DEFAULT_SETTINGS, **(org_record.settings if org_record else {})}
        if not org_settings.get("branch_overrides_allowed", True):
            raise HTTPException(status_code=403, detail="Organization settings do not permit branch overrides")
        scope_key = f"BRANCH:{request.branch_id}"
    else:
        from app.modules.authorization.services.authorization_service import AuthorizationService
        if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id, "APPOINTMENT_UPDATE"):
            raise HTTPException(status_code=403, detail="Organization-level appointment settings require organization-level permission")
        scope_key = "ORG"
    record = await _settings_record(session, current.organization_id, scope_key)
    if record is None:
        record = AppointmentSettings(organization_id=current.organization_id, branch_id=request.branch_id, scope_key=scope_key, settings={}, updated_by_user_id=current.user_id)
        session.add(record)
    record.settings = {**(record.settings or {}), **request.settings}
    record.updated_by_user_id = current.user_id
    await session.commit()
    return await get_appointment_settings(branch_id=request.branch_id, current=current, session=session)


@router.get("/walk-ins", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def list_walk_ins(
    branch_id: UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(WAITING|ASSIGNED|IN_SERVICE|CONVERTED|COMPLETED|CANCELLED)$"),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    query = select(WalkInQueueEntry).where(WalkInQueueEntry.organization_id == current.organization_id)
    if branch_id:
        await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
        query = query.where(WalkInQueueEntry.branch_id == branch_id)
    else:
        allowed_branches = await accessible_branch_ids(session, current, "APPOINTMENT_VIEW")
        if not allowed_branches:
            raise HTTPException(status_code=403, detail="No accessible branches for the walk-in queue")
        query = query.where(WalkInQueueEntry.branch_id.in_(allowed_branches))
    if status_filter:
        query = query.where(WalkInQueueEntry.status == status_filter)
    if branch_id:
        settings_response = await get_appointment_settings(branch_id=branch_id, current=current, session=session)
        queue_order = settings_response["effective_settings"].get("walkin_queue_order", "FIFO")
    else:
        organization_settings = await _settings_record(session, current.organization_id, "ORG")
        queue_order = (organization_settings.settings if organization_settings else {}).get("walkin_queue_order", "FIFO")
    if queue_order == "PRIORITY_FIFO":
        query = query.order_by(WalkInQueueEntry.priority.desc(), WalkInQueueEntry.arrived_at.asc(), WalkInQueueEntry.queue_number.asc())
    else:
        query = query.order_by(WalkInQueueEntry.arrived_at.asc(), WalkInQueueEntry.queue_number.asc())
    entries = (await session.execute(query)).scalars().all()
    output = []
    for entry in entries:
        appointment = None
        if entry.appointment_id:
            appointment = (await session.execute(select(Appointment).where(Appointment.id == entry.appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
        customer = (await session.execute(select(Customer).where(Customer.id == entry.customer_id, Customer.organization_id == current.organization_id))).scalar_one_or_none()
        branch = (await session.execute(select(Branch).where(Branch.id == entry.branch_id, Branch.organization_id == current.organization_id))).scalar_one_or_none()
        output.append({
            "id": str(entry.id), "branch_id": str(entry.branch_id), "branch_name": branch.name if branch else "Unknown branch",
            "customer_id": str(entry.customer_id), "customer_name": (customer.display_name or f"{customer.first_name} {customer.last_name or ''}").strip() if customer else "Unknown customer",
            "queue_number": entry.queue_number, "status": entry.status, "priority": entry.priority,
            "arrived_at": entry.arrived_at.isoformat(), "notes": entry.notes,
            "appointment_id": str(entry.appointment_id) if entry.appointment_id else None,
            "appointment": await _appointment_out(session, current.organization_id, appointment) if appointment else None,
        })
    return output


@router.post("/walk-ins", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_appointment_permission("APPOINTMENT_CREATE"))])
async def create_walk_in(
    request: WalkInCreate,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    org_id = current.organization_id
    await ensure_branch_permission(session, current, "APPOINTMENT_CREATE", request.branch_id)
    settings_response = await get_appointment_settings(branch_id=request.branch_id, current=current, session=session)
    if not settings_response["effective_settings"].get("walk_ins_enabled", True):
        raise HTTPException(status_code=403, detail="Walk-ins are disabled for this branch")
    if settings_response["effective_settings"].get("employee_assignment_required_at_booking", False) and any(not item.employee_ids for item in request.services):
        raise HTTPException(status_code=422, detail="Appointment settings require an employee assignment for every service at booking")
    branch = (await session.execute(select(Branch).where(Branch.id == request.branch_id, Branch.organization_id == org_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    customer = (await session.execute(select(Customer).where(Customer.id == request.customer_id, Customer.organization_id == org_id, Customer.status == "ACTIVE"))).scalar_one_or_none()
    if branch is None or customer is None:
        raise HTTPException(status_code=404, detail="Active branch or customer not found")
    now = datetime.now(timezone.utc)
    cursor = now
    resolved = []
    for item in request.services:
        branch_service = (await session.execute(select(BranchService).where(BranchService.id == item.branch_service_id, BranchService.organization_id == org_id, BranchService.branch_id == request.branch_id, BranchService.status.is_(True)))).scalar_one_or_none()
        if branch_service is None:
            raise HTTPException(status_code=422, detail="A selected service is not active for this branch")
        duration = branch_service.duration_minutes
        if not duration:
            service = (await session.execute(select(Service).where(Service.id == branch_service.service_id, Service.organization_id == org_id))).scalar_one_or_none()
            duration = service.duration_minutes if service else None
        if not duration:
            raise HTTPException(status_code=422, detail="Configure duration for every selected service")
        end = cursor + timedelta(minutes=int(duration))
        validation = await BookingService(session).validate_booking(
            organization_id=org_id,
            branch_id=request.branch_id,
            branch_service_id=branch_service.id,
            scheduled_start=cursor,
            scheduled_end=end,
            employee_ids=item.employee_ids,
            resource_ids=item.resource_ids,
        )
        if not validation.allowed:
            reason = validation.reason.value if validation.reason else "VALIDATION_FAILED"
            raise HTTPException(status_code=409, detail=f"Walk-in service is unavailable: {reason}")
        resolved.append((branch_service, int(duration), cursor, end, item))
        cursor = end
    appointment = Appointment(organization_id=org_id, branch_id=request.branch_id, customer_id=request.customer_id,
        appointment_number=f"APT-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:6].upper()}",
        scheduled_start=now, scheduled_end=cursor, status=AppointmentStatus.BOOKED,
        booking_source="WALK_IN", notes=request.notes)
    session.add(appointment)
    await session.flush()
    for branch_service, duration, line_start, line_end, item in resolved:
        line = AppointmentService(organization_id=org_id, branch_id=request.branch_id, appointment_id=appointment.id,
            branch_service_id=branch_service.id, quantity=1, duration_minutes=duration, unit_price=branch_service.price,
            scheduled_start=line_start, scheduled_end=line_end, status="PENDING")
        session.add(line)
        await session.flush()
        for employee_id in item.employee_ids:
            session.add(AppointmentServiceEmployee(organization_id=org_id, branch_id=request.branch_id, appointment_service_id=line.id, employee_id=employee_id))
        for resource_id in item.resource_ids:
            session.add(AppointmentServiceResource(organization_id=org_id, branch_id=request.branch_id, appointment_service_id=line.id, resource_id=resource_id))
    next_number = (await session.execute(select(func.coalesce(func.max(WalkInQueueEntry.queue_number), 0) + 1).where(WalkInQueueEntry.organization_id == org_id, WalkInQueueEntry.branch_id == request.branch_id))).scalar_one()
    entry = WalkInQueueEntry(organization_id=org_id, branch_id=request.branch_id, customer_id=request.customer_id,
        appointment_id=appointment.id, queue_number=int(next_number), status="WAITING", arrived_at=now,
        priority=request.priority, notes=request.notes, created_by_user_id=current.user_id)
    session.add(entry)
    session.add(AppointmentEvent(organization_id=org_id, appointment_id=appointment.id, event_type=AppointmentEventType.BOOKED, created_by_user_id=current.user_id, notes="Walk-in added to queue"))
    try:
        await session.commit()
        await session.refresh(entry)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Could not add walk-in to queue. Refresh and try again.") from exc
    return {"id": str(entry.id), "queue_number": entry.queue_number, "status": entry.status, "arrived_at": entry.arrived_at.isoformat(), "appointment": await _appointment_out(session, org_id, appointment)}


@router.patch("/walk-ins/{entry_id}", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def update_walk_in(entry_id: UUID, request: WalkInStatusUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    entry = (await session.execute(select(WalkInQueueEntry).where(WalkInQueueEntry.id == entry_id, WalkInQueueEntry.organization_id == current.organization_id))).scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Walk-in queue entry not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", entry.branch_id)
    allowed = {"WAITING": {"ASSIGNED", "IN_SERVICE", "CANCELLED"}, "ASSIGNED": {"WAITING", "IN_SERVICE", "CANCELLED"}, "IN_SERVICE": {"COMPLETED", "CANCELLED"}}
    if request.status not in allowed.get(entry.status, set()):
        raise HTTPException(status_code=409, detail=f"Cannot change walk-in from {entry.status} to {request.status}")
    entry.status = request.status
    if request.priority is not None: entry.priority = request.priority
    if request.notes is not None: entry.notes = request.notes
    if entry.appointment_id:
        appointment = (await session.execute(select(Appointment).where(Appointment.id == entry.appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
        if appointment and request.status == "IN_SERVICE":
            first_pending = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment.id, AppointmentService.status == "PENDING").order_by(AppointmentService.scheduled_start))).scalars().first()
            settings_response = await get_appointment_settings(branch_id=appointment.branch_id, current=current, session=session)
            if first_pending and settings_response["effective_settings"].get("employee_assignment_required_before_start", True):
                assigned = (await session.execute(select(AppointmentServiceEmployee.id).where(AppointmentServiceEmployee.appointment_service_id == first_pending.id).limit(1))).scalar_one_or_none()
                if assigned is None:
                    raise HTTPException(status_code=409, detail="Assign an employee to the next service before starting the walk-in")
            appointment.status = AppointmentStatus.IN_PROGRESS
            if first_pending: first_pending.status = "IN_PROGRESS"
        if appointment and request.status == "COMPLETED":
            lines = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment.id))).scalars().all()
            if any(line.status not in {"COMPLETED", "SKIPPED"} for line in lines):
                raise HTTPException(status_code=409, detail="Resolve all walk-in services before completing the queue entry")
            appointment.status = AppointmentStatus.COMPLETED
            session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=AppointmentEventType.COMPLETED, created_by_user_id=current.user_id, notes="Walk-in visit completed"))
        if appointment and request.status == "CANCELLED":
            appointment.status = AppointmentStatus.CANCELLED
            appointment.cancelled_at = datetime.now(timezone.utc)
            appointment.cancelled_by_user_id = current.user_id
            appointment.cancellation_reason = request.notes or "Walk-in cancelled"
    await session.commit()
    return {"id": str(entry.id), "queue_number": entry.queue_number, "status": entry.status, "priority": entry.priority}


@router.post("/walk-ins/{entry_id}/convert", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def convert_walk_in(entry_id: UUID, request: WalkInConvert, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    if request.scheduled_start.tzinfo is None or request.scheduled_start.utcoffset() is None:
        raise HTTPException(status_code=422, detail="scheduled_start must include a timezone offset")
    entry = (await session.execute(select(WalkInQueueEntry).where(WalkInQueueEntry.id == entry_id, WalkInQueueEntry.organization_id == current.organization_id))).scalar_one_or_none()
    if entry is None: raise HTTPException(status_code=404, detail="Walk-in queue entry not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", entry.branch_id)
    if entry.status not in {"WAITING", "ASSIGNED"}: raise HTTPException(status_code=409, detail="Only a waiting walk-in can be converted to a scheduled appointment")
    settings_response = await get_appointment_settings(branch_id=entry.branch_id, current=current, session=session)
    if not settings_response["effective_settings"].get("allow_walkin_conversion", True): raise HTTPException(status_code=403, detail="Walk-in conversion is disabled")
    appointment = (await session.execute(select(Appointment).where(Appointment.id == entry.appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Linked appointment not found")
    lines = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment.id, AppointmentService.organization_id == current.organization_id).order_by(AppointmentService.scheduled_start))).scalars().all()
    cursor = request.scheduled_start
    for line in lines:
        end = cursor + timedelta(minutes=line.duration_minutes)
        employee_ids = (await session.execute(select(AppointmentServiceEmployee.employee_id).where(AppointmentServiceEmployee.appointment_service_id == line.id))).scalars().all()
        resources = (await session.execute(select(AppointmentServiceResource.resource_id).where(AppointmentServiceResource.appointment_service_id == line.id))).scalars().all()
        validation = await BookingService(session).validate_booking(organization_id=current.organization_id, branch_id=entry.branch_id, branch_service_id=line.branch_service_id, scheduled_start=cursor, scheduled_end=end, employee_ids=employee_ids, resource_ids=resources)
        if not validation.allowed: raise HTTPException(status_code=409, detail=f"Conversion unavailable: {validation.reason.value if validation.reason else 'VALIDATION_FAILED'}")
        line.scheduled_start = cursor; line.scheduled_end = end; cursor = end
    appointment.scheduled_start = request.scheduled_start
    appointment.scheduled_end = cursor
    appointment.booking_source = "APPOINTMENT"
    appointment.status = AppointmentStatus.BOOKED
    entry.status = "CONVERTED"
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=AppointmentEventType.RESCHEDULED, created_by_user_id=current.user_id, notes="Walk-in converted to scheduled appointment; queue history retained"))
    await session.commit(); await session.refresh(appointment)
    return {"walk_in_id": str(entry.id), "status": entry.status, "appointment": await _appointment_out(session, current.organization_id, appointment)}
