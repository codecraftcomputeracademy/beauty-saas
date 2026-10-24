import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.organization.models.organization import Organization
from app.modules.identity.models.user import User


async def main():
    async with AsyncSessionLocal() as session:
        organizations = await session.execute(
            select(
                Organization.id,
                Organization.name,
                Organization.administrator_user_id,
            ).order_by(Organization.created_at)
        )

        print("\nORGANIZATIONS")
        print("-" * 80)

        for organization_id, name, administrator_user_id in organizations:
            print(
                f"ID: {organization_id}\n"
                f"Name: {name}\n"
                f"Administrator: {administrator_user_id}\n"
            )

        users = await session.execute(
            select(
                User.id,
                User.organization_id,
                User.username,
                User.status,
            ).order_by(User.created_at)
        )

        print("\nUSERS")
        print("-" * 80)

        for user_id, organization_id, username, status in users:
            print(
                f"ID: {user_id}\n"
                f"Organization: {organization_id}\n"
                f"Username: {username}\n"
                f"Status: {status}\n"
            )


if __name__ == "__main__":
    asyncio.run(main())