"""Idempotently grant configuration governance permissions to the protected
Organization Administrator role only. Run after seed_permissions.py.
"""
import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission


ROLE_CODE = "ORGANIZATION_MANAGE"
PERMISSION_CODES = (
    "CONFIGURATION_VIEW",
    "CONFIGURATION_MANAGE",
    "BRANCH_CONFIGURATION_VIEW",
    "BRANCH_CONFIGURATION_MANAGE",
    "CONFIGURATION_AUDIT_VIEW",
    "BRANCH_CONFIGURATION_AUDIT_VIEW",
)


async def main():
    async with AsyncSessionLocal() as session:
        roles = (await session.execute(
            select(Role).where(Role.code == ROLE_CODE, Role.status == "ACTIVE")
        )).scalars().all()
        if not roles:
            raise RuntimeError(
                f"No active {ROLE_CODE} role exists. No role permissions were changed."
            )

        permissions = (await session.execute(
            select(Permission).where(
                Permission.code.in_(PERMISSION_CODES), Permission.status == "ACTIVE"
            )
        )).scalars().all()
        by_code = {item.code: item for item in permissions}
        missing = [code for code in PERMISSION_CODES if code not in by_code]
        if missing:
            raise RuntimeError(
                "Missing active permissions: " + ", ".join(missing)
                + ". Run: python -m scripts.seeds.seed_permissions"
            )

        created = 0
        for role in roles:
            for code in PERMISSION_CODES:
                permission = by_code[code]
                existing = await session.get(RolePermission, (role.id, permission.id))
                if existing is None:
                    session.add(RolePermission(role_id=role.id, permission_id=permission.id))
                    created += 1
                    print(f"GRANTED: {role.code} ({role.organization_id or 'SYSTEM'}) -> {code}")
        await session.commit()
        print(f"\nActive protected roles found: {len(roles)}")
        print(f"Role-permission mappings created: {created}")
        print("Existing mappings were preserved; no other roles were modified.")


if __name__ == "__main__":
    asyncio.run(main())
