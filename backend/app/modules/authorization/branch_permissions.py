import logging
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_context import request_correlation
from app.modules.configuration.services.workflow_availability import capability_for_action, require_workflow_enabled, workflow_enabled
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.organization.models.branch import Branch


logger = logging.getLogger(__name__)


def require_any_branch_permission(permission_code: str):
    async def dependency(
        current: CurrentUserContext = Depends(get_current_user_context),
        session: AsyncSession = Depends(get_db_session),
    ):
        codes = await AuthorizationService(session).list_effective_permission_codes(current.organization_id, current.user_id)
        if permission_code in codes:
            return True
        logger.warning("permission_denied code=%s scope=any_branch request_id=%s", permission_code, request_correlation.get())
        raise HTTPException(status_code=403, detail="Permission denied")
    return dependency


async def ensure_branch_permission(session: AsyncSession, current: CurrentUserContext, permission_code: str, branch_id: UUID) -> None:
    if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id, permission_code, branch_id=branch_id):
        logger.warning("permission_denied code=%s branch=%s request_id=%s", permission_code, branch_id, request_correlation.get())
        raise HTTPException(status_code=403, detail="Permission denied for this branch")
    await require_workflow_enabled(session, current.organization_id, permission_code, branch_id)


async def accessible_branch_ids(session: AsyncSession, current: CurrentUserContext, permission_code: str) -> list[UUID]:
    manifest = await AuthorizationService(session).get_access_manifest(current.organization_id, current.user_id)
    if permission_code in manifest["organization_grants"]:
        branches = list(await session.scalars(select(Branch.id).where(
            Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
        ).order_by(Branch.id)))
    else:
        branches = [UUID(branch_id) for branch_id, codes in manifest["branch_grants"].items() if permission_code in codes]
    if not capability_for_action(permission_code):
        return branches
    return [branch for branch in branches if await workflow_enabled(session, current.organization_id, permission_code, branch)]
