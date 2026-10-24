import asyncio
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from main import app

from app.core.security import hash_password
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.identity.models.user import User


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
ACTOR_USER_ID = UUID("30aaaffe-58ca-4bc7-9420-453c29c19992")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")

HOSTNAME = "test-beauty.localhost"

LOGIN_USERNAME = "authorization_test_user"
LOGIN_PASSWORD = "Test@12345"


async def get_access_token(client: AsyncClient) -> str:
    response = await client.post(
        "/auth/login",
        json={
            "hostname": HOSTNAME,
            "username": LOGIN_USERNAME,
            "password": LOGIN_PASSWORD,
        },
    )

    assert response.status_code == 200, response.text

    return response.json()["access_token"]


async def create_test_user(session, username: str) -> User:
    user = User(
        organization_id=ORG_ID,
        username=username,
        password_hash=hash_password("Test@12345"),
        status="ACTIVE",
    )

    session.add(user)
    await session.flush()

    return user


async def create_custom_role(
    session,
    code: str,
    name: str,
) -> Role:
    role = Role(
        organization_id=ORG_ID,
        code=code,
        name=name,
        role_type="CUSTOM",
        status="ACTIVE",
    )

    session.add(role)
    await session.flush()

    return role


async def test_assign_organization_role_api():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.target.{uuid4().hex[:8]}",
        )

        role = await create_custom_role(
            session,
            f"API_ASSIGN_ROLE_{uuid4().hex[:8]}",
            f"API Assign Role {uuid4().hex[:8]}",
        )

        await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json={
                    "target_user_id": str(target_user.id),
                    "role_id": str(role.id),
                },
            )

            assert response.status_code == 201, response.text

            data = response.json()

            assert data["organization_id"] == str(ORG_ID)
            assert data["user_id"] == str(target_user.id)
            assert data["role_id"] == str(role.id)
            assert data["branch_id"] is None
            assert data["status"] == "ACTIVE"

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(role)

        await session.commit()

    print("PASS: Organization-wide role assignment API")


async def test_assign_branch_role_api():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.branch.target.{uuid4().hex[:8]}",
        )

        role = await create_custom_role(
            session,
            f"API_BRANCH_ROLE_{uuid4().hex[:8]}",
            f"API Branch Role {uuid4().hex[:8]}",
        )

        await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json={
                    "target_user_id": str(target_user.id),
                    "role_id": str(role.id),
                    "branch_id": str(BRANCH_ID),
                },
            )

            assert response.status_code == 201, response.text

            data = response.json()

            assert data["organization_id"] == str(ORG_ID)
            assert data["user_id"] == str(target_user.id)
            assert data["role_id"] == str(role.id)
            assert data["branch_id"] == str(BRANCH_ID)
            assert data["status"] == "ACTIVE"

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(role)

        await session.commit()

    print("PASS: Branch-specific role assignment API")


async def test_role_assignment_api_requires_authentication():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Host": HOSTNAME},
    ) as client:
        response = await client.post(
            "/role-assignments",
            json={
                "target_user_id": str(ACTOR_USER_ID),
                "role_id": str(uuid4()),
            },
        )

        assert response.status_code == 401

    print("PASS: Role assignment API requires authentication")


async def test_client_cannot_supply_organization_id():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.org.target.{uuid4().hex[:8]}",
        )

        role = await create_custom_role(
            session,
            f"API_ORG_ID_ROLE_{uuid4().hex[:8]}",
            f"API Org ID Role {uuid4().hex[:8]}",
        )

        await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            fake_organization_id = "11111111-1111-1111-1111-111111111111"

            response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json={
                    "organization_id": fake_organization_id,
                    "target_user_id": str(target_user.id),
                    "role_id": str(role.id),
                },
            )

            assert response.status_code == 201, response.text

            data = response.json()

            assert data["organization_id"] == str(ORG_ID)
            assert data["organization_id"] != fake_organization_id

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(role)

        await session.commit()

    print("PASS: Client cannot choose organization")


async def test_duplicate_role_assignment_api_rejected():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.duplicate.{uuid4().hex[:8]}",
        )

        role = await create_custom_role(
            session,
            f"API_DUPLICATE_ROLE_{uuid4().hex[:8]}",
            f"API Duplicate Role {uuid4().hex[:8]}",
        )

        await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            payload = {
                "target_user_id": str(target_user.id),
                "role_id": str(role.id),
            }

            first_response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json=payload,
            )

            assert first_response.status_code == 201, first_response.text

            second_response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json=payload,
            )

            assert second_response.status_code == 400
            assert (
                second_response.json()["detail"]
                == "Role is already assigned to this user"
            )

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(role)

        await session.commit()

    print("PASS: Duplicate role assignment rejected")


async def test_system_role_assignment_api_rejected():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.system.{uuid4().hex[:8]}",
        )

        system_role = Role(
            organization_id=None,
            code=f"API_SYSTEM_ROLE_{uuid4().hex[:8]}",
            name=f"API System Role {uuid4().hex[:8]}",
            role_type="SYSTEM",
            status="ACTIVE",
        )

        session.add(system_role)
        await session.flush()

        await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json={
                    "target_user_id": str(target_user.id),
                    "role_id": str(system_role.id),
                },
            )

            assert response.status_code == 400

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(system_role)

        await session.commit()

    print("PASS: System role assignment rejected")


async def test_invalid_branch_assignment_api_rejected():
    async with AsyncSessionLocal() as session:
        target_user = await create_test_user(
            session,
            f"api.assign.invalid.branch.{uuid4().hex[:8]}",
        )

        role = await create_custom_role(
            session,
            f"API_INVALID_BRANCH_ROLE_{uuid4().hex[:8]}",
            f"API Invalid Branch Role {uuid4().hex[:8]}",
        )

        await session.commit()

        invalid_branch_id = UUID(
            "11111111-1111-1111-1111-111111111111"
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Host": HOSTNAME},
        ) as client:
            token = await get_access_token(client)

            response = await client.post(
                "/role-assignments",
                headers={
                    "Authorization": f"Bearer {token}",
                },
                json={
                    "target_user_id": str(target_user.id),
                    "role_id": str(role.id),
                    "branch_id": str(invalid_branch_id),
                },
            )

            assert response.status_code == 400

        await session.execute(
            delete(RoleAssignment).where(
                RoleAssignment.user_id == target_user.id
            )
        )

        await session.delete(target_user)
        await session.delete(role)

        await session.commit()

    print("PASS: Invalid branch assignment rejected")


async def main():
    await test_assign_organization_role_api()
    await test_assign_branch_role_api()
    await test_role_assignment_api_requires_authentication()
    await test_client_cannot_supply_organization_id()
    await test_duplicate_role_assignment_api_rejected()
    await test_system_role_assignment_api_rejected()
    await test_invalid_branch_assignment_api_rejected()

    print()
    print("ALL ROLE ASSIGNMENT API TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())