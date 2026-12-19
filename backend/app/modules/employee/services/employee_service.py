
from datetime import date
from uuid import UUID

from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.employee.services.workforce_integrity import lock_hierarchy, validate_manager, validate_period, organization_today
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
    await lock_hierarchy(db, organization_id)
    manager_id = employment_fields.get("reporting_manager_id")
    await validate_manager(db, organization_id, None, manager_id)
    # Mark the collection as loaded before the first async flush. Accessing an
    # uninitialized lazy relationship after that flush would trigger implicit
    # I/O when appending the initial employment row.
    employee = Employee(organization_id=organization_id, employment_records=[], **values)
    db.add(employee)
    await db.flush()
    started_on = employment_fields.pop("joined_on") or await organization_today(db, organization_id)
    ended_on = employment_fields.pop("exit_date")
    employment_status = "ACTIVE" if employee.status == "ACTIVE" and ended_on is None else "ENDED"
    if employment_status == "ENDED":
        employee.status = "INACTIVE"
    if employment_status == "ENDED" and ended_on is None:
        ended_on = started_on
    validate_period(started_on, ended_on, employment_fields.get("probation_end_date"), employment_fields.get("confirmation_date"), today=await organization_today(db, organization_id))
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
    search: str = "",
    status: str | None = None,
) -> list[Employee]:
    from sqlalchemy.orm import selectinload
    statement = (
        select(Employee)
        .options(selectinload(Employee.employment_records))
        .where(*employee_filters(organization_id, search, status))
        .order_by(Employee.first_name, Employee.last_name, Employee.id)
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
    if "reporting_manager_id" in employment_fields:
        await validate_manager(db, organization_id, employee.id, manager_id)
    if "joined_on" in employment_fields and current_employment:
        proposed = employment_fields["joined_on"] or current_employment.started_on
        if any(item.id != current_employment.id and item.ended_on and item.ended_on > proposed for item in employee.employment_records):
            raise ValueError("Employment periods cannot overlap; joining must follow the previous exit date")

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
        current_employment.ended_on = current_employment.ended_on or await organization_today(db, organization_id)

    if current_employment:
        validate_period(current_employment.started_on, current_employment.ended_on,
                        current_employment.probation_end_date, current_employment.confirmation_date, today=await organization_today(db, organization_id))
    await db.flush()
    await db.refresh(employee)

    return employee


def employee_filters(organization_id, search="", status=None):
    conditions = [Employee.organization_id == organization_id]
    if status:
        conditions.append(Employee.status == status)
    if search.strip():
        needle = "%" + search.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        conditions.append(or_(*(column.ilike(needle, escape="!") for column in (
            Employee.employee_code, Employee.display_name, Employee.phone, Employee.email,
            func.concat_ws(" ", Employee.first_name, Employee.last_name))), Employee.id.in_(select(EmployeeEmployment.employee_id).where(EmployeeEmployment.organization_id == organization_id, EmployeeEmployment.status == "ACTIVE", EmployeeEmployment.department.ilike(needle, escape="!")))))
    return conditions
