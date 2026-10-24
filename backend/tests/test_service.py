
import asyncio
from uuid import UUID, uuid4

from sqlalchemy import delete

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.services.service_service import ServiceService


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
TEST_SUFFIX = uuid4().hex[:8]


async def create_test_category(session):
    category = ServiceCategory(
        organization_id=ORG_ID,
        code=f"TEST_CATEGORY_{uuid4().hex[:8]}",
        name=f"Test Category {uuid4().hex[:8]}",
        description="Category created for service tests",
        status="ACTIVE",
        is_system_seeded=False,
    )
    session.add(category)
    await session.flush()
    return category


async def create_test_service(
    service: ServiceService,
    session,
    category_id: UUID,
    code: str | None = None,
    name: str | None = None,
    duration_minutes: int = 30,
):
    suffix = uuid4().hex[:8]

    return await service.create_service(
        organization_id=ORG_ID,
        category_id=category_id,
        code=code or f"TEST_SERVICE_{suffix}",
        name=name or f"Test Service {suffix}",
        duration_minutes=duration_minutes,
        description="Service created for testing",
    )


async def test_create_service():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)

            result = await service.create_service(
                organization_id=ORG_ID,
                category_id=category.id,
                code=f"TEST_HAIR_{TEST_SUFFIX}",
                name=f"Test Hair Service {TEST_SUFFIX}",
                duration_minutes=45,
                description="Haircut service",
            )

            assert result.id is not None
            assert result.organization_id == ORG_ID
            assert result.category_id == category.id
            assert result.code == f"TEST_HAIR_{TEST_SUFFIX}"
            assert result.name == f"Test Hair Service {TEST_SUFFIX}"
            assert result.duration_minutes == 45
            assert result.description == "Haircut service"
            assert result.status == "ACTIVE"

            print("PASS: create service")
        finally:
            await session.rollback()


async def test_get_service():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            created = await create_test_service(
                service, session, category.id
            )

            result = await service.get_service(
                organization_id=ORG_ID,
                service_id=created.id,
            )

            assert result is not None
            assert result.id == created.id
            assert result.name == created.name

            print("PASS: get service")
        finally:
            await session.rollback()


async def test_get_service_wrong_organization():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            created = await create_test_service(
                service, session, category.id
            )

            result = await service.get_service(
                organization_id=uuid4(),
                service_id=created.id,
            )

            assert result is None

            print("PASS: organization isolation on get")
        finally:
            await session.rollback()


async def test_list_services():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)

            first = await create_test_service(
                service, session, category.id
            )
            second = await create_test_service(
                service, session, category.id
            )

            results = await service.list_services(
                organization_id=ORG_ID
            )

            result_ids = {item.id for item in results}

            assert first.id in result_ids
            assert second.id in result_ids

            print("PASS: list services")
        finally:
            await session.rollback()


async def test_filter_services_by_category():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category_one = await create_test_category(session)
            category_two = await create_test_category(session)

            first = await create_test_service(
                service, session, category_one.id
            )
            second = await create_test_service(
                service, session, category_two.id
            )

            results = await service.list_services(
                organization_id=ORG_ID,
                category_id=category_one.id,
            )

            result_ids = {item.id for item in results}

            assert first.id in result_ids
            assert second.id not in result_ids
            assert all(
                item.category_id == category_one.id
                for item in results
            )

            print("PASS: filter services by category")
        finally:
            await session.rollback()


async def test_filter_services_by_status():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)

            active_service = await create_test_service(
                service, session, category.id
            )
            inactive_service = await create_test_service(
                service, session, category.id
            )

            await service.set_service_status(
                organization_id=ORG_ID,
                service_id=inactive_service.id,
                status="INACTIVE",
            )

            results = await service.list_services(
                organization_id=ORG_ID,
                status="ACTIVE",
            )

            result_ids = {item.id for item in results}

            assert active_service.id in result_ids
            assert inactive_service.id not in result_ids

            print("PASS: filter services by status")
        finally:
            await session.rollback()


async def test_invalid_list_status():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)

            try:
                await service.list_services(
                    organization_id=ORG_ID,
                    status="DELETED",
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Invalid status should raise ValueError"
                )

            print("PASS: reject invalid list status")
        finally:
            await session.rollback()


async def test_duplicate_service_code():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            code = f"DUP_CODE_{uuid4().hex[:8]}"

            await create_test_service(
                service,
                session,
                category.id,
                code=code,
            )

            try:
                await create_test_service(
                    service,
                    session,
                    category.id,
                    code=code,
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Duplicate service code should be rejected"
                )

            print("PASS: reject duplicate service code")
        finally:
            await session.rollback()


async def test_duplicate_service_name():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            name = f"DUP_NAME_{uuid4().hex[:8]}"

            await create_test_service(
                service,
                session,
                category.id,
                name=name,
            )

            try:
                await create_test_service(
                    service,
                    session,
                    category.id,
                    name=name,
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Duplicate service name should be rejected"
                )

            print("PASS: reject duplicate service name")
        finally:
            await session.rollback()


async def test_invalid_category():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)

            try:
                await service.create_service(
                    organization_id=ORG_ID,
                    category_id=uuid4(),
                    code=f"INVALID_CAT_{uuid4().hex[:8]}",
                    name=f"Invalid Category Service {uuid4().hex[:8]}",
                    duration_minutes=30,
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Invalid category should be rejected"
                )

            print("PASS: reject invalid category")
        finally:
            await session.rollback()


async def test_invalid_duration():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)

            for duration in (0, -10):
                try:
                    await service.create_service(
                        organization_id=ORG_ID,
                        category_id=category.id,
                        code=f"INVALID_DURATION_{uuid4().hex[:8]}",
                        name=f"Invalid Duration {uuid4().hex[:8]}",
                        duration_minutes=duration,
                    )
                except ValueError:
                    pass
                else:
                    raise AssertionError(
                        f"Duration {duration} should be rejected"
                    )

            print("PASS: reject invalid duration")
        finally:
            await session.rollback()


async def test_update_service():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            updated_category = await create_test_category(session)

            created = await create_test_service(
                service, session, category.id
            )

            result = await service.update_service(
                organization_id=ORG_ID,
                service_id=created.id,
                category_id=updated_category.id,
                code=f"UPDATED_{uuid4().hex[:8]}",
                name=f"Updated Service {uuid4().hex[:8]}",
                description="Updated description",
                duration_minutes=60,
            )

            assert result is not None
            assert result.category_id == updated_category.id
            assert result.code.startswith("UPDATED_")
            assert result.name.startswith("Updated Service ")
            assert result.description == "Updated description"
            assert result.duration_minutes == 60

            print("PASS: update service")
        finally:
            await session.rollback()


async def test_update_duplicate_code():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)

            first = await create_test_service(
                service, session, category.id
            )
            second = await create_test_service(
                service, session, category.id
            )

            try:
                await service.update_service(
                    organization_id=ORG_ID,
                    service_id=second.id,
                    code=first.code,
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Updating to a duplicate code should fail"
                )

            print("PASS: reject duplicate code on update")
        finally:
            await session.rollback()


async def test_update_invalid_category():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            created = await create_test_service(
                service, session, category.id
            )

            try:
                await service.update_service(
                    organization_id=ORG_ID,
                    service_id=created.id,
                    category_id=uuid4(),
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Updating to an invalid category should fail"
                )

            print("PASS: reject invalid category on update")
        finally:
            await session.rollback()


async def test_set_service_status():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            created = await create_test_service(
                service, session, category.id
            )

            result = await service.set_service_status(
                organization_id=ORG_ID,
                service_id=created.id,
                status="INACTIVE",
            )

            assert result is not None
            assert result.status == "INACTIVE"

            result = await service.set_service_status(
                organization_id=ORG_ID,
                service_id=created.id,
                status="ACTIVE",
            )

            assert result is not None
            assert result.status == "ACTIVE"

            print("PASS: change service status")
        finally:
            await session.rollback()


async def test_invalid_service_status():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)
            category = await create_test_category(session)
            created = await create_test_service(
                service, session, category.id
            )

            try:
                await service.set_service_status(
                    organization_id=ORG_ID,
                    service_id=created.id,
                    status="DELETED",
                )
            except ValueError:
                pass
            else:
                raise AssertionError(
                    "Invalid service status should be rejected"
                )

            print("PASS: reject invalid service status")
        finally:
            await session.rollback()


async def test_service_not_found():
    async with AsyncSessionLocal() as session:
        try:
            service = ServiceService(session)

            result = await service.get_service(
                organization_id=ORG_ID,
                service_id=uuid4(),
            )
            assert result is None

            result = await service.update_service(
                organization_id=ORG_ID,
                service_id=uuid4(),
                name="Does Not Exist",
            )
            assert result is None

            result = await service.set_service_status(
                organization_id=ORG_ID,
                service_id=uuid4(),
                status="INACTIVE",
            )
            assert result is None

            print("PASS: handle service not found")
        finally:
            await session.rollback()


async def main():
    tests = [
        test_create_service,
        test_get_service,
        test_get_service_wrong_organization,
        test_list_services,
        test_filter_services_by_category,
        test_filter_services_by_status,
        test_invalid_list_status,
        test_duplicate_service_code,
        test_duplicate_service_name,
        test_invalid_category,
        test_invalid_duration,
        test_update_service,
        test_update_duplicate_code,
        test_update_invalid_category,
        test_set_service_status,
        test_invalid_service_status,
        test_service_not_found,
    ]

    passed = 0

    for test in tests:
        await test()
        passed += 1

    print(f"\nALL SERVICE TESTS PASSED: {passed}/{len(tests)}")


if __name__ == "__main__":
    asyncio.run(main())
