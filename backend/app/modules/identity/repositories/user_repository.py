from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models.user import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_username(self, organization_id: UUID, username: str, *, lock: bool = False) -> User | None:
        normalized = username.strip().lower()
        if not normalized:
            return None
        query = select(User).where(User.organization_id == organization_id, func.lower(User.username) == normalized)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(query)

    async def update_last_login_at(self, user: User) -> None:
        user.last_login_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def get_by_id(self, organization_id: UUID, user_id: UUID) -> User | None:
        return await self.session.scalar(select(User).where(User.id == user_id, User.organization_id == organization_id))
