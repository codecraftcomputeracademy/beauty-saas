import asyncio
from datetime import date
from uuid import UUID

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal
from app.modules.scheduling.models.branch_holiday import BranchHoliday


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")


async def main():
    async with AsyncSessionLocal() as session:
        holiday = BranchHoliday(
            organization_id=ORG_ID,
            branch_id=BRANCH_ID,
            holiday_date=date(2026, 9, 22),
            name="Test Holiday",
            reason="Availability test",
            status=True,
        )

        session.add(holiday)
        await session.commit()

        print("Holiday added successfully.")


if __name__ == "__main__":
    asyncio.run(main())