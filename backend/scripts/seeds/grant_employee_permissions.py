
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission


ORGANIZATION_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")

EMPLOYEE_PERMISSIONS = [
    "EMPLOYEE_VIEW",
    "EMPLOYEE_CREATE",
    "EMPLOYEE_UPDATE",
    "EMPLOYEE_DELETE",
]


async def main():
    async with AsyncSessionLocal() as session:
        role_result = await session.execute(
            select(Role).where(
                Role.organization_id == ORGANIZATION_ID,
                Role.code == "AUTHORIZATION_TEST_ROLE",
            )
        )
        role = role_result.scalar_one_or_none()

        if role is None:
            raise RuntimeError(
                "AUTHORIZATION_TEST_ROLE not found. "
                "Check the role code in your seed script."
            )

        for code in EMPLOYEE_PERMISSIONS:
            permission_result = await session.execute(
                select(Permission).where(
                    Permission.code == code,
                    Permission.status == "ACTIVE",
                )
            )
            permission = permission_result.scalar_one_or_none()

            if permission is None:
                print(
                    f"SKIPPED: {code} is missing or inactive. "
                    "Check the permission seed data."
                )
                continue

            existing_result = await session.execute(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == permission.id,
                )
            )

            if existing_result.scalar_one_or_none() is None:
                session.add(
                    RolePermission(
                        role_id=role.id,
                        permission_id=permission.id,
                    )
                )
                print(f"Granted: {code}")
            else:
                print(f"Already granted: {code}")

        await session.commit()
        print("Employee permission assignments processed.")


if __name__ == "__main__":
    asyncio.run(main())
