import asyncio
from datetime import date, time
from uuid import UUID

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal
from app.modules.scheduling.models.employee_schedule_exception import (
    EmployeeScheduleException,
    EmployeeScheduleExceptionType,
)


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")
EMPLOYEE_ID = UUID("452afac3-6df2-4dba-ab1a-e2927f8b37a6")


async def main():
    async with AsyncSessionLocal() as session:

        # 1. Full-day OFF
        session.add(
            EmployeeScheduleException(
                organization_id=ORG_ID,
                employee_id=EMPLOYEE_ID,
                branch_id=BRANCH_ID,
                exception_date=date(2026, 9, 22),
                exception_type=EmployeeScheduleExceptionType.OFF,
                starts_at=None,
                ends_at=None,
                reason="Full day leave",
            )
        )

        # 2. Partial OFF during normal working hours
        session.add(
            EmployeeScheduleException(
                organization_id=ORG_ID,
                employee_id=EMPLOYEE_ID,
                branch_id=BRANCH_ID,
                exception_date=date(2026, 9, 23),
                exception_type=EmployeeScheduleExceptionType.OFF,
                starts_at=time(11, 0),
                ends_at=time(12, 0),
                reason="Personal appointment",
            )
        )

        # 3. WORK exception on Saturday
        session.add(
            EmployeeScheduleException(
                organization_id=ORG_ID,
                employee_id=EMPLOYEE_ID,
                branch_id=BRANCH_ID,
                exception_date=date(2026, 9, 26),
                exception_type=EmployeeScheduleExceptionType.WORK,
                starts_at=time(10, 0),
                ends_at=time(14, 0),
                reason="Special Saturday shift",
            )
        )

        await session.commit()

        print("Employee schedule exceptions added successfully.")


if __name__ == "__main__":
    asyncio.run(main())