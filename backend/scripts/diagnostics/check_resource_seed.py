import asyncio

import app.model_registry  # noqa: F401

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.models.resource_schedule_exception import (
    ResourceScheduleException,
)
from app.modules.scheduling.models.resource_work_schedule import (
    ResourceWorkSchedule,
)


RESOURCE_ID = "8b249905-312f-4629-97b3-ec8e8ea24ff7"


async def main():
    async with AsyncSessionLocal() as session:

        resource_result = await session.execute(
            select(Resource).where(
                Resource.id == RESOURCE_ID
            )
        )
        resource = resource_result.scalar_one_or_none()

        print("RESOURCE")
        print("--------")
        print(resource)

        schedule_result = await session.execute(
            select(ResourceWorkSchedule)
            .where(
                ResourceWorkSchedule.resource_id == RESOURCE_ID
            )
            .order_by(
                ResourceWorkSchedule.day_of_week,
                ResourceWorkSchedule.starts_at,
            )
        )

        schedules = schedule_result.scalars().all()

        print()
        print("RECURRING SCHEDULES")
        print("-------------------")

        for schedule in schedules:
            print(
                f"Day={schedule.day_of_week} | "
                f"{schedule.starts_at} - {schedule.ends_at}"
            )

        exception_result = await session.execute(
            select(ResourceScheduleException)
            .where(
                ResourceScheduleException.resource_id
                == RESOURCE_ID
            )
            .order_by(
                ResourceScheduleException.exception_date
            )
        )

        exceptions = exception_result.scalars().all()

        print()
        print("EXCEPTIONS")
        print("----------")

        for exception in exceptions:
            print(
                f"Date={exception.exception_date} | "
                f"Type={exception.exception_type.value} | "
                f"{exception.starts_at} - {exception.ends_at} | "
                f"Reason={exception.reason}"
            )


if __name__ == "__main__":
    asyncio.run(main())