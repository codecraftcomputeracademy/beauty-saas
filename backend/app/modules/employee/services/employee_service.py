
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_employment import EmployeeEmployment
from app.modules.employee.schemas.employee import (
    EmployeeCreate,
    EmployeeUpdate,
)


async def create_employee(
    db: AsyncSession,
    organization_id: UUID,
    data: EmployeeCreate,
) -> Employee:
    values = data.model_dump(exclude={"login_account"})
    employment_fields = {key: values.pop(key) for key in ("joined_on", "employment_type", "department", "reporting_manager_id", "probation_end_date", "confirmation_date", "exit_date", "exit_reason")}
    manager_id = employment_fields.get("reporting_manager_id")
    if manager_id is not None:
        manager = await get_employee(db=db, organization_id=organization_id, employee_id=manager_id)
        if manager is None:
            raise ValueError("Reporting manager must be an employee in this organization")
    # Mark the collection as loaded before the first async flush. Accessing an
    # uninitialized lazy relationship after that flush would trigger implicit
    # I/O when appending the initial employment row.
    employee = Employee(organization_id=organization_id, employment_records=[], **values)
    db.add(employee)
    await db.flush()
    started_on = employment_fields.pop("joined_on") or date.today()
    ended_on = employment_fields.pop("exit_date")
    employment_status = "ACTIVE" if employee.status == "ACTIVE" and ended_on is None else "ENDED"
    if employment_status == "ENDED":
        employee.status = "INACTIVE"
    if employment_status == "ENDED" and ended_on is None:
        ended_on = started_on
    employment = EmployeeEmployment(
        organization_id=organization_id, employee_id=employee.id,
        started_on=started_on, ended_on=ended_on, status=employment_status, **employment_fields,
    )
    employee.employment_records.append(employment)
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
    from sqlalchemy.orm import selectinload
    statement = (
        select(Employee)
        .options(selectinload(Employee.employment_records))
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
    from sqlalchemy.orm import selectinload
    statement = select(Employee).options(selectinload(Employee.employment_records)).where(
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
    employment_fields = {key: changes.pop(key) for key in ("joined_on", "employment_type", "department", "reporting_manager_id", "probation_end_date", "confirmation_date", "exit_date", "exit_reason") if key in changes}
    if changes.get("status") == "ACTIVE" and employee.status != "ACTIVE":
        raise ValueError("Use the rehire workflow to reactivate an employee")
    current_employment = next((item for item in reversed(employee.employment_records) if item.status == "ACTIVE"), None)
    if employment_fields and current_employment is None:
        raise ValueError("Create a new employment record before changing employment details")
    manager_id = employment_fields.get("reporting_manager_id", current_employment.reporting_manager_id if current_employment else None)
    if manager_id is not None:
        if manager_id == employee.id:
            raise ValueError("An employee cannot report to themselves")
        manager = await get_employee(db=db, organization_id=organization_id, employee_id=manager_id)
        if manager is None:
            raise ValueError("Reporting manager must be an employee in this organization")

    # Required database columns cannot be set to null.
    required_fields = {"employee_code", "first_name", "status", "country_code"}

    for field, value in changes.items():
        if value is None and field in required_fields:
            raise ValueError(f"{field} cannot be null")

        setattr(employee, field, value)

    if current_employment:
        for field, value in employment_fields.items():
            if field == "joined_on":
                current_employment.started_on = value or current_employment.started_on
            elif field == "exit_date":
                current_employment.ended_on = value
                if value is not None:
                    current_employment.status = "ENDED"
                    employee.status = "INACTIVE"
            else:
                setattr(current_employment, field, value)
    if employee.status == "INACTIVE" and current_employment and current_employment.status == "ACTIVE":
        current_employment.status = "ENDED"
        current_employment.ended_on = current_employment.ended_on or date.today()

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
