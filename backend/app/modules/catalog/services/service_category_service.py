from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.organization.models.organization import Organization


class ServiceCategoryService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_category(
        self,
        organization_id: UUID,
        code: str,
        name: str,
        description: str | None = None,
        parent_category_id: UUID | None = None,
    ) -> ServiceCategory:
        code = code.strip()
        name = name.strip()

        if not code:
            raise ValueError("Category code is required")

        if not name:
            raise ValueError("Category name is required")

        # Verify organization exists.
        organization_result = await self.session.execute(
            select(Organization.id).where(
                Organization.id == organization_id,
            )
        )

        if organization_result.scalar_one_or_none() is None:
            raise ValueError("Organization not found")

        # Code must be unique within the organization.
        existing_code_result = await self.session.execute(
            select(ServiceCategory.id).where(
                ServiceCategory.organization_id == organization_id,
                ServiceCategory.code == code,
            )
        )

        if existing_code_result.scalar_one_or_none() is not None:
            raise ValueError(
                "Category code already exists in this organization"
            )

        # Name must be unique within the organization.
        existing_name_result = await self.session.execute(
            select(ServiceCategory.id).where(
                ServiceCategory.organization_id == organization_id,
                ServiceCategory.name == name,
            )
        )

        if existing_name_result.scalar_one_or_none() is not None:
            raise ValueError(
                "Category name already exists in this organization"
            )

        # Parent category must belong to the same organization.
        if parent_category_id is not None:
            parent_result = await self.session.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.id == parent_category_id,
                    ServiceCategory.organization_id == organization_id,
                )
            )

            if parent_result.scalar_one_or_none() is None:
                raise ValueError(
                    "Parent category not found in this organization"
                )

        category = ServiceCategory(
            organization_id=organization_id,
            code=code,
            name=name,
            description=description,
            parent_category_id=parent_category_id,
            is_system_seeded=False,
            status="ACTIVE",
        )

        self.session.add(category)

        await self.session.flush()

        return category

    async def get_category(
        self,
        organization_id: UUID,
        category_id: UUID,
    ) -> ServiceCategory | None:
        result = await self.session.execute(
            select(ServiceCategory).where(
                ServiceCategory.id == category_id,
                ServiceCategory.organization_id == organization_id,
            )
        )

        return result.scalar_one_or_none()

    async def list_categories(
        self,
        organization_id: UUID,
    ) -> list[ServiceCategory]:
        result = await self.session.execute(
            select(ServiceCategory)
            .where(
                ServiceCategory.organization_id == organization_id,
            )
            .order_by(
                ServiceCategory.parent_category_id,
                ServiceCategory.name,
            )
        )

        return list(result.scalars().all())

    async def update_category(
        self,
        organization_id: UUID,
        category_id: UUID,
        code: str | None = None,
        name: str | None = None,
        description: str | None = None,
        parent_category_id: UUID | None = None,
    ) -> ServiceCategory | None:
        category = await self.get_category(
            organization_id=organization_id,
            category_id=category_id,
        )

        if category is None:
            return None

        if code is not None:
            code = code.strip()

            if not code:
                raise ValueError("Category code is required")

            existing_code_result = await self.session.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.organization_id == organization_id,
                    ServiceCategory.code == code,
                    ServiceCategory.id != category_id,
                )
            )

            if existing_code_result.scalar_one_or_none() is not None:
                raise ValueError(
                    "Category code already exists in this organization"
                )

            category.code = code

        if name is not None:
            name = name.strip()

            if not name:
                raise ValueError("Category name is required")

            existing_name_result = await self.session.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.organization_id == organization_id,
                    ServiceCategory.name == name,
                    ServiceCategory.id != category_id,
                )
            )

            if existing_name_result.scalar_one_or_none() is not None:
                raise ValueError(
                    "Category name already exists in this organization"
                )

            category.name = name

        if description is not None:
            category.description = description

        if parent_category_id is not None:
            if parent_category_id == category_id:
                raise ValueError(
                    "A category cannot be its own parent"
                )

            parent_result = await self.session.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.id == parent_category_id,
                    ServiceCategory.organization_id == organization_id,
                )
            )

            if parent_result.scalar_one_or_none() is None:
                raise ValueError(
                    "Parent category not found in this organization"
                )

            category.parent_category_id = parent_category_id

        await self.session.flush()

        return category

    async def set_category_status(
        self,
        organization_id: UUID,
        category_id: UUID,
        status: str,
    ) -> ServiceCategory | None:
        allowed_statuses = {
            "ACTIVE",
            "INACTIVE",
        }

        status = status.upper().strip()

        if status not in allowed_statuses:
            raise ValueError(
                f"Invalid category status: {status}"
            )

        category = await self.get_category(
            organization_id=organization_id,
            category_id=category_id,
        )

        if category is None:
            return None

        category.status = status

        await self.session.flush()

        return category