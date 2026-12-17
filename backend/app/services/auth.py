from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from jose import JWTError
from starlette.concurrency import run_in_threadpool

from app.core import security
from app.core.config import settings
from app.models import AuthSession, User
from app.repositories.auth import AuthRepository
from app.schemas.auth import AdminCreate, Login, TokenPair

_DUMMY_HASH = security.hash_password("placeholder for unknown accounts")


def unauthorized():
    return HTTPException(
        401, "Invalid credentials or session", headers={"WWW-Authenticate": "Bearer"}
    )


class AuthService:
    def __init__(self, repo: AuthRepository):
        self.repo = repo

    async def create_admin(self, data: AdminCreate):
        if await self.repo.by_email(data.email):
            raise ValueError("Account already exists")
        password_hash = await run_in_threadpool(
            security.hash_password, data.password.get_secret_value()
        )
        await self.repo.add_user(
            User(**data.model_dump(exclude={"password"}), password_hash=password_hash)
        )

    async def login(self, login: Login):
        user = await self.repo.by_email(login.email)
        valid = await run_in_threadpool(
            security.verify_password,
            login.password.get_secret_value(),
            user.password_hash if user else _DUMMY_HASH,
        )
        if not user or not user.is_active or not valid:
            raise unauthorized()
        return await self._issue(user.id)

    async def _issue(self, user_id: UUID):
        sid = uuid4()
        await self.repo.start(
            AuthSession(
                id=sid,
                user_id=user_id,
                expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
            )
        )
        return TokenPair(
            access_token=security.create_access_token(str(user_id), str(sid)),
            refresh_token=security.create_refresh_token(str(user_id), str(sid)),
        )

    async def authenticate(self, token: str, kind: security.TokenType = "access"):
        try:
            claims = security.decode_token(token, kind)
            uid, sid = UUID(claims["sub"]), UUID(claims["sid"])
        except (JWTError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise unauthorized() from exc
        user = await self.repo.active_user(uid, sid)
        if user is None:
            raise unauthorized()
        return user, sid

    async def refresh(self, token: str):
        user, sid = await self.authenticate(token, "refresh")
        if not await self.repo.revoke(user.id, sid):
            raise unauthorized()
        return await self._issue(user.id)

    async def logout(self, token: str):
        user, sid = await self.authenticate(token)
        await self.repo.revoke(user.id, sid)
        await self.repo.db.commit()
