import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from app.modules.organization.models.organization import Organization


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                Organization.id,
                Organization.name,
                Organization.slug,
                Organization.code,
            ).order_by(Organization.created_at)
        )

        organizations = result.all()

        print(f"\nOrganizations found: {len(organizations)}\n")

        for organization in organizations:
            print(
                f"ID: {organization.id}\n"
                f"Name: {organization.name}\n"
                f"Slug: {organization.slug}\n"
                f"Code: {organization.code}\n"
                f"{'-' * 50}"
            )


if __name__ == "__main__":
    asyncio.run(main())