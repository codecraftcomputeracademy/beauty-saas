from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from secrets import token_urlsafe
from app.core.config import settings
from app.core.security import hash_password
from app.modules.identity.models.security_session import UserSession
from app.modules.authorization.services.administration_policy import audit_access_change

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.modules.identity.repositories.user_repository import UserRepository
from app.modules.identity.schemas.authentication import AuthenticationResult
from app.modules.organization.services.organization_service import (
    OrganizationService,
)


_dummy_hash = hash_password(token_urlsafe(32))


class AuthenticationError(Exception):
    """Raised when authentication fails."""


class AuthenticationService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.organization_service = OrganizationService(session)
        self.user_repository = UserRepository(session)

    async def authenticate(
        self,
        hostname: str,
        username: str,
        password: str,
    ) -> AuthenticationResult:
        organization = await self.organization_service.get_by_hostname(
            hostname
        )

        user = None
        if organization and organization.status == "ACTIVE" and organization.validity_until >= date.today():
            user = await self.user_repository.get_by_username(organization.id, username, lock=True)
        candidate_hash = user.password_hash if user and user.status == "ACTIVE" else _dummy_hash
        if not verify_password(password, candidate_hash) or user is None or user.status != "ACTIVE":
            raise AuthenticationError("Authentication failed")

        await self.user_repository.update_last_login_at(user)

        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_access_token_expire_minutes)
        session_id = uuid4()
        self.session.add(UserSession(id=session_id, user_id=user.id, organization_id=organization.id, expires_at=expires_at))
        access_token = create_access_token(user.id, organization.id, session_id, expires_at)

        audit_access_change(self.session, organization.id, user.id, "SESSION_STARTED", user.id)
        await self.session.commit()

        return AuthenticationResult(
            access_token=access_token,
            user_id=user.id,
            organization_id=organization.id,
            force_password_change=user.force_password_change,
        )
