
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.modules.catalog.schemas.service import (
    ServiceCreateRequest,
    ServiceResponse,
    ServiceStatusRequest,
    ServiceUpdateRequest,
)
from app.modules.catalog.services.service_service import ServiceService


router = APIRouter(
    prefix="/services",
    tags=["Services"],
)


@router.get(
    "",
    response_model=list[ServiceResponse],
    dependencies=[Depends(require_permission("SERVICE_VIEW"))],
)
async def list_services(
    category_id: UUID | None = None,
    service_status: str | None = Query(default=None, alias="status"),
    branch_id: UUID | None = None,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = ServiceService(session)

    try:
        return await service.list_services(
            organization_id=current_user.organization_id,
            category_id=category_id,
            status=service_status,
            branch_id=branch_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/{service_id}",
    response_model=ServiceResponse,
    dependencies=[Depends(require_permission("SERVICE_VIEW"))],
)
async def get_service(
    service_id: UUID,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = ServiceService(session)

    result = await service.get_service(
        organization_id=current_user.organization_id,
        service_id=service_id,
    )

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )

    return result


@router.post(
    "",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("SERVICE_CREATE"))],
)
async def create_service(
    request: ServiceCreateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = ServiceService(session)

    try:
        result = await service.create_service(
            organization_id=current_user.organization_id,
            category_id=request.category_id,
            code=request.code,
            name=request.name,
            description=request.description,
            duration_minutes=request.duration_minutes,
            branch_id=request.branch_id,
            service_audience_id=request.service_audience_id,
        )

        await session.commit()
        await session.refresh(result)
        return result

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{service_id}",
    response_model=ServiceResponse,
    dependencies=[Depends(require_permission("SERVICE_UPDATE"))],
)
async def update_service(
    service_id: UUID,
    request: ServiceUpdateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = ServiceService(session)

    try:
        result = await service.update_service(
            organization_id=current_user.organization_id,
            service_id=service_id,
            category_id=request.category_id,
            code=request.code,
            name=request.name,
            description=request.description,
            duration_minutes=request.duration_minutes,
            service_audience_id=request.service_audience_id,
        )

        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )

        await session.commit()
        await session.refresh(result)
        return result

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{service_id}/status",
    response_model=ServiceResponse,
    dependencies=[Depends(require_permission("SERVICE_UPDATE"))],
)
async def set_service_status(
    service_id: UUID,
    request: ServiceStatusRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = ServiceService(session)

    try:
        result = await service.set_service_status(
            organization_id=current_user.organization_id,
            service_id=service_id,
            status=request.status,
        )

        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )

        await session.commit()
        await session.refresh(result)
        return result

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
