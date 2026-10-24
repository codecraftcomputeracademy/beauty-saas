from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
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
)
from app.modules.authorization.services.role_assignment_service import (
    RoleAssignmentService,
)


router = APIRouter(
    prefix="/role-assignments",
    tags=["Role Assignments"],
)


@router.post(
    "",
    response_model=RoleAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ROLE_ASSIGN"))],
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