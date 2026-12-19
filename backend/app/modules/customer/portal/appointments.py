"""Owned appointment reads and governed customer commands. No staff principal."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from app.core.dependencies import get_db_session
from app.modules.organization.models.branch import Branch
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.billing.models.invoice import Invoice, InvoiceLine
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_event import AppointmentEvent, AppointmentEventType
from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
from app.modules.scheduling.services.appointment_policy import effective_settings, lock_policy
from app.modules.scheduling.services.booking_creation import persist_booking
from app.modules.scheduling.api.appointment_permissions import scheduling_write_session
from app.modules.customer.models.portal_command import CustomerPortalCommand as Command
from .dependencies import current_customer
from .service import locked_account, recheck_session, budget, audit
from .booking import digest, local_instants, prepare_booking, visit_lines, visit_revision, change_allowed

router = APIRouter(prefix="/portal", tags=["Customer appointments"])


class AvailabilityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    service_ids: list[UUID] = Field(default_factory=list, max_length=10)
    local_start: datetime
    appointment_id: UUID | None = None
    expected_revision: str | None = Field(default=None, max_length=64)


class BookingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_key: UUID
    branch_id: UUID
    service_ids: list[UUID] = Field(min_length=1, max_length=10)
    scheduled_start: datetime
    quote_review: str = Field(min_length=64, max_length=64)

    @model_validator(mode="after")
    def aware(self):
        if self.scheduled_start.tzinfo is None:
            raise ValueError("scheduled_start needs a timezone offset")
        return self


class RescheduleIn(BookingIn):
    expected_revision: str = Field(min_length=64, max_length=64)


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    operation_key: UUID
    expected_revision: str = Field(min_length=64, max_length=64)
    reason: str = Field(min_length=3, max_length=250)


async def branch_record(session, org_id, branch_id):
    row = await session.scalar(select(Branch).where(Branch.organization_id == org_id,
        Branch.id == branch_id, Branch.status == "ACTIVE").with_for_update(read=True))
    if row is None:
        raise HTTPException(404, "Active branch not found")
    return row


async def owned_visit(session, current, id, *, lock=False):
    query = select(Appointment).where(Appointment.organization_id == current.organization_id,
        Appointment.customer_id == current.customer_id, Appointment.id == id, Appointment.status != AppointmentStatus.DRAFT)
    if lock:
        query = query.with_for_update(key_share=True).execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row is None:
        raise HTTPException(404, "Appointment not found")
    return row


async def unbilled(session, visit, lines):
    return not await session.scalar(select(Invoice.id).where(Invoice.organization_id == visit.organization_id,
        (Invoice.appointment_id == visit.id) | Invoice.id.in_(select(InvoiceLine.invoice_id).where(
            InvoiceLine.organization_id == visit.organization_id,
            InvoiceLine.appointment_service_id.in_([row.id for row, _, _ in lines])))).limit(1))


async def appointment_document(session, current, visit):
    lines = await visit_lines(session, current.organization_id, visit.id)
    branch = await session.scalar(select(Branch).where(Branch.id == visit.branch_id, Branch.organization_id == current.organization_id))
    policy = await effective_settings(session, current.organization_id, visit.branch_id)
    names = dict((await session.execute(select(BranchService.id, Service.name).join(Service,
        (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id)).where(
        BranchService.organization_id == current.organization_id,
        BranchService.id.in_([row.branch_service_id for row, _, _ in lines])))).all())
    actions = {}
    bill_free = await unbilled(session, visit, lines)
    for action in ("cancel", "reschedule"):
        try:
            change_allowed(visit, lines, policy, action)
            actions["can_" + action] = bill_free and (action == "cancel" or branch.status == "ACTIVE")
        except HTTPException:
            actions["can_" + action] = False
    return {"id": str(visit.id), "appointment_number": visit.appointment_number,
        "branch_id": str(branch.id), "branch_name": branch.name, "timezone": branch.timezone,
        "currency_code": branch.currency_code, "status": visit.status,
        "scheduled_start": visit.scheduled_start.isoformat(), "scheduled_end": visit.scheduled_end.isoformat(),
        "revision": visit_revision(visit, lines), **actions,
        "services": [{"name": names.get(row.branch_service_id, "Service"), "branch_service_id": str(row.branch_service_id),
            "quantity": row.quantity, "unit_price": str(row.unit_price), "duration_minutes": row.duration_minutes,
            "status": row.status} for row, _, _ in lines],
        "estimated_total": str(sum((row.unit_price * row.quantity for row, _, _ in lines), Decimal("0"))),
        "cancellation_cutoff_minutes": policy["cancellation_cutoff_minutes"],
        "reschedule_cutoff_minutes": policy["reschedule_cutoff_minutes"]}


@router.get("/branches")
async def branches(current=Depends(current_customer), session=Depends(get_db_session)):
    rows = list(await session.scalars(select(Branch).where(Branch.organization_id == current.organization_id,
        Branch.status == "ACTIVE").order_by(Branch.name, Branch.id)))
    return [{"id": str(row.id), "name": row.name, "timezone": row.timezone, "currency_code": row.currency_code,
        "booking_enabled": (await effective_settings(session, current.organization_id, row.id))["customer_booking_enabled"]} for row in rows]


@router.get("/services")
async def services(branch_id: UUID, q: str = Query(default="", max_length=100), offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100), current=Depends(current_customer), session=Depends(get_db_session)):
    await branch_record(session, current.organization_id, branch_id)
    query = select(BranchService, Service).join(Service, (Service.id == BranchService.service_id) &
        (Service.organization_id == BranchService.organization_id)).where(BranchService.organization_id == current.organization_id,
        BranchService.branch_id == branch_id, BranchService.status.is_(True), Service.status == "ACTIVE")
    if q.strip(): query = query.where(Service.name.icontains(q.strip(), autoescape=True))
    count = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Service.name, BranchService.id).offset(offset).limit(limit))).all()
    return {"total": count, "items": [{"id": str(bs.id), "name": service.name, "price": str(bs.price),
        "duration_minutes": bs.duration_minutes or service.duration_minutes} for bs, service in rows]}


@router.get("/appointments")
async def appointments(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50),
    current=Depends(current_customer), session=Depends(get_db_session)):
    query = select(Appointment).where(Appointment.organization_id == current.organization_id,
        Appointment.customer_id == current.customer_id, Appointment.status != AppointmentStatus.DRAFT)
    count = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = list(await session.scalars(query.order_by(Appointment.scheduled_start.desc(), Appointment.id).offset(offset).limit(limit)))
    return {"total": count, "items": [await appointment_document(session, current, row) for row in rows]}


@router.get("/appointments/{appointment_id}")
async def appointment(appointment_id: UUID, current=Depends(current_customer), session=Depends(get_db_session)):
    return await appointment_document(session, current, await owned_visit(session, current, appointment_id))


async def mutation_start(session, current, http):
    await budget(session, http, "booking", current.account_id)
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await recheck_session(session, current, account)
    await lock_policy(session, current.organization_id)
    return account


async def change_review(session, current, appointment_id, expected, action):
    visit = await owned_visit(session, current, appointment_id, lock=True)
    lines = await visit_lines(session, current.organization_id, visit.id)
    policy = await effective_settings(session, current.organization_id, visit.branch_id)
    if visit_revision(visit, lines) != expected:
        raise HTTPException(409, "Your appointment changed. Reload and review it before continuing.")
    change_allowed(visit, lines, policy, action)
    if not await unbilled(session, visit, lines):
        raise HTTPException(409, "This appointment has a bill. Contact reception to make changes.")
    return visit, lines, policy


@router.post("/availability")
async def availability(body: AvailabilityIn, http: Request, current=Depends(current_customer), session=Depends(scheduling_write_session)):
    await mutation_start(session, current, http)
    branch = await branch_record(session, current.organization_id, body.branch_id)
    policy = await effective_settings(session, current.organization_id, branch.id)
    retained, visit = None, None
    ids = body.service_ids
    if body.appointment_id:
        visit, retained, policy = await change_review(session, current, body.appointment_id, body.expected_revision, "reschedule")
        if visit.branch_id != branch.id: raise HTTPException(422, "Rescheduling must keep the original branch")
        ids = [row.branch_service_id for row, _, _ in retained]
    elif not policy["customer_booking_enabled"]:
        raise HTTPException(409, "Online booking is closed at this branch. Contact reception.")
    instants = local_instants(body.local_start, branch.timezone)
    if not instants: raise HTTPException(422, "This local time does not exist because the clocks change. Choose another time.")
    options, failures = [], []
    for start in instants:
        try:
            _, quote = await prepare_booking(session, current.organization_id, branch, ids, start, policy, retained=retained, visit_id=visit.id if visit else None)
            options.append(quote)
        except HTTPException as exc:
            failures.append(exc)
    if not options: raise failures[0]
    return {"options": options, "message": "Availability is rechecked when you confirm. Pay at the salon."}


async def replay(session, current, kind, body, visit_id=None):
    intent = digest([kind, str(visit_id) if visit_id else None, body.model_dump(mode="json")])
    row = await session.scalar(select(Command).where(Command.organization_id == current.organization_id,
        Command.account_id == current.account_id, Command.operation_key == body.operation_key))
    if row:
        await owned_visit(session, current, row.appointment_id)
        if row.intent_hash != intent or row.kind != kind:
            raise HTTPException(409, "This operation key already belongs to a different request")
    return intent, row.result if row else None


async def finish(session, current, account, visit, body, kind, intent):
    await session.flush()
    result = await appointment_document(session, current, visit)
    session.add(Command(organization_id=current.organization_id, account_id=current.account_id, appointment_id=visit.id,
        operation_key=body.operation_key, kind=kind, intent_hash=intent, result=result))
    audit(session, account, "CUSTOMER_APPOINTMENT_" + kind, customer_actor=True,
        details={"appointment_id": str(visit.id), "operation_key": str(body.operation_key)})
    await session.commit()
    return result


@router.get("/commands/{operation_key}")
async def command_result(operation_key: UUID, current=Depends(current_customer), session=Depends(get_db_session)):
    row = await session.scalar(select(Command).where(Command.organization_id == current.organization_id,
        Command.account_id == current.account_id, Command.operation_key == operation_key))
    if row is None: raise HTTPException(404, "No committed result for this request")
    await owned_visit(session, current, row.appointment_id)
    return row.result


@router.post("/appointments", status_code=201)
async def book(body: BookingIn, http: Request, current=Depends(current_customer), session=Depends(scheduling_write_session)):
    account = await mutation_start(session, current, http)
    intent, result = await replay(session, current, "BOOK", body)
    if result is not None: return result
    branch = await branch_record(session, current.organization_id, body.branch_id)
    policy = await effective_settings(session, current.organization_id, branch.id)
    if not policy["customer_booking_enabled"]: raise HTTPException(409, "Online booking is closed at this branch")
    resolved, quote = await prepare_booking(session, current.organization_id, branch, body.service_ids, body.scheduled_start, policy)
    if quote["review"] != body.quote_review: raise HTTPException(409, "Prices or booking policies changed. Check the time and review again.")
    visit = await persist_booking(session, org_id=current.organization_id, branch_id=branch.id, customer_id=current.customer_id,
        scheduled_start=body.scheduled_start, service_lines=resolved, settings=policy, booking_source="ONLINE", customer_account_id=current.account_id)
    return await finish(session, current, account, visit, body, "BOOK", intent)


@router.post("/appointments/{appointment_id}/reschedule")
async def reschedule(appointment_id: UUID, body: RescheduleIn, http: Request, current=Depends(current_customer), session=Depends(scheduling_write_session)):
    account = await mutation_start(session, current, http)
    intent, result = await replay(session, current, "RESCHEDULE", body, appointment_id)
    if result is not None: return result
    visit, lines, policy = await change_review(session, current, appointment_id, body.expected_revision, "reschedule")
    if visit.branch_id != body.branch_id or body.service_ids != [row.branch_service_id for row, _, _ in lines]:
        raise HTTPException(422, "Rescheduling keeps the original branch and services")
    branch = await branch_record(session, current.organization_id, visit.branch_id)
    resolved, quote = await prepare_booking(session, current.organization_id, branch, body.service_ids, body.scheduled_start,
        policy, retained=lines, visit_id=visit.id)
    if quote["review"] != body.quote_review: raise HTTPException(409, "Booking terms changed. Review availability again.")
    for (line, employees, resources), (_, _, start, end, allocation) in zip(lines, resolved):
        line.scheduled_start, line.scheduled_end = start, end
        for id in set(allocation.employee_ids) - set(employees):
            session.add(AppointmentServiceEmployee(organization_id=current.organization_id, branch_id=branch.id, appointment_service_id=line.id, employee_id=id))
        for id in set(allocation.resource_ids) - set(resources):
            session.add(AppointmentServiceResource(organization_id=current.organization_id, branch_id=branch.id, appointment_service_id=line.id, resource_id=id))
    visit.scheduled_start, visit.scheduled_end = body.scheduled_start, resolved[-1][3]
    visit.status = AppointmentStatus.CONFIRMED if policy["confirmation_mode"] == "AUTO_CONFIRM" else AppointmentStatus.BOOKED
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=visit.id,
        event_type=AppointmentEventType.RESCHEDULED, created_by_customer_account_id=current.account_id))
    return await finish(session, current, account, visit, body, "RESCHEDULE", intent)


@router.post("/appointments/{appointment_id}/cancel")
async def cancel(appointment_id: UUID, body: CancelIn, http: Request, current=Depends(current_customer), session=Depends(scheduling_write_session)):
    account = await mutation_start(session, current, http)
    intent, result = await replay(session, current, "CANCEL", body, appointment_id)
    if result is not None: return result
    visit, _, _ = await change_review(session, current, appointment_id, body.expected_revision, "cancel")
    visit.status = AppointmentStatus.CANCELLED
    visit.cancelled_at = datetime.now(timezone.utc)
    visit.cancellation_reason = body.reason
    session.add(AppointmentEvent(organization_id=current.organization_id, appointment_id=visit.id,
        event_type=AppointmentEventType.CANCELLED, created_by_customer_account_id=current.account_id, notes=body.reason))
    return await finish(session, current, account, visit, body, "CANCEL", intent)
