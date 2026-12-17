from fastapi import APIRouter

from app.api.dependencies import Auth, Bearer, CurrentUser
from app.schemas.auth import Login, Refresh, TokenPair, UserRead

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenPair)
async def login(data: Login, service: Auth):
    return await service.login(data)


@router.post("/refresh", response_model=TokenPair)
async def refresh(data: Refresh, service: Auth):
    return await service.refresh(data.refresh_token)


@router.post("/logout", status_code=204)
async def logout(token: Bearer, service: Auth):
    await service.logout(token.credentials)


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser):
    return user
