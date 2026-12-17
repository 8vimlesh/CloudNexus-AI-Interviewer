from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models import User
from app.repositories.auth import AuthRepository
from app.schemas.auth import Role
from app.repositories.hiring import HiringRepository
from app.services.hiring import HiringService
from app.services.auth import AuthService

DB = Annotated[AsyncSession, Depends(get_db)]
Bearer = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


def auth_service(db: DB):
    return AuthService(AuthRepository(db))


Auth = Annotated[AuthService, Depends(auth_service)]


async def get_current_user(token: Bearer, service: Auth) -> User:
    user, _ = await service.authenticate(token.credentials)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: Role):
    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Role does not permit this operation")
        return user

    return check


require_staff = require_role("hr_admin", "sys_admin")
Staff = Annotated[User, Depends(require_staff)]


def hiring_service(db: DB):
    return HiringService(HiringRepository(db))


Hiring = Annotated[HiringService, Depends(hiring_service)]
