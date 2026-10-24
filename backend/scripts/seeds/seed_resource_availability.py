import asyncio

from datetime import date, time
from uuid import UUID

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.models.resource_schedule_exception import (
    ResourceScheduleException,
    ResourceScheduleExceptionType,
)
from app.modules.scheduling.models.resource_work_schedule import (
    ResourceWorkSchedule,
)
import app.model_registry  # noqa: F401

ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")


async def main():
    async with AsyncSessionLocal() as session:

        # ---------------------------------------------------------
        # 1. Find existing test resource
        # ---------------------------------------------------------
        result = await session.execute(
            select(Resource).where(
                Resource.organization_id == ORG_ID,
                Resource.branch_id == BRANCH_ID,
                Resource.code == "TEST-CHAIR-01",
            )
        )

        resource = result.scalar_one_or_none()

        if resource is None:
            resource = Resource(
                organization_id=ORG_ID,
                branch_id=BRANCH_ID,
                code="TEST-CHAIR-01",
                name="Test Chair 01",
                description="Resource availability test chair",
                resource_type="CHAIR",
                status="ACTIVE",
            )

            session.add(resource)
            await session.flush()

            print(f"Created resource: {resource.id}")

        else:
            print(f"Using existing resource: {resource.id}")

        # ---------------------------------------------------------
        # 2. Avoid duplicate recurring schedules
        # ---------------------------------------------------------
        existing_schedule = await session.execute(
            select(ResourceWorkSchedule).where(
                ResourceWorkSchedule.organization_id == ORG_ID,
                ResourceWorkSchedule.resource_id == resource.id,
                ResourceWorkSchedule.branch_id == BRANCH_ID,
            )
        )

        schedules = existing_schedule.scalars().all()

        if not schedules:
            for day_of_week in range(5):
                session.add(
                    ResourceWorkSchedule(
                        organization_id=ORG_ID,
                        branch_id=BRANCH_ID,
                        resource_id=resource.id,
                        day_of_week=day_of_week,
                        starts_at=time(9, 0),
                        ends_at=time(13, 0),
                    )
                )

                session.add(
                    ResourceWorkSchedule(
                        organization_id=ORG_ID,
                        branch_id=BRANCH_ID,
                        resource_id=resource.id,
                        day_of_week=day_of_week,
                        starts_at=time(14, 0),
                        ends_at=time(20, 0),
                    )
                )

            print("Created Monday-Friday recurring schedules.")

        else:
            print(
                f"Recurring schedules already exist: {len(schedules)} rows."
            )

        # ---------------------------------------------------------
        # 3. Avoid duplicate exceptions
        # ---------------------------------------------------------
        existing_exceptions = await session.execute(
            select(ResourceScheduleException).where(
                ResourceScheduleException.organization_id == ORG_ID,
                ResourceScheduleException.resource_id == resource.id,
                ResourceScheduleException.branch_id == BRANCH_ID,
            )
        )

        exceptions = existing_exceptions.scalars().all()

        existing_dates = {
            exception.exception_date
            for exception in exceptions
        }

        # ---------------------------------------------------------
        # 4. Full-day OFF — 2026-09-22
        # ---------------------------------------------------------
        off_date = date(2026, 9, 22)

        if off_date not in existing_dates:
            session.add(
                ResourceScheduleException(
                    organization_id=ORG_ID,
                    branch_id=BRANCH_ID,
                    resource_id=resource.id,
                    exception_date=off_date,
                    exception_type=ResourceScheduleExceptionType.OFF,
                    starts_at=None,
                    ends_at=None,
                    reason="Full day resource maintenance",
                )
            )

            print("Created 2026-09-22 full-day OFF.")

        # ---------------------------------------------------------
        # 5. Partial OFF — 2026-09-23 11:00-12:00
        # ---------------------------------------------------------
        partial_off_date = date(2026, 9, 23)

        if partial_off_date not in existing_dates:
            session.add(
                ResourceScheduleException(
                    organization_id=ORG_ID,
                    branch_id=BRANCH_ID,
                    resource_id=resource.id,
                    exception_date=partial_off_date,
                    exception_type=ResourceScheduleExceptionType.OFF,
                    starts_at=time(11, 0),
                    ends_at=time(12, 0),
                    reason="Resource maintenance",
                )
            )

            print("Created 2026-09-23 11:00-12:00 OFF.")

        # ---------------------------------------------------------
        # 6. WORK exception — Saturday 2026-09-26 10:00-14:00
        # ---------------------------------------------------------
        work_date = date(2026, 9, 26)

        if work_date not in existing_dates:
            session.add(
                ResourceScheduleException(
                    organization_id=ORG_ID,
                    branch_id=BRANCH_ID,
                    resource_id=resource.id,
                    exception_date=work_date,
                    exception_type=ResourceScheduleExceptionType.WORK,
                    starts_at=time(10, 0),
                    ends_at=time(14, 0),
                    reason="Special Saturday availability",
                )
            )

            print("Created 2026-09-26 10:00-14:00 WORK.")

        await session.commit()

        print()
        print("Resource availability seed completed.")
        print(f"Resource ID: {resource.id}")


if __name__ == "__main__":
    asyncio.run(main())