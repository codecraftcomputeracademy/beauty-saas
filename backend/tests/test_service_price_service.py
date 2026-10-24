
import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, select

from app.database import AsyncSessionLocal
import app.model_registry  # noqa: F401

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.service_price import ServicePrice
from app.modules.catalog.services.service_price_service import (
    create_service_price,
    end_service_price,
    get_service_price,
    list_service_price_history,
)
from app.modules.organization.models.branch import Branch


ORGANIZATION_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")


async def main():
    suffix = uuid4().hex[:10]
    category_id = None
    service_id = None
    branch_id = None

    async with AsyncSessionLocal() as session:
        try:
            # 1. Create isolated test records.
            category = ServiceCategory(
                organization_id=ORGANIZATION_ID,
                code=f"PRICE_CAT_{suffix}",
                name=f"Pricing Test Category {suffix}",
                description="Service pricing tests",
                status="ACTIVE",
                is_system_seeded=False,
            )
            session.add(category)
            await session.flush()
            category_id = category.id

            service = Service(
                organization_id=ORGANIZATION_ID,
                category_id=category.id,
                code=f"PRICE_SVC_{suffix}",
                name=f"Pricing Test Service {suffix}",
                description="Service pricing tests",
                duration_minutes=60,
                status="ACTIVE",
            )
            session.add(service)

            branch = Branch(
                organization_id=ORGANIZATION_ID,
                code=f"PRICE_BRANCH_{suffix}",
                name=f"Pricing Test Branch {suffix}",
                display_name=f"Pricing Test Branch {suffix}",
                status="ACTIVE",
                branch_type="BRANCH",
            )
            session.add(branch)

            await session.flush()
            service_id = service.id
            branch_id = branch.id
            await session.commit()

            now = datetime.now(timezone.utc)

            # 2. Create the initial organization-wide price.
            first_price = await create_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
                price=Decimal("500.00"),
                effective_from=now - timedelta(days=5),
            )
            await session.commit()

            assert first_price.price == Decimal("500.00")
            print("PASS | Create organization-wide price")

            # 3. Retrieve the default price.
            current = await get_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
            )
            assert current is not None
            assert current.price == Decimal("500.00")
            print("PASS | Retrieve current default price")

            # 4. A branch price should override the default.
            branch_price = await create_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
                branch_id=branch_id,
                price=Decimal("650.00"),
                effective_from=now - timedelta(days=1),
            )
            await session.commit()

            current = await get_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
                branch_id=branch_id,
            )
            assert current is not None
            assert current.id == branch_price.id
            assert current.price == Decimal("650.00")

            # A request without a branch still gets the default price.
            default_current = await get_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
            )
            assert default_current is not None
            assert default_current.price == Decimal("500.00")
            print("PASS | Branch override and default fallback")

            # 5. Change the organization-wide price.
            second_price = await create_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
                price=Decimal("550.00"),
                effective_from=now - timedelta(hours=12),
            )
            await session.commit()

            history = await list_service_price_history(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
            )
            assert len(history) == 2
            assert history[0].id == second_price.id
            assert history[0].price == Decimal("550.00")

            old_price = await session.get(ServicePrice, first_price.id)
            assert old_price is not None
            assert old_price.effective_until == second_price.effective_from
            print("PASS | Price changes preserve history")

            # 6. Reject negative prices.
            try:
                await create_service_price(
                    session=session,
                    organization_id=ORGANIZATION_ID,
                    service_id=service_id,
                    price=Decimal("-10.00"),
                )
                raise AssertionError("Negative price should be rejected")
            except ValueError as exc:
                assert "non-negative" in str(exc)

            # Reject a price with more than two decimal places.
            try:
                await create_service_price(
                    session=session,
                    organization_id=ORGANIZATION_ID,
                    service_id=service_id,
                    price=Decimal("100.123"),
                )
                raise AssertionError(
                    "Price with more than two decimal places should be rejected"
                )
            except ValueError as exc:
                assert "two decimal places" in str(exc)

            print("PASS | Invalid prices rejected")

            # 7. End the latest organization-wide price.
            end_time = datetime.now(timezone.utc)
            ended = await end_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                price_id=second_price.id,
                effective_until=end_time,
            )
            await session.commit()

            assert ended.effective_until == end_time

            # The branch still has its own effective price.
            branch_current = await get_service_price(
                session=session,
                organization_id=ORGANIZATION_ID,
                service_id=service_id,
                branch_id=branch_id,
            )
            assert branch_current is not None
            assert branch_current.price == Decimal("650.00")
            print("PASS | End price and retain branch pricing")

            # 8. Reject timezone-naive effective dates.
            try:
                await create_service_price(
                    session=session,
                    organization_id=ORGANIZATION_ID,
                    service_id=service_id,
                    price=Decimal("700.00"),
                    effective_from=datetime(2026, 1, 1),
                )
                raise AssertionError(
                    "Timezone-naive effective date should be rejected"
                )
            except ValueError as exc:
                assert "timezone" in str(exc)

            print("PASS | Timezone-naive dates rejected")

            print("ALL SERVICE PRICE TESTS PASSED: 8/8")

        finally:
            # Delete only records created by this test.
            if service_id is not None:
                await session.execute(
                    delete(ServicePrice).where(
                        ServicePrice.organization_id == ORGANIZATION_ID,
                        ServicePrice.service_id == service_id,
                    )
                )
                await session.execute(
                    delete(Service).where(Service.id == service_id)
                )

            if branch_id is not None:
                await session.execute(
                    delete(Branch).where(Branch.id == branch_id)
                )

            if category_id is not None:
                await session.execute(
                    delete(ServiceCategory).where(
                        ServiceCategory.id == category_id
                    )
                )

            await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
