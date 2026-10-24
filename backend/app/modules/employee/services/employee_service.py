
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.employee.models.employee import Employee
from app.modules.employee.schemas.employee import (
    EmployeeCreate,
    EmployeeUpdate,
)


async def create_employee(
    db: AsyncSession,
    organization_id: UUID,
    data: EmployeeCreate,
) -> Employee:
    employee = Employee(
        organization_id=organization_id,
        **data.model_dump(),
    )

    db.add(employee)
    await db.flush()
    await db.refresh(employee)

    return employee


async def list_employees(
    db: AsyncSession,
    organization_id: UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> list[Employee]:
    statement = (
        select(Employee)
        .where(Employee.organization_id == organization_id)
        .order_by(Employee.first_name, Employee.last_name)
        .offset(offset)
        .limit(limit)
    )

    result = await db.execute(statement)
    return list(result.scalars().all())


async def get_employee(
    db: AsyncSession,
    organization_id: UUID,
    employee_id: UUID,
) -> Employee | None:
    statement = select(Employee).where(
        Employee.id == employee_id,
        Employee.organization_id == organization_id,
    )

    result = await db.execute(statement)
    return result.scalar_one_or_none()


async def update_employee(
    db: AsyncSession,
    organization_id: UUID,
    employee_id: UUID,
    data: EmployeeUpdate,
) -> Employee | None:
    employee = await get_employee(
        db=db,
        organization_id=organization_id,
        employee_id=employee_id,
    )

    if employee is None:
        return None

    changes = data.model_dump(exclude_unset=True)

    # Required database columns cannot be set to null.
    required_fields = {"employee_code", "first_name", "status"}

    for field, value in changes.items():
        if value is None and field in required_fields:
            raise ValueError(f"{field} cannot be null")

        setattr(employee, field, value)

    await db.flush()
    await db.refresh(employee)

    return employee


async def delete_employee(
    db: AsyncSession,
    organization_id: UUID,
    employee_id: UUID,
) -> bool:
    employee = await get_employee(
        db=db,
        organization_id=organization_id,
        employee_id=employee_id,
    )

    if employee is None:
        return False

    await db.delete(employee)
    await db.flush()

    return True
