from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_, select
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.authorization.models.permission import Permission
from app.modules.organization.models.branch import Branch
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.modules.authorization.schemas.role_assignment import (
    RoleAssignmentCreateRequest,
    RoleAssignmentResponse,
    RoleAssignmentStatusRequest,
    RoleAssignmentUpdateRequest,
)
from app.modules.authorization.services.role_assignment_service import (
    RoleAssignmentService,
)
from app.modules.authorization.services.authorization_service import AuthorizationService, active_assignment_query


router = APIRouter(
    prefix="/role-assignments",
    tags=["Role Assignments"],
)


@router.get("/roles")
async def list_assignable_roles(
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    manifest = await AuthorizationService(session).get_access_manifest(current_user.organization_id, current_user.user_id)
    if "ROLE_ASSIGN" not in manifest["permission_codes"] and "ROLE_VIEW" not in manifest["organization_grants"]:
        raise HTTPException(status_code=403, detail="Role assignment access is required")
    result = await session.execute(
        select(Role, select(RolePermission.role_id).join(Permission, Permission.id == RolePermission.permission_id)
               .where(RolePermission.role_id == Role.id, Permission.status == "ACTIVE", Permission.code == "ROLE_ASSIGN")
               .exists().label("can_assign"))
        .where(or_(Role.organization_id == current_user.organization_id, Role.organization_id.is_(None)))
        .order_by(Role.role_type, Role.name)
    )
    return [
        {"id": str(role.id), "code": role.code, "name": role.name,
         "description": role.description, "status": role.status,
         "role_type": role.role_type, "can_assign": can_assign}
        for role, can_assign in result.all()
    ]


@router.get("/branches", dependencies=[Depends(require_permission("USER_VIEW"))])
async def list_role_branch_references(
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    """Minimal scope labels for account administration; no HR/configuration PII."""
    rows = (await session.execute(select(Branch.id, Branch.code, Branch.name, Branch.status).where(
        Branch.organization_id == current_user.organization_id,
        Branch.status == "ACTIVE",
    ).order_by(Branch.name))).all()
    return [{"id": str(row.id), "code": row.code, "name": row.name, "status": row.status} for row in rows]


@router.get(
    "/users/{user_id}",
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def list_user_role_assignments(
    user_id: UUID,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    """List role assignments for a user within the authenticated organisation."""
    query = (
        select(RoleAssignment, Role.name, Role.code, Role.role_type, Branch.name)
        .join(Role, Role.id == RoleAssignment.role_id)
        .outerjoin(Branch, Branch.id == RoleAssignment.branch_id)
        .where(
            RoleAssignment.organization_id == current_user.organization_id,
            RoleAssignment.user_id == user_id,
            or_(Role.organization_id.is_(None), Role.organization_id == current_user.organization_id),
        )
        .order_by(RoleAssignment.created_at.desc())
    )
    rows = (await session.execute(query)).all()
    return [
        {
            "id": str(item.id), "user_id": str(item.user_id),
            "role_id": str(item.role_id), "role_name": role_name,
            "role_code": role_code, "role_type": role_type, "branch_id": str(item.branch_id) if item.branch_id else None,
            "branch_name": branch_name or "All branches", "status": item.status,
        }
        for item, role_name, role_code, role_type, branch_name in rows
    ]


@router.get(
    "/users/{user_id}/effective-access",
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def get_user_effective_access(
    user_id: UUID,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    query = (
        active_assignment_query(
            current_user.organization_id, user_id,
            RoleAssignment, Role.name, Role.code, Branch.name,
            Permission.code, Permission.name, Permission.module,
        )
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, and_(Permission.id == RolePermission.permission_id, Permission.status == "ACTIVE"))
        .order_by(Role.name, Branch.name, Permission.module, Permission.name)
    )
    rows = (await session.execute(query)).all()
    result: dict[str, dict] = {}
    for assignment, role_name, role_code, branch_name, code, name, module in rows:
        key = str(assignment.id)
        entry = result.setdefault(key, {
            "assignment_id": key,
            "role_id": str(assignment.role_id),
            "role_name": role_name,
            "role_code": role_code,
            "branch_id": str(assignment.branch_id) if assignment.branch_id else None,
            "branch_name": branch_name or "All branches",
            "permissions": [],
        })
        if code:
            entry["permissions"].append({"code": code, "name": name, "module": module})
    return list(result.values())


@router.post(
    "",
    response_model=RoleAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def assign_role(
    request: RoleAssignmentCreateRequest,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = RoleAssignmentService(session)

    try:
        assignment = await service.assign_role(
            organization_id=current_user.organization_id,
            actor_user_id=current_user.user_id,
            target_user_id=request.target_user_id,
            role_id=request.role_id,
            branch_id=request.branch_id,
        )

        await session.commit()
        await session.refresh(assignment)

        return assignment

    except ValueError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/{assignment_id}",
    response_model=RoleAssignmentResponse,
)
async def update_role_assignment(
    assignment_id: UUID,
    request: RoleAssignmentStatusRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = RoleAssignmentService(session)
    try:
        assignment = await service.set_assignment_status(
            organization_id=current_user.organization_id,
            assignment_id=assignment_id,
            status=request.status,
            actor_user_id=current_user.user_id,
        )
        await session.commit()
        await session.refresh(assignment)
        return assignment
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put(
    "/{assignment_id}",
    response_model=RoleAssignmentResponse,
)
async def replace_role_assignment(
    assignment_id: UUID,
    request: RoleAssignmentUpdateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = RoleAssignmentService(session)
    try:
        assignment = await service.update_assignment(
            organization_id=current_user.organization_id,
            actor_user_id=current_user.user_id,
            assignment_id=assignment_id,
            role_id=request.role_id,
            branch_id=request.branch_id,
        )
        await session.commit()
        await session.refresh(assignment)
        return assignment
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
