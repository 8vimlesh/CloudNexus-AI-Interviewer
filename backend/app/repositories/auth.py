from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthSession, User


class AuthRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def by_email(self, email: str):
        return await self.db.scalar(select(User).where(func.lower(User.email) == email))

    async def active_user(self, user_id: UUID, session_id: UUID):
        return await self.db.scalar(
            select(User)
            .join(AuthSession)
            .where(
                User.id == user_id,
                User.is_active.is_(True),
                AuthSession.id == session_id,
                AuthSession.expires_at > func.now(),
            )
        )

    async def revoke(self, user_id: UUID, session_id: UUID):
        # DELETE RETURNING makes a refresh token consumable exactly once.
        return await self.db.scalar(
            delete(AuthSession)
            .where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
                AuthSession.expires_at > func.now(),
            )
            .returning(AuthSession.id)
        )

    async def start(self, session: AuthSession):
        await self.db.execute(
            delete(AuthSession).where(
                AuthSession.user_id == session.user_id, AuthSession.expires_at <= func.now()
            )
        )
        self.db.add(session)
        await self.db.commit()

    async def add_user(self, user: User):
        self.db.add(user)
        await self.db.commit()
