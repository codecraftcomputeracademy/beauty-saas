from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.scheduling.api.appointment_permissions import require_appointment_permission, ensure_branch_permission, accessible_branch_ids
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.customer.models.customer import Customer
from app.modules.customer.api.customers import _response as customer_response
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_event import AppointmentEvent, AppointmentEventType
from app.modules.scheduling.models.appointment_service import AppointmentService
from app.modules.scheduling.models.appointment_settings import AppointmentSettings
from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry
from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.services.booking_service import BookingService

router = APIRouter(prefix="/appointments", tags=["Appointments"])


class AppointmentServiceInput(BaseModel):
    branch_service_id: UUID
    employee_ids: list[UUID] = Field(default_factory=list, max_length=10)
    resource_ids: list[UUID] = Field(default_factory=list, max_length=10)


class AppointmentCreate(BaseModel):
    branch_id: UUID
    customer_id: UUID
    scheduled_start: datetime
    services: list[AppointmentServiceInput] = Field(default_factory=list, max_length=20)
    # Legacy single-service fields remain accepted for compatibility.
    branch_service_id: UUID | None = None
    employee_ids: list[UUID] = Field(default_factory=list, max_length=10)
    resource_ids: list[UUID] = Field(default_factory=list, max_length=10)
    notes: str | None = Field(default=None, max_length=4000)
    booking_source: str = Field(default="APPOINTMENT", pattern="^(APPOINTMENT|PHONE|WALK_IN|WHATSAPP|ONLINE)$")

    @model_validator(mode="after")
    def validate_request(self):
        if self.scheduled_start.tzinfo is None or self.scheduled_start.utcoffset() is None:
            raise ValueError("scheduled_start must include a timezone offset")
        if not self.services and self.branch_service_id is None:
            raise ValueError("At least one service is required")
        if self.services and self.branch_service_id is not None:
            raise ValueError("Use either services or branch_service_id, not both")
        return self

    def normalized_services(self) -> list[AppointmentServiceInput]:
        if self.services:
            return self.services
        return [AppointmentServiceInput(branch_service_id=self.branch_service_id, employee_ids=self.employee_ids, resource_ids=self.resource_ids)]  # type: ignore[arg-type]


class AppointmentStatusUpdate(BaseModel):
    status: str = Field(pattern="^(CONFIRMED|CHECKED_IN|IN_PROGRESS|COMPLETED|CANCELLED|NO_SHOW)$")
    reason: str | None = Field(default=None, max_length=1000)


class ServiceEmployeesUpdate(BaseModel):
    employee_ids: list[UUID] = Field(default_factory=list, max_length=10)


class ServiceResourcesUpdate(BaseModel):
    resource_ids: list[UUID] = Field(default_factory=list, max_length=10)


class ServiceStatusUpdate(BaseModel):
    status: str = Field(pattern="^(PENDING|IN_PROGRESS|COMPLETED|SKIPPED)$")
    skipped_reason: str | None = Field(default=None, max_length=500)


async def _appointment_out(session: AsyncSession, org_id: UUID, appointment: Appointment) -> dict:
    service_result = await session.execute(
        select(AppointmentService, Service.name)
        .join(BranchService, BranchService.id == AppointmentService.branch_service_id)
        .join(Service, Service.id == BranchService.service_id)
        .where(AppointmentService.organization_id == org_id, AppointmentService.appointment_id == appointment.id)
        .order_by(AppointmentService.scheduled_start, AppointmentService.created_at)
    )
    customer = await session.get(Customer, appointment.customer_id)
    branch = await session.get(Branch, appointment.branch_id)
    services = []
    total_price = Decimal("0.00")
    total_duration = 0
    for line, service_name in service_result.all():
        employee_result = await session.execute(
            select(AppointmentServiceEmployee.employee_id).where(
                AppointmentServiceEmployee.organization_id == org_id,
                AppointmentServiceEmployee.appointment_service_id == line.id,
            )
        )
        employees = [{"id": str(x)} for x in employee_result.scalars().all()]
        resource_result = await session.execute(
            select(Resource.id, Resource.name, Resource.resource_type)
            .join(AppointmentServiceResource, AppointmentServiceResource.resource_id == Resource.id)
            .where(
                AppointmentServiceResource.organization_id == org_id,
                AppointmentServiceResource.branch_id == appointment.branch_id,
                AppointmentServiceResource.appointment_service_id == line.id,
                Resource.organization_id == org_id,
                Resource.branch_id == appointment.branch_id,
            )
        )
        resources = [{"id": str(resource_id), "name": name, "resource_type": resource_type} for resource_id, name, resource_type in resource_result.all()]
        services.append({
            "id": str(line.id), "branch_service_id": str(line.branch_service_id), "service_name": service_name,
            "price": str(line.unit_price), "duration_minutes": line.duration_minutes,
            "scheduled_start": line.scheduled_start.isoformat(), "scheduled_end": line.scheduled_end.isoformat(),
            "status": line.status, "skipped_reason": line.skipped_reason, "employees": employees, "resources": resources,
        })
        total_price += line.unit_price * line.quantity
        total_duration += line.duration_minutes * line.quantity
    customer_out = await customer_response(session, org_id, customer) if customer else {}
    return {
        "id": str(appointment.id), "appointment_number": appointment.appointment_number,
        "branch_id": str(appointment.branch_id), "branch_name": branch.name if branch else "Unknown branch",
        "customer_id": str(appointment.customer_id),
        "customer_name": (customer.display_name or f"{customer.first_name} {customer.last_name or ''}").strip() if customer else "Unknown customer",
        "customer_phone": customer_out.get("phone"),
        "scheduled_start": appointment.scheduled_start.isoformat(), "scheduled_end": appointment.scheduled_end.isoformat(),
        "status": appointment.status.value if hasattr(appointment.status, "value") else appointment.status,
        "booking_source": appointment.booking_source, "services": services,
        "service_name": ", ".join(s["service_name"] for s in services) or "Service",
        "branch_service_id": services[0]["branch_service_id"] if services else None,
        "price": str(total_price), "duration_minutes": total_duration,
        "employees": [e for service in services for e in service["employees"]], "notes": appointment.notes,
        "created_at": appointment.created_at.isoformat() if appointment.created_at else None,
    }


@router.get("", dependencies=[Depends(require_appointment_permission("APPOINTMENT_VIEW"))])
async def list_appointments(
    branch_id: UUID | None = None, start: datetime | None = None, end: datetime | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(DRAFT|BOOKED|CONFIRMED|CHECKED_IN|IN_PROGRESS|COMPLETED|CANCELLED|NO_SHOW)$"),
    offset: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=500),
    current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session),
):
    query = select(Appointment).where(Appointment.organization_id == current.organization_id)
    if branch_id:
        await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", branch_id)
        query = query.where(Appointment.branch_id == branch_id)
    else:
        allowed_branches = await accessible_branch_ids(session, current, "APPOINTMENT_VIEW")
        if not allowed_branches:
            raise HTTPException(status_code=403, detail="No accessible branches for appointments")
        query = query.where(Appointment.branch_id.in_(allowed_branches))
    if start: query = query.where(Appointment.scheduled_start >= start)
    if end: query = query.where(Appointment.scheduled_start < end)
    if status_filter: query = query.where(Appointment.status == AppointmentStatus(status_filter))
    query = query.order_by(Appointment.scheduled_start.desc()).offset(offset).limit(limit)
    appointments = (await session.execute(query)).scalars().all()
    return [await _appointment_out(session, current.organization_id, item) for item in appointments]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_appointment_permission("APPOINTMENT_CREATE"))])
async def create_appointment(
    request: AppointmentCreate, current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    org_id = current.organization_id
    await ensure_branch_permission(session, current, "APPOINTMENT_CREATE", request.branch_id)
    branch = (await session.execute(select(Branch).where(Branch.id == request.branch_id, Branch.organization_id == org_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    if branch is None: raise HTTPException(status_code=404, detail="Active branch not found")
    customer = (await session.execute(select(Customer).where(Customer.id == request.customer_id, Customer.organization_id == org_id, Customer.status == "ACTIVE"))).scalar_one_or_none()
    if customer is None: raise HTTPException(status_code=404, detail="Active customer not found")

    org_settings_for_rules = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
    branch_settings_for_rules = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == f"BRANCH:{request.branch_id}").limit(1))).scalar_one_or_none()
    org_rule_values = org_settings_for_rules.settings if org_settings_for_rules else {}
    overrides_allowed_for_rules = org_rule_values.get("branch_overrides_allowed", True)
    effective_rule_values = {**org_rule_values, **(branch_settings_for_rules.settings if branch_settings_for_rules and overrides_allowed_for_rules else {})}
    if effective_rule_values.get("employee_assignment_required_at_booking", False) and any(not item.employee_ids for item in request.normalized_services()):
        raise HTTPException(status_code=422, detail="Appointment settings require an employee assignment for every service at booking")
    now_utc = datetime.now(timezone.utc)
    requested_start_utc = request.scheduled_start.astimezone(timezone.utc)
    if requested_start_utc < now_utc + timedelta(minutes=int(effective_rule_values.get("minimum_advance_minutes", 0))):
        raise HTTPException(status_code=422, detail="Appointment does not meet the minimum advance-notice policy")
    if requested_start_utc > now_utc + timedelta(days=int(effective_rule_values.get("maximum_advance_days", 90))):
        raise HTTPException(status_code=422, detail="Appointment exceeds the maximum advance-booking window")

    service_lines = []
    cursor = request.scheduled_start
    for item in request.normalized_services():
        branch_service = (await session.execute(select(BranchService).where(BranchService.id == item.branch_service_id, BranchService.organization_id == org_id, BranchService.branch_id == request.branch_id, BranchService.status.is_(True)))).scalar_one_or_none()
        if branch_service is None: raise HTTPException(status_code=422, detail="A selected service is not active for this branch")
        duration = branch_service.duration_minutes
        if not duration:
            service = (await session.execute(select(Service).where(Service.id == branch_service.service_id, Service.organization_id == org_id))).scalar_one_or_none()
            duration = service.duration_minutes if service and service.duration_minutes else None
        if not duration: raise HTTPException(status_code=422, detail="Configure a duration for each branch service before booking")
        end = cursor + timedelta(minutes=duration)
        validation = await BookingService(session).validate_booking(organization_id=org_id, branch_id=request.branch_id, branch_service_id=item.branch_service_id, scheduled_start=cursor, scheduled_end=end, employee_ids=item.employee_ids, resource_ids=item.resource_ids)
        if not validation.allowed:
            raise HTTPException(status_code=409, detail=f"Booking unavailable for selected service: {validation.reason.value if validation.reason else 'VALIDATION_FAILED'}")
        service_lines.append((branch_service, int(duration), cursor, end, item))
        cursor = end

    org_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
    branch_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == f"BRANCH:{request.branch_id}").limit(1))).scalar_one_or_none()
    organization_settings = org_settings.settings if org_settings else {}
    branch_overrides_allowed = organization_settings.get("branch_overrides_allowed", True)
    confirmation_mode = ((branch_settings.settings if branch_settings and branch_overrides_allowed else {}).get("confirmation_mode") or organization_settings.get("confirmation_mode") or "AUTO_CONFIRM")
    initial_status = AppointmentStatus.CONFIRMED if confirmation_mode == "AUTO_CONFIRM" else AppointmentStatus.BOOKED
    appointment = Appointment(organization_id=org_id, branch_id=request.branch_id, customer_id=request.customer_id,
        appointment_number=f"APT-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:6].upper()}",
        scheduled_start=request.scheduled_start, scheduled_end=cursor, status=initial_status,
        booking_source=request.booking_source, notes=request.notes)
    session.add(appointment); await session.flush()
    for branch_service, duration, line_start, line_end, item in service_lines:
        line = AppointmentService(organization_id=org_id, branch_id=request.branch_id, appointment_id=appointment.id,
            branch_service_id=branch_service.id, quantity=1, duration_minutes=duration, unit_price=branch_service.price,
            scheduled_start=line_start, scheduled_end=line_end, status="PENDING")
        session.add(line); await session.flush()
        for employee_id in item.employee_ids:
            session.add(AppointmentServiceEmployee(organization_id=org_id, branch_id=request.branch_id, appointment_service_id=line.id, employee_id=employee_id))
        for resource_id in item.resource_ids:
            session.add(AppointmentServiceResource(organization_id=org_id, branch_id=request.branch_id, appointment_service_id=line.id, resource_id=resource_id))
    session.add(AppointmentEvent(organization_id=org_id, appointment_id=appointment.id, event_type=AppointmentEventType.CONFIRMED if initial_status == AppointmentStatus.CONFIRMED else AppointmentEventType.BOOKED, created_by_user_id=current.user_id, notes=request.notes))
    try:
        await session.commit(); await session.refresh(appointment)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Appointment conflicts with existing records. Refresh and try again.") from exc
    return await _appointment_out(session, org_id, appointment)


@router.patch("/{appointment_id}", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def edit_appointment(appointment_id: UUID, request: AppointmentCreate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    org_id = current.organization_id
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == org_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    if appointment.status in {AppointmentStatus.IN_PROGRESS, AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}: raise HTTPException(status_code=409, detail="This appointment can no longer be edited")
    if request.branch_id != appointment.branch_id: raise HTTPException(status_code=422, detail="Changing the branch is not supported when editing an existing appointment")
    org_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
    branch_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id, AppointmentSettings.scope_key == f"BRANCH:{appointment.branch_id}").limit(1))).scalar_one_or_none()
    org_values = org_settings.settings if org_settings else {}
    effective = {**org_values, **(branch_settings.settings if branch_settings and org_values.get("branch_overrides_allowed", True) else {})}
    if effective.get("employee_assignment_required_at_booking", False) and any(not item.employee_ids for item in request.normalized_services()): raise HTTPException(status_code=422, detail="Appointment settings require an employee assignment for every service at booking")
    now_utc = datetime.now(timezone.utc)
    requested_start_utc = request.scheduled_start.astimezone(timezone.utc)
    if requested_start_utc < now_utc + timedelta(minutes=int(effective.get("minimum_advance_minutes", 0))): raise HTTPException(status_code=422, detail="Appointment does not meet the minimum advance-notice policy")
    if requested_start_utc > now_utc + timedelta(days=int(effective.get("maximum_advance_days", 90))): raise HTTPException(status_code=422, detail="Appointment exceeds the maximum advance-booking window")
    customer = (await session.execute(select(Customer).where(Customer.id == request.customer_id, Customer.organization_id == org_id, Customer.status == "ACTIVE"))).scalar_one_or_none()
    if customer is None: raise HTTPException(status_code=404, detail="Active customer not found")
    old_lines = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment.id, AppointmentService.organization_id == org_id))).scalars().all()
    if any(line.status in {"COMPLETED", "SKIPPED", "IN_PROGRESS"} for line in old_lines): raise HTTPException(status_code=409, detail="An appointment with service progress cannot be edited")
    for line in old_lines:
        for row in (await session.execute(select(AppointmentServiceEmployee).where(AppointmentServiceEmployee.appointment_service_id == line.id))).scalars().all(): await session.delete(row)
        for row in (await session.execute(select(AppointmentServiceResource).where(AppointmentServiceResource.appointment_service_id == line.id))).scalars().all(): await session.delete(row)
        await session.delete(line)
    await session.flush()
    cursor = request.scheduled_start
    resolved = []
    for item in request.normalized_services():
        branch_service = (await session.execute(select(BranchService).where(BranchService.id == item.branch_service_id, BranchService.organization_id == org_id, BranchService.branch_id == appointment.branch_id, BranchService.status.is_(True)))).scalar_one_or_none()
        if branch_service is None: raise HTTPException(status_code=422, detail="A selected service is not active for this branch")
        duration = branch_service.duration_minutes
        if not duration:
            service = (await session.execute(select(Service).where(Service.id == branch_service.service_id, Service.organization_id == org_id))).scalar_one_or_none()
            duration = service.duration_minutes if service else None
        if not duration: raise HTTPException(status_code=422, detail="Configure duration for each branch service before booking")
        end = cursor + timedelta(minutes=int(duration))
        validation = await BookingService(session).validate_booking(organization_id=org_id, branch_id=appointment.branch_id, branch_service_id=item.branch_service_id, scheduled_start=cursor, scheduled_end=end, employee_ids=item.employee_ids, resource_ids=item.resource_ids)
        if not validation.allowed: raise HTTPException(status_code=409, detail=f"Booking unavailable: {validation.reason.value if validation.reason else 'VALIDATION_FAILED'}")
        resolved.append((branch_service, int(duration), cursor, end, item)); cursor = end
    appointment.customer_id = request.customer_id
    appointment.scheduled_start = request.scheduled_start
    appointment.scheduled_end = cursor
    appointment.notes = request.notes
    for branch_service, duration, line_start, line_end, item in resolved:
        line = AppointmentService(organization_id=org_id, branch_id=appointment.branch_id, appointment_id=appointment.id, branch_service_id=branch_service.id, quantity=1, duration_minutes=duration, unit_price=branch_service.price, scheduled_start=line_start, scheduled_end=line_end, status="PENDING")
        session.add(line); await session.flush()
        for employee_id in item.employee_ids: session.add(AppointmentServiceEmployee(organization_id=org_id, branch_id=appointment.branch_id, appointment_service_id=line.id, employee_id=employee_id))
        for resource_id in item.resource_ids: session.add(AppointmentServiceResource(organization_id=org_id, branch_id=appointment.branch_id, appointment_service_id=line.id, resource_id=resource_id))
    session.add(AppointmentEvent(organization_id=org_id, appointment_id=appointment.id, event_type=AppointmentEventType.RESCHEDULED, created_by_user_id=current.user_id, notes="Appointment details updated"))
    await session.commit(); await session.refresh(appointment)
    return await _appointment_out(session, org_id, appointment)


@router.put("/{appointment_id}/services/{service_id}/employees", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def assign_service_employees(appointment_id: UUID, service_id: UUID, request: ServiceEmployeesUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    line = (await session.execute(select(AppointmentService).where(AppointmentService.id == service_id, AppointmentService.appointment_id == appointment_id, AppointmentService.organization_id == current.organization_id))).scalar_one_or_none()
    if line is None: raise HTTPException(status_code=404, detail="Appointment service not found")
    if line.status in {"COMPLETED", "SKIPPED"}: raise HTTPException(status_code=409, detail="Employees cannot be reassigned after the service is resolved")
    for employee_id in request.employee_ids:
        validation = await BookingService(session).validate_booking(organization_id=current.organization_id, branch_id=appointment.branch_id, branch_service_id=line.branch_service_id, scheduled_start=line.scheduled_start, scheduled_end=line.scheduled_end, employee_ids=[employee_id], resource_ids=[], exclude_appointment_service_id=line.id)
        if not validation.allowed: raise HTTPException(status_code=409, detail=f"Employee assignment unavailable: {validation.reason.value if validation.reason else 'VALIDATION_FAILED'}")
    existing = (await session.execute(select(AppointmentServiceEmployee).where(AppointmentServiceEmployee.organization_id == current.organization_id, AppointmentServiceEmployee.appointment_service_id == line.id))).scalars().all()
    for row in existing: await session.delete(row)
    await session.flush()
    for employee_id in dict.fromkeys(request.employee_ids):
        session.add(AppointmentServiceEmployee(organization_id=current.organization_id, branch_id=appointment.branch_id, appointment_service_id=line.id, employee_id=employee_id))
    await session.commit()
    return await _appointment_out(session, current.organization_id, appointment)


@router.put("/{appointment_id}/services/{service_id}/resources", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def assign_service_resources(appointment_id: UUID, service_id: UUID, request: ServiceResourcesUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    line = (await session.execute(select(AppointmentService).where(
        AppointmentService.id == service_id, AppointmentService.appointment_id == appointment_id,
        AppointmentService.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if line is None:
        raise HTTPException(status_code=404, detail="Appointment service not found")
    if line.status in {"COMPLETED", "SKIPPED"}:
        raise HTTPException(status_code=409, detail="Resources cannot be reassigned after the service is resolved")
    employee_ids = (await session.execute(select(AppointmentServiceEmployee.employee_id).where(
        AppointmentServiceEmployee.organization_id == current.organization_id,
        AppointmentServiceEmployee.appointment_service_id == line.id,
    ))).scalars().all()
    resource_ids = list(dict.fromkeys(request.resource_ids))
    validation = await BookingService(session).validate_booking(
        organization_id=current.organization_id, branch_id=appointment.branch_id,
        branch_service_id=line.branch_service_id, scheduled_start=line.scheduled_start,
        scheduled_end=line.scheduled_end, employee_ids=employee_ids, resource_ids=resource_ids,
        exclude_appointment_service_id=line.id,
    )
    if not validation.allowed:
        raise HTTPException(status_code=409, detail=f"Resource assignment unavailable: {validation.reason.value if validation.reason else 'VALIDATION_FAILED'}")
    existing = (await session.execute(select(AppointmentServiceResource).where(
        AppointmentServiceResource.organization_id == current.organization_id,
        AppointmentServiceResource.appointment_service_id == line.id,
    ))).scalars().all()
    for row in existing:
        await session.delete(row)
    await session.flush()
    for resource_id in resource_ids:
        session.add(AppointmentServiceResource(
            organization_id=current.organization_id, branch_id=appointment.branch_id,
            appointment_service_id=line.id, resource_id=resource_id,
        ))
    await session.commit()
    return await _appointment_out(session, current.organization_id, appointment)


@router.patch("/{appointment_id}/services/{service_id}/status", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def update_service_status(appointment_id: UUID, service_id: UUID, request: ServiceStatusUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    line = (await session.execute(select(AppointmentService).where(AppointmentService.id == service_id, AppointmentService.appointment_id == appointment_id, AppointmentService.organization_id == current.organization_id))).scalar_one_or_none()
    if line is None: raise HTTPException(status_code=404, detail="Appointment service not found")
    if appointment.status in {AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW, AppointmentStatus.COMPLETED}: raise HTTPException(status_code=409, detail="Services cannot be changed after the appointment is closed")
    service_transitions = {"PENDING": {"IN_PROGRESS", "SKIPPED"}, "IN_PROGRESS": {"COMPLETED", "SKIPPED"}, "COMPLETED": set(), "SKIPPED": set()}
    if request.status not in service_transitions.get(line.status, set()): raise HTTPException(status_code=409, detail=f"Cannot change service from {line.status} to {request.status}")
    if request.status == "SKIPPED":
        org_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
        branch_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == f"BRANCH:{appointment.branch_id}").limit(1))).scalar_one_or_none()
        org_values = org_settings.settings if org_settings else {}
        overrides_allowed = org_values.get("branch_overrides_allowed", True)
        effective = {**org_values, **(branch_settings.settings if branch_settings and overrides_allowed else {})}
        if effective.get("require_skip_reason", True) and not (request.skipped_reason or "").strip():
            raise HTTPException(status_code=422, detail="A reason is required when skipping a service")
    if request.status == "IN_PROGRESS":
        assigned = (await session.execute(select(AppointmentServiceEmployee.id).where(AppointmentServiceEmployee.organization_id == current.organization_id, AppointmentServiceEmployee.appointment_service_id == line.id).limit(1))).scalar_one_or_none()
        org_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
        branch_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == f"BRANCH:{appointment.branch_id}").limit(1))).scalar_one_or_none()
        org_values = org_settings.settings if org_settings else {}
        overrides_allowed = org_values.get("branch_overrides_allowed", True)
        effective = {**org_values, **(branch_settings.settings if branch_settings and overrides_allowed else {})}
        if effective.get("employee_assignment_required_before_start", True) and assigned is None:
            raise HTTPException(status_code=409, detail="Assign an employee before starting this service")
    line.status = request.status; line.skipped_reason = request.skipped_reason.strip() if request.status == "SKIPPED" and request.skipped_reason else None
    if request.status == "IN_PROGRESS": appointment.status = AppointmentStatus.IN_PROGRESS
    all_lines = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment_id, AppointmentService.organization_id == current.organization_id))).scalars().all()
    all_resolved = bool(all_lines) and all(x.status in {"COMPLETED", "SKIPPED"} for x in all_lines)
    if request.status == "COMPLETED" and not all_resolved:
        appointment.status = AppointmentStatus.IN_PROGRESS
    if all_resolved:
        org_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == "ORG"))).scalar_one_or_none()
        branch_settings = (await session.execute(select(AppointmentSettings).where(AppointmentSettings.organization_id == current.organization_id, AppointmentSettings.scope_key == f"BRANCH:{appointment.branch_id}").limit(1))).scalar_one_or_none()
        org_values = org_settings.settings if org_settings else {}
        overrides_allowed = org_values.get("branch_overrides_allowed", True)
        effective = {**org_values, **(branch_settings.settings if branch_settings and overrides_allowed else {})}
        if effective.get("auto_close_when_services_resolved", False):
            appointment.status = AppointmentStatus.COMPLETED
            session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=AppointmentEventType.COMPLETED, created_by_user_id=current.user_id, notes="Auto-closed after all services were resolved by appointment settings"))
    service_event_type = AppointmentEventType.STARTED if request.status == "IN_PROGRESS" else AppointmentEventType.COMPLETED if request.status in {"COMPLETED", "SKIPPED"} else AppointmentEventType.CREATED
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=service_event_type, created_by_user_id=current.user_id, notes=f"Service {line.id} status changed to {request.status}" + (f": {line.skipped_reason}" if line.skipped_reason else "")))
    await session.commit(); await session.refresh(appointment)
    return await _appointment_out(session, current.organization_id, appointment)


@router.patch("/{appointment_id}/close", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def close_appointment(appointment_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    lines = (await session.execute(select(AppointmentService).where(AppointmentService.appointment_id == appointment_id, AppointmentService.organization_id == current.organization_id))).scalars().all()
    if not lines or any(line.status not in {"COMPLETED", "SKIPPED"} for line in lines): raise HTTPException(status_code=409, detail="Resolve every service before closing the appointment")
    if appointment.status in {AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}: raise HTTPException(status_code=409, detail="Cancelled or no-show appointments cannot be closed as completed")
    appointment.status = AppointmentStatus.COMPLETED
    if appointment.booking_source == "WALK_IN":
        queue_entry = (await session.execute(select(WalkInQueueEntry).where(WalkInQueueEntry.appointment_id == appointment.id, WalkInQueueEntry.organization_id == current.organization_id))).scalar_one_or_none()
        if queue_entry and queue_entry.status in {"WAITING", "ASSIGNED", "IN_SERVICE"}: queue_entry.status = "COMPLETED"
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=AppointmentEventType.COMPLETED, created_by_user_id=current.user_id, notes="Appointment closed after all services were resolved"))
    await session.commit(); await session.refresh(appointment)
    return await _appointment_out(session, current.organization_id, appointment)


@router.patch("/{appointment_id}/status", dependencies=[Depends(require_appointment_permission("APPOINTMENT_UPDATE"))])
async def update_appointment_status(appointment_id: UUID, request: AppointmentStatusUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(Appointment.id == appointment_id, Appointment.organization_id == current.organization_id))).scalar_one_or_none()
    if appointment is None: raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_UPDATE", appointment.branch_id)
    target = AppointmentStatus(request.status)
    transitions = {AppointmentStatus.BOOKED: {AppointmentStatus.CONFIRMED, AppointmentStatus.CHECKED_IN, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}, AppointmentStatus.CONFIRMED: {AppointmentStatus.CHECKED_IN, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}, AppointmentStatus.CHECKED_IN: {AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}, AppointmentStatus.IN_PROGRESS: {AppointmentStatus.CANCELLED}, AppointmentStatus.DRAFT: {AppointmentStatus.BOOKED, AppointmentStatus.CANCELLED}}
    if target not in transitions.get(appointment.status, set()): raise HTTPException(status_code=409, detail=f"Cannot change appointment from {appointment.status.value} to {target.value}")
    appointment.status = target
    event_type = {AppointmentStatus.CONFIRMED: AppointmentEventType.CONFIRMED, AppointmentStatus.CHECKED_IN: AppointmentEventType.CHECKED_IN, AppointmentStatus.IN_PROGRESS: AppointmentEventType.STARTED, AppointmentStatus.COMPLETED: AppointmentEventType.COMPLETED, AppointmentStatus.CANCELLED: AppointmentEventType.CANCELLED, AppointmentStatus.NO_SHOW: AppointmentEventType.NO_SHOW, AppointmentStatus.BOOKED: AppointmentEventType.BOOKED}[target]
    if target == AppointmentStatus.CANCELLED:
        appointment.cancelled_at = datetime.now(timezone.utc); appointment.cancelled_by_user_id = current.user_id; appointment.cancellation_reason = request.reason
        if appointment.booking_source == "WALK_IN":
            queue_entry = (await session.execute(select(WalkInQueueEntry).where(WalkInQueueEntry.appointment_id == appointment.id, WalkInQueueEntry.organization_id == current.organization_id))).scalar_one_or_none()
            if queue_entry and queue_entry.status in {"WAITING", "ASSIGNED", "IN_SERVICE"}: queue_entry.status = "CANCELLED"
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=appointment.id, event_type=event_type, created_by_user_id=current.user_id, notes=request.reason))
    await session.commit(); await session.refresh(appointment)
    return await _appointment_out(session, current.organization_id, appointment)
