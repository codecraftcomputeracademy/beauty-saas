from datetime import date, time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.branch_business_hours import BranchBusinessHours
from app.modules.scheduling.models.branch_holiday import BranchHoliday
from app.modules.scheduling.models.resource import Resource
from app.modules.scheduling.models.resource_work_schedule import ResourceWorkSchedule

router = APIRouter(prefix="/branch-operations", tags=["Branch Operations"])


class BusinessHourItem(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    is_closed: bool
    opens_at: time | None = None
    closes_at: time | None = None

    @model_validator(mode="after")
    def validate_times(self):
        if self.is_closed:
            if self.opens_at is not None or self.closes_at is not None:
                raise ValueError("Closed days must not have opening or closing times")
        elif self.opens_at is None or self.closes_at is None or self.opens_at >= self.closes_at:
            raise ValueError("Open days require valid opening and closing times")
        return self


class BusinessHoursIn(BaseModel):
    days: list[BusinessHourItem] = Field(min_length=7, max_length=7)

    @model_validator(mode="after")
    def require_all_days(self):
        if {x.day_of_week for x in self.days} != set(range(7)):
            raise ValueError("Provide exactly one entry for every day of the week")
        return self


class HolidayIn(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=100)
    reason: str | None = None


class ResourceIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    resource_type: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=500)
    status: str = Field(default="ACTIVE", pattern="^(ACTIVE|INACTIVE)$")


class ResourceScheduleItem(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    starts_at: time
    ends_at: time

    @model_validator(mode="after")
    def validate_interval(self):
        if self.starts_at >= self.ends_at:
            raise ValueError("Schedule start must be before schedule end")
        return self


async def _ensure_permission(session: AsyncSession, current: CurrentUserContext, branch_id: UUID, permission: str) -> None:
    allowed = await AuthorizationService(session).has_permission(
        organization_id=current.organization_id,
        user_id=current.user_id,
        permission_code=permission,
        branch_id=branch_id,
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Permission denied for this branch")


async def _ensure_resource_view(session: AsyncSession, current: CurrentUserContext, branch_id: UUID) -> None:
    authz = AuthorizationService(session)
    can_view = await authz.has_permission(current.organization_id, current.user_id, "RESOURCE_VIEW", branch_id)
    if not can_view:
        can_view = await authz.has_permission(current.organization_id, current.user_id, "RESOURCE_MANAGE", branch_id)
    if not can_view:
        raise HTTPException(status_code=403, detail="Permission denied for this branch")


async def _ensure_branch(session: AsyncSession, organization_id: UUID, branch_id: UUID) -> Branch:
    result = await session.execute(select(Branch).where(
        Branch.id == branch_id,
        Branch.organization_id == organization_id,
        Branch.status == "ACTIVE",
    ))
    branch = result.scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    return branch


@router.get("/branches")
async def list_accessible_branches(
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    # Return only branches with an applicable schedule or resource permission.
    authz = AuthorizationService(session)
    global_access = any([await authz.has_permission(current.organization_id, current.user_id, code) for code in ("BRANCH_SCHEDULE_VIEW", "RESOURCE_VIEW", "RESOURCE_MANAGE", "BILLING_POLICY_MANAGE")])
    if global_access:
        result = await session.execute(select(Branch).where(
            Branch.organization_id == current.organization_id,
            Branch.status == "ACTIVE",
        ).order_by(Branch.name))
        branches = result.scalars().all()
    else:
        result = await session.execute(select(Branch).where(
            Branch.organization_id == current.organization_id,
            Branch.status == "ACTIVE",
        ).order_by(Branch.name))
        candidates = result.scalars().all()
        branches = []
        for branch in candidates:
            allowed = await authz.has_permission(current.organization_id, current.user_id, "BRANCH_SCHEDULE_VIEW", branch.id)
            if not allowed:
                allowed = await authz.has_permission(current.organization_id, current.user_id, "RESOURCE_VIEW", branch.id)
            if not allowed:
                allowed = await authz.has_permission(current.organization_id, current.user_id, "RESOURCE_MANAGE", branch.id)
            if not allowed:
                allowed = await authz.has_permission(current.organization_id, current.user_id, "BILLING_POLICY_MANAGE", branch.id)
            if allowed:
                branches.append(branch)
    return [{"id": str(x.id), "code": x.code, "name": x.display_name or x.name, "timezone": x.timezone} for x in branches]


@router.get("/branches/{branch_id}/business-hours")
async def get_business_hours(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_VIEW")
    result = await session.execute(select(BranchBusinessHours).where(
        BranchBusinessHours.organization_id == current.organization_id,
        BranchBusinessHours.branch_id == branch_id,
    ).order_by(BranchBusinessHours.day_of_week))
    rows = {x.day_of_week: x for x in result.scalars().all()}
    return [{"day_of_week": day, "is_closed": rows[day].is_closed if day in rows else day == 6,
             "opens_at": rows[day].opens_at.isoformat(timespec="minutes") if day in rows and rows[day].opens_at else ("09:00" if day not in rows and day != 6 else None),
             "closes_at": rows[day].closes_at.isoformat(timespec="minutes") if day in rows and rows[day].closes_at else ("18:00" if day not in rows and day != 6 else None)} for day in range(7)]


@router.put("/branches/{branch_id}/business-hours")
async def save_business_hours(branch_id: UUID, request: BusinessHoursIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_MANAGE")
    result = await session.execute(select(BranchBusinessHours).where(
        BranchBusinessHours.organization_id == current.organization_id,
        BranchBusinessHours.branch_id == branch_id,
    ))
    existing = {x.day_of_week: x for x in result.scalars().all()}
    for item in request.days:
        row = existing.get(item.day_of_week)
        if row is None:
            row = BranchBusinessHours(organization_id=current.organization_id, branch_id=branch_id, day_of_week=item.day_of_week)
            session.add(row)
        row.is_closed = item.is_closed
        row.opens_at = None if item.is_closed else item.opens_at
        row.closes_at = None if item.is_closed else item.closes_at
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Business hours conflict with an existing record") from exc
    return await get_business_hours(branch_id, current, session)


@router.get("/branches/{branch_id}/holidays")
async def list_holidays(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_VIEW")
    result = await session.execute(select(BranchHoliday).where(
        BranchHoliday.organization_id == current.organization_id,
        BranchHoliday.branch_id == branch_id,
    ).order_by(BranchHoliday.holiday_date.desc()))
    return [{"id": str(x.id), "holiday_date": x.holiday_date.isoformat(), "name": x.name,
             "reason": x.reason, "status": x.status} for x in result.scalars().all()]


@router.post("/branches/{branch_id}/holidays", status_code=status.HTTP_201_CREATED)
async def create_holiday(branch_id: UUID, request: HolidayIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_MANAGE")
    item = BranchHoliday(organization_id=current.organization_id, branch_id=branch_id,
                         holiday_date=request.holiday_date, name=request.name.strip(), reason=request.reason)
    session.add(item)
    try:
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A holiday or closure already exists for this date") from exc
    return {"id": str(item.id), "holiday_date": item.holiday_date.isoformat(), "name": item.name, "reason": item.reason, "status": item.status}


@router.put("/branches/{branch_id}/holidays/{holiday_id}")
async def update_holiday(branch_id: UUID, holiday_id: UUID, request: HolidayIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_MANAGE")
    result = await session.execute(select(BranchHoliday).where(
        BranchHoliday.id == holiday_id,
        BranchHoliday.organization_id == current.organization_id,
        BranchHoliday.branch_id == branch_id,
    ))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Holiday or closure not found")
    item.holiday_date = request.holiday_date
    item.name = request.name.strip()
    item.reason = request.reason
    try:
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A holiday or closure already exists for this date") from exc
    return {"id": str(item.id), "holiday_date": item.holiday_date.isoformat(), "name": item.name, "reason": item.reason, "status": item.status}


@router.patch("/branches/{branch_id}/holidays/{holiday_id}/status")
async def set_holiday_status(branch_id: UUID, holiday_id: UUID, request: dict, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "BRANCH_SCHEDULE_MANAGE")
    status_value = request.get("status")
    if status_value not in ("ACTIVE", "INACTIVE"):
        raise HTTPException(status_code=422, detail="Status must be ACTIVE or INACTIVE")
    result = await session.execute(select(BranchHoliday).where(
        BranchHoliday.id == holiday_id,
        BranchHoliday.organization_id == current.organization_id,
        BranchHoliday.branch_id == branch_id,
    ))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Holiday or closure not found")
    item.status = status_value == "ACTIVE"
    await session.commit()
    return {"id": str(item.id), "status": status_value}


@router.get("/branches/{branch_id}/resources")
async def list_branch_resources(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_resource_view(session, current, branch_id)
    rows = (await session.execute(select(Resource).where(
        Resource.organization_id == current.organization_id, Resource.branch_id == branch_id,
    ).order_by(Resource.status, Resource.resource_type, Resource.name))).scalars().all()
    return [{"id": str(row.id), "branch_id": str(row.branch_id), "code": row.code, "name": row.name,
             "resource_type": row.resource_type, "description": row.description, "status": row.status} for row in rows]


@router.post("/branches/{branch_id}/resources", status_code=status.HTTP_201_CREATED)
async def create_branch_resource(branch_id: UUID, request: ResourceIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "RESOURCE_MANAGE")
    row = Resource(organization_id=current.organization_id, branch_id=branch_id, code=request.code.strip().upper(),
                   name=request.name.strip(), resource_type=request.resource_type.strip().upper(),
                   description=(request.description or "").strip() or None, status=request.status)
    session.add(row)
    try:
        await session.commit()
        await session.refresh(row)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A resource with this code already exists at the branch") from exc
    return {"id": str(row.id), "branch_id": str(row.branch_id), "code": row.code, "name": row.name,
            "resource_type": row.resource_type, "description": row.description, "status": row.status}


@router.patch("/branches/{branch_id}/resources/{resource_id}")
async def update_branch_resource(branch_id: UUID, resource_id: UUID, request: ResourceIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "RESOURCE_MANAGE")
    row = (await session.execute(select(Resource).where(
        Resource.id == resource_id, Resource.organization_id == current.organization_id, Resource.branch_id == branch_id,
    ).with_for_update())).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    row.code = request.code.strip().upper()
    row.name = request.name.strip()
    row.resource_type = request.resource_type.strip().upper()
    row.description = (request.description or "").strip() or None
    row.status = request.status
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A resource with this code already exists at the branch") from exc
    return {"id": str(row.id), "branch_id": str(row.branch_id), "code": row.code, "name": row.name,
            "resource_type": row.resource_type, "description": row.description, "status": row.status}


@router.get("/branches/{branch_id}/resources/{resource_id}/weekly-schedule")
async def get_resource_weekly_schedule(branch_id: UUID, resource_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_resource_view(session, current, branch_id)
    resource = (await session.execute(select(Resource.id).where(
        Resource.id == resource_id, Resource.organization_id == current.organization_id, Resource.branch_id == branch_id,
    ))).scalar_one_or_none()
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    rows = (await session.execute(select(ResourceWorkSchedule).where(
        ResourceWorkSchedule.organization_id == current.organization_id,
        ResourceWorkSchedule.branch_id == branch_id, ResourceWorkSchedule.resource_id == resource_id,
    ).order_by(ResourceWorkSchedule.day_of_week, ResourceWorkSchedule.starts_at))).scalars().all()
    return [{"id": str(row.id), "day_of_week": row.day_of_week, "starts_at": row.starts_at.isoformat(timespec="minutes"),
             "ends_at": row.ends_at.isoformat(timespec="minutes")} for row in rows]


@router.put("/branches/{branch_id}/resources/{resource_id}/weekly-schedule")
async def save_resource_weekly_schedule(branch_id: UUID, resource_id: UUID, schedules: list[ResourceScheduleItem], current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await _ensure_branch(session, current.organization_id, branch_id)
    await _ensure_permission(session, current, branch_id, "RESOURCE_MANAGE")
    resource = (await session.execute(select(Resource).where(
        Resource.id == resource_id, Resource.organization_id == current.organization_id, Resource.branch_id == branch_id,
    ).with_for_update())).scalar_one_or_none()
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    ordered = sorted(schedules, key=lambda item: (item.day_of_week, item.starts_at))
    for previous, current_item in zip(ordered, ordered[1:]):
        if previous.day_of_week == current_item.day_of_week and current_item.starts_at < previous.ends_at:
            raise HTTPException(status_code=422, detail="Resource weekly schedule intervals cannot overlap")
    await session.execute(delete(ResourceWorkSchedule).where(
        ResourceWorkSchedule.organization_id == current.organization_id,
        ResourceWorkSchedule.branch_id == branch_id, ResourceWorkSchedule.resource_id == resource_id,
    ))
    session.add_all([ResourceWorkSchedule(
        organization_id=current.organization_id, branch_id=branch_id, resource_id=resource_id,
        day_of_week=item.day_of_week, starts_at=item.starts_at, ends_at=item.ends_at,
    ) for item in ordered])
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Could not save resource schedule") from exc
    return await get_resource_weekly_schedule(branch_id, resource_id, current, session)
