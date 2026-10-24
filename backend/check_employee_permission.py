
import asyncio
from sqlalchemy import select

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal
from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.authorization.models.role_assignment import RoleAssignment

ORG_ID = "5d3602f7-042b-4422-a030-5360569b68e5"
USER_ID = "30aaaffe-58ca-4bc7-9420-453c29c19992"

async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                Role.code,
                Role.name,
                Role.status,
                RoleAssignment.status,
                RoleAssignment.branch_id,
            )
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .join(RoleAssignment, RoleAssignment.role_id == Role.id)
            .where(
                RoleAssignment.organization_id == ORG_ID,
                RoleAssignment.user_id == USER_ID,
                Permission.code == "EMPLOYEE_UPDATE",
            )
        )

        rows = result.all()
        if not rows:
            print("No matching role-permission assignment found.")
        else:
            for row in rows:
                print(row)

asyncio.run(main())
