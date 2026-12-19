from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.scheduling.models.appointment import (
    Appointment,
    RESERVING_VISIT_STATUSES, RESERVING_SERVICE_STATUSES,
)
from app.modules.scheduling.models.appointment_service import (
    AppointmentService,
)
from app.modules.scheduling.models.appointment_service_resource import (
    AppointmentServiceResource,
)


class ResourceConflictService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def has_conflict(
        self,
        organization_id: UUID,
        resource_id: UUID,
        branch_id: UUID,
        requested_start: datetime,
        requested_end: datetime,
        exclude_appointment_service_id: UUID | None = None,
        exclude_appointment_id: UUID | None = None,
    ) -> bool:

        if requested_start >= requested_end:
            return False

        stmt = (
            select(AppointmentService.id)
            .join(
                AppointmentServiceResource,
                AppointmentServiceResource.appointment_service_id
                == AppointmentService.id,
            )
            .join(
                Appointment,
                Appointment.id == AppointmentService.appointment_id,
            )
            .where(
                AppointmentService.organization_id
                == organization_id,
                AppointmentService.branch_id
                == branch_id,
                AppointmentServiceResource.organization_id
                == organization_id,
                AppointmentServiceResource.branch_id
                == branch_id,
                AppointmentServiceResource.resource_id
                == resource_id,
                Appointment.branch_id == branch_id,
                Appointment.organization_id == organization_id,
                Appointment.status.in_(RESERVING_VISIT_STATUSES),
                AppointmentService.status.in_(RESERVING_SERVICE_STATUSES),
                AppointmentService.scheduled_start < requested_end,
                AppointmentService.scheduled_end > requested_start,
            )
        )

        if exclude_appointment_service_id is not None:
            stmt = stmt.where(
                AppointmentService.id
                != exclude_appointment_service_id
            )

        if exclude_appointment_id is not None:
            stmt = stmt.where(Appointment.id != exclude_appointment_id)

        stmt = stmt.limit(1)

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none() is not None