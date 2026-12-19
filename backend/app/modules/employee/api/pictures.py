from app.modules.employee.services.workforce_integrity import review_employee_write, audit_workforce, lock_hierarchy, review_headers

import logging
from uuid import UUID
from fastapi.responses import Response

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.infrastructure.storage import create_storage_backend
from app.modules.employee.models.employee import Employee


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/employees",
    tags=["Employees"],
)

MAX_IMAGE_SIZE = 5 * 1024 * 1024



@router.put(
    "/{employee_id}/picture",
    dependencies=[Depends(require_permission("EMPLOYEE_UPDATE")), Depends(review_employee_write)],
    status_code=status.HTTP_200_OK,
)

async def upload_employee_picture(
    employee_id: UUID,
    picture: UploadFile = File(...),
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        # Restrict employee lookup to the authenticated organization.
        result = await session.execute(
            select(Employee).where(
                Employee.id == employee_id,
                Employee.organization_id
                == current_user.organization_id,
            )
        )
        employee = result.scalar_one_or_none()

        if employee is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Employee not found",
            )

        content = await picture.read(MAX_IMAGE_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Image cannot be empty",
            )

        if len(content) > MAX_IMAGE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Image must not exceed 5 MB",
            )

        storage = create_storage_backend()
        old_file_key = employee.picture_file_key
        new_file_key = None

        try:
            new_file_key = await storage.save_image(
                organization_id=current_user.organization_id,
                category="employees",
                content=content,
            )

            employee.picture_file_key = new_file_key
            await session.commit()

        except ValueError as exc:
            await session.rollback()

            if new_file_key:
                try:
                    await storage.delete(
                        current_user.organization_id,
                        new_file_key,
                    )
                except Exception:
                    logger.exception(
                        "Failed to clean up new employee picture"
                    )

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        except Exception:
            await session.rollback()

            if new_file_key:
                try:
                    await storage.delete(
                        current_user.organization_id,
                        new_file_key,
                    )
                except Exception:
                    logger.exception(
                        "Failed to clean up new employee picture"
                    )

            raise

        # Delete the old image only after the database commit succeeds.
        if old_file_key and old_file_key != new_file_key:
            try:
                await storage.delete(
                    current_user.organization_id,
                    old_file_key,
                )
            except Exception:
                logger.exception(
                    "Could not delete the previous employee picture"
                )

        return {
            "employee_id": str(employee.id),
            "picture_file_key": new_file_key,
            "message": "Employee picture uploaded successfully",
        }

    finally:
        await picture.close()


@router.get(
    "/{employee_id}/picture",
    dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))],
    response_class=Response,
)
async def get_employee_picture(
    employee_id: UUID,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.organization_id == current_user.organization_id,
        )
    )
    employee = result.scalar_one_or_none()

    if employee is None or not employee.picture_file_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee or picture not found",
        )

    storage = create_storage_backend()

    try:
        content, content_type = await storage.read_image(
            organization_id=current_user.organization_id,
            file_key=employee.picture_file_key,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee picture not found",
        ) from None
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee picture not found",
        ) from None

    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store"},
    )
