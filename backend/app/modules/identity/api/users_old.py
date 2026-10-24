from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    require_permission,
)
from app.modules.identity.schemas.user import (
    ChangePasswordRequest,
    UserCreateRequest,
    UserResponse,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.modules.identity.services.user_management_service import (
    UserManagementService,
)


router = APIRouter(
    prefix="/users",
    tags=["User Management"],
)


async def get_db_session():
    async with AsyncSessionLocal() as session:
        yield session


@router.get(
    "",
    response_model=list[UserResponse],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def list_users(
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    return await service.list_users(
        organization_id=current_user.organization_id,
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def get_user(
    user_id: UUID,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    user = await service.get_user(
        organization_id=current_user.organization_id,
        user_id=user_id,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("USER_CREATE"))],
)
async def create_user(
    request: UserCreateRequest,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    try:
        user = await service.create_user(
            organization_id=current_user.organization_id,
            username=request.username,
            password=request.password,
            email=request.email,
            phone=request.phone,
            first_name=request.first_name,
            last_name=request.last_name,
            display_name=request.display_name,
        )

        await session.commit()

        return user

    except ValueError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_permission("USER_UPDATE"))],
)
async def update_user(
    user_id: UUID,
    request: UserUpdateRequest,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    try:
        user = await service.update_user(
            organization_id=current_user.organization_id,
            user_id=user_id,
            username=request.username,
            email=request.email,
            phone=request.phone,
            first_name=request.first_name,
            last_name=request.last_name,
            display_name=request.display_name,
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        await session.commit()

        return user

    except ValueError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/{user_id}/status",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permission("USER_STATUS_MANAGE"))
    ],
)
async def set_user_status(
    user_id: UUID,
    request: UserStatusRequest,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    try:
        user = await service.set_user_status(
            organization_id=current_user.organization_id,
            user_id=user_id,
            status=request.status,
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        await session.commit()

        return user

    except ValueError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/me/password",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def change_my_password(
    request: ChangePasswordRequest,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)

    try:
        user = await service.change_password(
            organization_id=current_user.organization_id,
            user_id=current_user.user_id,
            current_password=request.current_password,
            new_password=request.new_password,
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        await session.commit()

        return user

    except ValueError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )