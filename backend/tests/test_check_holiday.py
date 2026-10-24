# backend/test_check_holiday.py

import asyncio
from uuid import UUID

from sqlalchemy import select

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal

from app.modules.scheduling.models.branch_holiday import BranchHoliday


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")


async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(BranchHoliday)
            .where(
                BranchHoliday.organization_id == ORG_ID,
                BranchHoliday.branch_id == BRANCH_ID,
            )
        )

        holidays = result.scalars().all()

        for holiday in holidays:
            print(
                f"Holiday: "
                f"date={holiday.holiday_date}, "
                f"status={holiday.status}, "
                f"name={holiday.name}"
            )

        if not holidays:
            print("NO HOLIDAY FOUND")


if __name__ == "__main__":
    asyncio.run(main())