
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission


ORGANIZATION_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
PERMISSION_CODE = "EMPLOYEE_VIEW"

async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Role).where(
                Role.organization_id == ORGANIZATION_ID,
                Role.code == "AUTHORIZATION_TEST_ROLE",
            )
        )
        role = result.scalar_one_or_none()

        if role is None:
            raise RuntimeError("AUTHORIZATION_TEST_ROLE not found")

        result = await session.execute(
            select(Permission).where(
                Permission.code == PERMISSION_CODE,
                Permission.status == "ACTIVE",
            )
        )
        permission = result.scalar_one_or_none()

        if permission is None:
            raise RuntimeError("EMPLOYEE_VIEW is missing or inactive")

        result = await session.execute(
            select(RolePermission).where(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == permission.id,
            )
        )

        if result.scalar_one_or_none() is None:
            session.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=permission.id,
                )
            )
            await session.commit()
            print("Granted: EMPLOYEE_VIEW")
        else:
            print("Already granted: EMPLOYEE_VIEW")


if __name__ == "__main__":
    asyncio.run(main())
