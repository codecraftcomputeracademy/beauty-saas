import asyncio
from datetime import date, time
from uuid import UUID, uuid4

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal
from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_branch_assignment import (
    EmployeeBranchAssignment,
)
from app.modules.scheduling.models.employee_work_schedule import (
    EmployeeWorkSchedule,
)


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")

EMPLOYEE_ID = uuid4()


async def main():
    async with AsyncSessionLocal() as session:

        employee = Employee(
            id=EMPLOYEE_ID,
            organization_id=ORG_ID,
            employee_code="TEST-EMP-001",
            first_name="Test",
            last_name="Employee",
            display_name="Test Employee",
            status="ACTIVE",
        )

        session.add(employee)

        assignment = EmployeeBranchAssignment(
            organization_id=ORG_ID,
            employee_id=EMPLOYEE_ID,
            branch_id=BRANCH_ID,
            from_date=date(2026, 1, 1),
            to_date=None,
            status="ACTIVE",
        )

        session.add(assignment)

        for day in range(5):
            session.add(
                EmployeeWorkSchedule(
                    organization_id=ORG_ID,
                    employee_id=EMPLOYEE_ID,
                    branch_id=BRANCH_ID,
                    day_of_week=day,
                    starts_at=time(9, 0),
                    ends_at=time(13, 0),
                )
            )

            session.add(
                EmployeeWorkSchedule(
                    organization_id=ORG_ID,
                    employee_id=EMPLOYEE_ID,
                    branch_id=BRANCH_ID,
                    day_of_week=day,
                    starts_at=time(14, 0),
                    ends_at=time(20, 0),
                )
            )

        await session.commit()

        print(f"Employee created: {EMPLOYEE_ID}")


if __name__ == "__main__":
    asyncio.run(main())