from app.modules.employee.services.workforce_integrity import validate_reserved_work, open_allocations, organization_today
from app.modules.employee.services.workforce_integrity import review_employee_write, audit_workforce, lock_hierarchy, review_headers
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, delete, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.infrastructure.storage import create_storage_backend
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.skill import Skill
from app.modules.employee.models.designation import Designation
from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
from app.modules.employee.models.employee_compensation import EmployeeCompensation
from app.modules.employee.models.employee_document import EmployeeDocument
from app.modules.employee.models.employee_emergency_contact import EmployeeEmergencyContact
from app.modules.employee.models.employee_designation import EmployeeDesignation
from app.modules.employee.models.employee_service_assignment import EmployeeServiceAssignment
from app.modules.employee.models.employee_skill import EmployeeSkill
from app.modules.identity.models.user import User
from app.modules.employee.schemas.employee import EmployeeLoginCreate
from app.modules.employee.services.account_lifecycle import create_employee_login
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.services.role_assignment_service import RoleAssignmentService
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.employee_work_schedule import EmployeeWorkSchedule
from app.modules.scheduling.models.employee_schedule_exception import EmployeeScheduleException, EmployeeScheduleExceptionType

router = APIRouter(prefix="/employees", tags=["Employee Management"])

class IdList(BaseModel):
    ids: list[UUID] = Field(max_length=100)

class BranchAssignmentIn(BaseModel):
    branch_id: UUID
    from_date: date = Field(default_factory=date.today)

class BranchAssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    branch_id: UUID
    from_date: date
    to_date: date | None
    status: str

class ScheduleIn(BaseModel):
    branch_id: UUID
    day_of_week: int = Field(ge=0, le=6, description="Monday=0, Sunday=6")
    starts_at: time
    ends_at: time
    break_starts_at: time | None = None
    break_ends_at: time | None = None

    @model_validator(mode="after")
    def valid_times(self):
        if self.starts_at >= self.ends_at:
            raise ValueError("Shift start must be before shift end")
        if (self.break_starts_at is None) != (self.break_ends_at is None):
            raise ValueError("Both break start and break end are required")
        if self.break_starts_at and self.break_ends_at:
            if not (self.starts_at <= self.break_starts_at < self.break_ends_at <= self.ends_at):
                raise ValueError("Break must fall within the working shift")
        return self

class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    branch_id: UUID
    day_of_week: int
    starts_at: time
    ends_at: time
    break_starts_at: time | None
    break_ends_at: time | None

class ScheduleExceptionIn(BaseModel):
    branch_id: UUID
    exception_date: date
    exception_type: Literal["OFF", "WORK"]
    starts_at: time | None = None
    ends_at: time | None = None
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_exception(self):
        if self.exception_type == "OFF":
            if (self.starts_at is None) != (self.ends_at is None):
                raise ValueError("For a partial-day off, both start and end times are required")
            if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
                raise ValueError("Exception start must be before end")
        elif self.starts_at is None or self.ends_at is None or self.starts_at >= self.ends_at:
            raise ValueError("A work override requires a valid start and end time")
        return self

class ServiceAssignmentIn(BaseModel):
    branch_id: UUID
    service_id: UUID
    skill_level: str | None = Field(default=None, max_length=30)
    from_date: date | None = None

class SkillAssignmentIn(BaseModel):
    skill_id: UUID
    from_date: date = Field(default_factory=date.today)

class DesignationAssignmentIn(BaseModel):
    designation_id: UUID | None = None
    from_date: date | None = None

class CompensationIn(BaseModel):
    pay_type: Literal["HOURLY", "DAILY", "WEEKLY", "MONTHLY", "COMMISSION", "MIXED"] = "MONTHLY"
    base_salary: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("999999999"))
    service_commission_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    product_commission_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    effective_from: date = Field(default_factory=date.today)
    effective_to: date | None = None

class EmergencyContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    relationship: str = Field(min_length=1, max_length=50)
    phone: str = Field(min_length=1, max_length=30)
    alternate_phone: str | None = Field(default=None, max_length=30)

class RoleAssignmentIn(BaseModel):
    role_id: UUID
    branch_id: UUID | None = None

class RoleAssignmentStatusIn(BaseModel):
    status: Literal["ACTIVE", "INACTIVE"]

async def _employee(session: AsyncSession, org_id: UUID, employee_id: UUID) -> Employee:
    result = await session.execute(select(Employee).where(Employee.id == employee_id, Employee.organization_id == org_id))
    employee = result.scalar_one_or_none()
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee

async def _ensure_branch(session: AsyncSession, org_id: UUID, branch_id: UUID) -> Branch:
    result = await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == org_id, Branch.status == "ACTIVE"))
    branch = result.scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=422, detail="Branch is not active or does not belong to this organization")
    return branch

async def _ensure_branch_assigned(session: AsyncSession, org_id: UUID, employee_id: UUID, branch_id: UUID) -> None:
    employee = await _employee(session, org_id, employee_id)
    if employee.status != "ACTIVE":
        raise HTTPException(409, "Rehire the employee before assigning operational work")
    await _ensure_branch(session, org_id, branch_id)
    result = await session.execute(select(EmployeeBranchAssignment.id).where(EmployeeBranchAssignment.organization_id == org_id, EmployeeBranchAssignment.employee_id == employee_id, EmployeeBranchAssignment.branch_id == branch_id, EmployeeBranchAssignment.status == "ACTIVE", EmployeeBranchAssignment.to_date.is_(None)))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=422, detail="Assign this employee to the branch before configuring its schedule or services")

@router.get("/lookups/workspace", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_workspace_options(current: CurrentUserContext = Depends(get_current_user_context),
                                     session: AsyncSession = Depends(get_db_session)):
    from app.modules.configuration.services.workflow_availability import workflow_enabled
    return {"compensation_available": await workflow_enabled(session, current.organization_id, "EMPLOYEE_COMPENSATION_VIEW")}


@router.get("/lookups/users", dependencies=[Depends(require_permission("USER_VIEW"))])
async def employee_user_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(User).where(User.organization_id == current.organization_id, User.status == "ACTIVE").order_by(User.username))
    return [{"id": str(x.id), "username": x.username} for x in result.scalars().all()]

@router.get("/lookups/roles", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def employee_role_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Role).where(Role.status == "ACTIVE", Role.organization_id == current.organization_id, Role.role_type == "CUSTOM").order_by(Role.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "scope": "SYSTEM" if x.organization_id is None else "ORGANIZATION"} for x in result.scalars().all()]

@router.get("/{employee_id}/user-account", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def get_employee_user_account(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.user_id is None: return {"user_id": None, "username": None, "principal_type": None, "status": None, "roles": []}
    user_result = await session.execute(select(User).where(User.id == employee.user_id, User.organization_id == current.organization_id))
    user = user_result.scalar_one_or_none()
    role_result = await session.execute(select(RoleAssignment, Role.name, Role.code).join(Role, Role.id == RoleAssignment.role_id).where(RoleAssignment.organization_id == current.organization_id, RoleAssignment.user_id == employee.user_id, RoleAssignment.status == "ACTIVE", or_(Role.organization_id.is_(None), Role.organization_id == current.organization_id)).order_by(Role.name))
    roles = [{"id": str(a.id), "role_id": str(a.role_id), "role_name": name, "role_code": code, "branch_id": str(a.branch_id) if a.branch_id else None} for a, name, code in role_result.all()]
    return {"user_id": str(user.id) if user else None, "username": user.username if user else None, "principal_type": user.principal_type if user else None, "status": user.status if user else None, "employee_name": employee.display_name or f"{employee.first_name} {employee.last_name or ''}".strip(), "roles": roles}

@router.post("/{employee_id}/user-account", status_code=201, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(require_permission("USER_CREATE")), Depends(review_employee_write)])
async def set_employee_user_account(employee_id: UUID, request: EmployeeLoginCreate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee_result = await session.execute(
        select(Employee)
        .where(
            Employee.id == employee_id,
            Employee.organization_id == current.organization_id,
        )
        .with_for_update()
    )
    employee = employee_result.scalar_one_or_none()
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    try:
        await create_employee_login(
            session,
            current.organization_id,
            employee,
            current.user_id,
            request.username,
            request.temporary_password,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="A login account already exists for this employee or the username is already taken",
        ) from exc
    return await get_employee_user_account(employee_id, current, session)

@router.post("/{employee_id}/role-assignments", status_code=201, dependencies=[Depends(require_permission("ROLE_ASSIGN")), Depends(review_employee_write)])
async def assign_employee_role(employee_id: UUID, request: RoleAssignmentIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.user_id is None: raise HTTPException(status_code=422, detail="Link an active user account to the employee before assigning roles")
    role_result = await session.execute(select(Role).where(Role.id == request.role_id, Role.status == "ACTIVE", Role.organization_id == current.organization_id, Role.role_type == "CUSTOM"))
    if role_result.scalar_one_or_none() is None: raise HTTPException(status_code=422, detail="Role is not active or available to this organization")
    if request.branch_id is not None: await _ensure_branch_assigned(session, current.organization_id, employee_id, request.branch_id)
    service = RoleAssignmentService(session)
    try:
        assignment = await service.assign_role(organization_id=current.organization_id, actor_user_id=current.user_id, target_user_id=employee.user_id, role_id=request.role_id, branch_id=request.branch_id)
        await session.commit()
        await session.refresh(assignment)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Role assignment conflicts with an existing assignment") from exc
    return {"id": str(assignment.id), "role_id": str(assignment.role_id), "branch_id": str(assignment.branch_id) if assignment.branch_id else None, "status": assignment.status}

@router.patch("/{employee_id}/role-assignments/{assignment_id}", dependencies=[Depends(require_permission("ROLE_ASSIGN")), Depends(review_employee_write)])
async def update_employee_role_assignment(employee_id: UUID, assignment_id: UUID, request: RoleAssignmentStatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.user_id is None: raise HTTPException(status_code=404, detail="Employee has no linked user account")
    check = await session.execute(select(RoleAssignment.id).where(RoleAssignment.id == assignment_id, RoleAssignment.organization_id == current.organization_id, RoleAssignment.user_id == employee.user_id))
    if check.scalar_one_or_none() is None: raise HTTPException(status_code=404, detail="Role assignment not found for this employee")
    service = RoleAssignmentService(session)
    try:
        assignment = await service.set_assignment_status(current.organization_id, assignment_id, request.status, current.user_id)
        await session.commit()
        return {"id": str(assignment.id), "role_id": str(assignment.role_id), "branch_id": str(assignment.branch_id) if assignment.branch_id else None, "status": assignment.status}
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/lookups/branches", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_branch_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Branch).where(Branch.organization_id == current.organization_id, Branch.status == "ACTIVE").order_by(Branch.name))
    return [{"id": str(x.id), "code": x.code, "name": x.display_name or x.name} for x in result.scalars().all()]

@router.get("/lookups/services", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_service_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Service).where(Service.organization_id == current.organization_id, Service.status == "ACTIVE").order_by(Service.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "duration_minutes": x.duration_minutes} for x in result.scalars().all()]

@router.get("/lookups/skills", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_skill_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Skill).where(Skill.organization_id == current.organization_id, Skill.status == "ACTIVE").order_by(Skill.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name} for x in result.scalars().all()]

@router.get("/lookups/designations", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_designation_options(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Designation).where(Designation.organization_id == current.organization_id, Designation.status == "ACTIVE").order_by(Designation.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name} for x in result.scalars().all()]

@router.get("/{employee_id}/branches", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_employee_branches(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeBranchAssignment, Branch.name, Branch.display_name).join(Branch, (Branch.id == EmployeeBranchAssignment.branch_id) & (Branch.organization_id == EmployeeBranchAssignment.organization_id)).where(EmployeeBranchAssignment.organization_id == current.organization_id, EmployeeBranchAssignment.employee_id == employee_id, EmployeeBranchAssignment.status == "ACTIVE", EmployeeBranchAssignment.to_date.is_(None)).order_by(Branch.name)
    result = await session.execute(q)
    return [{"id": str(a.id), "branch_id": str(a.branch_id), "branch_name": display or name, "from_date": a.from_date.isoformat(), "to_date": None, "status": a.status} for a, name, display in result.all()]

@router.put("/{employee_id}/branches", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def replace_employee_branches(employee_id: UUID, request: IdList, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.status != "ACTIVE": raise HTTPException(409, "Rehire the employee before assigning branches")
    ids = list(dict.fromkeys(request.ids))
    for branch_id in ids: await _ensure_branch(session, current.organization_id, branch_id)
    today = await organization_today(session, current.organization_id)
    existing_result = await session.execute(select(EmployeeBranchAssignment).where(EmployeeBranchAssignment.organization_id == current.organization_id, EmployeeBranchAssignment.employee_id == employee_id, EmployeeBranchAssignment.status == "ACTIVE", EmployeeBranchAssignment.to_date.is_(None)))
    existing = list(existing_result.scalars().all())
    existing_ids = {x.branch_id for x in existing}
    for assignment in existing:
        if assignment.branch_id not in ids:
            assignment.to_date = max(today, assignment.from_date)
            assignment.status = "INACTIVE"
            await session.execute(delete(EmployeeWorkSchedule).where(EmployeeWorkSchedule.organization_id == current.organization_id, EmployeeWorkSchedule.employee_id == employee_id, EmployeeWorkSchedule.branch_id == assignment.branch_id))
            for service in (await session.execute(select(EmployeeServiceAssignment).where(
                EmployeeServiceAssignment.organization_id == current.organization_id,
                EmployeeServiceAssignment.employee_id == employee_id,
                EmployeeServiceAssignment.branch_id == assignment.branch_id,
                EmployeeServiceAssignment.to_date.is_(None)))).scalars():
                service.status = "INACTIVE"
                service.to_date = max(today, service.from_date)
            await session.execute(delete(EmployeeScheduleException).where(EmployeeScheduleException.organization_id == current.organization_id, EmployeeScheduleException.employee_id == employee_id, EmployeeScheduleException.branch_id == assignment.branch_id))
    for branch_id in ids:
        if branch_id not in existing_ids:
            session.add(EmployeeBranchAssignment(organization_id=current.organization_id, employee_id=employee_id, branch_id=branch_id, from_date=today, status="ACTIVE"))
    await validate_reserved_work(session, current.organization_id, employee_id)
    await session.commit()
    return await list_employee_branches(employee_id, current, session)

@router.get("/{employee_id}/schedules", response_model=list[ScheduleOut], dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_employee_schedules(employee_id: UUID, branch_id: UUID | None = None, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeWorkSchedule).where(EmployeeWorkSchedule.organization_id == current.organization_id, EmployeeWorkSchedule.employee_id == employee_id)
    if branch_id:
        await _ensure_branch_assigned(session, current.organization_id, employee_id, branch_id)
        q = q.where(EmployeeWorkSchedule.branch_id == branch_id)
    result = await session.execute(q.order_by(EmployeeWorkSchedule.branch_id, EmployeeWorkSchedule.day_of_week, EmployeeWorkSchedule.starts_at))
    return list(result.scalars().all())

@router.put("/{employee_id}/schedules", response_model=list[ScheduleOut], dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def replace_employee_schedules(employee_id: UUID, schedules: list[ScheduleIn], current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    if len(schedules) > 100: raise HTTPException(status_code=422, detail="Too many schedule rows")
    from app.modules.employee.services.workforce_schedule import validate_schedules
    branch_ids = {x.branch_id for x in schedules}
    for branch_id in branch_ids: await _ensure_branch_assigned(session, current.organization_id, employee_id, branch_id)
    timezones = {branch_id: (await _ensure_branch(session, current.organization_id, branch_id)).timezone for branch_id in branch_ids}
    validate_schedules(schedules, timezones)
    await session.execute(delete(EmployeeWorkSchedule).where(EmployeeWorkSchedule.organization_id == current.organization_id, EmployeeWorkSchedule.employee_id == employee_id))
    for item in schedules:
        session.add(EmployeeWorkSchedule(organization_id=current.organization_id, employee_id=employee_id, branch_id=item.branch_id, day_of_week=item.day_of_week, starts_at=item.starts_at, ends_at=item.ends_at, break_starts_at=item.break_starts_at, break_ends_at=item.break_ends_at))
    await validate_reserved_work(session, current.organization_id, employee_id)
    await session.commit()
    return await list_employee_schedules(employee_id, None, current, session)

@router.get("/{employee_id}/schedule-exceptions", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_employee_schedule_exceptions(employee_id: UUID, from_date: date | None = None, to_date: date | None = None, branch_id: UUID | None = None, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    if from_date and to_date and to_date < from_date: raise HTTPException(status_code=422, detail="to_date cannot precede from_date")
    q = select(EmployeeScheduleException).where(EmployeeScheduleException.organization_id == current.organization_id, EmployeeScheduleException.employee_id == employee_id)
    if from_date: q = q.where(EmployeeScheduleException.exception_date >= from_date)
    if to_date: q = q.where(EmployeeScheduleException.exception_date <= to_date)
    if branch_id:
        await _ensure_branch_assigned(session, current.organization_id, employee_id, branch_id)
        q = q.where(EmployeeScheduleException.branch_id == branch_id)
    rows = (await session.execute(q.order_by(EmployeeScheduleException.exception_date, EmployeeScheduleException.branch_id))).scalars().all()
    return [{"id": str(x.id), "branch_id": str(x.branch_id), "exception_date": x.exception_date.isoformat(), "exception_type": x.exception_type.value, "starts_at": x.starts_at.isoformat() if x.starts_at else None, "ends_at": x.ends_at.isoformat() if x.ends_at else None, "reason": x.reason} for x in rows]

@router.post("/{employee_id}/schedule-exceptions", status_code=201, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def create_employee_schedule_exception(employee_id: UUID, request: ScheduleExceptionIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    await _ensure_branch_assigned(session, current.organization_id, employee_id, request.branch_id)
    row = EmployeeScheduleException(organization_id=current.organization_id, employee_id=employee_id, branch_id=request.branch_id, exception_date=request.exception_date, exception_type=EmployeeScheduleExceptionType(request.exception_type), starts_at=request.starts_at, ends_at=request.ends_at, reason=request.reason)
    session.add(row)
    try:
        await validate_reserved_work(session, current.organization_id, employee_id)
        await session.commit(); await session.refresh(row)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Could not save schedule exception") from exc
    return {"id": str(row.id), "branch_id": str(row.branch_id), "exception_date": row.exception_date.isoformat(), "exception_type": row.exception_type.value, "starts_at": row.starts_at.isoformat() if row.starts_at else None, "ends_at": row.ends_at.isoformat() if row.ends_at else None, "reason": row.reason}

@router.delete("/{employee_id}/schedule-exceptions/{exception_id}", status_code=204, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def delete_employee_schedule_exception(employee_id: UUID, exception_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeScheduleException).where(EmployeeScheduleException.id == exception_id, EmployeeScheduleException.employee_id == employee_id, EmployeeScheduleException.organization_id == current.organization_id)
    row = (await session.execute(q)).scalar_one_or_none()
    if row is None: raise HTTPException(status_code=404, detail="Schedule exception not found")
    await session.delete(row)
    await validate_reserved_work(session, current.organization_id, employee_id)
    await session.commit(); return Response(status_code=204, headers=review_headers(session))

@router.get("/{employee_id}/skills", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_employee_skills(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeSkill, Skill.name).join(Skill, (Skill.id == EmployeeSkill.skill_id) & (Skill.organization_id == EmployeeSkill.organization_id)).where(EmployeeSkill.organization_id == current.organization_id, EmployeeSkill.employee_id == employee_id, EmployeeSkill.to_date.is_(None), EmployeeSkill.status == "ACTIVE").order_by(Skill.name)
    result = await session.execute(q)
    return [{"id": str(a.id), "skill_id": str(a.skill_id), "name": name, "from_date": a.from_date.isoformat()} for a, name in result.all()]

@router.put("/{employee_id}/skills", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def replace_employee_skills(employee_id: UUID, request: IdList, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    ids = list(dict.fromkeys(request.ids))
    if ids:
        found = await session.execute(select(Skill.id).where(Skill.organization_id == current.organization_id, Skill.status == "ACTIVE", Skill.id.in_(ids)))
        if set(found.scalars().all()) != set(ids): raise HTTPException(status_code=422, detail="One or more skills are invalid")
    today = await organization_today(session, current.organization_id)
    old_result = await session.execute(select(EmployeeSkill).where(EmployeeSkill.organization_id == current.organization_id, EmployeeSkill.employee_id == employee_id, EmployeeSkill.to_date.is_(None), EmployeeSkill.status == "ACTIVE"))
    old = list(old_result.scalars().all()); old_ids = {x.skill_id for x in old}
    for x in old:
        if x.skill_id not in ids: x.to_date = today; x.status = "INACTIVE"
    for skill_id in ids:
        if skill_id not in old_ids: session.add(EmployeeSkill(organization_id=current.organization_id, employee_id=employee_id, skill_id=skill_id, from_date=today, status="ACTIVE"))
    await validate_reserved_work(session, current.organization_id, employee_id)
    await session.commit()
    return await list_employee_skills(employee_id, current, session)

@router.get("/{employee_id}/designation", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def get_employee_designation(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeDesignation, Designation.name).join(Designation, (Designation.id == EmployeeDesignation.designation_id) & (Designation.organization_id == EmployeeDesignation.organization_id)).where(EmployeeDesignation.organization_id == current.organization_id, EmployeeDesignation.employee_id == employee_id, EmployeeDesignation.to_date.is_(None)).order_by(EmployeeDesignation.from_date.desc())
    result = await session.execute(q); row = result.first()
    if not row: return None
    a, name = row
    return {"id": str(a.id), "designation_id": str(a.designation_id), "name": name, "from_date": a.from_date.isoformat()}

@router.put("/{employee_id}/designation", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def set_employee_designation(employee_id: UUID, request: DesignationAssignmentIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.status != "ACTIVE": raise HTTPException(409, "Rehire the employee before setting a designation")
    request.from_date = request.from_date or await organization_today(session, current.organization_id)
    if request.designation_id is not None:
        d = await session.execute(select(Designation).where(Designation.id == request.designation_id, Designation.organization_id == current.organization_id, Designation.status == "ACTIVE"))
        if d.scalar_one_or_none() is None: raise HTTPException(status_code=422, detail="Designation is invalid")
    old_result = await session.execute(select(EmployeeDesignation).where(EmployeeDesignation.organization_id == current.organization_id, EmployeeDesignation.employee_id == employee_id, EmployeeDesignation.to_date.is_(None)))
    old_rows = list(old_result.scalars())
    if len(old_rows) == 1 and old_rows[0].designation_id == request.designation_id:
        await session.commit()
        return await get_employee_designation(employee_id, current, session)
    for old in old_rows:
        if old.from_date > request.from_date:
            raise HTTPException(422, "Designation change cannot precede the current period")
        old.to_date = request.from_date
    await session.flush()
    if request.designation_id is not None:
        session.add(EmployeeDesignation(organization_id=current.organization_id, employee_id=employee_id, designation_id=request.designation_id, from_date=request.from_date))
    await session.commit()
    return await get_employee_designation(employee_id, current, session)

@router.get("/{employee_id}/services", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_employee_services(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeServiceAssignment, Service.name, Branch.name, Branch.display_name).join(Service, (Service.id == EmployeeServiceAssignment.service_id) & (Service.organization_id == EmployeeServiceAssignment.organization_id)).join(Branch, (Branch.id == EmployeeServiceAssignment.branch_id) & (Branch.organization_id == EmployeeServiceAssignment.organization_id)).where(EmployeeServiceAssignment.organization_id == current.organization_id, EmployeeServiceAssignment.employee_id == employee_id, EmployeeServiceAssignment.status == "ACTIVE", EmployeeServiceAssignment.to_date.is_(None)).order_by(Branch.name, Service.name)
    result = await session.execute(q)
    return [{"id": str(a.id), "branch_id": str(a.branch_id), "branch_name": display or branch_name, "service_id": str(a.service_id), "service_name": service_name, "skill_level": a.skill_level, "from_date": a.from_date.isoformat()} for a, service_name, branch_name, display in result.all()]

@router.put("/{employee_id}/services", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def replace_employee_services(employee_id: UUID, assignments: list[ServiceAssignmentIn], current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    if len(assignments) > 200: raise HTTPException(status_code=422, detail="Too many service assignments")
    today = await organization_today(session, current.organization_id)
    seen = set()
    for item in assignments:
        item.from_date = item.from_date or today
        key = (item.branch_id, item.service_id)
        if key in seen: raise HTTPException(status_code=422, detail="Duplicate branch/service assignment")
        seen.add(key)
        await _ensure_branch_assigned(session, current.organization_id, employee_id, item.branch_id)
        q = select(BranchService.id).where(BranchService.organization_id == current.organization_id, BranchService.branch_id == item.branch_id, BranchService.service_id == item.service_id, BranchService.status.is_(True))
        if (await session.execute(q)).scalar_one_or_none() is None: raise HTTPException(status_code=422, detail="Service is not enabled at the selected branch")
    old = list((await session.execute(select(EmployeeServiceAssignment).where(
        EmployeeServiceAssignment.organization_id == current.organization_id,
        EmployeeServiceAssignment.employee_id == employee_id,
        EmployeeServiceAssignment.status == "ACTIVE", EmployeeServiceAssignment.to_date.is_(None)))).scalars())
    requested = {(item.branch_id, item.service_id): item for item in assignments}
    previous = {(item.branch_id, item.service_id): item for item in old}
    removed = set(previous) - set(requested)
    for key, item in previous.items():
        if key not in requested or item.skill_level != requested[key].skill_level:
            item.status = "INACTIVE"
            item.to_date = max(today, item.from_date)
    await session.flush()
    for key, item in requested.items():
        if key not in previous or previous[key].status != "ACTIVE":
            session.add(EmployeeServiceAssignment(organization_id=current.organization_id,
                employee_id=employee_id, **item.model_dump(), status="ACTIVE"))
    await validate_reserved_work(session, current.organization_id, employee_id, removed)
    await session.commit()
    return await list_employee_services(employee_id, current, session)

@router.get("/{employee_id}/compensation", dependencies=[Depends(require_permission("EMPLOYEE_COMPENSATION_VIEW"))])
async def get_employee_compensation(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeCompensation).where(EmployeeCompensation.organization_id == current.organization_id, EmployeeCompensation.employee_id == employee_id).order_by(EmployeeCompensation.effective_from.desc())
    rows = (await session.execute(q)).scalars().all()
    return rows

@router.put("/{employee_id}/compensation", dependencies=[Depends(require_permission("EMPLOYEE_COMPENSATION_MANAGE")), Depends(review_employee_write)])
async def set_employee_compensation(employee_id: UUID, request: CompensationIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    if request.effective_to and request.effective_to < request.effective_from: raise HTTPException(status_code=422, detail="Effective end date cannot precede start date")
    from datetime import timedelta
    employee = await _employee(session, current.organization_id, employee_id)
    if employee.status != "ACTIVE":
        raise HTTPException(409, "Rehire the employee before setting compensation")
    rows = list((await session.execute(select(EmployeeCompensation).where(
        EmployeeCompensation.organization_id == current.organization_id,
        EmployeeCompensation.employee_id == employee_id))).scalars())
    for previous in rows:
        if previous.effective_from < request.effective_from and previous.effective_to is None:
            previous.effective_to = request.effective_from - timedelta(days=1)
        elif previous.effective_from <= (request.effective_to or date.max) and (previous.effective_to or date.max) >= request.effective_from:
            raise HTTPException(409, "Compensation periods cannot overlap. Review the existing period dates.")
    row = EmployeeCompensation(organization_id=current.organization_id, employee_id=employee_id, **request.model_dump())
    session.add(row); await session.commit(); await session.refresh(row)
    return row

@router.get("/{employee_id}/emergency-contact", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def get_emergency_contact(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeEmergencyContact).where(EmployeeEmergencyContact.organization_id == current.organization_id, EmployeeEmergencyContact.employee_id == employee_id).order_by(EmployeeEmergencyContact.created_at.desc())
    row = (await session.execute(q)).scalars().first()
    return row

@router.put("/{employee_id}/emergency-contact", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)])
async def set_emergency_contact(employee_id: UUID, request: EmergencyContactIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeEmergencyContact).where(EmployeeEmergencyContact.organization_id == current.organization_id, EmployeeEmergencyContact.employee_id == employee_id)
    row = (await session.execute(q)).scalars().first()
    if row:
        for k, v in request.model_dump().items(): setattr(row, k, v)
    else:
        row = EmployeeEmergencyContact(organization_id=current.organization_id, employee_id=employee_id, **request.model_dump()); session.add(row)
    await session.commit(); await session.refresh(row); return row

@router.get("/{employee_id}/documents", dependencies=[Depends(require_permission("EMPLOYEE_DOCUMENT_VIEW"))])
async def list_employee_documents(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeDocument).where(EmployeeDocument.organization_id == current.organization_id, EmployeeDocument.employee_id == employee_id).order_by(EmployeeDocument.uploaded_at.desc())
    rows = (await session.execute(q)).scalars().all()
    return [_document_payload(row) for row in rows]

def _document_payload(row: EmployeeDocument):
    return {"id": str(row.id), "document_type": row.document_type, "file_name": row.file_name, "content_type": row.content_type, "size_bytes": row.size_bytes, "expires_on": row.expires_on.isoformat() if row.expires_on else None, "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at else None}

@router.post("/{employee_id}/documents", status_code=201, dependencies=[Depends(require_permission("EMPLOYEE_DOCUMENT_MANAGE")), Depends(review_employee_write)])
async def upload_employee_document(employee_id: UUID, document_type: str = Form(..., min_length=1, max_length=50), expires_on: date | None = Form(default=None), file: UploadFile = File(...), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    content = await file.read(10 * 1024 * 1024 + 1)
    if not content: raise HTTPException(status_code=400, detail="Document cannot be empty")
    if len(content) > 10 * 1024 * 1024: raise HTTPException(status_code=413, detail="Document must not exceed 10 MB")
    filename = Path(file.filename or "document").name
    suffix = Path(filename).suffix.lower()
    allowed = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".xlsx", ".txt"}
    if suffix not in allowed: raise HTTPException(status_code=415, detail="Allowed document types: PDF, PNG, JPG, WEBP, DOCX, XLSX, TXT")
    signatures = {".pdf": content.startswith(b"%PDF-"), ".png": content.startswith(b"\x89PNG\r\n\x1a\n"), ".jpg": content.startswith(b"\xff\xd8\xff"), ".jpeg": content.startswith(b"\xff\xd8\xff"), ".webp": len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP", ".docx": content.startswith(b"PK\x03\x04"), ".xlsx": content.startswith(b"PK\x03\x04"), ".txt": b"\x00" not in content}
    if not signatures[suffix]: raise HTTPException(status_code=415, detail="File content does not match its extension")
    mime_types = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".txt": "text/plain; charset=utf-8"}
    storage = create_storage_backend()
    try:
        key = await storage.save_document(current.organization_id, content, suffix)
    except (AttributeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Document storage is not configured for this file type") from exc
    row = EmployeeDocument(organization_id=current.organization_id, employee_id=employee_id, document_type=document_type, file_name=filename, storage_key=key, content_type=mime_types[suffix], size_bytes=len(content), expires_on=expires_on)
    session.add(row)
    try:
        await session.commit(); await session.refresh(row)
    except Exception:
        await session.rollback()
        try: await storage.delete(current.organization_id, key)
        except Exception: pass
        raise
    finally:
        await file.close()
    return _document_payload(row)

@router.get("/{employee_id}/documents/{document_id}/download", dependencies=[Depends(require_permission("EMPLOYEE_DOCUMENT_VIEW"))])
async def download_employee_document(employee_id: UUID, document_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeDocument).where(EmployeeDocument.id == document_id, EmployeeDocument.employee_id == employee_id, EmployeeDocument.organization_id == current.organization_id)
    row = (await session.execute(q)).scalar_one_or_none()
    if row is None: raise HTTPException(status_code=404, detail="Employee document not found")
    storage = create_storage_backend()
    try: content = await storage.read_document(current.organization_id, row.storage_key)
    except (AttributeError, FileNotFoundError, ValueError): raise HTTPException(status_code=404, detail="Document not found") from None
    return Response(content=content, media_type=row.content_type, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.file_name)}", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

@router.delete("/{employee_id}/documents/{document_id}", status_code=204, dependencies=[Depends(require_permission("EMPLOYEE_DOCUMENT_MANAGE")), Depends(review_employee_write)])
async def delete_employee_document(employee_id: UUID, document_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _employee(session, current.organization_id, employee_id)
    q = select(EmployeeDocument).where(EmployeeDocument.id == document_id, EmployeeDocument.employee_id == employee_id, EmployeeDocument.organization_id == current.organization_id)
    row = (await session.execute(q)).scalar_one_or_none()
    if row is None: raise HTTPException(status_code=404, detail="Employee document not found")
    storage = create_storage_backend()
    await session.delete(row); await session.commit()
    try: await storage.delete(current.organization_id, row.storage_key)
    except Exception: pass
    return Response(status_code=204, headers=review_headers(session))

@router.get("/{employee_id}/history", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def employee_history(employee_id: UUID, current: CurrentUserContext = Depends(get_current_user_context),
                           session: AsyncSession = Depends(get_db_session)):
    employee = await _employee(session, current.organization_id, employee_id)
    from app.modules.employee.models.employee_employment import EmployeeEmployment
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    periods = (await session.execute(select(EmployeeEmployment).where(
        EmployeeEmployment.organization_id == current.organization_id, EmployeeEmployment.employee_id == employee_id
    ).order_by(EmployeeEmployment.started_on.desc(), EmployeeEmployment.created_at.desc()))).scalars().all()
    branches = (await session.execute(select(EmployeeBranchAssignment, Branch.name).join(
        Branch, Branch.id == EmployeeBranchAssignment.branch_id).where(
        EmployeeBranchAssignment.organization_id == current.organization_id,
        EmployeeBranchAssignment.employee_id == employee_id).order_by(EmployeeBranchAssignment.created_at.desc()))).all()
    events = (await session.execute(select(ConfigurationAuditEvent).where(
        ConfigurationAuditEvent.organization_id == current.organization_id,
        ConfigurationAuditEvent.subject_key == f"employee:{employee_id}",
        ConfigurationAuditEvent.action.in_(["WORKFORCE_UPDATED", "WORKFORCE_CREATED"])
    ).order_by(ConfigurationAuditEvent.created_at.desc(), ConfigurationAuditEvent.id.desc()).limit(50))).scalars().all()
    work = await open_allocations(session, current.organization_id, employee_id)
    return {"updated_at": employee.updated_at, "employment_records": [
        {"id": p.id, "started_on": p.started_on, "ended_on": p.ended_on, "status": p.status,
         "department": p.department, "employment_type": p.employment_type} for p in periods],
        "branch_history": [{"id": a.id, "branch_name": name, "from_date": a.from_date,
            "to_date": a.to_date, "status": a.status} for a, name in branches],
        "open_work_total": len(work),
        "open_work": [{"appointment_id": line.appointment_id, "branch_id": branch.id,
            "branch_name": branch.display_name or branch.name, "branch_timezone": branch.timezone, "scheduled_start": line.scheduled_start,
            "status": line.status} for line, branch in work[:25]],
        "events": [{"id": e.id, "action": e.action, "created_at": e.created_at,
            "actor_user_id": e.actor_user_id, "section": e.details.get("section", "onboarding"),
            "request_id": e.details.get("request_id")} for e in events]}
