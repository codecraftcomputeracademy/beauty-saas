"""Grant payroll permissions to one organization-owned custom role.

Run from backend after applying migrations and seeding permissions:
    python scripts/seeds/grant_employee_compensation_permissions.py \
      --organization-id <UUID> --role-code SALON_MANAGER
"""
import argparse
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission

PERMISSION_CODES = ("EMPLOYEE_COMPENSATION_VIEW", "EMPLOYEE_COMPENSATION_MANAGE")

async def grant(organization_id: UUID, role_code: str) -> None:
    async with AsyncSessionLocal() as session:
        role_result = await session.execute(select(Role).where(Role.organization_id == organization_id, Role.code == role_code.strip().upper(), Role.role_type == "CUSTOM", Role.status == "ACTIVE"))
        role = role_result.scalar_one_or_none()
        if role is None:
            raise SystemExit("Active organization-owned custom role not found; verify organization ID and role code.")
        for code in PERMISSION_CODES:
            result = await session.execute(select(Permission).where(Permission.code == code, Permission.status == "ACTIVE"))
            permission = result.scalar_one_or_none()
            if permission is None:
                raise SystemExit(f"Permission {code} not found. Run the employee-management migration first.")
            existing = await session.execute(select(RolePermission.role_id).where(RolePermission.role_id == role.id, RolePermission.permission_id == permission.id))
            if existing.scalar_one_or_none() is None:
                session.add(RolePermission(role_id=role.id, permission_id=permission.id))
                print(f"Granted {code} to {role.code}")
            else:
                print(f"Already granted {code} to {role.code}")
        await session.commit()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization-id", required=True)
    parser.add_argument("--role-code", required=True)
    args = parser.parse_args()
    asyncio.run(grant(UUID(args.organization_id), args.role_code))
