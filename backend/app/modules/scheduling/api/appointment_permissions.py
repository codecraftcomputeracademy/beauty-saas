"""Scheduling request dependencies and compatibility imports."""
from app.modules.authorization.branch_permissions import (
    accessible_branch_ids, ensure_branch_permission,
    require_any_branch_permission as require_appointment_permission,
)


from fastapi import Depends, HTTPException
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db_session


async def scheduling_write_session(session: AsyncSession = Depends(get_db_session)):
    try:
        yield session
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) not in {"40P01", "40001"}:
            raise
        await session.rollback()
        raise HTTPException(409, "Another desk updated the schedule. Review the visit and retry.") from error
