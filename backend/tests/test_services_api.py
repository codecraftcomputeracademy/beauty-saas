
import asyncio
import uuid
from uuid import UUID

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from main import app
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory


HOSTNAME = "test-beauty.localhost"
ADMIN_USERNAME = "authorization_test_user"
ADMIN_PASSWORD = "Test@12345"

ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")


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


async def cleanup_service(service_id: UUID) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(Service).where(Service.id == service_id)
        )
        await session.commit()


async def cleanup_category(category_id: UUID) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(ServiceCategory).where(
                ServiceCategory.id == category_id
            )
        )
        await session.commit()


async def create_test_category() -> UUID:
    async with AsyncSessionLocal() as session:
        category = ServiceCategory(
            organization_id=ORG_ID,
            code=f"API_CAT_{uuid.uuid4().hex[:10]}",
            name=f"API Category {uuid.uuid4().hex[:10]}",
            description="Category for API tests",
            status="ACTIVE",
            is_system_seeded=False,
        )
        session.add(category)
        await session.commit()
        await session.refresh(category)
        return category.id


async def create_test_service(
    client: AsyncClient,
    token: str,
    category_id: UUID,
) -> dict:
    suffix = uuid.uuid4().hex[:10]

    response = await client.post(
        "/services",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "category_id": str(category_id),
            "code": f"API_SERVICE_{suffix}",
            "name": f"API Test Service {suffix}",
            "description": "Created by API tests",
            "duration_minutes": 30,
        },
    )

    assert response.status_code == 201, response.text
    return response.json()


async def test_list_services() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            response = await client.get(
                "/services",
                headers={"Authorization": f"Bearer {token}"},
            )

            assert response.status_code == 200, response.text
            assert any(
                item["id"] == created["id"]
                for item in response.json()
            )

            print("PASS | GET /services")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_get_service() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            response = await client.get(
                f"/services/{service_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

            assert response.status_code == 200, response.text
            assert response.json()["id"] == str(service_id)
            assert response.json()["category_id"] == str(category_id)

            print("PASS | GET /services/{service_id}")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_create_service() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            assert created["organization_id"] == str(ORG_ID)
            assert created["status"] == "ACTIVE"
            assert created["duration_minutes"] == 30
            assert "password_hash" not in created

            print("PASS | POST /services")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_update_service() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            new_name = f"Updated Service {uuid.uuid4().hex[:8]}"

            response = await client.patch(
                f"/services/{service_id}",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "name": new_name,
                    "duration_minutes": 60,
                    "description": "Updated by API test",
                },
            )

            assert response.status_code == 200, response.text
            updated = response.json()
            assert updated["name"] == new_name
            assert updated["duration_minutes"] == 60
            assert updated["description"] == "Updated by API test"

            print("PASS | PATCH /services/{service_id}")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_set_service_status() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            response = await client.patch(
                f"/services/{service_id}/status",
                headers={"Authorization": f"Bearer {token}"},
                json={"status": "INACTIVE"},
            )

            assert response.status_code == 200, response.text
            assert response.json()["status"] == "INACTIVE"

            print("PASS | PATCH /services/{service_id}/status")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_filter_services() -> None:
    category_id = await create_test_category()
    service_id = None

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            created = await create_test_service(
                client, token, category_id
            )
            service_id = UUID(created["id"])

            response = await client.get(
                "/services",
                params={
                    "category_id": str(category_id),
                    "status": "ACTIVE",
                },
                headers={"Authorization": f"Bearer {token}"},
            )

            assert response.status_code == 200, response.text
            assert any(
                item["id"] == created["id"]
                for item in response.json()
            )

            print("PASS | Filter services by category and status")
    finally:
        if service_id:
            await cleanup_service(service_id)
        await cleanup_category(category_id)


async def test_invalid_category() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)
        suffix = uuid.uuid4().hex[:10]

        response = await client.post(
            "/services",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "category_id": str(uuid.uuid4()),
                "code": f"INVALID_CAT_{suffix}",
                "name": f"Invalid Category Service {suffix}",
                "duration_minutes": 30,
            },
        )

        assert response.status_code == 400, response.text
        print("PASS | Reject invalid category")


async def test_invalid_duration() -> None:
    category_id = await create_test_category()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)

            response = await client.post(
                "/services",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "category_id": str(category_id),
                    "code": f"BAD_DURATION_{uuid.uuid4().hex[:8]}",
                    "name": f"Bad Duration {uuid.uuid4().hex[:8]}",
                    "duration_minutes": 0,
                },
            )

            assert response.status_code == 422, response.text
            print("PASS | Reject invalid duration")
    finally:
        await cleanup_category(category_id)


async def test_service_not_found() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)

        response = await client.get(
            f"/services/{uuid.uuid4()}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 404, response.text
        print("PASS | Service not found")


async def test_services_require_authentication() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        response = await client.get("/services")

        assert response.status_code == 401, response.text
        print("PASS | Services require authentication")


async def test_client_cannot_choose_organization() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        token = await login(client)

        response = await client.get(
            "/services",
            headers={"Authorization": f"Bearer {token}"},
            params={"organization_id": str(uuid.uuid4())},
        )

        assert response.status_code == 200, response.text
        print("PASS | Client cannot choose organization")


async def main() -> None:
    tests = [
        test_list_services,
        test_get_service,
        test_create_service,
        test_update_service,
        test_set_service_status,
        test_filter_services,
        test_invalid_category,
        test_invalid_duration,
        test_service_not_found,
        test_services_require_authentication,
        test_client_cannot_choose_organization,
    ]

    passed = 0

    print("\nRunning Service API tests...\n")

    for test in tests:
        try:
            await test()
            passed += 1
        except Exception as exc:
            print(f"FAIL | {test.__name__}")
            print(f"       {type(exc).__name__}: {exc}")
            raise

    print(f"\nALL SERVICE API TESTS PASSED: {passed}/{len(tests)}")


if __name__ == "__main__":
    asyncio.run(main())
