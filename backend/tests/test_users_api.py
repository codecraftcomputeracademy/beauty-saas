import asyncio
import uuid
from uuid import UUID

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from main import app
from app.modules.identity.models.user import User


HOSTNAME = "test-beauty.localhost"
ADMIN_USERNAME = "authorization_test_user"
ADMIN_PASSWORD = "Test@12345"

INVALID_ORG_ID = "00000000-0000-0000-0000-000000000001"


async def login(
    client: AsyncClient,
    username: str = ADMIN_USERNAME,
    password: str = ADMIN_PASSWORD,
) -> str:
    response = await client.post(
        "/auth/login",
        json={
            "hostname": HOSTNAME,
            "username": username,
            "password": password,
        },
    )

    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def cleanup_user(user_id: str | UUID) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(User).where(User.id == UUID(str(user_id)))
        )
        await session.commit()


async def create_test_user(
    client: AsyncClient,
    token: str,
) -> dict:
    username = f"api_test_{uuid.uuid4().hex[:12]}"

    response = await client.post(
        "/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": username,
            "password": "Test@12345",
            "email": f"{username}@test.local",
            "first_name": "API",
            "last_name": "Test",
            "display_name": "API Test User",
        },
    )

    assert response.status_code == 201, response.text
    return response.json()


async def test_list_users() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)

        response = await client.get(
            "/users",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()
        assert isinstance(data, list)
        assert any(
            user["username"] == ADMIN_USERNAME
            for user in data
        )

        print("PASS | GET /users")


async def test_get_user() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)

        users_response = await client.get(
            "/users",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert users_response.status_code == 200, users_response.text

        admin_user = next(
            user
            for user in users_response.json()
            if user["username"] == ADMIN_USERNAME
        )

        response = await client.get(
            f"/users/{admin_user['id']}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()
        assert data["id"] == admin_user["id"]
        assert data["username"] == ADMIN_USERNAME

        print("PASS | GET /users/{user_id}")


async def test_create_user() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)
        user = await create_test_user(client, token)

        try:
            assert user["username"].startswith("api_test_")
            assert user["email"].endswith("@test.local")
            assert user["status"] == "ACTIVE"
            assert "password_hash" not in user
            assert "organization_id" in user

            print("PASS | POST /users")
        finally:
            await cleanup_user(user["id"])


async def test_update_user() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)
        user = await create_test_user(client, token)

        try:
            response = await client.patch(
                f"/users/{user['id']}",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "first_name": "Updated",
                    "last_name": "User",
                    "display_name": "Updated API User",
                },
            )

            assert response.status_code == 200, response.text

            updated = response.json()
            assert updated["first_name"] == "Updated"
            assert updated["last_name"] == "User"
            assert updated["display_name"] == "Updated API User"

            print("PASS | PATCH /users/{user_id}")
        finally:
            await cleanup_user(user["id"])


async def test_set_user_status() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)
        user = await create_test_user(client, token)

        try:
            response = await client.patch(
                f"/users/{user['id']}/status",
                headers={"Authorization": f"Bearer {token}"},
                json={"status": "INACTIVE"},
            )

            assert response.status_code == 200, response.text
            assert response.json()["status"] == "INACTIVE"

            print("PASS | PATCH /users/{user_id}/status")
        finally:
            await cleanup_user(user["id"])


async def test_change_my_password() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        admin_token = await login(client)
        user = await create_test_user(client, admin_token)

        try:
            user_token = await login(
                client,
                user["username"],
                "Test@12345",
            )

            response = await client.patch(
                "/users/me/password",
                headers={"Authorization": f"Bearer {user_token}"},
                json={
                    "current_password": "Test@12345",
                    "new_password": "NewTest@12345",
                },
            )

            assert response.status_code == 200, response.text

            new_token = await login(
                client,
                user["username"],
                "NewTest@12345",
            )
            assert new_token

            print("PASS | PATCH /users/me/password")
        finally:
            await cleanup_user(user["id"])


async def test_users_require_authentication() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        response = await client.get("/users")

        assert response.status_code == 401, response.text

        print("PASS | User API requires authentication")


async def test_client_cannot_choose_organization() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)
        user = await create_test_user(client, token)

        try:
            response = await client.get(
                f"/users/{user['id']}",
                headers={"Authorization": f"Bearer {token}"},
                params={"organization_id": INVALID_ORG_ID},
            )

            assert response.status_code == 200, response.text

            data = response.json()
            assert data["organization_id"] != INVALID_ORG_ID

            print("PASS | Client cannot choose organization")
        finally:
            await cleanup_user(user["id"])


async def main() -> None:
    tests = [
        test_list_users,
        test_get_user,
        test_create_user,
        test_update_user,
        test_set_user_status,
        test_change_my_password,
        test_users_require_authentication,
        test_client_cannot_choose_organization,
    ]

    passed = 0

    print("\nRunning User Management API tests...\n")

    for test in tests:
        try:
            await test()
            passed += 1
        except Exception as exc:
            print(f"FAIL | {test.__name__}")
            print(f"       {type(exc).__name__}: {exc}")
            raise

    print(f"\nAll {passed} User Management API tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
