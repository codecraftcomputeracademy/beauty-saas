from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.modules.catalog.schemas.service_price import (
    ServicePriceCreateRequest,
    ServicePriceEndRequest,
    ServicePriceResponse,
)
from app.modules.catalog.services.service_price_service import (
    create_service_price,
    end_service_price,
    get_service_price,
    list_service_price_history,
)


router = APIRouter(
    prefix="",
    tags=["Service Pricing"],
)


@router.post(
    "/service-prices",
    response_model=ServicePriceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("SERVICE_PRICE_CREATE"))],
)
async def create_price(
    request: ServicePriceCreateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        price = await create_service_price(
            session=session,
            organization_id=current_user.organization_id,
            service_id=request.service_id,
            branch_id=request.branch_id,
            price=request.price,
            effective_from=request.effective_from,
        )
        await session.commit()
        await session.refresh(price)
        return price

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/services/{service_id}/price",
    response_model=ServicePriceResponse,
    dependencies=[Depends(require_permission("SERVICE_PRICE_VIEW"))],
)
async def get_applicable_price(
    service_id: UUID,
    branch_id: UUID | None = Query(default=None),
    at_time: datetime | None = Query(default=None),
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        price = await get_service_price(
            session=session,
            organization_id=current_user.organization_id,
            service_id=service_id,
            branch_id=branch_id,
            at_time=at_time,
        )

        if price is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No applicable price found",
            )

        return price

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/services/{service_id}/price-history",
    response_model=list[ServicePriceResponse],
    dependencies=[Depends(require_permission("SERVICE_PRICE_VIEW"))],
)
async def get_price_history(
    service_id: UUID,
    branch_id: UUID | None = Query(default=None),
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        return await list_service_price_history(
            session=session,
            organization_id=current_user.organization_id,
            service_id=service_id,
            branch_id=branch_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.patch(
    "/service-prices/{price_id}/end",
    response_model=ServicePriceResponse,
    dependencies=[Depends(require_permission("SERVICE_PRICE_UPDATE"))],
)
async def end_price(
    price_id: UUID,
    request: ServicePriceEndRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        price = await end_service_price(
            session=session,
            organization_id=current_user.organization_id,
            price_id=price_id,
            effective_until=request.effective_until,
        )

        if price is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service price not found",
            )

        await session.commit()
        await session.refresh(price)
        return price

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc