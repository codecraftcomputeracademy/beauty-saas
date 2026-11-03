"""Idempotently create one organisation admin and two branch admins for development.

Required environment: TEST_ORGANIZATION_ID, TEST_BRANCH_1_ID, TEST_BRANCH_2_ID,
TEST_ORG_ADMIN_PASSWORD, TEST_BRANCH_1_ADMIN_PASSWORD, TEST_BRANCH_2_ADMIN_PASSWORD.
Optional usernames/email/role codes are configurable below via environment.
Run: python -m scripts.seeds.seed_organization_test_users
"""
import asyncio, os
from uuid import UUID
from sqlalchemy import select
from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from app.modules.organization.models.organization import Organization
from app.modules.organization.models.branch import Branch
from app.modules.identity.models.user import User
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.core.security import hash_password

async def main():
    required = ["TEST_ORGANIZATION_ID", "TEST_BRANCH_1_ID", "TEST_BRANCH_2_ID", "TEST_ORG_ADMIN_PASSWORD", "TEST_BRANCH_1_ADMIN_PASSWORD", "TEST_BRANCH_2_ADMIN_PASSWORD"]
    missing = [k for k in required if not os.getenv(k)]
    if missing: raise SystemExit("Missing environment variables: " + ", ".join(missing))
    org_id, b1_id, b2_id = (UUID(os.environ[k]) for k in required[:3])
    users_cfg = [
        ("TEST_ORG_ADMIN_USERNAME", "org.admin", "TEST_ORG_ADMIN_PASSWORD", "org.admin@test.local", "ORGANIZATION_MANAGE", None),
        ("TEST_BRANCH_1_ADMIN_USERNAME", "branch1.admin", "TEST_BRANCH_1_ADMIN_PASSWORD", "branch1.admin@test.local", os.getenv("TEST_BRANCH_ADMIN_ROLE_CODE", "BRANCH_ADMIN"), b1_id),
        ("TEST_BRANCH_2_ADMIN_USERNAME", "branch2.admin", "TEST_BRANCH_2_ADMIN_PASSWORD", "branch2.admin@test.local", os.getenv("TEST_BRANCH_ADMIN_ROLE_CODE", "BRANCH_ADMIN"), b2_id),
    ]
    async with AsyncSessionLocal() as s:
        org = await s.get(Organization, org_id)
        if not org: raise SystemExit("TEST_ORGANIZATION_ID does not exist")
        for bid in (b1_id, b2_id):
            branch = (await s.execute(select(Branch).where(Branch.id == bid, Branch.organization_id == org_id))).scalar_one_or_none()
            if not branch: raise SystemExit(f"Branch {bid} does not belong to the configured organisation")
        for username_env, default_username, password_env, default_email, role_code, branch_id in users_cfg:
            username = os.getenv(username_env, default_username)
            user = (await s.execute(select(User).where(User.organization_id == org_id, User.username == username))).scalar_one_or_none()
            if user is None:
                user = User(organization_id=org_id, username=username, password_hash=hash_password(os.environ[password_env]), email=os.getenv(username_env.replace("USERNAME", "EMAIL"), default_email), display_name=username.replace(".", " ").title(), status="ACTIVE")
                s.add(user); await s.flush()
            role = (await s.execute(select(Role).where(Role.code == role_code, Role.status == "ACTIVE", (Role.organization_id == org_id) | (Role.organization_id.is_(None))))).scalars().first()
            if role is None: raise SystemExit(f"Active role code {role_code!r} not found for organisation")
            assignment = (await s.execute(select(RoleAssignment).where(RoleAssignment.organization_id == org_id, RoleAssignment.user_id == user.id, RoleAssignment.role_id == role.id, RoleAssignment.branch_id == branch_id, RoleAssignment.status == "ACTIVE"))).scalar_one_or_none()
            if assignment is None:
                s.add(RoleAssignment(organization_id=org_id, user_id=user.id, role_id=role.id, branch_id=branch_id, status="ACTIVE"))
            if branch_id is None and org.administrator_user_id is None: org.administrator_user_id = user.id
            print(f"Prepared {username} ({role_code})" + (f" for branch {branch_id}" if branch_id else " at organisation scope"))
        await s.commit()
    print("Organisation test users seeded. Passwords were not printed.")

if __name__ == "__main__": asyncio.run(main())
