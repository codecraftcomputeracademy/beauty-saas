
import asyncio
from uuid import UUID, uuid4

import app.model_registry  # noqa: F401

from sqlalchemy import select

from app.database import AsyncSessionLocal, engine
from app.modules.employee.models.employee import Employee
from app.modules.employee.services.employee_service import (
    get_employee,
    list_employees,
)


ORGANIZATION_A_ID = UUID(
    "5d3602f7-042b-4422-a030-5360569b68e5"
)


async def test_get_employee_is_organization_scoped():
    async with AsyncSessionLocal() as session:
        # Find an existing employee in Organization A.
        result = await session.execute(
            select(Employee).where(
                Employee.organization_id == ORGANIZATION_A_ID
            ).limit(1)
        )
        employee = result.scalar_one_or_none()

        assert employee is not None, (
            "This test needs at least one employee in Organization A."
        )

        # Request that employee using a different organization ID.
        other_organization_id = uuid4()

        result = await get_employee(
            db=session,
            organization_id=other_organization_id,
            employee_id=employee.id,
        )

        assert result is None, (
            "Tenant isolation failure: another organization "
            "could retrieve this employee."
        )

        print("PASS: employee lookup is organization-scoped")


async def test_list_employees_is_organization_scoped():
    async with AsyncSessionLocal() as session:
        employees = await list_employees(
            db=session,
            organization_id=ORGANIZATION_A_ID,
            offset=0,
            limit=100,
        )

        assert all(
            employee.organization_id == ORGANIZATION_A_ID
            for employee in employees
        ), "Employee list contains a record from another organization."

        print("PASS: employee list contains only the requested organization")


async def test_update_employee_is_organization_scoped():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Employee)
            .where(Employee.organization_id == ORGANIZATION_A_ID)
            .limit(1)
        )
        employee = result.scalar_one_or_none()

        assert employee is not None, "An existing employee is required."

        other_organization_id = uuid4()

        from app.modules.employee.schemas.employee import EmployeeUpdate
        from app.modules.employee.services.employee_service import (
            update_employee,
        )

        updated = await update_employee(
            db=session,
            organization_id=other_organization_id,
            employee_id=employee.id,
            data=EmployeeUpdate(display_name="Isolation test"),
        )

        assert updated is None, (
            "Tenant isolation failure: another organization "
            "could update this employee."
        )

        print("PASS: employee update is organization-scoped")


async def test_delete_employee_is_organization_scoped():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Employee)
            .where(Employee.organization_id == ORGANIZATION_A_ID)
            .limit(1)
        )
        employee = result.scalar_one_or_none()

        assert employee is not None, "An existing employee is required."

        other_organization_id = uuid4()

        from app.modules.employee.services.employee_service import (
            delete_employee,
        )

        deleted = await delete_employee(
            db=session,
            organization_id=other_organization_id,
            employee_id=employee.id,
        )

        assert deleted is False, (
            "Tenant isolation failure: another organization "
            "could delete this employee."
        )

        print("PASS: employee deletion is organization-scoped")

async def main():
    try:
        await test_get_employee_is_organization_scoped()
        await test_list_employees_is_organization_scoped()
        await test_update_employee_is_organization_scoped()
        await test_delete_employee_is_organization_scoped()
        print("\nAll tenant-isolation service tests passed.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
