"""Shared appointment persistence after allocation validation; caller owns transaction."""
from datetime import datetime, timezone
from uuid import uuid4
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_service import AppointmentService
from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
from app.modules.scheduling.models.appointment_event import AppointmentEvent, AppointmentEventType

async def persist_booking(session, *, org_id, branch_id, customer_id, scheduled_start, service_lines,
                          settings, booking_source, notes=None, staff_id=None, customer_account_id=None):
    cursor = service_lines[-1][3]
    confirmation_mode = settings.get("confirmation_mode", "AUTO_CONFIRM")
    initial_status = AppointmentStatus.CONFIRMED if confirmation_mode == "AUTO_CONFIRM" else AppointmentStatus.BOOKED
    appointment = Appointment(organization_id=org_id, branch_id=branch_id, customer_id=customer_id,
        appointment_number=f"APT-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:6].upper()}",
        scheduled_start=scheduled_start, scheduled_end=cursor, status=initial_status,
        booking_source=booking_source, notes=notes)
    session.add(appointment); await session.flush()
    for branch_service, duration, line_start, line_end, item in service_lines:
        line = AppointmentService(organization_id=org_id, branch_id=branch_id, appointment_id=appointment.id,
            branch_service_id=branch_service.id, quantity=1, duration_minutes=duration, unit_price=branch_service.price,
            scheduled_start=line_start, scheduled_end=line_end, status="PENDING")
        session.add(line); await session.flush()
        for employee_id in item.employee_ids:
            session.add(AppointmentServiceEmployee(organization_id=org_id, branch_id=branch_id, appointment_service_id=line.id, employee_id=employee_id))
        for resource_id in item.resource_ids:
            session.add(AppointmentServiceResource(organization_id=org_id, branch_id=branch_id, appointment_service_id=line.id, resource_id=resource_id))
    session.add(AppointmentEvent(organization_id=org_id, appointment_id=appointment.id, event_type=AppointmentEventType.CONFIRMED if initial_status == AppointmentStatus.CONFIRMED else AppointmentEventType.BOOKED, created_by_user_id=staff_id, created_by_customer_account_id=customer_account_id, notes=notes))
    await session.flush()
    return appointment
