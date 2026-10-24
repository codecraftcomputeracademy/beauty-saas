import asyncio
from uuid import UUID, uuid4

from sqlalchemy import select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.services.service_category_service import (
    ServiceCategoryService,
)


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
TEST_SUFFIX = uuid4().hex[:8]

async def test_create_category():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_HAIR_{TEST_SUFFIX}",
            name=f"Test Hair Services {TEST_SUFFIX}",
            description="Test category",
        )

        assert category.organization_id == ORG_ID
        assert category.code == f"TEST_HAIR_{TEST_SUFFIX}"
        assert category.name == f"Test Hair Services {TEST_SUFFIX}"
        assert category.status == "ACTIVE"
        assert category.is_system_seeded is False
        assert category.parent_category_id is None

        await session.rollback()

        print("PASS | Create service category")


async def test_get_category():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_GET_CATEGORY_{TEST_SUFFIX}",
            name=f"Test Get Category {TEST_SUFFIX}",
        )

        found = await service.get_category(
            organization_id=ORG_ID,
            category_id=category.id,
        )

        assert found is not None
        assert found.id == category.id
        assert found.organization_id == ORG_ID

        await session.rollback()

        print("PASS | Get service category")


async def test_list_categories():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_LIST_A_{TEST_SUFFIX}",
            name=f"Test List A {TEST_SUFFIX}",
        )

        await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_LIST_B_{TEST_SUFFIX}",
            name=f"Test List B {TEST_SUFFIX}",
        )

        categories = await service.list_categories(
            organization_id=ORG_ID,
        )

        assert any(
            category.code == f"TEST_LIST_A_{TEST_SUFFIX}"
            for category in categories
        )

        assert any(
            category.code == f"TEST_LIST_B_{TEST_SUFFIX}"
            for category in categories
        )

        await session.rollback()

        print("PASS | List service categories")


async def test_create_child_category():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        parent = await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_PARENT_{TEST_SUFFIX}",
            name=f"Test Parent {TEST_SUFFIX}",
        )

        child = await service.create_category(
            organization_id=ORG_ID,
            code=f"TEST_CHILD_{TEST_SUFFIX}",
            name=f"Test Child {TEST_SUFFIX}",
            parent_category_id=parent.id,
        )

        assert child.parent_category_id == parent.id

        await session.rollback()

        print("PASS | Create child service category")


async def test_parent_category_must_belong_to_organization():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        invalid_parent_id = uuid4()

        try:
            await service.create_category(
                organization_id=ORG_ID,
                code="TEST_INVALID_PARENT",
                name="Test Invalid Parent",
                parent_category_id=invalid_parent_id,
            )

            assert False, "Invalid parent category was accepted"

        except ValueError as exc:
            assert str(exc) == (
                "Parent category not found in this organization"
            )

        await session.rollback()

        print("PASS | Parent category organization validation")


async def test_category_cannot_be_its_own_parent():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code="TEST_SELF_PARENT",
            name="Test Self Parent",
        )

        try:
            await service.update_category(
                organization_id=ORG_ID,
                category_id=category.id,
                parent_category_id=category.id,
            )

            assert False, "Category was allowed to be its own parent"

        except ValueError as exc:
            assert str(exc) == "A category cannot be its own parent"

        await session.rollback()

        print("PASS | Self-parent validation")


async def test_duplicate_category_code():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        await service.create_category(
            organization_id=ORG_ID,
            code="TEST_DUP_CODE",
            name="Test Duplicate Code One",
        )

        try:
            await service.create_category(
                organization_id=ORG_ID,
                code="TEST_DUP_CODE",
                name="Test Duplicate Code Two",
            )

            assert False, "Duplicate category code was accepted"

        except ValueError as exc:
            assert str(exc) == (
                "Category code already exists in this organization"
            )

        await session.rollback()

        print("PASS | Duplicate category code validation")


async def test_duplicate_category_name():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        await service.create_category(
            organization_id=ORG_ID,
            code="TEST_DUP_NAME_A",
            name="Test Duplicate Name",
        )

        try:
            await service.create_category(
                organization_id=ORG_ID,
                code="TEST_DUP_NAME_B",
                name="Test Duplicate Name",
            )

            assert False, "Duplicate category name was accepted"

        except ValueError as exc:
            assert str(exc) == (
                "Category name already exists in this organization"
            )

        await session.rollback()

        print("PASS | Duplicate category name validation")


async def test_update_category():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code="TEST_UPDATE",
            name="Test Update",
        )

        updated = await service.update_category(
            organization_id=ORG_ID,
            category_id=category.id,
            code="TEST_UPDATED",
            name="Test Updated",
            description="Updated description",
        )

        assert updated is not None
        assert updated.code == "TEST_UPDATED"
        assert updated.name == "Test Updated"
        assert updated.description == "Updated description"

        await session.rollback()

        print("PASS | Update service category")


async def test_set_category_status():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code="TEST_STATUS",
            name="Test Status",
        )

        updated = await service.set_category_status(
            organization_id=ORG_ID,
            category_id=category.id,
            status="INACTIVE",
        )

        assert updated is not None
        assert updated.status == "INACTIVE"

        await session.rollback()

        print("PASS | Set service category status")


async def test_invalid_category_status():
    async with AsyncSessionLocal() as session:
        service = ServiceCategoryService(session)

        category = await service.create_category(
            organization_id=ORG_ID,
            code="TEST_INVALID_STATUS",
            name="Test Invalid Status",
        )

        try:
            await service.set_category_status(
                organization_id=ORG_ID,
                category_id=category.id,
                status="DELETED",
            )

            assert False, "Invalid category status was accepted"

        except ValueError as exc:
            assert str(exc) == "Invalid category status: DELETED"

        await session.rollback()

        print("PASS | Invalid category status validation")


async def main():
    await test_create_category()
    await test_get_category()
    await test_list_categories()
    await test_create_child_category()
    await test_parent_category_must_belong_to_organization()
    await test_category_cannot_be_its_own_parent()
    await test_duplicate_category_code()
    await test_duplicate_category_name()
    await test_update_category()
    await test_set_category_status()
    await test_invalid_category_status()

    print("\nALL SERVICE CATEGORY TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())