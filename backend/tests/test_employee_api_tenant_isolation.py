
import asyncio
from datetime import date, timedelta
from uuid import uuid4

# from fastapi.testclient import TestClient
import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.model_registry  # noqa: F401
from main import app

from app.core.security import hash_password
from app.database import AsyncSessionLocal, engine
from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.employee.models.employee import Employee
from app.modules.identity.models.user import User
from app.modules.organization.models.organization import Organization


# Existing Organization A in your development database.
ORGANIZATION_A_ID = "5d3602f7-042b-4422-a030-5360569b68e5"

# Use a unique temporary login for Organization B.
TEST_PASSWORD = "TenantIsolation@12345"
REQUIRED_PERMISSIONS = (
    "EMPLOYEE_VIEW",
    "EMPLOYEE_UPDATE",
    "EMPLOYEE_DELETE",
)


async def setup_test_data():
    """Create a temporary tenant and select an existing employee in tenant A."""
    suffix = uuid4().hex[:10]
    organization_b_id = None
    user_b_id = None
    role_b_id = None

    async with AsyncSessionLocal() as session:
        try:
            # Select an existing employee from Organization A.
            employee_result = await session.execute(
                select(Employee).where(
                    Employee.organization_id == ORGANIZATION_A_ID
                ).limit(1)
            )
            employee = employee_result.scalar_one_or_none()

            if employee is None:
                raise RuntimeError(
                    "No employee exists in Organization A. Create an employee "
                    "under test-beauty.localhost, then run this test again."
                )

            employee_snapshot = {
                "id": employee.id,
                "employee_code": employee.employee_code,
                "first_name": employee.first_name,
                "last_name": employee.last_name,
                "display_name": employee.display_name,
                "status": employee.status,
            }

            # Reuse existing shared permissions; never create or delete them.
            permission_result = await session.execute(
                select(Permission).where(
                    Permission.code.in_(REQUIRED_PERMISSIONS),
                    Permission.status == "ACTIVE",
                )
            )
            permissions = {
                permission.code: permission
                for permission in permission_result.scalars().all()
            }

            missing = set(REQUIRED_PERMISSIONS) - set(permissions)
            if missing:
                raise RuntimeError(
                    "Missing active permissions required by this test: "
                    + ", ".join(sorted(missing))
                    + ". Seed the employee permissions and retry."
                )

            organization_b = Organization(
                client_id=f"TENANTTEST{suffix.upper()}",
                name="Temporary Tenant Isolation Test",
                legal_name="Temporary Tenant Isolation Test",
                slug=f"tenant-test-{suffix}",
                code=f"TT{suffix.upper()}",
                hostname=f"test-beauty-b-{suffix}.localhost",
                status="ACTIVE",
                validity_until=date.today() + timedelta(days=30),
            )
            session.add(organization_b)
            await session.flush()
            organization_b_id = organization_b.id

            user_b = User(
                organization_id=organization_b.id,
                username=f"tenant_test_{suffix}",
                password_hash=hash_password(TEST_PASSWORD),
                status="ACTIVE",
            )
            session.add(user_b)
            await session.flush()
            user_b_id = user_b.id

            role_b = Role(
                organization_id=organization_b.id,
                code=f"TENANT_TEST_{suffix.upper()}",
                name=f"Tenant Isolation Test {suffix}",
                role_type="CUSTOM",
                status="ACTIVE",
            )
            session.add(role_b)
            await session.flush()
            role_b_id = role_b.id

            for permission in permissions.values():
                session.add(
                    RolePermission(
                        role_id=role_b.id,
                        permission_id=permission.id,
                    )
                )

            session.add(
                RoleAssignment(
                    organization_id=organization_b.id,
                    user_id=user_b.id,
                    role_id=role_b.id,
                    branch_id=None,
                    status="ACTIVE",
                )
            )

            await session.commit()

            return {
                "organization_id": organization_b_id,
                "user_id": user_b_id,
                "role_id": role_b_id,
                "hostname": organization_b.hostname,
                "username": user_b.username,
                "employee_snapshot": employee_snapshot,
            }

        except Exception:
            await session.rollback()
            raise


async def verify_employee_unchanged(snapshot):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Employee).where(
                Employee.id == snapshot["id"],
                Employee.organization_id == ORGANIZATION_A_ID,
            )
        )
        employee = result.scalar_one_or_none()

        assert employee is not None, (
            "The original employee was deleted or became inaccessible "
            "in Organization A."
        )

        for field in (
            "employee_code",
            "first_name",
            "last_name",
            "display_name",
            "status",
        ):
            assert getattr(employee, field) == snapshot[field], (
                f"Employee field {field!r} changed during the cross-tenant test."
            )


async def cleanup_test_data(data):
    """Delete only records created for the temporary tenant."""
    async with AsyncSessionLocal() as session:
        try:
            organization_id = data.get("organization_id")
            user_id = data.get("user_id")
            role_id = data.get("role_id")

            if organization_id and user_id:
                await session.execute(
                    delete(RoleAssignment).where(
                        RoleAssignment.organization_id == organization_id,
                        RoleAssignment.user_id == user_id,
                    )
                )

            if role_id:
                await session.execute(
                    delete(RolePermission).where(
                        RolePermission.role_id == role_id
                    )
                )
                await session.execute(
                    delete(Role).where(Role.id == role_id)
                )

            if user_id:
                await session.execute(
                    delete(User).where(User.id == user_id)
                )

            if organization_id:
                await session.execute(
                    delete(Organization).where(
                        Organization.id == organization_id
                    )
                )

            await session.commit()
        except Exception:
            await session.rollback()
            raise



async def run_http_tenant_isolation():
    data = await setup_test_data()
    snapshot = data["employee_snapshot"]
    employee_id = str(snapshot["id"])
    hostname = data["hostname"]

    headers = {"Host": hostname}

    try:
        # AsyncClient keeps HTTP requests and database work on one event loop.
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport,
            base_url=f"http://{hostname}",
        ) as client:
            login_response = await client.post(
                "/auth/login",
                headers=headers,
                json={
                    "hostname": hostname,
                    "username": data["username"],
                    "password": TEST_PASSWORD,
                },
            )

            assert login_response.status_code == 200, (
                "Temporary Organization B login failed: "
                f"{login_response.status_code} {login_response.text}"
            )

            access_token = login_response.json()["access_token"]
            auth_headers = {
                "Host": hostname,
                "Authorization": f"Bearer {access_token}",
            }

            # Organization B must not see Organization A's employee.
            response = await client.get(
                "/employees",
                headers=auth_headers,
            )
            assert response.status_code == 200, (
                f"Employee list failed: {response.status_code} "
                f"{response.text}"
            )
            assert employee_id not in response.text, (
                "Organization B's employee list exposed Organization A's employee."
            )
            print("PASS: employee list does not expose Organization A data")

            # Cross-tenant detail access must return 404.
            response = await client.get(
                f"/employees/{employee_id}",
                headers=auth_headers,
            )
            assert response.status_code == 404, (
                f"Expected GET 404, got {response.status_code}: {response.text}"
            )
            print("PASS: cross-tenant employee GET returns 404")

            # Cross-tenant updates must return 404.
            response = await client.patch(
                f"/employees/{employee_id}",
                headers=auth_headers,
                json={"display_name": "CROSS-TENANT-ATTEMPT"},
            )
            assert response.status_code == 404, (
                f"Expected PATCH 404, got {response.status_code}: {response.text}"
            )
            print("PASS: cross-tenant employee PATCH returns 404")

            # Cross-tenant deletion must return 404.
            response = await client.delete(
                f"/employees/{employee_id}",
                headers=auth_headers,
            )
            assert response.status_code == 404, (
                f"Expected DELETE 404, got {response.status_code}: {response.text}"
            )
            print("PASS: cross-tenant employee DELETE returns 404")

        await verify_employee_unchanged(snapshot)
        print("PASS: Organization A's employee remains unchanged")

    finally:
        try:
            await cleanup_test_data(data)
            print("PASS: temporary Organization B test records cleaned up")
        finally:
            await engine.dispose()


def test_http_tenant_isolation():
    asyncio.run(run_http_tenant_isolation())


if __name__ == "__main__":
    test_http_tenant_isolation()
    print("\nHTTP tenant-isolation test passed.")
