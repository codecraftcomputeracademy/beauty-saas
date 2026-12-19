from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.core.health import SchemaNotReady, require_current_schema
from app.modules.authorization.services.administration_policy import audit_access_change
from app.modules.identity.models.security_session import UserSession
from app.modules.identity.schemas.authentication import AuthenticationResult
from app.modules.identity.schemas.login import LoginRequest
from app.modules.identity.services.authentication_service import AuthenticationError, AuthenticationService
from app.modules.identity.services.login_limits import LoginRateLimit, check_login_budget

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=AuthenticationResult)
async def login(request: LoginRequest, http_request: Request, session: AsyncSession = Depends(get_db_session)):
    hostname = (http_request.url.hostname or "").lower()
    # Keep the legacy body field as a consistency hint, never tenant authority.
    if not hostname or request.hostname.strip().lower() != hostname:
        raise HTTPException(401, "Authentication failed")
    peer = http_request.client.host if http_request.client else "unknown"
    try:
        # An older audit schema can fail only after valid credentials are supplied.
        # Stop before checking credentials or consuming any attempt budget.
        await require_current_schema(session)
        await check_login_budget(session, peer, hostname, request.username)
        return await AuthenticationService(session).authenticate(hostname, request.username, request.password)
    except SchemaNotReady as exc:
        raise HTTPException(
            503, "Sign-in is temporarily unavailable. Ask your administrator to check the database update."
        ) from exc
    except LoginRateLimit as exc:
        raise HTTPException(429, "Too many sign-in attempts. Try again later.",
                            headers={"Retry-After": str(exc.retry_after)}) from exc
    except AuthenticationError as exc:
        raise HTTPException(401, "Authentication failed") from exc


@router.post("/logout", status_code=204)
async def logout(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await session.execute(delete(UserSession).where(
        UserSession.id == current.session_id, UserSession.user_id == current.user_id,
        UserSession.organization_id == current.organization_id,
    ))
    audit_access_change(session, current.organization_id, current.user_id, "SESSION_LOGOUT", current.user_id)
    await session.commit()
    return Response(status_code=204)
