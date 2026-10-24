
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401
from main import app

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.service_price import ServicePrice


HOSTNAME = "test-beauty.localhost"
ADMIN_USERNAME = "authorization_test_user"
ADMIN_PASSWORD = "Test@12345"

ORGANIZATION_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")


async def login(client: AsyncClient) -> str:
    response = await client.post(
        "/auth/login",
        json={
            "hostname": HOSTNAME,
            "username": ADMIN_USERNAME,
            "password": ADMIN_PASSWORD,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def create_test_service() -> tuple[UUID, UUID]:
    suffix = uuid.uuid4().hex[:12]

    async with AsyncSessionLocal() as session:
        category = ServiceCategory(
            organization_id=ORGANIZATION_ID,
            code=f"PRICE_TEST_CAT_{suffix}",
            name=f"Pricing Test Category {suffix}",
            description="Temporary API test category",
            status="ACTIVE",
            is_system_seeded=False,
        )
        session.add(category)
        await session.flush()

        service = Service(
            organization_id=ORGANIZATION_ID,
            category_id=category.id,
            code=f"PRICE_TEST_SVC_{suffix}",
            name=f"Pricing Test Service {suffix}",
            description="Temporary API test service",
            duration_minutes=60,
            status="ACTIVE",
        )
        session.add(service)
        await session.commit()

        return category.id, service.id


async def cleanup_test_data(
    category_id: UUID,
    service_id: UUID,
) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            delete(ServicePrice).where(
                ServicePrice.organization_id == ORGANIZATION_ID,
                ServicePrice.service_id == service_id,
            )
        )
        await session.execute(
            delete(Service).where(
                Service.organization_id == ORGANIZATION_ID,
                Service.id == service_id,
            )
        )
        await session.execute(
            delete(ServiceCategory).where(
                ServiceCategory.organization_id == ORGANIZATION_ID,
                ServiceCategory.id == category_id,
            )
        )
        await session.commit()


async def test_default_price_and_history() -> None:
    category_id, service_id = await create_test_service()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            headers = {"Authorization": f"Bearer {token}"}

            create_response = await client.post(
                "/service-prices",
                headers=headers,
                json={
                    "service_id": str(service_id),
                    "price": "750.00",
                },
            )
            assert create_response.status_code == 201, create_response.text
            created = create_response.json()
            assert created["price"] == "750.00"
            assert created["branch_id"] is None

            price_response = await client.get(
                f"/services/{service_id}/price",
                headers=headers,
            )
            assert price_response.status_code == 200, price_response.text
            assert price_response.json()["price"] == "750.00"

            history_response = await client.get(
                f"/services/{service_id}/price-history",
                headers=headers,
            )
            assert history_response.status_code == 200, history_response.text
            history = history_response.json()
            assert any(item["id"] == created["id"] for item in history)

            print("PASS | Default service price and history")
    finally:
        await cleanup_test_data(category_id, service_id)


async def test_branch_override_and_default_fallback() -> None:
    category_id, service_id = await create_test_service()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            headers = {"Authorization": f"Bearer {token}"}

            default_response = await client.post(
                "/service-prices",
                headers=headers,
                json={
                    "service_id": str(service_id),
                    "price": "750.00",
                },
            )
            assert default_response.status_code == 201, default_response.text

            branch_response = await client.post(
                "/service-prices",
                headers=headers,
                json={
                    "service_id": str(service_id),
                    "branch_id": str(BRANCH_ID),
                    "price": "900.00",
                },
            )
            assert branch_response.status_code == 201, branch_response.text

            override = await client.get(
                f"/services/{service_id}/price",
                headers=headers,
                params={"branch_id": str(BRANCH_ID)},
            )
            assert override.status_code == 200, override.text
            assert override.json()["price"] == "900.00"

            # A branch without its own override should use the default.
            fallback = await client.get(
                f"/services/{service_id}/price",
                headers=headers,
            )
            assert fallback.status_code == 200, fallback.text
            assert fallback.json()["price"] == "750.00"

            print("PASS | Branch override and default fallback")
    finally:
        await cleanup_test_data(category_id, service_id)


async def test_end_price_period() -> None:
    category_id, service_id = await create_test_service()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=f"http://{HOSTNAME}",
        ) as client:
            token = await login(client)
            headers = {"Authorization": f"Bearer {token}"}

            create_response = await client.post(
                "/service-prices",
                headers=headers,
                json={
                    "service_id": str(service_id),
                    "price": "650.00",
                },
            )
            assert create_response.status_code == 201, create_response.text
            price = create_response.json()

            # Ensure the end time is after the price start time.
            end_time = datetime.now(timezone.utc) + timedelta(minutes=5)

            end_response = await client.patch(
                f"/service-prices/{price['id']}/end",
                headers=headers,
                json={"effective_until": end_time.isoformat()},
            )
            assert end_response.status_code == 200, end_response.text
            assert end_response.json()["effective_until"] is not None

            print("PASS | End service price period")
    finally:
        await cleanup_test_data(category_id, service_id)


async def test_pricing_requires_authentication() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{HOSTNAME}",
    ) as client:
        response = await client.get(
            "/services/e294a421-f94c-4d9f-8ef1-b5996ff18702/price"
        )
        assert response.status_code == 401, response.text
        print("PASS | Pricing API requires authentication")


async def main() -> None:
    tests = [
        test_default_price_and_history,
        test_branch_override_and_default_fallback,
        test_end_price_period,
        test_pricing_requires_authentication,
    ]

    print("\nRunning Service Pricing API tests...\n")

    for test in tests:
        try:
            await test()
        except Exception as exc:
            print(f"FAIL | {test.__name__}")
            print(f"       {type(exc).__name__}: {exc}")
            raise

    print("\nAll Service Pricing API tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
