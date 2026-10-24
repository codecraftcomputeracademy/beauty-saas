
import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from app.modules.organization.models.organization import Organization


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Organization.id, Organization.name, Organization.hostname)
            .order_by(Organization.name)
        )

        for organization_id, name, hostname in result.all():
            print(f"{name} | {hostname} | {organization_id}")


if __name__ == "__main__":
    asyncio.run(main())
