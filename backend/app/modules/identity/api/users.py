from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.modules.identity.schemas.user import (
    ChangePasswordRequest,
    AdminPasswordResetRequest,
    UserCreateRequest,
    UserResponse,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.modules.identity.services.user_management_service import (
    UserManagementService,
)
from app.modules.identity.models.external_user_profile import ExternalUserProfile
from app.modules.identity.models.user import User
from app.modules.identity.schemas.user import ExternalProfileInput
from app.modules.authorization.services.administration_policy import audit_access_change, lock_access_management
from app.modules.authorization.services.authorization_service import AuthorizationService


router = APIRouter(
    prefix="/users",
    tags=["User Management"],
)


@router.get(
    "",
    response_model=list[UserResponse],
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def list_users(
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    return await service.list_users(
        organization_id=current_user.organization_id,
    )


@router.get("/me/access")
async def my_navigation_access(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    authorization = AuthorizationService(session)
    return await authorization.get_access_manifest(current.organization_id, current.user_id)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_permission("USER_VIEW"))],
)
async def get_user(
    user_id: UUID,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    user = await service.get_user(
        organization_id=current_user.organization_id,
        user_id=user_id,
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("USER_CREATE"))],
)
async def create_user(
    request: UserCreateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    try:
        user = await service.create_user(
            organization_id=current_user.organization_id,
            username=request.username,
            password=request.password,
        )
        if request.external_profile is not None:
            session.add(ExternalUserProfile(organization_id=current_user.organization_id, user_id=user.id, **request.external_profile.model_dump()))
        await session.commit()
        await session.refresh(user)
        return user
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "Account change conflicts with an existing record") from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_permission("USER_UPDATE"))],
)
async def update_user(
    user_id: UUID,
    request: UserUpdateRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    try:
        organization = await lock_access_management(session, current_user.organization_id)
        if user_id == organization.administrator_user_id and user_id != current_user.user_id:
            raise HTTPException(403, "Only the organization owner can change their login name")
        user = await service.update_user(
            organization_id=current_user.organization_id,
            user_id=user_id,
            username=request.username,
        )
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        await session.commit()
        await session.refresh(user)
        return user
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "Account change conflicts with an existing record") from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch(
    "/{user_id}/status",
    response_model=UserResponse,
    dependencies=[Depends(require_permission("USER_STATUS_MANAGE"))],
)
async def set_user_status(
    user_id: UUID,
    request: UserStatusRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    try:
        await lock_access_management(session, current_user.organization_id)
        if not await AuthorizationService(session).has_permission(current_user.organization_id, current_user.user_id, "USER_STATUS_MANAGE"):
            raise HTTPException(403, "Permission denied")
        user = await service.set_user_status(
            organization_id=current_user.organization_id,
            user_id=user_id,
            status=request.status,
        )
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        audit_access_change(session, current_user.organization_id, current_user.user_id, "ACCOUNT_STATUS_CHANGED",
                            user_id, after={"status": user.status})
        await session.commit()
        await session.refresh(user)
        return user
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/{user_id}/password-reset",
    response_model=UserResponse,
    dependencies=[Depends(require_permission("USER_PASSWORD_RESET"))],
)
async def reset_user_password(
    user_id: UUID,
    request: AdminPasswordResetRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = UserManagementService(session)
    try:
        user = await service.reset_password(current_user.organization_id, user_id, request.temporary_password,
                                            actor_id=current_user.user_id, actor_password=request.actor_password)
    except PermissionError as exc:
        await session.rollback()
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    await session.commit()
    await session.refresh(user)
    return user


@router.patch(
    "/me/password",
    response_model=UserResponse,
)
async def change_my_password(
    request: ChangePasswordRequest,
    current_user: CurrentUserContext = Depends(get_current_user_context),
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
            raise HTTPException(status_code=404, detail="User not found")
        await session.commit()
        await session.refresh(user)
        return user
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{user_id}/external-profile", dependencies=[Depends(require_permission("USER_VIEW"))])
async def get_external_profile(user_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    user = (await session.execute(select(User).where(User.id == user_id, User.organization_id == current.organization_id))).scalar_one_or_none()
    if user is None: raise HTTPException(status_code=404, detail="User not found")
    if user.principal_type != "EXTERNAL": raise HTTPException(status_code=409, detail="Employee profile details are managed on the Employee record")
    row = (await session.execute(select(ExternalUserProfile).where(ExternalUserProfile.user_id == user.id, ExternalUserProfile.organization_id == current.organization_id))).scalar_one_or_none()
    return row


@router.put("/{user_id}/external-profile", dependencies=[Depends(require_permission("USER_UPDATE"))])
async def save_external_profile(user_id: UUID, request: ExternalProfileInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    user = (await session.execute(select(User).where(User.id == user_id, User.organization_id == current.organization_id))).scalar_one_or_none()
    if user is None: raise HTTPException(status_code=404, detail="User not found")
    if user.principal_type != "EXTERNAL": raise HTTPException(status_code=409, detail="Employee profile details are managed on the Employee record")
    row = (await session.execute(select(ExternalUserProfile).where(ExternalUserProfile.user_id == user.id, ExternalUserProfile.organization_id == current.organization_id))).scalar_one_or_none()
    if row is None:
        row = ExternalUserProfile(organization_id=current.organization_id, user_id=user.id, **request.model_dump())
        session.add(row)
    else:
        for field, value in request.model_dump().items(): setattr(row, field, value)
    await session.commit(); await session.refresh(row)
    return row
