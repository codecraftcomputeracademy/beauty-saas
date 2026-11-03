"""Frontend-managed organization configuration for employee management.

All records are created through authenticated API calls; this module does not
seed organization-specific data at startup or through scripts.
"""
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.services.role_assignment_service import RoleAssignmentService
from app.modules.identity.models.user import User
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_audience import ServiceAudience
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.skill import Skill
from app.modules.employee.models.designation import Designation
from app.modules.organization.models.branch import Branch

router = APIRouter(prefix="/configuration", tags=["Organization Configuration"])

# These are system-defined permission metadata, not organization/business data.
# An administrator explicitly registers them from the UI when they are needed.
MANAGED_PERMISSION_DEFINITIONS = {
    "ORGANIZATION_MANAGE": {
        "name": "Manage organization profile",
        "description": "View and update organization profile and business settings",
        "module": "ORGANIZATION",
    },
    "EMPLOYEE_COMPENSATION_VIEW": {
        "name": "View employee compensation",
        "description": "View salary and incentive information",
        "module": "EMPLOYEE",
    },
    "EMPLOYEE_COMPENSATION_MANAGE": {
        "name": "Manage employee compensation",
        "description": "Create or change salary and incentive information",
        "module": "EMPLOYEE",
    },
    "APPOINTMENT_VIEW": {"name": "View appointments", "description": "View appointments within the organisation and authorised branches", "module": "APPOINTMENTS"},
    "APPOINTMENT_CREATE": {"name": "Create appointments", "description": "Book appointments for customers and services", "module": "APPOINTMENTS"},
    "APPOINTMENT_UPDATE": {"name": "Update appointment status", "description": "Confirm, start, complete, cancel or mark appointments as no-show", "module": "APPOINTMENTS"},
    "BILLING_VIEW": {"name": "View invoices and sales history", "description": "Review invoices and payment balances for authorized branches", "module": "BILLING"},
    "BILLING_CREATE": {"name": "Create salon bills", "description": "Create service invoices and record customer payments", "module": "BILLING"},
    "CUSTOMER_VIEW": {
        "name": "View customers",
        "description": "View and search customer records",
        "module": "CUSTOMER",
    },
    "CUSTOMER_CREATE": {
        "name": "Add customers",
        "description": "Create customer records",
        "module": "CUSTOMER",
    },
    "CUSTOMER_UPDATE": {
        "name": "Edit customers",
        "description": "Update customer records and activate or deactivate them",
        "module": "CUSTOMER",
    },
    "CUSTOMER_RELATIONSHIP_VIEW": {
        "name": "View customer relationships",
        "description": "View customer relationships and relationship types",
        "module": "CUSTOMER",
    },
    "CUSTOMER_RELATIONSHIP_MANAGE": {
        "name": "Manage customer relationships",
        "description": "Create and update customer relationship types and links",
        "module": "CUSTOMER",
    },
    "LEAD_VIEW": {"name": "View leads and enquiries", "description": "View and search organisation leads", "module": "CUSTOMER"},
    "LEAD_CREATE": {"name": "Create leads and enquiries", "description": "Create lead records", "module": "CUSTOMER"},
    "LEAD_UPDATE": {"name": "Update leads and enquiries", "description": "Edit lead details, status and conversion", "module": "CUSTOMER"},
    "BRANCH_SCHEDULE_VIEW": {
        "name": "View branch operating hours and holidays",
        "description": "View operating hours, weekly offs, holidays and closures for authorised branches",
        "module": "BRANCH_OPERATIONS",
    },
    "BRANCH_SCHEDULE_MANAGE": {
        "name": "Manage branch operating hours and holidays",
        "description": "Create or change operating hours, weekly offs, holidays and closures for authorised branches",
        "module": "BRANCH_OPERATIONS",
    },
}


class BranchIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    display_name: str | None = Field(default=None, max_length=250)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=30)
    address_line_1: str | None = Field(default=None, max_length=250)
    address_line_2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=50)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    branch_type: str = Field(default="BRANCH", min_length=1, max_length=30)


class BranchAdminIn(BaseModel):
    target_user_id: UUID
    role_id: UUID


class CatalogItemIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None


class StatusIn(BaseModel):
    status: str = Field(pattern="^(ACTIVE|INACTIVE)$")


class CategoryIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    parent_category_id: UUID | None = None


class ServiceIn(BaseModel):
    category_id: UUID
    service_audience_id: UUID | None = None
    branch_id: UUID | None = None
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    duration_minutes: int = Field(gt=0, le=1440)


class BranchServiceItem(BaseModel):
    service_id: UUID
    price: Decimal = Field(ge=0, le=Decimal("999999999"))
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)


class BranchServicesIn(BaseModel):
    services: list[BranchServiceItem] = Field(max_length=500)


class RoleIn(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None


class RoleUpdateIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None


class RoleStatusIn(BaseModel):
    status: str = Field(pattern="^(ACTIVE|INACTIVE)$")


class RolePermissionsIn(BaseModel):
    permission_ids: list[UUID] = Field(max_length=300)


def _branch_out(item: Branch) -> dict:
    return {"id": str(item.id), "code": item.code, "name": item.name,
            "display_name": item.display_name, "email": item.email,
            "phone": item.phone, "address_line_1": item.address_line_1,
            "address_line_2": item.address_line_2, "city": item.city,
            "state": item.state, "postal_code": item.postal_code,
            "country_code": item.country_code, "timezone": item.timezone,
            "currency_code": item.currency_code, "branch_type": item.branch_type,
            "status": item.status}


@router.get("/branches", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_branches(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Branch).where(Branch.organization_id == current.organization_id).order_by(Branch.name))
    return [_branch_out(x) for x in result.scalars().all()]


@router.post("/branches", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def create_branch(request: BranchIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    branch = Branch(organization_id=current.organization_id, code=request.code.strip().upper(), name=request.name.strip(), **request.model_dump(exclude={"code", "name"}))
    session.add(branch)
    try:
        await session.commit()
        await session.refresh(branch)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Branch code already exists in this organization") from exc
    return _branch_out(branch)


@router.patch("/branches/{branch_id}/status", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def set_branch_status(branch_id: UUID, request: StatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id))
    branch = result.scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    branch.status = request.status
    await session.commit()
    return _branch_out(branch)


@router.put("/branches/{branch_id}", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def update_branch(branch_id: UUID, request: BranchIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id))
    branch = result.scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    values = request.model_dump()
    values["code"] = request.code.strip().upper()
    values["name"] = request.name.strip()
    values["currency_code"] = request.currency_code.strip().upper()
    values["country_code"] = request.country_code.strip().upper()
    for key, value in values.items():
        setattr(branch, key, value.strip() if isinstance(value, str) and key not in {"code", "name", "currency_code", "country_code"} else value)
    try:
        await session.commit()
        await session.refresh(branch)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Branch code already exists in this organization") from exc
    return _branch_out(branch)


@router.get("/branches/{branch_id}/admin", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def get_branch_admin(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    branch_result = await session.execute(select(Branch.id).where(Branch.id == branch_id, Branch.organization_id == current.organization_id))
    if branch_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    result = await session.execute(
        select(RoleAssignment, User, Role)
        .join(User, (User.id == RoleAssignment.user_id) & (User.organization_id == RoleAssignment.organization_id))
        .join(Role, Role.id == RoleAssignment.role_id)
        .where(RoleAssignment.organization_id == current.organization_id, RoleAssignment.branch_id == branch_id,
               RoleAssignment.status == "ACTIVE", Role.organization_id == current.organization_id,
               Role.status == "ACTIVE", User.status == "ACTIVE")
        .order_by(User.username)
    )
    rows = []
    for assignment, user, role in result.all():
        if "ADMIN" not in role.code.upper() and "ADMIN" not in role.name.upper():
            continue
        rows.append({"assignment_id": str(assignment.id), "user_id": str(user.id), "username": user.username,
                     "display_name": user.username, "email": None,
                     "role_id": str(role.id), "role_code": role.code, "role_name": role.name})
    return rows


@router.put("/branches/{branch_id}/admin", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def assign_branch_admin(branch_id: UUID, request: BranchAdminIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    branch_result = await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id))
    branch = branch_result.scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    user_result = await session.execute(select(User).where(User.id == request.target_user_id, User.organization_id == current.organization_id, User.status == "ACTIVE"))
    if user_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=422, detail="Choose an active user in this organization")
    role_result = await session.execute(select(Role).where(Role.id == request.role_id, Role.organization_id == current.organization_id, Role.role_type == "CUSTOM", Role.status == "ACTIVE"))
    role = role_result.scalar_one_or_none()
    if role is None or ("ADMIN" not in role.code.upper() and "ADMIN" not in role.name.upper()):
        raise HTTPException(status_code=422, detail="Choose an active organization role whose name or code identifies it as an admin role")

    service = RoleAssignmentService(session)
    try:
        current_result = await session.execute(
            select(RoleAssignment, Role).join(Role, Role.id == RoleAssignment.role_id)
            .where(RoleAssignment.organization_id == current.organization_id, RoleAssignment.branch_id == branch_id,
                   RoleAssignment.status == "ACTIVE", Role.organization_id == current.organization_id)
        )
        for assignment, existing_role in current_result.all():
            if "ADMIN" in existing_role.code.upper() or "ADMIN" in existing_role.name.upper():
                await service.set_assignment_status(current.organization_id, assignment.id, "INACTIVE", current.user_id)
        assignment = await service.assign_role(
            organization_id=current.organization_id, actor_user_id=current.user_id,
            target_user_id=request.target_user_id, role_id=request.role_id, branch_id=branch_id,
        )
        await session.commit()
        await session.refresh(assignment)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="The branch admin role conflicts with an existing assignment") from exc
    return await get_branch_admin(branch_id, current, session)


@router.get("/designations", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_designations(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Designation).where(Designation.organization_id == current.organization_id).order_by(Designation.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "status": x.status, "role_type": x.role_type} for x in result.scalars().all()]


@router.post("/designations", status_code=201, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def create_designation(request: CatalogItemIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = Designation(organization_id=current.organization_id, code=request.code.strip().upper(), name=request.name.strip(), description=request.description)
    session.add(item)
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Designation code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status, "role_type": item.role_type}


@router.patch("/designations/{item_id}/status", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def set_designation_status(item_id: UUID, request: StatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Designation).where(Designation.id == item_id, Designation.organization_id == current.organization_id))
    item = result.scalar_one_or_none()
    if item is None: raise HTTPException(status_code=404, detail="Designation not found")
    item.status = request.status; await session.commit()
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.get("/skills", dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))])
async def list_skills(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Skill).where(Skill.organization_id == current.organization_id).order_by(Skill.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "status": x.status} for x in result.scalars().all()]


@router.post("/skills", status_code=201, dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def create_skill(request: CatalogItemIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = Skill(organization_id=current.organization_id, code=request.code.strip().upper(), name=request.name.strip(), description=request.description)
    session.add(item)
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Skill code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.patch("/skills/{item_id}/status", dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))])
async def set_skill_status(item_id: UUID, request: StatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Skill).where(Skill.id == item_id, Skill.organization_id == current.organization_id))
    item = result.scalar_one_or_none()
    if item is None: raise HTTPException(status_code=404, detail="Skill not found")
    item.status = request.status; await session.commit()
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.get("/service-categories", dependencies=[Depends(require_permission("SERVICE_VIEW"))])
async def list_service_categories(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(ServiceCategory).where(ServiceCategory.organization_id == current.organization_id).order_by(ServiceCategory.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "parent_category_id": str(x.parent_category_id) if x.parent_category_id else None, "status": x.status} for x in result.scalars().all()]


@router.get("/service-audiences", dependencies=[Depends(require_permission("SERVICE_VIEW"))])
async def list_service_audiences(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(ServiceAudience).where(
        ServiceAudience.organization_id == current.organization_id,
    ).order_by(ServiceAudience.sort_order, ServiceAudience.name))
    return [{"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status} for item in result.scalars().all()]


@router.post("/service-categories", status_code=201, dependencies=[Depends(require_permission("SERVICE_CREATE"))])
async def create_service_category(request: CategoryIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    parent_id = request.parent_category_id
    if parent_id is not None:
        parent_result = await session.execute(select(ServiceCategory).where(ServiceCategory.id == parent_id, ServiceCategory.organization_id == current.organization_id, ServiceCategory.status == "ACTIVE"))
        if parent_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=422, detail="Parent category must be active and belong to this organization")
    item = ServiceCategory(organization_id=current.organization_id, parent_category_id=parent_id, code=request.code.strip().upper(), name=request.name.strip(), description=request.description, is_system_seeded=False)
    session.add(item)
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Service category code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "parent_category_id": str(item.parent_category_id) if item.parent_category_id else None, "status": item.status}


@router.patch("/service-categories/{category_id}/status", dependencies=[Depends(require_permission("SERVICE_UPDATE"))])
async def set_service_category_status(category_id: UUID, request: StatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(ServiceCategory).where(ServiceCategory.id == category_id, ServiceCategory.organization_id == current.organization_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Service category not found")
    if request.status == "INACTIVE":
        child_result = await session.execute(select(ServiceCategory.id).where(ServiceCategory.parent_category_id == category_id, ServiceCategory.organization_id == current.organization_id, ServiceCategory.status == "ACTIVE"))
        if child_result.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="Deactivate child categories before deactivating this category")
        service_result = await session.execute(select(Service.id).where(Service.category_id == category_id, Service.organization_id == current.organization_id, Service.status == "ACTIVE"))
        if service_result.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="Deactivate services in this category before deactivating the category")
    item.status = request.status
    await session.commit()
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "parent_category_id": str(item.parent_category_id) if item.parent_category_id else None, "status": item.status}


@router.post("/services", status_code=201, dependencies=[Depends(require_permission("SERVICE_CREATE"))])
async def create_service(request: ServiceIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    cat_result = await session.execute(select(ServiceCategory).where(ServiceCategory.id == request.category_id, ServiceCategory.organization_id == current.organization_id, ServiceCategory.status == "ACTIVE"))
    if cat_result.scalar_one_or_none() is None: raise HTTPException(status_code=422, detail="Choose an active category in this organization")
    audience_query = select(ServiceAudience).where(ServiceAudience.organization_id == current.organization_id, ServiceAudience.status == "ACTIVE")
    if request.service_audience_id is None:
        audience_query = audience_query.where(ServiceAudience.code == "UNISEX")
    else:
        audience_query = audience_query.where(ServiceAudience.id == request.service_audience_id)
    audience = (await session.execute(audience_query)).scalar_one_or_none()
    if audience is None: raise HTTPException(status_code=422, detail="Choose an active service audience in this organization")
    if request.branch_id is not None:
        branch_result = await session.execute(select(Branch.id).where(Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))
        if branch_result.scalar_one_or_none() is None: raise HTTPException(status_code=422, detail="Choose an active branch in this organization")
    item = Service(organization_id=current.organization_id, branch_id=request.branch_id, category_id=request.category_id, service_audience_id=audience.id, code=request.code.strip().upper(), name=request.name.strip(), description=request.description, duration_minutes=request.duration_minutes, status="ACTIVE")
    session.add(item)
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Service code or name already exists") from exc
    return {"id": str(item.id), "category_id": str(item.category_id), "service_audience_id": str(item.service_audience_id), "branch_id": str(item.branch_id) if item.branch_id else None, "code": item.code, "name": item.name, "description": item.description, "duration_minutes": item.duration_minutes, "status": item.status}


@router.put("/branches/{branch_id}/services", dependencies=[Depends(require_permission("SERVICE_UPDATE"))])
async def replace_branch_services(branch_id: UUID, request: BranchServicesIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    b = await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))
    if b.scalar_one_or_none() is None: raise HTTPException(status_code=404, detail="Active branch not found")
    ids = [x.service_id for x in request.services]
    if len(ids) != len(set(ids)): raise HTTPException(status_code=422, detail="A service may only be listed once")
    if ids:
        valid = await session.execute(select(Service.id).where(Service.id.in_(ids), Service.organization_id == current.organization_id, Service.status == "ACTIVE", ((Service.branch_id.is_(None)) | (Service.branch_id == branch_id))))
        if set(valid.scalars().all()) != set(ids): raise HTTPException(status_code=422, detail="One or more services are inactive or outside this organization")
    existing_result = await session.execute(select(BranchService).where(BranchService.branch_id == branch_id, BranchService.organization_id == current.organization_id))
    existing = list(existing_result.scalars().all())
    existing_by_service = {row.service_id: row for row in existing}
    requested_by_service = {item.service_id: item for item in request.services}
    # Preserve old rows for appointment/history foreign keys; disable removed services instead of deleting them.
    for row in existing:
        if row.service_id not in requested_by_service:
            row.status = False
        else:
            requested = requested_by_service[row.service_id]
            row.status = True
            row.price = requested.price
            row.duration_minutes = requested.duration_minutes
    for item in request.services:
        if item.service_id not in existing_by_service:
            session.add(BranchService(organization_id=current.organization_id, branch_id=branch_id, service_id=item.service_id, price=item.price, duration_minutes=item.duration_minutes, status=True))
    try: await session.commit()
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Branch service configuration conflicts with an existing record") from exc
    return await list_branch_services(branch_id, current, session)


@router.get("/branches/{branch_id}/services", dependencies=[Depends(require_permission("SERVICE_VIEW"))])
async def list_branch_services(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    b = await session.execute(select(Branch.id).where(Branch.id == branch_id, Branch.organization_id == current.organization_id))
    if b.scalar_one_or_none() is None: raise HTTPException(status_code=404, detail="Branch not found")
    q = select(BranchService, Service.name, Service.code).join(Service, Service.id == BranchService.service_id).where(BranchService.organization_id == current.organization_id, BranchService.branch_id == branch_id, BranchService.status.is_(True)).order_by(Service.name)
    result = await session.execute(q)
    return [{"id": str(x.id), "service_id": str(x.service_id), "service_name": name, "service_code": code, "price": str(x.price), "duration_minutes": x.duration_minutes} for x, name, code in result.all()]


@router.get("/roles", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def list_roles(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Role).where(Role.organization_id == current.organization_id, Role.role_type == "CUSTOM").order_by(Role.name))
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "status": x.status} for x in result.scalars().all()]


@router.post("/roles", status_code=201, dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def create_role(request: RoleIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = Role(organization_id=current.organization_id, code=request.code.strip().upper(), name=request.name.strip(), description=request.description, role_type="CUSTOM", status="ACTIVE")
    session.add(item)
    try: await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Role code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.patch("/roles/{role_id}", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def update_role(role_id: UUID, request: RoleUpdateIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Role).where(Role.id == role_id, Role.organization_id == current.organization_id, Role.role_type == "CUSTOM"))
    role = result.scalar_one_or_none()
    if role is None: raise HTTPException(status_code=404, detail="Custom role not found")
    name = request.name.strip()
    if not name: raise HTTPException(status_code=422, detail="Role name is required")
    duplicate = await session.execute(select(Role.id).where(Role.organization_id == current.organization_id, Role.name == name, Role.id != role_id))
    if duplicate.scalar_one_or_none() is not None: raise HTTPException(status_code=409, detail="Role name already exists")
    role.name = name
    role.description = request.description
    try: await session.commit(); await session.refresh(role)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Role name conflicts with an existing role") from exc
    return {"id": str(role.id), "code": role.code, "name": role.name, "description": role.description, "status": role.status}


@router.patch("/roles/{role_id}/status", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def set_role_status(role_id: UUID, request: RoleStatusIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Role).where(Role.id == role_id, Role.organization_id == current.organization_id, Role.role_type == "CUSTOM"))
    role = result.scalar_one_or_none()
    if role is None: raise HTTPException(status_code=404, detail="Custom role not found")
    role.status = request.status
    await session.commit()
    return {"id": str(role.id), "code": role.code, "name": role.name, "status": role.status}


@router.get("/permissions", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def list_permissions(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    result = await session.execute(select(Permission).where(Permission.status == "ACTIVE").order_by(Permission.module, Permission.name))
    rows = [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "module": x.module, "registered": True} for x in result.scalars().all()]
    existing = {x["code"] for x in rows}
    for code, data in MANAGED_PERMISSION_DEFINITIONS.items():
        if code not in existing:
            rows.append({"id": None, "code": code, **data, "registered": False})
    return rows


@router.post("/permissions/register", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def register_permission(request: dict, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    code = str(request.get("code", "")).strip().upper()
    definition = MANAGED_PERMISSION_DEFINITIONS.get(code)
    if definition is None: raise HTTPException(status_code=422, detail="This permission is not available for registration through this screen")
    result = await session.execute(select(Permission).where(Permission.code == code))
    item = result.scalar_one_or_none()
    if item is None:
        item = Permission(code=code, **definition, status="ACTIVE")
        session.add(item)
    else:
        item.status = "ACTIVE"
    await session.commit(); await session.refresh(item)
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "module": item.module, "registered": True}


@router.get("/roles/{role_id}/permissions", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def get_role_permissions(role_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    role_result = await session.execute(select(Role.id).where(Role.id == role_id, Role.organization_id == current.organization_id, Role.role_type == "CUSTOM"))
    if role_result.scalar_one_or_none() is None: raise HTTPException(status_code=404, detail="Custom role not found")
    q = select(Permission).join(RolePermission, RolePermission.permission_id == Permission.id).where(RolePermission.role_id == role_id, Permission.status == "ACTIVE").order_by(Permission.module, Permission.name)
    result = await session.execute(q)
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "module": x.module, "registered": True} for x in result.scalars().all()]


@router.put("/roles/{role_id}/permissions", dependencies=[Depends(require_permission("ROLE_ASSIGN"))])
async def replace_role_permissions(role_id: UUID, request: RolePermissionsIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    role_result = await session.execute(select(Role).where(Role.id == role_id, Role.organization_id == current.organization_id, Role.role_type == "CUSTOM", Role.status == "ACTIVE"))
    role = role_result.scalar_one_or_none()
    if role is None: raise HTTPException(status_code=404, detail="Active custom role not found")
    ids = list(dict.fromkeys(request.permission_ids))
    if ids:
        result = await session.execute(select(Permission.id).where(Permission.id.in_(ids), Permission.status == "ACTIVE"))
        if set(result.scalars().all()) != set(ids): raise HTTPException(status_code=422, detail="One or more permissions are unavailable")
    await session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
    for permission_id in ids: session.add(RolePermission(role_id=role_id, permission_id=permission_id))
    await session.commit()
    return await get_role_permissions(role_id, current, session)
