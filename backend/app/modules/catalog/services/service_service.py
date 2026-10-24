from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.organization.models.organization import Organization


class ServiceService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_service(
        self,
        organization_id: UUID,
        category_id: UUID,
        code: str,
        name: str,
        duration_minutes: int,
        description: str | None = None,
    ) -> Service:
        code = code.strip()
        name = name.strip()

        if not code:
            raise ValueError("Service code is required")

        if not name:
            raise ValueError("Service name is required")

        if duration_minutes <= 0:
            raise ValueError("Duration must be greater than zero")

        organization_result = await self.session.execute(
            select(Organization.id).where(
                Organization.id == organization_id,
            )
        )

        if organization_result.scalar_one_or_none() is None:
            raise ValueError("Organization not found")

        category_result = await self.session.execute(
            select(ServiceCategory.id).where(
                ServiceCategory.id == category_id,
                ServiceCategory.organization_id == organization_id,
            )
        )

        if category_result.scalar_one_or_none() is None:
            raise ValueError(
                "Category not found in this organization"
            )

        existing_code = await self.session.execute(
            select(Service.id).where(
                Service.organization_id == organization_id,
                Service.code == code,
            )
        )

        if existing_code.scalar_one_or_none() is not None:
            raise ValueError(
                "Service code already exists in this organization"
            )

        existing_name = await self.session.execute(
            select(Service.id).where(
                Service.organization_id == organization_id,
                Service.name == name,
            )
        )

        if existing_name.scalar_one_or_none() is not None:
            raise ValueError(
                "Service name already exists in this organization"
            )

        service = Service(
            organization_id=organization_id,
            category_id=category_id,
            code=code,
            name=name,
            description=description,
            duration_minutes=duration_minutes,
            status="ACTIVE",
        )

        self.session.add(service)
        await self.session.flush()

        return service

    async def get_service(
        self,
        organization_id: UUID,
        service_id: UUID,
    ) -> Service | None:
        result = await self.session.execute(
            select(Service).where(
                Service.id == service_id,
                Service.organization_id == organization_id,
            )
        )

        return result.scalar_one_or_none()

    async def list_services(
        self,
        organization_id: UUID,
        category_id: UUID | None = None,
        status: str | None = None,
    ) -> list[Service]:
        query = select(Service).where(
            Service.organization_id == organization_id,
        )

        if category_id is not None:
            query = query.where(
                Service.category_id == category_id,
            )

        if status is not None:
            status = status.strip().upper()

            if status not in {"ACTIVE", "INACTIVE"}:
                raise ValueError(f"Invalid service status: {status}")

            query = query.where(Service.status == status)

        query = query.order_by(Service.name)

        result = await self.session.execute(query)

        return list(result.scalars().all())

    async def update_service(
        self,
        organization_id: UUID,
        service_id: UUID,
        category_id: UUID | None = None,
        code: str | None = None,
        name: str | None = None,
        description: str | None = None,
        duration_minutes: int | None = None,
    ) -> Service | None:
        service = await self.get_service(
            organization_id=organization_id,
            service_id=service_id,
        )

        if service is None:
            return None

        if category_id is not None:
            category_result = await self.session.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.id == category_id,
                    ServiceCategory.organization_id == organization_id,
                )
            )

            if category_result.scalar_one_or_none() is None:
                raise ValueError(
                    "Category not found in this organization"
                )

            service.category_id = category_id

        if code is not None:
            code = code.strip()

            if not code:
                raise ValueError("Service code is required")

            existing_code = await self.session.execute(
                select(Service.id).where(
                    Service.organization_id == organization_id,
                    Service.code == code,
                    Service.id != service_id,
                )
            )

            if existing_code.scalar_one_or_none() is not None:
                raise ValueError(
                    "Service code already exists in this organization"
                )

            service.code = code

        if name is not None:
            name = name.strip()

            if not name:
                raise ValueError("Service name is required")

            existing_name = await self.session.execute(
                select(Service.id).where(
                    Service.organization_id == organization_id,
                    Service.name == name,
                    Service.id != service_id,
                )
            )

            if existing_name.scalar_one_or_none() is not None:
                raise ValueError(
                    "Service name already exists in this organization"
                )

            service.name = name

        if description is not None:
            service.description = description

        if duration_minutes is not None:
            if duration_minutes <= 0:
                raise ValueError(
                    "Duration must be greater than zero"
                )

            service.duration_minutes = duration_minutes

        await self.session.flush()

        return service

    async def set_service_status(
        self,
        organization_id: UUID,
        service_id: UUID,
        status: str,
    ) -> Service | None:
        status = status.strip().upper()

        if status not in {"ACTIVE", "INACTIVE"}:
            raise ValueError(f"Invalid service status: {status}")

        service = await self.get_service(
            organization_id=organization_id,
            service_id=service_id,
        )

        if service is None:
            return None

        service.status = status

        await self.session.flush()

        return service
