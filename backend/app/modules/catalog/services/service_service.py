from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.service_audience import ServiceAudience
from app.modules.organization.models.organization import Organization
from app.modules.organization.models.branch import Branch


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
        branch_id: UUID | None = None,
        service_audience_id: UUID | None = None,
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

        if branch_id is not None:
            branch_result = await self.session.execute(
                select(Branch.id).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                    Branch.status == "ACTIVE",
                )
            )
            if branch_result.scalar_one_or_none() is None:
                raise ValueError("Branch not found in this organization")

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

        audience = await self._resolve_audience(organization_id, service_audience_id)

        existing_code = await self.session.execute(
            select(Service.id).where(
                Service.organization_id == organization_id,
                Service.code == code,
                Service.branch_id.is_(None) if branch_id is None else Service.branch_id == branch_id,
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
                Service.branch_id.is_(None) if branch_id is None else Service.branch_id == branch_id,
            )
        )

        if existing_name.scalar_one_or_none() is not None:
            raise ValueError(
                "Service name already exists in this organization"
            )

        service = Service(
            organization_id=organization_id,
            branch_id=branch_id,
            category_id=category_id,
            service_audience_id=audience.id,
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

    async def _resolve_audience(self, organization_id: UUID, audience_id: UUID | None) -> ServiceAudience:
        query = select(ServiceAudience).where(
            ServiceAudience.organization_id == organization_id,
            ServiceAudience.status == "ACTIVE",
        )
        if audience_id is None:
            query = query.where(ServiceAudience.code == "UNISEX")
        else:
            query = query.where(ServiceAudience.id == audience_id)
        audience = (await self.session.execute(query)).scalar_one_or_none()
        if audience is None:
            if audience_id is None:
                raise ValueError("The Unisex service audience is not configured for this organization")
            raise ValueError("Choose an active service audience in this organization")
        return audience

    async def list_services(
        self,
        organization_id: UUID,
        category_id: UUID | None = None,
        status: str | None = None,
        branch_id: UUID | None = None,
    ) -> list[Service]:
        query = select(Service).where(
            Service.organization_id == organization_id,
        )
        if branch_id is None:
            query = query.where(Service.branch_id.is_(None))
        else:
            branch_result = await self.session.execute(select(Branch.id).where(Branch.id == branch_id, Branch.organization_id == organization_id))
            if branch_result.scalar_one_or_none() is None:
                raise ValueError("Branch not found in this organization")
            query = query.where(or_(Service.branch_id.is_(None), Service.branch_id == branch_id))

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
        service_audience_id: UUID | None = None,
    ) -> Service | None:
        service = await self.get_service(
            organization_id=organization_id,
            service_id=service_id,
        )

        if service is None:
            return None

        if service_audience_id is not None:
            audience = await self._resolve_audience(organization_id, service_audience_id)
            service.service_audience_id = audience.id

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
                    Service.branch_id.is_(None) if service.branch_id is None else Service.branch_id == service.branch_id,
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
                    Service.branch_id.is_(None) if service.branch_id is None else Service.branch_id == service.branch_id,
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
