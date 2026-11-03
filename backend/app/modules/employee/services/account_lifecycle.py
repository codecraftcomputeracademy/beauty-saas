from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_user_link import EmployeeUserLink
from app.modules.identity.models.user import User
from app.modules.organization.models.organization import Organization
from app.modules.identity.services.user_management_service import UserManagementService


async def create_employee_login(session: AsyncSession, organization_id: UUID, employee: Employee, actor_user_id: UUID, username: str, temporary_password: str) -> User:
    if employee.status != "ACTIVE":
        raise HTTPException(status_code=409, detail="Activate the employee through the rehire workflow before creating a login")
    if employee.user_id is not None:
        raise HTTPException(status_code=409, detail="This employee already has an active login account")
    user = await UserManagementService(session).create_user(organization_id, username, temporary_password, principal_type="EMPLOYEE")
    user.force_password_change = True
    employee.user_id = user.id
    session.add(EmployeeUserLink(organization_id=organization_id, employee_id=employee.id, user_id=user.id, created_by_user_id=actor_user_id))
    await session.flush()
    return user


async def deactivate_employee_login(session: AsyncSession, organization_id: UUID, employee: Employee, reason: str) -> None:
    user_id = employee.user_id
    if user_id is None:
        return
    organization = (await session.execute(select(Organization).where(Organization.id == organization_id))).scalar_one_or_none()
    if organization and organization.administrator_user_id == user_id:
        raise HTTPException(status_code=409, detail="Transfer organization ownership before deactivating its employee account")
    user = (await session.execute(select(User).where(User.id == user_id, User.organization_id == organization_id).with_for_update())).scalar_one_or_none()
    if user:
        user.status = "INACTIVE"
    link = (await session.execute(select(EmployeeUserLink).where(EmployeeUserLink.organization_id == organization_id, EmployeeUserLink.employee_id == employee.id, EmployeeUserLink.user_id == user_id, EmployeeUserLink.ended_at.is_(None)).with_for_update())).scalar_one_or_none()
    if link:
        link.ended_at = datetime.now(timezone.utc)
        link.ended_reason = reason[:200]
    employee.user_id = None
    await session.flush()


async def start_employment(session: AsyncSession, organization_id: UUID, employee: Employee, employment_values: dict, actor_user_id: UUID, username: str, temporary_password: str):
    if employee.status == "ACTIVE":
        raise HTTPException(status_code=409, detail="Only an inactive employee can be rehired")
    if employee.user_id is not None:
        await deactivate_employee_login(session, organization_id, employee, "New employment period")
    started_on = employment_values.pop("joined_on", None) or date.today()
    employment_values.pop("exit_date", None)
    from app.modules.employee.models.employee_employment import EmployeeEmployment
    employment = EmployeeEmployment(organization_id=organization_id, employee_id=employee.id, started_on=started_on, status="ACTIVE", **employment_values)
    session.add(employment)
    employee.status = "ACTIVE"
    user = await create_employee_login(session, organization_id, employee, actor_user_id, username, temporary_password)
    await session.flush()
    return employment, user
