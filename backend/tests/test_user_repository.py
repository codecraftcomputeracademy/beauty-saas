import asyncio
from uuid import UUID

from app.database import AsyncSessionLocal, engine
import app.model_registry  # noqa: F401

from app.modules.identity.repositories.user_repository import UserRepository
from app.modules.organization.models.organization import Organization


ORGANIZATION_ID = UUID(
    "5d3602f7-042b-4422-a030-5360569b68e5"
)


async def test_get_by_username():
    async with AsyncSessionLocal() as session:
        organization = await session.get(
            Organization,
            ORGANIZATION_ID,
        )

        assert organization is not None

        repository = UserRepository(session)

        user = await repository.get_by_username(
            organization_id=organization.id,
            username="authorization_test_user",
        )

        assert user is not None
        assert user.username == "authorization_test_user"
        assert user.organization_id == organization.id

        print("PASS: correct organization + username")


async def test_get_by_username_with_whitespace():
    async with AsyncSessionLocal() as session:
        organization = await session.get(
            Organization,
            ORGANIZATION_ID,
        )

        assert organization is not None

        repository = UserRepository(session)

        user = await repository.get_by_username(
            organization_id=organization.id,
            username="  authorization_test_user  ",
        )

        assert user is not None
        assert user.username == "authorization_test_user"

        print("PASS: username whitespace normalization")


async def test_get_by_username_unknown_user():
    async with AsyncSessionLocal() as session:
        organization = await session.get(
            Organization,
            ORGANIZATION_ID,
        )

        assert organization is not None

        repository = UserRepository(session)

        user = await repository.get_by_username(
            organization_id=organization.id,
            username="does_not_exist",
        )

        assert user is None

        print("PASS: unknown username returns None")


async def test_get_by_username_wrong_organization():
    async with AsyncSessionLocal() as session:
        organization = await session.get(
            Organization,
            ORGANIZATION_ID,
        )

        assert organization is not None

        repository = UserRepository(session)

        wrong_organization_id = UUID(
            "00000000-0000-0000-0000-000000000001"
        )

        user = await repository.get_by_username(
            organization_id=wrong_organization_id,
            username="authorization_test_user",
        )

        assert user is None

        print("PASS: wrong organization returns None")


async def main():
    try:
        await test_get_by_username()
        await test_get_by_username_with_whitespace()
        await test_get_by_username_unknown_user()
        await test_get_by_username_wrong_organization()

        print("\nAll UserRepository tests passed.")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())