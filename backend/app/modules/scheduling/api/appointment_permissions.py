from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.organization.models.branch import Branch


def require_appointment_permission(permission_code: str):
    async def dependency(
        current: CurrentUserContext = Depends(get_current_user_context),
        session: AsyncSession = Depends(get_db_session),
    ):
        authorization = AuthorizationService(session)
        if await authorization.has_permission(current.organization_id, current.user_id, permission_code):
            return True
        branches = (await session.execute(select(Branch.id).where(Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalars().all()
        for branch_id in branches:
            if await authorization.has_permission(current.organization_id, current.user_id, permission_code, branch_id=branch_id):
                return True
        raise HTTPException(status_code=403, detail="Permission denied")
    return dependency


async def ensure_branch_permission(session: AsyncSession, current: CurrentUserContext, permission_code: str, branch_id: UUID) -> None:
    if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id, permission_code, branch_id=branch_id):
        raise HTTPException(status_code=403, detail="Permission denied for this branch")


async def accessible_branch_ids(session: AsyncSession, current: CurrentUserContext, permission_code: str) -> list[UUID]:
    authorization = AuthorizationService(session)
    if await authorization.has_permission(current.organization_id, current.user_id, permission_code):
        return list((await session.execute(select(Branch.id).where(Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalars().all())
    branches = (await session.execute(select(Branch.id).where(Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalars().all()
    allowed = []
    for branch_id in branches:
        if await authorization.has_permission(current.organization_id, current.user_id, permission_code, branch_id=branch_id):
            allowed.append(branch_id)
    return allowed
